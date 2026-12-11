from odoo import api, models
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.ondelete(at_uninstall=False)
    def _unlink_except_various_partner(self):
        various_partner = self.env.ref("pms.various_pms_partner")
        if various_partner.id in self.ids:
            raise ValidationError(
                self.env._(
                    "The partner %(partner)s cannot be deleted",
                    partner=various_partner.name,
                )
            )
