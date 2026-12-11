from odoo.exceptions import ValidationError

from odoo.addons.base.tests.common import BaseCommon


class TestResPartner(BaseCommon):
    def test_various_partner_is_anonymous_cash_customer(self):
        various_partner = self.env.ref("pms.various_pms_partner")
        self.assertTrue(various_partner.aeat_anonymous_cash_customer)

    def test_various_partner_cannot_be_deleted(self):
        various_partner = self.env.ref("pms.various_pms_partner")
        with self.assertRaises(ValidationError) as error:
            various_partner.unlink()
        self.assertEqual(
            str(error.exception),
            f"The partner {various_partner.name} cannot be deleted",
        )
