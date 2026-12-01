# Copyright 2021 Eric Antones
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError
from odoo.orm.model_classes import add_to_registry
from odoo.tests import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.multi_pms_properties import (
    _description_domain,
    _description_domain_origin,
)


@tagged("-at_install", "post_install")
class TestMultiPmsProperties(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from .multi_pms_properties_tester import (
            ChildTester,
            ParentTester,
            PropertyTester,
        )

        tester_models = [PropertyTester, ParentTester, ChildTester]
        model_names = [model._name for model in tester_models]
        for model in tester_models:
            add_to_registry(cls.registry, model)
        cls.registry._setup_models__(cls.env.cr, model_names)
        cls.registry.init_models(cls.env.cr, model_names, {"models_to_check": True})
        for model_name in model_names:
            cls.addClassCleanup(cls.registry.__delitem__, model_name)
        cls.Property = cls.env["pms.property.tester"]
        cls.Parent = cls.env["pms.parent.tester"]
        cls.Child = cls.env["pms.child.tester"]
        cls.company = cls.env.company
        cls.other_company = cls.env["res.company"].create({"name": "Other company"})
        cls.property1, cls.property2, cls.property3 = cls.Property.create(
            [
                {"name": f"Property {i}", "company_id": cls.company.id}
                for i in range(1, 4)
            ]
        )
        cls.other_company_property = cls.Property.create(
            {"name": "Other company property", "company_id": cls.other_company.id}
        )

    def _create_parent(self, properties, **vals):
        return self.Parent.create(
            {
                "name": "Parent",
                "pms_property_ids": [Command.set(properties.ids)],
                **vals,
            }
        )

    def _create_child(self, pms_property, parent=None):
        return self.Child.create(
            {
                "name": "Child",
                "pms_property_id": pms_property.id,
                "parent_id": parent.id if parent else False,
            }
        )

    def _eval_domain(self, model, fname, eval_context):
        field = self.env[model]._fields[fname]
        return safe_eval(_description_domain(field, self.env), eval_context)

    # Consistency checks on create and write

    def test_child_in_one_of_the_parent_properties(self):
        parent = self._create_parent(self.property1 | self.property2)
        self._create_child(self.property1, parent)

    def test_child_outside_the_parent_properties(self):
        parent = self._create_parent(self.property1 | self.property2)
        with self.assertRaisesRegex(UserError, "Incompatible properties"):
            self._create_child(self.property3, parent)

    def test_child_without_property_on_parent_with_properties(self):
        parent = self._create_parent(self.property1)
        with self.assertRaisesRegex(UserError, "Incompatible properties"):
            self._create_child(self.Property, parent)

    def test_parent_without_properties_takes_any_child(self):
        parent = self._create_parent(self.Property)
        self._create_child(self.property3, parent)

    def test_move_child_out_of_the_parent_properties(self):
        parent = self._create_parent(self.property1)
        child = self._create_child(self.property1, parent)
        with self.assertRaisesRegex(UserError, "Incompatible properties"):
            child.pms_property_id = self.property2

    def test_remove_from_parent_the_property_of_a_child(self):
        parent = self._create_parent(self.property1 | self.property2)
        self._create_child(self.property2, parent)
        with self.assertRaisesRegex(UserError, "Incompatible properties"):
            parent.pms_property_ids = self.property1

    def test_company_other_than_the_properties_company(self):
        with self.assertRaisesRegex(UserError, "company other than"):
            self._create_parent(self.property1, company_id=self.other_company.id)

    def test_properties_from_several_companies(self):
        with self.assertRaisesRegex(UserError, "company other than"):
            self._create_parent(
                self.property1 | self.other_company_property,
                company_id=self.company.id,
            )

    # Domain offered by check_pms_properties fields

    def test_domain_many2one(self):
        parent1 = self._create_parent(self.property1 | self.property2)
        self._create_parent(self.property2)
        parent_all = self._create_parent(self.Property)
        domain = self._eval_domain(
            "pms.child.tester", "parent_id", {"pms_property_id": self.property1.id}
        )
        self.assertEqual(self.Parent.search(domain), parent1 | parent_all)

    def test_domain_one2many(self):
        child1 = self._create_child(self.property1)
        child2 = self._create_child(self.property2)
        self._create_child(self.property3)
        child_none = self._create_child(self.Property)
        domain = self._eval_domain(
            "pms.parent.tester",
            "child_ids",
            {"pms_property_ids": (self.property1 | self.property2).ids},
        )
        self.assertEqual(self.Child.search(domain), child1 | child2 | child_none)

    def test_domain_explicit_domain_left_to_odoo(self):
        field = self.Parent._fields["named_child_ids"]
        self.assertEqual(
            _description_domain(field, self.env),
            _description_domain_origin(field, self.env),
        )

    def test_domain_check_company_left_to_odoo(self):
        field = self.Parent._fields["main_child_id"]
        self.assertEqual(
            _description_domain(field, self.env),
            _description_domain_origin(field, self.env),
        )
