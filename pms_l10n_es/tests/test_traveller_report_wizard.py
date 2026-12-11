import xml.etree.ElementTree as ET
from unittest.mock import Mock, patch

from odoo import fields
from odoo.tests import tagged

from odoo.addons.pms_l10n_es.wizards.traveller_report import (
    _ses_xml_municipality_code,
)

from .common import TestPms

SES_SEND_RESPONSE = """<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
    <soap:Body>
        <ns2:comunicacionResponse
            xmlns:ns2="http://www.soap.servicios.hospedajes.mir.es/comunicacion"
        >
            <respuesta>
                <codigo>0</codigo>
                <descripcion>Ok</descripcion>
                <lote>BATCH-1</lote>
            </respuesta>
        </ns2:comunicacionResponse>
    </soap:Body>
</soap:Envelope>
"""


@tagged("post_install", "-at_install")
class TestTravellerReportWizard(TestPms):
    def setUp(self):
        super().setUp()
        self.sale_channel_direct1 = self.env["pms.sale.channel"].create(
            {
                "name": "Door",
                "channel_type": "direct",
            }
        )
        self.room_type = self.env["pms.room.type"].create(
            {
                "name": "Room type test",
                "default_code": "DBL_Test",
                "class_id": self.room_type_class1.id,
            }
        )
        self.room = self.env["pms.room"].create(
            {
                "pms_property_id": self.pms_property1.id,
                "name": "Room test 1",
                "room_type_id": self.room_type.id,
                "capacity": 2,
            }
        )
        self.pms_property1.write(
            {
                "institution": "ses",
                "email": "hotel@example.com",
                "institution_lessor_id": "Dummy lessor id",
                "institution_user": "user",
                "institution_password": "password",
                "ses_url": "https://ses.example.com",
            }
        )
        self.reservation = self.env["pms.reservation"].create(
            {
                "pms_property_id": self.pms_property1.id,
                "room_type_id": self.room_type.id,
                "preferred_room_id": self.room.id,
                "checkin": fields.Date.today(),
                "checkout": fields.Date.add(fields.Date.today(), days=1),
                "adults": 1,
                "sale_channel_origin_id": self.sale_channel_direct1.id,
                "partner_name": "Test reservation",
            }
        )

    def _create_folio_payment(self, journal_type):
        self.env["account.chart.template"].try_loading(
            "generic_coa", company=self.company1, install_demo=False
        )
        journal = self.env["account.journal"].search(
            [("type", "=", journal_type), ("company_id", "=", self.company1.id)],
            limit=1,
        ) or self.env["account.journal"].create(
            {
                "name": "Journal test",
                "type": journal_type,
                "code": "TEST",
                "company_id": self.company1.id,
            }
        )
        return self.env["account.payment"].create(
            {
                "journal_id": journal.id,
                "payment_type": "inbound",
                "partner_type": "customer",
                "amount": 10,
                "folio_ids": [(6, 0, self.reservation.folio_id.ids)],
            }
        )

    def _ses_payment_type(self):
        xml = self.env["traveller.report.wizard"].generate_xml_reservations(
            self.reservation.ids
        )
        return ET.fromstring(xml).find(".//tipoPago").text

    def test_ses_payment_type_without_confirmed_payments(self):
        """A reservation without confirmed payments is paid at destination"""
        self._create_folio_payment("bank")
        self.assertEqual(self._ses_payment_type(), "DESTI")

    def test_ses_payment_type_cash_payment(self):
        payment = self._create_folio_payment("cash")
        payment.action_post()
        self.assertEqual(self._ses_payment_type(), "EFECT")

    def test_ses_payment_type_bank_payment_not_reconciled(self):
        """A bank payment counts while it waits for the bank statement"""
        payment = self._create_folio_payment("bank")
        payment.action_post()
        self.assertEqual(payment.state, "in_process")
        self.assertEqual(self._ses_payment_type(), "PLATF")

    def test_municipality_code_from_zip(self):
        self.assertEqual(
            _ses_xml_municipality_code("15001", self.pms_property1), "15030"
        )

    def test_send_communication_stores_the_batch(self):
        communication = self.reservation.ses_communication_ids
        response = Mock(text=SES_SEND_RESPONSE)
        with patch(
            "odoo.addons.pms_l10n_es.wizards.traveller_report.requests.request",
            return_value=response,
        ):
            self.env["traveller.report.wizard"].ses_send_communications("RH")
        self.assertEqual(
            communication.state, "to_process", communication.sending_result
        )
        self.assertEqual(communication.batch_id, "BATCH-1")

    def test_force_send_communication_sends_only_that_communication(self):
        communication = self.reservation.ses_communication_ids
        other_reservation = self.env["pms.reservation"].create(
            {
                "pms_property_id": self.pms_property1.id,
                "room_type_id": self.room_type.id,
                "preferred_room_id": self.room.id,
                "checkin": fields.Date.add(fields.Date.today(), days=1),
                "checkout": fields.Date.add(fields.Date.today(), days=2),
                "adults": 1,
                "sale_channel_origin_id": self.sale_channel_direct1.id,
                "partner_name": "Other reservation",
            }
        )
        other_communication = other_reservation.ses_communication_ids
        response = Mock(text=SES_SEND_RESPONSE)
        with patch(
            "odoo.addons.pms_l10n_es.wizards.traveller_report.requests.request",
            return_value=response,
        ):
            communication.force_send_communication()
        self.assertEqual(
            communication.state, "to_process", communication.sending_result
        )
        self.assertEqual(other_communication.state, "to_send")
