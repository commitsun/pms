# Copyright 2021 Eric Antones
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models


class PropertyTester(models.Model):
    _name = "pms.property.tester"
    _description = "Property tester"

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True)


class ParentTester(models.Model):
    _name = "pms.parent.tester"
    _description = "Parent tester"
    _check_pms_properties_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company")
    pms_property_ids = fields.Many2many("pms.property.tester")
    child_ids = fields.One2many(
        "pms.child.tester", "parent_id", check_pms_properties=True
    )
    named_child_ids = fields.One2many(
        "pms.child.tester",
        "parent_id",
        domain=[("name", "like", "named")],
        check_pms_properties=True,
    )
    main_child_id = fields.Many2one(
        "pms.child.tester", check_company=True, check_pms_properties=True
    )


class ChildTester(models.Model):
    _name = "pms.child.tester"
    _description = "Child tester"
    _check_pms_properties_auto = True

    name = fields.Char(required=True)
    pms_property_id = fields.Many2one("pms.property.tester")
    parent_id = fields.Many2one("pms.parent.tester", check_pms_properties=True)
