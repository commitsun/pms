# Copyright 2017  Alexandre Díaz, Pablo Quesada, Darío Lodeiros
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"
    _order = (
        "applied_on, min_quantity desc, categ_id desc, has_properties desc, id desc"
    )
    _check_pms_properties_auto = True

    pms_property_ids = fields.Many2many(
        string="Properties",
        help="Properties with access to the element;"
        " if not set, all properties can access",
        comodel_name="pms.property",
        relation="product_pricelist_item_pms_property_rel",
        column1="product_pricelist_item_id",
        column2="pms_property_id",
        ondelete="restrict",
        check_pms_properties=True,
    )
    date_start_consumption = fields.Date(
        string="Start Date Consumption",
        help="Start date to apply daily pricelist items",
    )
    date_end_consumption = fields.Date(
        string="End Date Consumption",
        help="End date to apply daily pricelist items",
    )
    pricelist_id = fields.Many2one(
        string="Pricelist",
        help="Pricelist in which this item is included",
        index=True,
        check_pms_properties=True,
    )
    product_id = fields.Many2one(
        string="Product", help="Product associated with the item", index=True
    )
    product_tmpl_id = fields.Many2one(
        string="Product Template",
        help="Product template associated with the item",
        index=True,
        check_pms_properties=True,
    )
    has_properties = fields.Boolean(compute="_compute_has_properties", store=True)

    @api.depends("pms_property_ids")
    def _compute_has_properties(self):
        """Compute if the pricelist has properties associated."""
        for record in self:
            record.has_properties = len(record.pms_property_ids) != 0

    def write(self, vals):
        # Check that the price in product room types are not
        # minor that min price in room type defined
        # REVIEW: By the momment only check fixed prices
        if "fixed_price" in vals:
            if any(
                [
                    item.product_id.room_type_id
                    and item.product_id.room_type_id.min_price
                    and vals["fixed_price"] < item.product_id.room_type_id.min_price
                    for item in self
                ]
            ):
                raise ValueError(
                    """The price in product room types can't be minor
                    that min price in room type defined"""
                )
        return super().write(vals)

    def create(self, vals):
        # Check that the price in product room types are not
        # minor that min price in room type defined
        # REVIEW: By the momment only check fixed prices
        if "fixed_price" in vals:
            product_id = self.env["product.product"].browse(vals["product_id"])
            if product_id.room_type_id and product_id.room_type_id.min_price:
                if vals["fixed_price"] < product_id.room_type_id.min_price:
                    raise ValueError(
                        """The price in product room types can't be minor
                        that min price in room type defined"""
                    )
        return super().create(vals)

    def _compute_price(self, product, quantity, uom, date, currency=None, **kwargs):
        """Price for the occupancy asked for, if any (see _apply_occupancy_price)"""
        price = super()._compute_price(
            product, quantity, uom, date, currency=currency, **kwargs
        )
        return self._apply_occupancy_price(product, price, **kwargs)

    def _apply_occupancy_price(self, product, price, **kwargs):
        """Derive the price for the occupancy asked for, if any.

        The price of the rule is the one for the default occupancy of the room
        type. Callers that do not ask for an occupancy get that price, so this
        is transparent to anything pricing a room type without guests in hand.
        """
        occupancy = kwargs.get("occupancy")
        room_type = product.room_type_id if occupancy else False
        if not room_type:
            return price
        pricelist = kwargs.get("pricelist") or self.pricelist_id
        return room_type._get_occupancy_price(price, occupancy, pricelist)

    def _compute_base_price(self, product, quantity, uom, date, currency, **kwargs):
        """With no rule (empty self), a room type deriving its price from another
        one gets it from the price of that room type instead of its list price.
        """
        if not self:
            price = self._compute_derived_room_type_price(
                product, quantity, uom, date, currency, **kwargs
            )
            if price is not None:
                return price
        return super()._compute_base_price(
            product, quantity, uom, date, currency, **kwargs
        )

    def _compute_derived_room_type_price(
        self, product, quantity, uom, date, target_currency, **kwargs
    ):
        """Price of a room type derived from the price of its base room type.

        Only reached when the pricelist has no rule at all for the product:
        any rule covering the room type, its own items (overrides) as well as
        generic rules, wins over the derivation. The base room type is priced
        by the same pricelist, so it can derive its price in turn.

        :returns: the derived price, in the target currency, or None when the
            product is not a room type deriving its price in the pricelist of
            the computation (``kwargs["pricelist"]``)
        """
        pricelist = kwargs.get("pricelist")
        if (
            not pricelist
            or not kwargs.get("consumption_date")
            or not kwargs.get("pms_property_id")
            or product._name != "product.product"
        ):
            return None
        # Cheap lookup restricted to room types with a base one, as most
        # products priced with no rule are not room types deriving their price.
        # As superuser: the derivation is configuration, the price must not
        # depend on what the user pricing can access
        room_type = (
            self.env["pms.room.type"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [
                    ("product_id", "=", product.id),
                    ("price_base_room_type_id", "!=", False),
                ],
                limit=1,
            )
        )
        if not room_type._get_price_derivation(pricelist):
            return None
        depth = kwargs.get("price_derivation_depth", 0)
        if depth >= room_type._price_derivation_max_depth:
            raise UserError(
                self.env._(
                    "The price of %(room_type)s is derived through too many levels.",
                    room_type=room_type.display_name,
                )
            )
        base_product = room_type.price_base_room_type_id.product_id
        base_price = pricelist._get_product_price(
            base_product,
            quantity,
            uom=base_product.uom_id,
            date=date,
            price_derivation_depth=depth + 1,
            **self._get_price_derivation_base_kwargs(kwargs),
        )
        price = room_type._derive_price(base_price, pricelist.currency_id)
        if base_product.uom_id != uom:
            price = base_product.uom_id._compute_price(price, uom)
        if pricelist.currency_id != target_currency:
            price = pricelist.currency_id._convert(
                price, target_currency, self.env.company, date, round=False
            )
        return price

    @api.model
    def _get_price_derivation_base_kwargs(self, kwargs):
        """What the price of a base room type is computed with.

        The dimensions of the stay only: the base room type is priced for its
        default occupancy, and whatever depends on the guests (occupancy,
        children...) is applied afterwards to the derived room type, by the
        computation of its own price. Extend it to forward other dimensions.
        """
        return {
            key: kwargs[key]
            for key in ("consumption_date", "pms_property_id")
            if key in kwargs
        }
