from odoo import fields

from .common import TestPms


class TestTravellerReportTemplate(TestPms):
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

    def test_traveller_report_prints_ine_category_in_both_copies(self):
        """The property INE category is printed in the two copies of the
        traveller report"""
        self.pms_property1.ine_category_id = self.env.ref(
            "pms_l10n_es.turism_category_1"
        )
        reservation = self.env["pms.reservation"].create(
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
        html, _report_type = self.env["ir.actions.report"]._render_qweb_html(
            "pms.action_traveller_report",
            reservation.checkin_partner_ids[:1].ids,
        )
        self.assertEqual(html.decode().count("H1 (Hoteles)"), 2)
