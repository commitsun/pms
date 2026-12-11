from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    # pylint: disable=W8110
    def _compute_l10n_es_is_simplified(self):
        super()._compute_l10n_es_is_simplified()
        various_partner = self.env.ref("pms.various_pms_partner")
        for move in self:
            if (
                move.country_code == "ES"
                and move.commercial_partner_id == various_partner
            ):
                move.l10n_es_is_simplified = True
