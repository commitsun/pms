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


class PMSReservation(models.Model):
    _name = "pms.reservation"
    _inherit = ["pms.reservation", "pos.load.mixin"]

    @api.model
    def _load_pos_data_domain(self, data, config):
        reservation_ids = {
            order["pms_reservation_id"]
            for order in data.get("pos.order", [])
            if order.get("pms_reservation_id")
        }
        reservation_ids |= {
            line["reservation_id"] for line in data.get("pms.service.line", [])
        }
        return [("id", "in", list(reservation_ids))]

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            "id",
            "name",
            "state",
            "partner_name",
            "rooms",
            "adults",
            "children",
            "checkin",
            "checkout",
            "folio_internal_comment",
        ]

    @api.model
    def _load_pos_data_search_read(self, data, config):
        # The POS users may not be PMS users: the domain limits the read to
        # the reservations of the orders loaded in the POS
        return super(PMSReservation, self.sudo())._load_pos_data_search_read(
            data, config
        )

    @api.model
    def _get_pos_reservation_domain(self, config):
        today = fields.Date.context_today(self)
        domain = [
            ("state", "!=", "cancel"),
            ("checkin", "<=", today),
            ("checkout", ">=", today),
        ]
        properties = config.sudo().reservation_allowed_propertie_ids
        if properties:
            domain.append(("pms_property_id", "in", properties.ids))
        return domain

    @api.model
    def _get_pos_config(self, config_id):
        """The POS config of the reservations read with sudo, if the user can
        read it"""
        config = self.env["pos.config"].browse(config_id)
        config.check_access("read")
        return config

    @api.model
    def get_pos_reservations(self, config_id):
        """Reservations that can be charged from the POS, with their services,
        to choose one of them in the POS"""
        config = self._get_pos_config(config_id)
        reservations = self.sudo().search(self._get_pos_reservation_domain(config))
        return [
            {
                **reservation.read(self._load_pos_data_fields(config))[0],
                "services": [
                    {
                        "id": service.id,
                        "name": service.name,
                        "lines": [
                            {
                                "id": line.id,
                                "date": line.date,
                                "product": line.product_id.display_name,
                                "day_qty": line.day_qty,
                            }
                            for line in service.service_line_ids
                        ],
                    }
                    for service in reservation.service_ids
                ],
            }
            for reservation in reservations
        ]

    @api.model
    def load_reservation_from_pos(self, reservation_id, config_id, order_uuids):
        """The reservation and its service lines of today, with the quantity
        already served in the POS orders that are not ``order_uuids``"""
        config = self._get_pos_config(config_id)
        reservation = self.sudo().search(
            self._get_pos_reservation_domain(config) + [("id", "=", reservation_id)]
        )
        service_lines = reservation.service_ids.service_line_ids.filtered(
            lambda line: line.date == fields.Date.context_today(self)
        )
        service_lines_data = service_lines._load_pos_data_read(service_lines, config)
        for line_data in service_lines_data:
            pos_lines = service_lines.browse(line_data["id"]).pos_order_line_ids
            line_data["_pos_served_qty"] = sum(
                pos_lines.filtered(
                    lambda line: line.order_id.state != "cancel"
                    and line.order_id.uuid not in order_uuids
                ).mapped("qty")
            )
        return {
            "pms.reservation": reservation._load_pos_data_read(reservation, config),
            "pms.service.line": service_lines_data,
        }
