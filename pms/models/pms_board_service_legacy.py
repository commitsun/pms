# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Board services migrated from the models before board services as products.

TEMPORARY. A database that had board services (``pms.board.service`` and its
copies per room type) keeps them working as they did:

* a board service still makes the guests consume the products of its lines
  (breakfast, dinner...), each one counted by the guests it was for, so
  invoices, reports and kitchen counts do not change;
* their price comes from pricelist rules that can say, besides the product,
  the dates and the property, the board service, the guests, the room types
  and the days of the week: what the copies per room type and the date rules
  of the board prices said;
* a board service is only offered in the room types it had a copy for;
* the copies are kept as they were, so the API clients that work with their
  ids (``pms_api_rest``) keep receiving and sending them.
"""

from odoo import api, fields, models

WEEKDAY_FIELDS = (
    "weekday_monday",
    "weekday_tuesday",
    "weekday_wednesday",
    "weekday_thursday",
    "weekday_friday",
    "weekday_saturday",
    "weekday_sunday",
)

GUEST_TYPES = [
    ("adults", "Adults"),
    ("children", "Children"),
    ("all", "All the guests"),
]


class PmsBoardServiceComponent(models.Model):
    _name = "pms.board.service.component"
    _description = "Product a board service makes the guests consume (legacy)"
    _order = "sequence, id"

    board_service_id = fields.Many2one(
        string="Board Service",
        comodel_name="product.template",
        required=True,
        index=True,
        ondelete="cascade",
        domain="[('is_board_service', '=', True)]",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        ondelete="restrict",
    )
    board_guest_type = fields.Selection(
        string="Guests",
        selection=GUEST_TYPES,
        required=True,
        default="all",
    )
    sequence = fields.Integer(default=10)


class PmsBoardServiceLegacy(models.Model):
    """A copy per room type of a board service, as the API clients knew it."""

    _name = "pms.board.service.legacy"
    _description = "Board service per room type before products (legacy)"
    _order = "legacy_id"

    legacy_id = fields.Integer(
        string="Legacy Id",
        required=True,
        index=True,
        help="Id of the copy per room type (pms.board.service.room.type).",
    )
    legacy_board_service_id = fields.Integer(
        string="Legacy Board Service Id",
        required=True,
        index=True,
        help="Id of the board service (pms.board.service).",
    )
    board_service_id = fields.Many2one(
        string="Board Service",
        comodel_name="product.template",
        required=True,
        index=True,
        ondelete="cascade",
    )
    pms_property_id = fields.Many2one(
        string="Property", comodel_name="pms.property", index=True
    )
    pms_room_type_id = fields.Many2one(
        string="Room Type", comodel_name="pms.room.type", index=True
    )
    amount = fields.Float(help="Static amount of the copy, as the API sent it.")
    by_default = fields.Boolean()
    active = fields.Boolean(default=True)

    @api.model
    def _board_service_from_legacy(self, legacy_board_service_id):
        """:return: the board service product of a legacy board service id."""
        return (
            self.sudo()
            .with_context(active_test=False)
            .search(
                [("legacy_board_service_id", "=", legacy_board_service_id)], limit=1
            )
            .board_service_id
        )


class ProductTemplate(models.Model):
    _inherit = "product.template"

    board_component_ids = fields.One2many(
        string="Consumed Products",
        help="Products a board service migrated from before board services "
        "as products makes the guests consume (legacy)",
        comodel_name="pms.board.service.component",
        inverse_name="board_service_id",
    )
    board_room_type_ids = fields.Many2many(
        string="Offered in Room Types",
        help="Room types a migrated board service is offered in. Empty for all of them",
        comodel_name="pms.room.type",
        relation="product_template_board_room_type_rel",
        column1="product_tmpl_id",
        column2="room_type_id",
    )

    def _get_board_service_products(self, adults, children):
        self.ensure_one()
        if not self.board_component_ids:
            return super()._get_board_service_products(adults, children)
        guests = {"adults": adults, "children": children, "all": adults + children}
        return [
            (component.product_id, component.board_guest_type)
            for component in self.board_component_ids
            if guests[component.board_guest_type]
        ]

    def _get_board_service_price(self, pricelist, pms_property, date, adults, children):
        self.ensure_one()
        if not self.board_component_ids:
            return super()._get_board_service_price(
                pricelist, pms_property, date, adults, children
            )
        guests = {"adults": adults, "children": children, "all": adults + children}
        price = 0.0
        for product, guest_type in self._get_board_service_products(adults, children):
            unit_price = pricelist._get_product_price(
                product=product,
                quantity=1,
                consumption_date=date,
                pms_property_id=pms_property.id,
                board_service_id=self.id,
                board_guest_type=guest_type,
                room_type_id=self.env.context.get("room_type_id"),
            )
            price += unit_price * (guests[guest_type] if product.per_person else 1)
        return price


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    board_service_tmpl_id = fields.Many2one(
        string="Board Service",
        help="Applies only to the products consumed with this board service",
        comodel_name="product.template",
        index=True,
        domain="[('is_board_service', '=', True)]",
    )
    board_guest_type = fields.Selection(
        string="Board Service Guests",
        help="Applies only to the products consumed by these guests",
        selection=GUEST_TYPES,
    )
    pms_room_type_ids = fields.Many2many(
        string="Room Types",
        help="Applies only to these room types. Empty for all of them",
        comodel_name="pms.room.type",
        relation="product_pricelist_item_pms_room_type_rel",
        column1="item_id",
        column2="room_type_id",
    )
    weekday_monday = fields.Boolean(string="Monday")
    weekday_tuesday = fields.Boolean(string="Tuesday")
    weekday_wednesday = fields.Boolean(string="Wednesday")
    weekday_thursday = fields.Boolean(string="Thursday")
    weekday_friday = fields.Boolean(string="Friday")
    weekday_saturday = fields.Boolean(string="Saturday")
    weekday_sunday = fields.Boolean(string="Sunday")
    has_weekdays = fields.Boolean(
        compute="_compute_has_weekdays",
        store=True,
        help="Applies only on the days of the week checked",
    )

    @api.depends(*WEEKDAY_FIELDS)
    def _compute_has_weekdays(self):
        for item in self:
            item.has_weekdays = any(item[field] for field in WEEKDAY_FIELDS)


class ProductPricelist(models.Model):
    _inherit = "product.pricelist"

    def _get_applicable_rules_domain(self, products, date, **kwargs):
        domain = super()._get_applicable_rules_domain(products, date, **kwargs)
        board_service_id = kwargs.get("board_service_id")
        guest_type = kwargs.get("board_guest_type")
        room_type_id = kwargs.get("room_type_id")
        consumption_date = kwargs.get("consumption_date")
        domain.append(
            (
                "board_service_tmpl_id",
                "in",
                [False, board_service_id] if board_service_id else [False],
            )
        )
        domain.append(
            ("board_guest_type", "in", [False, guest_type] if guest_type else [False])
        )
        if room_type_id:
            domain.extend(
                [
                    "|",
                    ("pms_room_type_ids", "=", False),
                    ("pms_room_type_ids", "in", [room_type_id]),
                ]
            )
        else:
            domain.append(("pms_room_type_ids", "=", False))
        if consumption_date:
            weekday = fields.Date.to_date(consumption_date).weekday()
            domain.extend(
                [
                    "|",
                    ("has_weekdays", "=", False),
                    (WEEKDAY_FIELDS[weekday], "=", True),
                ]
            )
        return domain


class PmsService(models.Model):
    _inherit = "pms.service"

    def _get_price_unit_line(self, date=False):
        self.ensure_one()
        reservation = self.reservation_id
        board_service = reservation.board_service_id
        if not (
            self.is_board_service
            and self.board_guest_type
            and board_service.board_component_ids
            and reservation.reservation_type in ("normal", "staff")
        ):
            return super()._get_price_unit_line(date=date)
        price = reservation.pricelist_id._get_product_price(
            product=self.product_id.with_context(
                property=reservation.pms_property_id.id
            ),
            quantity=self.product_qty,
            partner=reservation.partner_id.id,
            consumption_date=date,
            pms_property_id=reservation.pms_property_id.id,
            board_service_id=board_service.id,
            board_guest_type=self.board_guest_type,
            room_type_id=reservation.room_type_id.id,
        )
        return self.env["account.tax"]._fix_tax_included_price_company(
            price,
            self.product_id.taxes_id,
            self.tax_ids,
            reservation.company_id,
        )


class PmsReservation(models.Model):
    _inherit = "pms.reservation"

    @api.depends(
        "pricelist_id", "pms_property_id", "checkin", "checkout", "room_type_id"
    )
    def _compute_allowed_board_service_ids(self):
        result = super()._compute_allowed_board_service_ids()
        for reservation in self:
            allowed = reservation.allowed_board_service_ids
            if not allowed:
                continue
            # A reservation being edited (onchange, new()) holds new versions
            # of its records: compare the records they come from.
            room_type = reservation.room_type_id._origin
            reservation.allowed_board_service_ids = allowed.filtered(
                lambda board, rt=room_type: (
                    not board._origin.board_room_type_ids
                    or rt in board._origin.board_room_type_ids
                )
            )
        return result
