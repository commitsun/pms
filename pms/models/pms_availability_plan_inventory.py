# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Inventory per availability plan, as it worked before ``pms.inventory.rule``.

TEMPORARY. A property whose revenue team loads a quota per availability plan
(one for the direct sales, another one for the OTAs...) keeps working exactly
as before the inventory moved to ``pms.inventory.rule``, until it is moved to
its scopes:

* the quota of a plan is a counter of the rooms left to sell on the night: the
  revenue team writes what is left, and every night sold, whatever its rate,
  takes one from the quota of every plan;
* what a plan offers on a night is the lowest of its quota, its maximum
  availability and the real availability;
* a night with a row here is decided by it for the plan of the rate being sold
  (or the plan an API client publishes); any other night follows
  ``pms.inventory.rule``.

Only the properties the database asked to keep per plan when it was migrated
(system parameter ``pms.legacy_inventory_per_plan``) have rows; the others are
on the new model.
"""

from odoo import api, fields, models

NO_LIMIT = -1


class PmsAvailabilityPlanInventory(models.Model):
    _name = "pms.availability.plan.inventory"
    _description = "Inventory per availability plan (legacy)"
    _order = "date, availability_plan_id, room_type_id"

    availability_plan_id = fields.Many2one(
        string="Availability Plan",
        comodel_name="pms.availability.plan",
        required=True,
        index=True,
        ondelete="cascade",
    )
    pms_property_id = fields.Many2one(
        string="Property",
        comodel_name="pms.property",
        required=True,
        index=True,
        ondelete="cascade",
    )
    room_type_id = fields.Many2one(
        string="Room Type",
        comodel_name="pms.room.type",
        required=True,
        index=True,
        ondelete="cascade",
    )
    date = fields.Date(required=True, index=True)
    quota = fields.Integer(
        default=NO_LIMIT,
        help="Rooms left to sell in the plan on the night. "
        "-1 for no quota and 0 to close the plan.",
    )
    max_avail = fields.Integer(
        string="Max. Availability",
        default=NO_LIMIT,
        help="Maximum availability the plan shows on the night. "
        "-1 for no limit and 0 to close the plan.",
    )

    _sql_constraints = [
        (
            "unique_night",
            "unique(availability_plan_id, pms_property_id, room_type_id, date)",
            "The plan already has an inventory for this room type and night.",
        ),
    ]

    @api.model
    def _get_rows(
        self,
        availability_plan_id,
        pms_property_id,
        date_from,
        date_to,
        room_type_ids=None,
    ):
        """:return: ``{(room_type_id, date): (quota, max_avail)}`` of the nights
        the plan has a row for."""
        self.flush_model()
        query = """
            SELECT room_type_id, date, quota, max_avail
            FROM pms_availability_plan_inventory
            WHERE availability_plan_id = %s
              AND pms_property_id = %s
              AND date BETWEEN %s AND %s
        """
        params = [availability_plan_id, pms_property_id, date_from, date_to]
        if room_type_ids:
            query += " AND room_type_id = ANY(%s)"
            params.append(list(room_type_ids))
        self.env.cr.execute(query, params)
        return {
            (room_type_id, date): (quota, max_avail)
            for room_type_id, date, quota, max_avail in self.env.cr.fetchall()
        }

    @api.model
    def _get_caps(
        self,
        availability_plan_id,
        pms_property_id,
        date_from,
        date_to,
        room_type_ids=None,
    ):
        """:return: ``{(room_type_id, date): int or None}``, the cap of every
        night the plan has a row for: the lowest of its quota and maximum
        availability, ``None`` when neither limits it."""
        caps = {}
        for key, limits in self._get_rows(
            availability_plan_id,
            pms_property_id,
            date_from,
            date_to,
            room_type_ids=room_type_ids,
        ).items():
            set_limits = [value for value in limits if value is not None and value >= 0]
            caps[key] = min(set_limits) if set_limits else None
        return caps

    @api.model
    def _consume(self, pms_property_id, room_type_id, date):
        """Take a night sold from the quota of every plan, as before."""
        rows = self.sudo().search(
            [
                ("pms_property_id", "=", pms_property_id),
                ("room_type_id", "=", room_type_id),
                ("date", "=", date),
                ("quota", ">", 0),
            ]
        )
        for row in rows:
            row.quota -= 1
        return bool(rows)


class PmsInventoryRule(models.Model):
    _inherit = "pms.inventory.rule"

    @api.model
    def _legacy_availability_plan_id(self):
        """The plan whose rows decide, from the context: the plan an API
        client publishes, or the plan of the rate being sold."""
        context = self.env.context
        plan_id = context.get("legacy_availability_plan_id")
        if not plan_id and context.get("pricelist_id"):
            pricelist = self.env["product.pricelist"].browse(context["pricelist_id"])
            plan_id = pricelist.availability_plan_id.id
        return plan_id

    def get_inventory_caps(
        self,
        pms_property_id,
        date_from,
        date_to,
        room_type_ids=None,
        sale_channel_id=None,
        agency_id=None,
    ):
        caps = super().get_inventory_caps(
            pms_property_id,
            date_from,
            date_to,
            room_type_ids=room_type_ids,
            sale_channel_id=sale_channel_id,
            agency_id=agency_id,
        )
        plan_id = self._legacy_availability_plan_id()
        if plan_id:
            caps.update(
                self.env["pms.availability.plan.inventory"]._get_caps(
                    plan_id,
                    pms_property_id,
                    date_from,
                    date_to,
                    room_type_ids=room_type_ids,
                )
            )
        return caps


class PmsReservationLine(models.Model):
    _inherit = "pms.reservation.line"

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        inventory = self.env["pms.availability.plan.inventory"]
        for line in records:
            reservation = line.reservation_id
            if reservation.room_type_id and line.date:
                inventory._consume(
                    reservation.pms_property_id.id,
                    reservation.room_type_id.id,
                    line.date,
                )
        return records
