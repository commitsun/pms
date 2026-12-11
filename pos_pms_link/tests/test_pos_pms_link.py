from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon

from .common import create_pms_reservation, create_pms_service


@tagged("post_install", "-at_install")
class TestPosPmsLink(TestPoSCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.basic_config
        cls.reservation = create_pms_reservation(cls.env, cls.company)
        cls.reservation_pm = cls.env["pos.payment.method"].create(
            {"name": "Reservation", "split_transactions": False}
        )
        cls.config.sudo().write(
            {
                "pay_on_reservation": True,
                "pay_on_reservation_method_id": cls.reservation_pm.id,
                "reservation_allowed_propertie_ids": [
                    (6, 0, cls.reservation.pms_property_id.ids)
                ],
            }
        )
        cls.coffee = cls.create_product("Coffee", cls.categ_basic, 10)
        cls.breakfast = cls.create_product("Breakfast", cls.categ_basic, 8)
        cls.pos_user = new_test_user(
            cls.env,
            login="pos_pms_link_user",
            groups="base.group_user,point_of_sale.group_pos_user",
        )

    def _sync_order(self, lines, payments, reservation=None, state="paid"):
        order_args = {"state": state}
        if reservation:
            order_args.update(
                {"paid_on_reservation": True, "pms_reservation_id": reservation.id}
            )
        order_data = self.create_ui_order_data(
            lines, pos_order_ui_args=order_args, payments=payments
        )
        result = self.env["pos.order"].sync_from_ui([order_data])
        return self.env["pos.order"].browse(result["pos.order"][0]["id"])

    def _create_reservation(self, checkin):
        reservation = self.reservation.sudo()
        return reservation.create(
            {
                "checkin": checkin,
                "checkout": checkin + timedelta(days=1),
                "room_type_id": reservation.room_type_id.id,
                "partner_id": reservation.partner_id.id,
                "pms_property_id": reservation.pms_property_id.id,
                "pricelist_id": reservation.pricelist_id.id,
                "sale_channel_origin_id": reservation.sale_channel_origin_id.id,
            }
        )

    def test_pay_on_reservation_adds_the_lines_as_services(self):
        self.open_new_session()

        order = self._sync_order(
            [(self.coffee, 2)], [(self.reservation_pm, 20)], self.reservation
        )

        self.assertEqual(order.pms_reservation_id, self.reservation)
        self.assertRecordValues(
            order.lines.pms_service_line_id.sudo(),
            [
                {
                    "reservation_id": self.reservation.id,
                    "product_id": self.coffee.id,
                    "date": fields.Date.today(),
                    "day_qty": 2,
                    "price_unit": 10,
                }
            ],
        )

    def test_reservation_services_are_not_added_again(self):
        service = create_pms_service(self.reservation, self.breakfast, 2)
        self.open_new_session()

        order = self._sync_order(
            [
                {
                    "product": self.breakfast,
                    "quantity": 2,
                    "pms_service_line_id": service.service_line_ids.id,
                },
                (self.coffee, 1),
            ],
            [(self.reservation_pm, 26)],
            self.reservation,
        )

        breakfast_line = order.lines.filtered(
            lambda line: line.product_id == self.breakfast
        )
        self.assertEqual(breakfast_line.pms_service_line_id, service.service_line_ids)
        new_services = self.reservation.sudo().service_ids - service
        self.assertEqual(new_services.product_id, self.coffee)

    def test_draft_orders_do_not_add_services(self):
        self.open_new_session()

        order = self._sync_order(
            [(self.coffee, 1)], [], self.reservation, state="draft"
        )

        self.assertFalse(order.lines.pms_service_line_id)

    def test_closing_leaves_out_the_orders_paid_on_reservation(self):
        session = self.open_new_session()
        self._sync_order([(self.coffee, 1)], [(self.cash_pm1, 10)])
        self._sync_order(
            [(self.coffee, 2)], [(self.reservation_pm, 20)], self.reservation
        )

        session.post_closing_cash_details(10)
        session.close_session_from_ui()

        self.assertEqual(session.state, "closed")
        self.assertEqual(sum(session.move_id.line_ids.mapped("debit")), 10)

    def test_cash_move_partner(self):
        session = self.open_new_session()

        session.try_cash_in_out(
            "in",
            50,
            "Change",
            self.env.user.partner_id.id,
            {
                "translatedType": "in",
                "formattedAmount": "50",
                "cash_move_partner_id": self.customer.id,
            },
        )

        self.assertEqual(session.statement_line_ids.partner_id, self.customer)

    def test_pos_reservations_are_the_ones_staying_today(self):
        create_pms_service(self.reservation, self.breakfast, 2)
        today = fields.Date.context_today(self.reservation)
        self._create_reservation(today + timedelta(days=1))
        self._create_reservation(today).action_cancel()
        other_property_reservation = create_pms_reservation(
            self.env, self.company, code="OTHER"
        )
        Reservation = self.env["pms.reservation"].with_user(self.pos_user)

        reservations = Reservation.get_pos_reservations(self.config.id)

        self.assertEqual([r["id"] for r in reservations], self.reservation.ids)
        self.assertEqual(
            reservations[0]["services"][0]["lines"][0]["day_qty"],
            2,
        )

        self.config.sudo().reservation_allowed_propertie_ids = False
        reservations = Reservation.get_pos_reservations(self.config.id)

        self.assertIn(other_property_reservation.id, [r["id"] for r in reservations])

    def test_pos_reservations_need_access_to_the_pos(self):
        user = new_test_user(self.env, login="pos_pms_link_no_pos")

        with self.assertRaises(AccessError):
            self.env["pms.reservation"].with_user(user).get_pos_reservations(
                self.config.id
            )

    def test_load_reservation_counts_what_other_orders_served(self):
        service = create_pms_service(self.reservation, self.breakfast, 3)
        self.open_new_session()
        order = self._sync_order(
            [
                {
                    "product": self.breakfast,
                    "quantity": 1,
                    "pms_service_line_id": service.service_line_ids.id,
                }
            ],
            [(self.cash_pm1, 8)],
        )
        Reservation = self.env["pms.reservation"].with_user(self.pos_user)

        records = Reservation.load_reservation_from_pos(
            self.reservation.id, self.config.id, []
        )

        self.assertEqual(records["pms.reservation"][0]["id"], self.reservation.id)
        self.assertEqual(
            [
                (line["id"], line["_pos_served_qty"])
                for line in records["pms.service.line"]
            ],
            [(service.service_line_ids.id, 1)],
        )
        records = Reservation.load_reservation_from_pos(
            self.reservation.id, self.config.id, [order.uuid]
        )
        self.assertEqual(records["pms.service.line"][0]["_pos_served_qty"], 0)

    def test_load_reservation_only_if_staying_today(self):
        tomorrow = fields.Date.context_today(self.reservation) + timedelta(days=1)
        reservation = self._create_reservation(tomorrow)

        records = (
            self.env["pms.reservation"]
            .with_user(self.pos_user)
            .load_reservation_from_pos(reservation.id, self.config.id, [])
        )

        self.assertEqual(records["pms.reservation"], [])

    def test_pos_loads_the_reservations_of_its_orders(self):
        service = create_pms_service(self.reservation, self.breakfast, 1)
        data = {
            "pos.order": [{"pms_reservation_id": False}],
            "pos.order.line": [
                {"pms_service_line_id": service.service_line_ids.id},
                {"pms_service_line_id": False},
            ],
        }

        data["pms.service.line"] = (
            self.env["pms.service.line"]
            .with_user(self.pos_user)
            ._load_pos_data_search_read(data, self.config)
        )
        reservations = (
            self.env["pms.reservation"]
            .with_user(self.pos_user)
            ._load_pos_data_search_read(data, self.config)
        )

        self.assertEqual(
            [line["id"] for line in data["pms.service.line"]],
            service.service_line_ids.ids,
        )
        self.assertEqual([r["id"] for r in reservations], self.reservation.ids)
