from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon

from .common import create_pms_reservation, create_pms_service


@tagged("post_install", "-at_install")
class TestPosPmsLinkFrontend(TestPointOfSaleHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reservation = create_pms_reservation(
            cls.env, cls.main_pos_config.company_id, partner_name="Tour guest"
        )
        cls.reservation_pm = cls.env["pos.payment.method"].create(
            {"name": "Reservation", "split_transactions": False}
        )
        cls.main_pos_config.sudo().write(
            {
                "pay_on_reservation": True,
                "pay_on_reservation_method_id": cls.reservation_pm.id,
            }
        )
        cls.breakfast = cls.env["product.product"].create(
            {
                "name": "Tour breakfast",
                "available_in_pos": True,
                "list_price": 5,
                "taxes_id": False,
            }
        )
        cls.breakfast_service = create_pms_service(cls.reservation, cls.breakfast, 2)

    def test_pay_on_reservation(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()

        self.start_pos_tour("pos_pms_link_pay_on_reservation")

        order = self.main_pos_config.current_session_id.order_ids
        self.assertEqual(order.pms_reservation_id, self.reservation)
        self.assertEqual(
            order.lines.pms_service_line_id.sudo().service_id.product_id,
            self.breakfast | self.whiteboard_pen.product_variant_id,
        )
        self.assertEqual(
            self.reservation.sudo().service_ids.product_id,
            self.breakfast | self.whiteboard_pen.product_variant_id,
        )

    def test_reservation_payment_removed(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()

        self.start_pos_tour("pos_pms_link_reservation_payment_removed")

        order = self.main_pos_config.current_session_id.order_ids
        self.assertRecordValues(
            order,
            [
                {
                    "state": "paid",
                    "paid_on_reservation": False,
                    "pms_reservation_id": False,
                }
            ],
        )
        self.assertEqual(self.reservation.sudo().service_ids.product_id, self.breakfast)

    def test_cash_move_partner(self):
        self.main_pos_config.sudo().cash_move_partner = True
        self.main_pos_config.with_user(self.pos_admin).open_ui()

        self.start_pos_tour("pos_pms_link_cash_move_partner", login="pos_admin")

        session = self.main_pos_config.current_session_id
        self.assertRecordValues(
            session.statement_line_ids,
            [{"amount": -12, "partner_id": self.partner_full.id}],
        )
        self.assertIn(
            "Reason: Laundry - Partner: Partner Full",
            "\n".join(session.message_ids.mapped("body")),
        )
