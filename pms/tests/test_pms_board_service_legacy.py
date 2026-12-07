# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import datetime

from odoo import fields

from .common import TestPms


class TestBoardServiceLegacy(TestPms):
    """A board service migrated from the models before board services as
    products (temporary) still makes the guests consume the products of its
    lines, priced by pricelist rules that can say the board service, the
    guests, the room types and the days of the week, and is only offered in
    the room types it had a copy for."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        RoomType = cls.env["pms.room.type"]
        cls.standard = RoomType.create(
            {
                "pms_property_ids": [cls.pms_property1.id],
                "name": "Standard",
                "default_code": "STD",
                "class_id": cls.room_type_class1.id,
            }
        )
        cls.superior = RoomType.create(
            {
                "pms_property_ids": [cls.pms_property1.id],
                "name": "Superior",
                "default_code": "SUP",
                "class_id": cls.room_type_class1.id,
            }
        )
        for room_type in (cls.standard, cls.superior):
            cls.env["pms.room"].create(
                {
                    "pms_property_id": cls.pms_property1.id,
                    "name": room_type.default_code + "1",
                    "room_type_id": room_type.id,
                    "capacity": 3,
                }
            )
        cls.breakfast = cls.env["product.product"].create(
            {
                "name": "Breakfast",
                "type": "service",
                "per_day": True,
                "per_person": True,
                "consumed_on": "after",
                "list_price": 7,
            }
        )
        cls.board = cls.env["product.template"].create(
            {
                "name": "Bed and breakfast",
                "default_code": "AD",
                "type": "service",
                "is_board_service": True,
                "board_component_ids": [
                    (0, 0, {"product_id": cls.breakfast.id, "board_guest_type": guests})
                    for guests in ("adults", "children")
                ],
            }
        )
        cls.pricelist1.write(
            {"is_pms_available": True, "board_service_ids": [(4, cls.board.id)]}
        )
        # As the migration creates them: the general amounts, the amount of a
        # room type that differed, then the date rules (the newest wins).
        cls._item(10, "adults")
        cls._item(5, "children")
        cls._item(12, "adults", pms_room_type_ids=[(6, 0, cls.superior.ids)])
        cls._item(14, "adults", weekday_saturday=True)
        today = fields.Date.today()
        cls.friday = today + datetime.timedelta(days=(4 - today.weekday()) % 7 + 7)
        cls.saturday = cls.friday + datetime.timedelta(days=1)
        cls.monday = cls.friday + datetime.timedelta(days=3)
        cls.partner = cls.env["res.partner"].create({"name": "Guest"})
        cls.sale_channel = cls.env["pms.sale.channel"].create(
            {"name": "Door", "channel_type": "direct"}
        )

    @classmethod
    def _item(cls, price, guests, **vals):
        return cls.env["product.pricelist.item"].create(
            dict(
                {
                    "pricelist_id": cls.pricelist1.id,
                    "applied_on": "0_product_variant",
                    "product_id": cls.breakfast.id,
                    "compute_price": "fixed",
                    "fixed_price": price,
                    "board_service_tmpl_id": cls.board.id,
                    "board_guest_type": guests,
                },
                **vals,
            )
        )

    def _price(self, room_type, guests, date, board=True):
        kwargs = {}
        if board:
            kwargs = {
                "board_service_id": self.board.id,
                "board_guest_type": guests,
                "room_type_id": room_type.id,
            }
        return self.pricelist1._get_product_price(
            product=self.breakfast,
            quantity=1,
            consumption_date=date,
            pms_property_id=self.pms_property1.id,
            **kwargs,
        )

    def _reservation(self, room_type, **vals):
        return self.env["pms.reservation"].create(
            dict(
                {
                    "checkin": self.friday,
                    "checkout": self.friday + datetime.timedelta(days=2),
                    "room_type_id": room_type.id,
                    "pms_property_id": self.pms_property1.id,
                    "partner_id": self.partner.id,
                    "pricelist_id": self.pricelist1.id,
                    "sale_channel_origin_id": self.sale_channel.id,
                    "adults": 2,
                    "children": 1,
                    "board_service_id": self.board.id,
                },
                **vals,
            )
        )

    def _board_services(self, reservation):
        return {
            (service.product_id, service.board_guest_type): [
                line.price_unit for line in service.service_line_ids.sorted("date")
            ]
            for service in reservation.service_ids.filtered("is_board_service")
        }

    def test_prices_by_guests_room_type_and_day_of_the_week(self):
        self.assertEqual(self._price(self.standard, "adults", self.monday), 10)
        self.assertEqual(self._price(self.superior, "adults", self.monday), 12)
        self.assertEqual(self._price(self.standard, "children", self.monday), 5)
        self.assertEqual(self._price(self.superior, "children", self.monday), 5)
        self.assertEqual(self._price(self.standard, "adults", self.saturday), 14)
        self.assertEqual(self._price(self.superior, "adults", self.saturday), 14)

    def test_the_product_alone_does_not_take_the_board_service_prices(self):
        self.assertEqual(self._price(self.standard, "adults", self.monday, False), 7)

    def test_the_guests_consume_the_products_of_the_board_service(self):
        reservation = self._reservation(self.standard)
        # Friday and Saturday nights: breakfasts on Saturday and Sunday
        self.assertEqual(
            self._board_services(reservation),
            {
                (self.breakfast, "adults"): [14, 10],
                (self.breakfast, "children"): [5, 5],
            },
        )
        adults = reservation.service_ids.filtered(
            lambda service: service.board_guest_type == "adults"
        )
        self.assertEqual(set(adults.service_line_ids.mapped("day_qty")), {2})

    def test_changing_the_guests_does_not_duplicate_the_services(self):
        reservation = self._reservation(self.superior)
        reservation.adults = 1
        services = reservation.service_ids.filtered("is_board_service")
        self.assertEqual(len(services), 2)
        adults = services.filtered(lambda s: s.board_guest_type == "adults")
        self.assertEqual(set(adults.service_line_ids.mapped("day_qty")), {1})
        reservation.children = 0
        self.assertEqual(
            reservation.service_ids.filtered("is_board_service").mapped(
                "board_guest_type"
            ),
            ["adults"],
        )

    def test_offered_only_in_the_room_types_it_had_a_copy_for(self):
        self.board.board_room_type_ids = [(6, 0, self.standard.ids)]
        values = {
            "pricelist_id": self.pricelist1.id,
            "pms_property_id": self.pms_property1.id,
            "checkin": self.friday,
            "checkout": self.monday,
        }
        Reservation = self.env["pms.reservation"]
        standard = Reservation.new(dict(values, room_type_id=self.standard.id))
        superior = Reservation.new(dict(values, room_type_id=self.superior.id))
        # The new reservations hold new versions of the board services
        self.assertIn(self.board, standard.allowed_board_service_ids._origin)
        self.assertNotIn(self.board, superior.allowed_board_service_ids._origin)

    def test_a_copy_id_gives_its_board_service(self):
        self.env["pms.board.service.legacy"].create(
            {
                "legacy_id": 71,
                "legacy_board_service_id": 7,
                "board_service_id": self.board.id,
                "pms_property_id": self.pms_property1.id,
                "pms_room_type_id": self.standard.id,
            }
        )
        Legacy = self.env["pms.board.service.legacy"]
        self.assertEqual(Legacy._board_service_from_legacy(7), self.board)
        self.assertFalse(Legacy._board_service_from_legacy(8))
