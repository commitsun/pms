from lxml import etree

from odoo.addons.base.tests.common import BaseCommon


class TestHrPropertyViews(BaseCommon):
    def test_workplaces_on_employee_card_without_work_phone(self):
        view = self.env.ref("hr.hr_kanban_view_employees")
        arch = etree.fromstring(
            self.env["hr.employee"].get_view(view.id, "kanban")["arch"]
        )
        self.assertTrue(arch.xpath("//field[@name='property_ids']"))
        self.assertFalse(
            arch.xpath(
                "//*[contains(@t-if, 'work_phone')]//field[@name='property_ids']"
            )
        )

    def test_employees_tab_of_property_has_title(self):
        view = self.env.ref("pms.pms_property_views_form")
        arch = etree.fromstring(
            self.env["pms.property"].get_view(view.id, "form")["arch"]
        )
        page = arch.xpath("//page[@name='staff_property']")[0]
        self.assertEqual(page.get("string"), "Employees")
