# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import datetime

from odoo import fields
from odoo.exceptions import ValidationError

from ..models.pms_board_service_legacy import board_compositions
from .common import TestPms


class BoardServiceLegacyCase(TestPms):
    """A migrated board service (breakfast for adults and children) with its
    pricelist rules, two room types and the helpers of the tests."""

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


class TestBoardServiceLegacy(BoardServiceLegacyCase):
    """A board service migrated from the models before board services as
    products (temporary) still makes the guests consume the products of its
    lines, priced by pricelist rules that can say the board service, the
    guests, the room types and the days of the week, and is only offered in
    the room types it had a copy for."""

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


class TestBoardServiceComponentsPerProperty(BoardServiceLegacyCase):
    """Each property, and each room type of a property, consumes the products
    its own copies consumed, not the ones of the other properties."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pms_property2 = cls.env["pms.property"].create(
            {
                "name": "Property 2",
                "company_id": cls.company1.id,
                "default_pricelist_id": cls.pricelist1.id,
            }
        )
        cls.kids_breakfast = cls.env["product.product"].create(
            {
                "name": "Kids breakfast",
                "type": "service",
                "per_day": True,
                "per_person": True,
                "consumed_on": "after",
                "list_price": 3,
            }
        )
        # The board service of the base class: breakfast for adults and for
        # children everywhere; property 1 gives the kids their own
        # breakfast, and its superior rooms only breakfast for adults
        Component = cls.env["pms.board.service.component"]
        Component.create(
            [
                cls._component(cls.breakfast, "adults", cls.pms_property1),
                cls._component(cls.kids_breakfast, "children", cls.pms_property1),
                cls._component(
                    cls.breakfast, "adults", cls.pms_property1, cls.superior
                ),
            ]
        )

    @classmethod
    def _component(cls, product, guests, pms_property=False, room_type=False):
        return {
            "board_service_id": cls.board.id,
            "product_id": product.id,
            "board_guest_type": guests,
            "pms_property_id": pms_property and pms_property.id,
            "pms_room_type_id": room_type and room_type.id,
        }

    def _consumed(self, pms_property, room_type=False):
        return set(
            self.board._get_board_service_products(
                2, 1, pms_property=pms_property, room_type=room_type
            )
        )

    def test_the_most_specific_components_win(self):
        self.assertEqual(
            self._consumed(self.pms_property2),
            {(self.breakfast, "adults"), (self.breakfast, "children")},
        )
        self.assertEqual(
            self._consumed(self.pms_property1, self.standard),
            {(self.breakfast, "adults"), (self.kids_breakfast, "children")},
        )
        self.assertEqual(
            self._consumed(self.pms_property1, self.superior),
            {(self.breakfast, "adults")},
        )
        # Without property: the general ones, unless the context says it
        self.assertEqual(
            set(self.board._get_board_service_products(2, 1)),
            {(self.breakfast, "adults"), (self.breakfast, "children")},
        )
        self.assertEqual(
            set(
                self.board.with_context(
                    pms_property_id=self.pms_property1.id
                )._get_board_service_products(2, 1)
            ),
            {(self.breakfast, "adults"), (self.kids_breakfast, "children")},
        )

    def test_the_guests_consume_the_products_of_their_property(self):
        reservation = self._reservation(self.standard)
        self.assertEqual(
            set(self._board_services(reservation)),
            {(self.breakfast, "adults"), (self.kids_breakfast, "children")},
        )

    def test_changing_the_room_type_changes_the_products(self):
        reservation = self._reservation(self.standard)
        reservation.room_type_id = self.superior
        self.assertEqual(
            set(self._board_services(reservation)), {(self.breakfast, "adults")}
        )

    def test_the_board_price_counts_the_products_of_the_property(self):
        # On a Monday: breakfast for adults 10 (rule), kids breakfast 3 (its
        # price) in property 1; breakfast for children 5 (rule) elsewhere
        self.assertEqual(
            self.board.with_context(
                room_type_id=self.standard.id
            )._get_board_service_price(
                self.pricelist1, self.pms_property1, self.monday, 2, 1
            ),
            23,
        )
        self.assertEqual(
            self.board._get_board_service_price(
                self.pricelist1, self.pms_property2, self.monday, 2, 1
            ),
            25,
        )

    def test_a_room_type_needs_its_property(self):
        with self.assertRaises(ValidationError):
            self.env["pms.board.service.component"].create(
                self._component(self.breakfast, "all", False, self.standard)
            )


class TestBoardCompositions(TestPms):
    """The composition of each property and room type, from the copies."""

    def _copy(self, copy_id, property_id, room_type_id, lines, by_default=False):
        return {
            "id": copy_id,
            "property_id": property_id,
            "room_type_id": room_type_id,
            "by_default": by_default,
            "lines": lines,
        }

    def test_the_most_common_composition_is_the_general_one(self):
        adults_kids = [(1, "adults"), (2, "children")]
        everyone = [(1, "all")]
        copies = [
            self._copy(1, 10, 100, adults_kids),
            self._copy(2, 10, 101, adults_kids),
            self._copy(3, 20, 100, adults_kids),
            self._copy(4, 30, 100, everyone),
            self._copy(5, 30, 101, everyone),
            # Property 40: one room type differs from its property
            self._copy(6, 40, 100, adults_kids),
            self._copy(7, 40, 101, adults_kids),
            self._copy(8, 40, 102, everyone),
            # Without lines: it says nothing
            self._copy(9, 50, 100, []),
        ]
        self.assertEqual(
            board_compositions(copies),
            [
                (False, False, ((1, "adults"), (2, "children"))),
                (30, False, ((1, "all"),)),
                (40, 102, ((1, "all"),)),
            ],
        )

    def test_a_tie_goes_to_the_default_copy(self):
        copies = [
            self._copy(1, 10, 100, [(1, "all")]),
            self._copy(2, 10, 101, [(1, "adults")], by_default=True),
        ]
        self.assertEqual(
            board_compositions(copies),
            [
                (False, False, ((1, "adults"),)),
                (10, 100, ((1, "all"),)),
            ],
        )

    def test_no_copies_no_composition(self):
        self.assertEqual(board_compositions([]), [])

    def test_rebuild_from_the_tables_of_the_copies(self):
        cr = self.env.cr
        cr.execute("SELECT to_regclass('pms_board_service_room_type_rel')")
        if cr.fetchone()[0]:
            self.skipTest("The tables of the copies already exist here")
        breakfast, kids = self.env["product.product"].create(
            [
                {"name": "Breakfast", "type": "service"},
                {"name": "Kids breakfast", "type": "service"},
            ]
        )
        board = self.env["product.template"].create(
            {
                "name": "Bed and breakfast",
                "type": "service",
                "is_board_service": True,
                "board_component_ids": [
                    (0, 0, {"product_id": product.id, "board_guest_type": guests})
                    for product, guests in (
                        (breakfast, "adults"),
                        (breakfast, "children"),
                        (kids, "children"),
                    )
                ],
            }
        )
        pms_property2 = self.env["pms.property"].create(
            {
                "name": "Property 2",
                "company_id": self.company1.id,
                "default_pricelist_id": self.pricelist1.id,
            }
        )
        self.env["pms.board.service.legacy"].create(
            {
                "legacy_id": 1,
                "legacy_board_service_id": 7,
                "board_service_id": board.id,
            }
        )
        cr.execute(
            """
            CREATE TABLE pms_board_service_room_type_rel (
                id int, pms_board_service_id int, pms_property_id int,
                pms_room_type_id int, by_default bool, active bool);
            CREATE TABLE pms_board_service_room_type_line (
                id serial, pms_board_service_room_type_id int, product_id int,
                adults bool, children bool, active bool);
            INSERT INTO pms_board_service_room_type_rel VALUES
                (1, 7, %(p1)s, NULL, false, true),
                (2, 7, %(p2)s, NULL, false, true),
                (3, 7, %(p2)s, NULL, false, false);
            INSERT INTO pms_board_service_room_type_line
                (pms_board_service_room_type_id, product_id, adults, children, active)
            VALUES
                (1, %(breakfast)s, true, true, true),
                (2, %(breakfast)s, true, false, true),
                (2, %(kids)s, false, true, true),
                (3, %(breakfast)s, true, false, true);
            """,
            {
                "p1": self.pms_property1.id,
                "p2": pms_property2.id,
                "breakfast": breakfast.id,
                "kids": kids.id,
            },
        )
        result = self.env["pms.board.service.legacy"]._rebuild_board_components()
        self.assertEqual(list(result), [board])
        # A tie between the properties: the copy with the lowest id wins
        self.assertEqual(
            {
                (c.product_id, c.board_guest_type, c.pms_property_id)
                for c in board.board_component_ids
            },
            {
                (breakfast, "all", self.env["pms.property"]),
                (breakfast, "adults", pms_property2),
                (kids, "children", pms_property2),
            },
        )
