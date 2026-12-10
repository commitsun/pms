# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Board services migrated from the models before board services as products.

TEMPORARY. A database that had board services (``pms.board.service`` and its
copies per room type) keeps them working as they did:

* a board service still makes the guests consume the products of its lines
  (breakfast, dinner...), each one counted by the guests it was for, so
  invoices, reports and kitchen counts do not change;
* each property, and each room type of a property, consumes the products of
  its own copies: the most common composition of a board service is the
  general one, and the properties and room types that differed keep theirs;
* their price comes from pricelist rules that can say, besides the product,
  the dates and the property, the board service, the guests, the room types
  and the days of the week: what the copies per room type and the date rules
  of the board prices said;
* a board service is only offered in the room types it had a copy for;
* the copies are kept as they were, so the API clients that work with their
  ids (``pms_api_rest``) keep receiving and sending them.
"""

from collections import Counter, defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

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
    pms_property_id = fields.Many2one(
        string="Property",
        help="Consumed only in this property, instead of the products without "
        "property. Empty for the properties without products of their own",
        comodel_name="pms.property",
        index=True,
        ondelete="cascade",
    )
    pms_room_type_id = fields.Many2one(
        string="Room Type",
        help="Consumed only in this room type of the property, instead of the "
        "products of the property. Empty for all its room types",
        comodel_name="pms.room.type",
        index=True,
        ondelete="cascade",
    )

    @api.constrains("pms_property_id", "pms_room_type_id")
    def _check_room_type_has_property(self):
        for component in self:
            if component.pms_room_type_id and not component.pms_property_id:
                raise ValidationError(
                    _("A product consumed in a room type needs its property.")
                )


def board_compositions(copies):
    """What each property and room type consumed, from the copies per room
    type of a board service, with as few components as possible.

    :param copies: list of dicts with ``id``, ``property_id``,
        ``room_type_id``, ``by_default`` and ``lines``, the (product id, guest
        type) pairs the copy consumed
    :return: list of (property id, room type id, lines): the most common
        composition of the properties without property, the one of a property
        that differs from it with its property, and the one of a room type
        that differs from its property with both
    """

    def most_common(candidates):
        # candidates: (composition, tie-break key); the lowest key wins a tie
        counts = Counter(composition for composition, _key in candidates)
        first = {}
        for composition, key in candidates:
            first[composition] = min(first.get(composition, key), key)
        return min(counts, key=lambda c: (-counts[c], first[c]))

    by_room_type = defaultdict(list)
    for copy in copies:
        lines = tuple(sorted(set(copy["lines"])))
        if lines:
            key = (0 if copy["by_default"] else 1, copy["id"])
            by_room_type[copy["property_id"], copy["room_type_id"]].append((lines, key))
    if not by_room_type:
        return []
    room_type_lines = {
        place: (most_common(candidates), min(key for _l, key in candidates))
        for place, candidates in by_room_type.items()
    }
    by_property = defaultdict(list)
    for (property_id, _room_type_id), candidate in room_type_lines.items():
        by_property[property_id].append(candidate)
    property_lines = {
        property_id: (most_common(candidates), min(key for _l, key in candidates))
        for property_id, candidates in by_property.items()
    }
    general = most_common(list(property_lines.values()))
    result = [(False, False, general)]
    # A copy without property (or room type) can only count for the general
    # composition (or its property's)
    for property_id, (lines, _key) in sorted(property_lines.items(), key=str):
        if property_id and lines != general:
            result.append((property_id, False, lines))
    for (property_id, room_type_id), (lines, _key) in sorted(
        room_type_lines.items(), key=str
    ):
        if property_id and room_type_id and lines != property_lines[property_id][0]:
            result.append((property_id, room_type_id, lines))
    return result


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

    @api.model
    def _rebuild_board_components(self):
        """Give each property and room type the products its copies consumed.

        The migration to products made every board service consume the
        products of all its copies, so a property consumed what the others
        did too. The tables of the copies outlive the update: read them and
        replace the components of each board service with
        :func:`board_compositions`. A board service without copies keeps its
        components.

        :return: {board service: list of (property id, room type id, lines)}
        """
        cr = self.env.cr
        cr.execute(
            "SELECT to_regclass('pms_board_service_room_type_rel'),"
            " to_regclass('pms_board_service_room_type_line')"
        )
        if not all(cr.fetchone()):
            return {}
        cr.execute(
            "SELECT id, pms_board_service_id, pms_property_id, pms_room_type_id,"
            " by_default FROM pms_board_service_room_type_rel"
            " WHERE active IS NOT FALSE ORDER BY id"
        )
        copies = {
            row[0]: {
                "id": row[0],
                "board_id": row[1],
                "property_id": row[2] or False,
                "room_type_id": row[3] or False,
                "by_default": bool(row[4]),
                "lines": [],
            }
            for row in cr.fetchall()
        }
        cr.execute(
            "SELECT pms_board_service_room_type_id, product_id, adults, children"
            " FROM pms_board_service_room_type_line"
            " WHERE active IS NOT FALSE AND product_id IS NOT NULL ORDER BY id"
        )
        for copy_id, product_id, adults, children in cr.fetchall():
            guest_type = (
                "all"
                if adults and children
                else "adults"
                if adults
                else "children"
                if children
                else False
            )
            if copy_id in copies and guest_type:
                copies[copy_id]["lines"].append((product_id, guest_type))
        by_board = defaultdict(list)
        for copy in copies.values():
            by_board[copy["board_id"]].append(copy)
        result = {}
        Component = self.env["pms.board.service.component"].sudo()
        for board_id, board_copies in sorted(by_board.items()):
            board = self._board_service_from_legacy(board_id)
            compositions = board_compositions(board_copies)
            if not board or not compositions:
                continue
            board.sudo().board_component_ids.unlink()
            Component.create(
                [
                    {
                        "board_service_id": board.id,
                        "product_id": product_id,
                        "board_guest_type": guest_type,
                        "pms_property_id": property_id,
                        "pms_room_type_id": room_type_id,
                        "sequence": sequence * 10,
                    }
                    for property_id, room_type_id, lines in compositions
                    for sequence, (product_id, guest_type) in enumerate(lines)
                ]
            )
            result[board] = compositions
        return result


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

    def _get_board_components(self, pms_property=False, room_type=False):
        """The components a stay in this property and room type consumes: the
        ones of its room type in the property, if any; else the ones of the
        property, if any; else the ones without property.

        Without property (or room type), they are taken from the context
        (``pms_property_id`` and ``room_type_id``)."""
        self.ensure_one()
        context = self.env.context
        pms_property = pms_property or self.env["pms.property"].browse(
            context.get("pms_property_id")
        )
        room_type = room_type or self.env["pms.room.type"].browse(
            context.get("room_type_id")
        )
        components = self.board_component_ids
        if pms_property:
            own = components.filtered(
                lambda c: c.pms_property_id == pms_property._origin
            )
            if room_type:
                exact = own.filtered(lambda c: c.pms_room_type_id == room_type._origin)
                if exact:
                    return exact
            own = own.filtered(lambda c: not c.pms_room_type_id)
            if own:
                return own
        return components.filtered(lambda c: not c.pms_property_id)

    def _get_board_service_products(
        self, adults, children, pms_property=False, room_type=False
    ):
        self.ensure_one()
        if not self.board_component_ids:
            return super()._get_board_service_products(adults, children)
        guests = {"adults": adults, "children": children, "all": adults + children}
        return [
            (component.product_id, component.board_guest_type)
            for component in self._get_board_components(pms_property, room_type)
            if guests[component.board_guest_type]
        ]

    def _get_board_service_price(self, pricelist, pms_property, date, adults, children):
        self.ensure_one()
        if not self.board_component_ids:
            return super()._get_board_service_price(
                pricelist, pms_property, date, adults, children
            )
        guests = {"adults": adults, "children": children, "all": adults + children}
        room_type = self.env["pms.room.type"].browse(
            self.env.context.get("room_type_id")
        )
        price = 0.0
        for product, guest_type in self._get_board_service_products(
            adults, children, pms_property=pms_property, room_type=room_type
        ):
            unit_price = pricelist._get_product_price(
                product=product,
                quantity=1,
                consumption_date=date,
                pms_property_id=pms_property.id,
                board_service_id=self.id,
                board_guest_type=guest_type,
                room_type_id=room_type.id,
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

    @api.depends("pms_property_id", "room_type_id")
    def _compute_board_service_ids(self):  # pylint: disable=missing-return
        # The products a board service makes the guests consume depend on the
        # property and the room type of the stay
        for reservation in self:
            super(
                PmsReservation,
                reservation.with_context(
                    pms_property_id=reservation.pms_property_id.id,
                    room_type_id=reservation.room_type_id.id,
                ),
            )._compute_board_service_ids()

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
