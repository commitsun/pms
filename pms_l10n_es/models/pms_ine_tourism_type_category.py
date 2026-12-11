from odoo import api, fields, models


class PmsIneTourismCategory(models.Model):
    _name = "pms.ine.tourism.type.category"
    _description = "Hotel category in the Ministry of Tourism. Used for INE statistics."

    type = fields.Char(required=True)
    category = fields.Char(required=True)

    @api.depends("type", "category")
    def _compute_display_name(self):
        for record in self:
            record.display_name = record.category + " (" + record.type + ") "
