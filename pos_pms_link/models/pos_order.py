##############################################################################
#    License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html
#    Copyright (C) 2022 Comunitea Servicios Tecnológicos S.L. All Rights Reserved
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
from odoo import api, fields, models


class PosOrder(models.Model):
    _inherit = "pos.order"

    paid_on_reservation = fields.Boolean("Paid on reservation", default=False)
    pms_reservation_id = fields.Many2one("pms.reservation", string="PMS reservation")

    @api.model
    def _process_order(self, order, existing_order):
        order_id = super()._process_order(order, existing_order)
        if (
            order.get("state") != "draft"
            and order.get("paid_on_reservation")
            and order.get("pms_reservation_id")
        ):
            pos_order = self.browse(order_id)
            pos_order.add_order_lines_to_reservation(pos_order.pms_reservation_id)
        return order_id

    def add_order_lines_to_reservation(self, pms_reservation_id):
        self.lines.filtered(lambda x: not x.pms_service_line_id)._generate_pms_service(
            pms_reservation_id
        )


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    pms_service_line_id = fields.Many2one("pms.service.line", string="PMS Service line")

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + ["pms_service_line_id"]

    def _generate_pms_service(self, pms_reservation_id):
        for line in self:
            vals = {
                "product_id": line.product_id.id,
                "reservation_id": pms_reservation_id.id,
                "is_board_service": False,
                "service_line_ids": [
                    (
                        0,
                        False,
                        {
                            "date": fields.Date.today(),
                            "price_unit": line.price_unit,
                            "discount": line.discount,
                            "day_qty": line.qty,
                        },
                    )
                ],
            }
            service = self.env["pms.service"].sudo().create(vals)

            line.write({"pms_service_line_id": service.service_line_ids.id})
