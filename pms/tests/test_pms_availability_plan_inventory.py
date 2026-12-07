# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import datetime

from odoo import fields

from .common import TestPms


class TestAvailabilityPlanInventory(TestPms):
    """The inventory per availability plan (temporary) works as before
    ``pms.inventory.rule``: each plan caps the rates that use it with the
    lowest of its quota and maximum availability, and every night sold takes
    one from the quota of every plan."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.room_type = cls.env["pms.room.type"].create(
            {
                "pms_property_ids": [cls.pms_property1.id],
                "name": "Double",
                "default_code": "DBL",
                "class_id": cls.room_type_class1.id,
            }
        )
        for name in ("101", "102", "103"):
            cls.env["pms.room"].create(
                {
                    "pms_property_id": cls.pms_property1.id,
                    "name": name,
                    "room_type_id": cls.room_type.id,
                    "capacity": 2,
                }
            )
        cls.ota_plan = cls.availability_plan1
        cls.direct_plan = cls.env["pms.availability.plan"].create(
            {"name": "Direct sales"}
        )
        cls.direct_pricelist = cls.env["product.pricelist"].create(
            {
                "name": "Direct rate",
                "availability_plan_id": cls.direct_plan.id,
                "is_pms_available": True,
            }
        )
        cls.night = fields.Date.today() + datetime.timedelta(days=5)
        Inventory = cls.env["pms.availability.plan.inventory"]
        cls.ota_row = Inventory.create(
            {
                "availability_plan_id": cls.ota_plan.id,
                "pms_property_id": cls.pms_property1.id,
                "room_type_id": cls.room_type.id,
                "date": cls.night,
                "quota": 1,
                "max_avail": 2,
            }
        )
        cls.direct_row = Inventory.create(
            {
                "availability_plan_id": cls.direct_plan.id,
                "pms_property_id": cls.pms_property1.id,
                "room_type_id": cls.room_type.id,
                "date": cls.night,
                "quota": 2,
                "max_avail": -1,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Guest"})
        cls.sale_channel = cls.env["pms.sale.channel"].create(
            {"name": "Door", "channel_type": "direct"}
        )

    def _cap(self, **context):
        caps = (
            self.env["pms.inventory.rule"]
            .with_context(**context)
            .get_inventory_caps(
                self.pms_property1.id,
                self.night,
                self.night,
                room_type_ids=self.room_type.ids,
            )
        )
        return caps.get((self.room_type.id, self.night))

    def _sell_the_night(self):
        self.env["pms.reservation"].create(
            {
                "checkin": self.night,
                "checkout": self.night + datetime.timedelta(days=1),
                "room_type_id": self.room_type.id,
                "pms_property_id": self.pms_property1.id,
                "partner_id": self.partner.id,
                "pricelist_id": self.direct_pricelist.id,
                "sale_channel_origin_id": self.sale_channel.id,
                "adults": 1,
            }
        )
        self.env.invalidate_all()

    def test_each_plan_caps_with_its_lowest_limit(self):
        self.assertEqual(self._cap(legacy_availability_plan_id=self.ota_plan.id), 1)
        self.assertEqual(self._cap(legacy_availability_plan_id=self.direct_plan.id), 2)

    def test_the_rate_decides_the_plan(self):
        self.assertEqual(self._cap(pricelist_id=self.direct_pricelist.id), 2)
        self.assertEqual(self._cap(pricelist_id=self.pricelist1.id), 1)

    def test_a_plan_without_limits_does_not_cap(self):
        self.direct_row.quota = -1
        self.assertIsNone(self._cap(legacy_availability_plan_id=self.direct_plan.id))

    def test_without_a_plan_the_rows_do_not_count(self):
        self.assertIsNone(self._cap())

    def test_a_night_sold_takes_one_from_every_plan(self):
        self._sell_the_night()
        self.assertEqual((self.ota_row.quota, self.direct_row.quota), (0, 1))
        # The maximum availability is not a counter
        self.assertEqual((self.ota_row.max_avail, self.direct_row.max_avail), (2, -1))

    def test_a_closed_or_unlimited_quota_is_left_as_it_is(self):
        self.ota_row.quota = 0
        self.direct_row.quota = -1
        self._sell_the_night()
        self.assertEqual((self.ota_row.quota, self.direct_row.quota), (0, -1))
