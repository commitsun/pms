##############################################################################
#    License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html
#    Copyright (C) 2023 Comunitea Servicios Tecnológicos S.L. All Rights Reserved
#    Vicente Ángel Gutiérrez <vicente@comunitea.com>
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as published
#    by the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################

from odoo import api, models


class PosSession(models.Model):
    _inherit = "pos.session"

    @api.model
    def _load_pos_data_models(self, config):
        # The service lines go first: the reservations of the loaded orders
        # include the ones of their service lines
        return super()._load_pos_data_models(config) + [
            "pms.service.line",
            "pms.reservation",
        ]

    def _accumulate_amounts(self, data):
        # The orders paid on a reservation are invoiced with its folio
        return super(
            PosSession, self.with_context(pos_pms_link_skip_reservation_orders=True)
        )._accumulate_amounts(data)

    def _get_closed_orders(self):
        orders = super()._get_closed_orders()
        if self.env.context.get("pos_pms_link_skip_reservation_orders"):
            orders = orders.filtered(lambda order: not order.pms_reservation_id)
        return orders

    def _prepare_account_bank_statement_line_vals(
        self, session, sign, amount, reason, partner_id, extras
    ):
        vals = super()._prepare_account_bank_statement_line_vals(
            session, sign, amount, reason, partner_id, extras
        )
        if extras.get("cash_move_partner_id"):
            vals["partner_id"] = extras["cash_move_partner_id"]
        return vals
