from odoo.addons.base.tests.common import BaseCommon


class TestResPartner(BaseCommon):
    def test_various_partner_is_anonymous_cash_customer(self):
        various_partner = self.env.ref("pms.various_pms_partner")
        self.assertTrue(various_partner.aeat_anonymous_cash_customer)
