# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class FolioPaymentLink(models.TransientModel):
    _inherit = "payment.link.wizard"
    _description = "Generate Folio Payment Link"

    def _prepare_query_params(self, related_document):
        """Override of `payment` to add the folio and its property to the link.

        The folio links the payment to it, and the property filters the
        providers offered on the payment page.
        """
        params = super()._prepare_query_params(related_document)
        if self.res_model == "pms.folio":
            params.update(
                {
                    "pms_folio_id": related_document.id,
                    "pms_property_id": related_document.pms_property_id.id,
                }
            )
        return params
