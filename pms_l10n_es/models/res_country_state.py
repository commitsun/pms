from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResCountryState(models.Model):
    _inherit = "res.country.state"

    ine_code = fields.Char(string="INE State Code")

    @api.constrains("ine_code")
    def _check_ine_code(self):
        for record in self:
            if record.country_id.code == "ES" and not record.ine_code:
                raise ValidationError(
                    self.env._(
                        "The state %(state)s of %(country)s must have an INE code",
                        state=record.name,
                        country=record.country_id.name,
                    )
                )
