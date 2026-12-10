from datetime import date, timedelta

from odoo.addons.pms.tests.common import TestPms


class TestPmsCheckinPartner(TestPms):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        room_type = cls.env["pms.room.type"].create(
            {
                "pms_property_ids": [cls.pms_property1.id],
                "name": "Triple",
                "default_code": "TRP",
                "class_id": cls.room_type_class1.id,
            }
        )
        cls.env["pms.room"].create(
            {
                "pms_property_id": cls.pms_property1.id,
                "name": "Triple 101",
                "room_type_id": room_type.id,
                "capacity": 3,
            }
        )
        sale_channel = cls.env["pms.sale.channel"].create(
            {
                "name": "Door",
                "channel_type": "direct",
            }
        )
        cls.host = cls.env["res.partner"].create(
            {
                "firstname": "Miguel",
                "lastname": "Pérez",
                "lastname2": "Gómez",
            }
        )
        checkin = date(2012, 1, 14)
        cls.reservation = cls.env["pms.reservation"].create(
            {
                "checkin": checkin,
                "checkout": checkin + timedelta(days=3),
                "room_type_id": room_type.id,
                "partner_id": cls.host.id,
                "adults": 3,
                "pms_property_id": cls.pms_property1.id,
                "sale_channel_origin_id": sale_channel.id,
            }
        )

    def test_partner_created_with_second_lastname(self):
        """The partner created from the checkin data gets the second lastname"""
        checkin = self.env["pms.checkin.partner"].create(
            {
                "reservation_id": self.reservation.id,
                "firstname": "Ana",
                "lastname": "López",
                "lastname2": "Ruiz",
            }
        )
        self.assertEqual(checkin.partner_id.lastname2, "Ruiz")

    def test_second_lastname_alone_creates_partner(self):
        """The second lastname is enough to create the partner"""
        checkin = self.env["pms.checkin.partner"].create(
            {
                "reservation_id": self.reservation.id,
                "lastname2": "Ruiz",
            }
        )
        self.assertEqual(checkin.partner_id.lastname2, "Ruiz")

    def test_name_includes_second_lastname(self):
        """The name of a checkin without partner includes the second lastname"""
        checkin = self.env["pms.checkin.partner"].new(
            {
                "firstname": "Ana",
                "lastname": "López",
                "lastname2": "Ruiz",
            }
        )
        self.assertIn("Ruiz", checkin.name)

    def test_second_lastname_synced_with_partner(self):
        """The second lastname comes from the partner and goes back to it"""
        checkin = self.env["pms.checkin.partner"].create(
            {
                "reservation_id": self.reservation.id,
                "partner_id": self.host.id,
            }
        )
        self.assertEqual(checkin.lastname2, "Gómez")
        checkin.lastname2 = "Ruiz"
        self.assertEqual(self.host.lastname2, "Ruiz")

    def test_traveller_report_shows_second_lastname(self):
        """Both copies of the traveller report show the second lastname"""
        arch = self.env.ref("pms.traveller_report")._get_combined_arch()
        after_lastname = arch.xpath(
            "//span[@t-field='docs.lastname']/following-sibling::*[1]/@t-field"
        )
        self.assertEqual(after_lastname, ["docs.lastname2", "docs.lastname2"])
