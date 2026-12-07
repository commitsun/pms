# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Move the board services to products without losing anything (temporary).

Board services as products drop ``pms.board.service`` and its copies per room
type. Their tables are still there while the update runs (Odoo drops the
tables and columns of removed models at the very end), so their content is
moved here to what keeps every board service working as before (see
``models/pms_board_service_legacy.py``):

* a board service product per board service, consuming the products of its
  lines, each one for the guests it was for;
* the room types it had a copy for, where it is still offered;
* pricelist rules with the amounts of the copies, by property, board service,
  guests and, when a room type differed, room type; and the date rules of the
  board prices (``pms.board.service.room.type.line.rule``) with their dates and
  days of the week, created after them in their priority order, since the
  newest applicable rule wins;
* every pricelist sells every board service of its properties, and Room Only;
* the reservations point to their board service product, kept as chosen, and
  the board services of the reservations to come say the guests they count;
* the copies themselves, for the API clients that work with their ids.

Named to run after the other post-migration scripts of the version.
"""
import json
import logging
from collections import Counter, defaultdict

from openupgradelib import openupgrade

_logger = logging.getLogger(__name__)

WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def _guest_type(adults, children):
    if adults and children:
        return "all"
    if adults:
        return "adults"
    if children:
        return "children"
    return None


def _fetch(cr, query, params=None):
    cr.execute(query, params or ())
    columns = [column[0] for column in cr.description]
    return [dict(zip(columns, row)) for row in cr.fetchall()]


@openupgrade.migrate()
def migrate(env, version):  # noqa: C901 - one pass, kept in order on purpose
    cr = env.cr
    if not openupgrade.table_exists(cr, "pms_board_service") or not (
        openupgrade.table_exists(cr, "pms_board_service_room_type_rel")
    ):
        _logger.info("No board services to move to products.")
        return
    if env["pms.board.service.legacy"].search_count([]):
        _logger.info("The board services were already moved to products.")
        return
    cr.execute("SELECT CURRENT_DATE")
    today = cr.fetchone()[0]

    boards = _fetch(cr, "SELECT * FROM pms_board_service ORDER BY id")
    board_properties = defaultdict(list)
    for row in _fetch(cr, "SELECT * FROM pms_board_service_pms_property_rel"):
        board_properties[row["board_service_id"]].append(row["pms_property_id"])
    # A line without a product (its product was deleted) consumes and charges
    # nothing a board service product can hold: it is left out.
    cr.execute(
        "SELECT (SELECT COUNT(*) FROM pms_board_service_line"
        " WHERE active IS NOT FALSE AND product_id IS NULL)"
        " + (SELECT COUNT(*) FROM pms_board_service_room_type_line"
        " WHERE active IS NOT FALSE AND product_id IS NULL)"
    )
    without_product = cr.fetchone()[0]
    if without_product:
        _logger.warning("Board lines without a product left out: %s", without_product)
    board_lines = defaultdict(list)
    for row in _fetch(
        cr,
        "SELECT * FROM pms_board_service_line "
        "WHERE active IS NOT FALSE AND product_id IS NOT NULL ORDER BY id",
    ):
        board_lines[row["pms_board_service_id"]].append(row)
    copies = _fetch(cr, "SELECT * FROM pms_board_service_room_type_rel ORDER BY id")
    copy_lines = defaultdict(list)
    for row in _fetch(
        cr,
        "SELECT * FROM pms_board_service_room_type_line "
        "WHERE active IS NOT FALSE AND product_id IS NOT NULL ORDER BY id",
    ):
        copy_lines[row["pms_board_service_room_type_id"]].append(row)

    # 1. A board service product per board service, with its consumed products.
    Template = env["product.template"].with_context(
        tracking_disable=True, active_test=False
    )
    template_of = {}
    for board in boards:
        name = board["name"] or {}
        if isinstance(name, str):
            name = {"en_US": name}
        components = []
        seen = set()
        lines = list(board_lines[board["id"]])
        for copy in (c for c in copies if c["pms_board_service_id"] == board["id"]):
            lines.extend(copy_lines[copy["id"]])
        for line in lines:
            guest_type = _guest_type(line["adults"], line["children"])
            key = (line["product_id"], guest_type)
            if not guest_type or key in seen:
                continue
            seen.add(key)
            components.append(
                (
                    0,
                    0,
                    {
                        "product_id": line["product_id"],
                        "board_guest_type": guest_type,
                        "sequence": len(components) * 10,
                    },
                )
            )
        room_types = {
            copy["pms_room_type_id"]
            for copy in copies
            if copy["pms_board_service_id"] == board["id"]
            and copy["active"] is not False
            and copy["pms_room_type_id"]
        }
        template = Template.create(
            {
                "name": name.get("en_US") or next(iter(name.values()), "Board"),
                "default_code": board["default_code"],
                "type": "service",
                "is_board_service": True,
                "purchase_ok": False,
                "list_price": 0.0,
                "active": board["active"] is not False,
                "pms_property_ids": [(6, 0, board_properties[board["id"]])],
                "board_show_detail_report": bool(board.get("show_detail_report")),
                "board_component_ids": components,
                "board_room_type_ids": [(6, 0, sorted(room_types))],
            }
        )
        if len(name) > 1 or "en_US" not in name:
            cr.execute(
                "UPDATE product_template SET name = %s::jsonb WHERE id = %s",
                (json.dumps(name), template.id),
            )
        template_of[board["id"]] = template
    _logger.info("Board services moved to products: %s", len(template_of))

    # 2. The copies, as the API clients know them.
    env["pms.board.service.legacy"].create(
        [
            {
                "legacy_id": copy["id"],
                "legacy_board_service_id": copy["pms_board_service_id"],
                "board_service_id": template_of[copy["pms_board_service_id"]].id,
                "pms_property_id": copy["pms_property_id"],
                "pms_room_type_id": copy["pms_room_type_id"],
                "amount": copy["amount"] or 0.0,
                "by_default": bool(copy["by_default"]),
                "active": copy["active"] is not False,
            }
            for copy in copies
            if copy["pms_board_service_id"] in template_of
        ]
    )

    # 3. What every pricelist sells: the board services of its properties.
    pricelists = env["product.pricelist"].with_context(active_test=False).search(
        [
            "|",
            ("is_pms_available", "=", True),
            (
                "id",
                "in",
                [
                    row["pricelist_id"]
                    for row in _fetch(
                        cr,
                        "SELECT DISTINCT pricelist_id FROM pms_reservation "
                        "WHERE pricelist_id IS NOT NULL AND checkout >= %s",
                        (today,),
                    )
                ],
            ),
        ]
    )
    room_only = Template._room_only_board_service()
    all_templates = env["product.template"].browse(
        [template.id for template in template_of.values()]
    )
    for pricelist in pricelists:
        sold = all_templates.filtered(
            lambda t, p=pricelist: not t.pms_property_ids
            or not p.pms_property_ids
            or (t.pms_property_ids & p.pms_property_ids)
        )
        pricelist.write({"board_service_ids": [(6, 0, (sold | room_only).ids)]})

    # 4. Prices: the amounts of the copies, then the date rules.
    groups = defaultdict(dict)  # (property, board, product, guests) -> {room type: amount}
    for copy in copies:
        if copy["active"] is False or copy["pms_board_service_id"] not in template_of:
            continue
        for line in copy_lines[copy["id"]]:
            guest_type = _guest_type(line["adults"], line["children"])
            if not guest_type:
                continue
            key = (
                copy["pms_property_id"],
                copy["pms_board_service_id"],
                line["product_id"],
                guest_type,
            )
            groups[key][copy["pms_room_type_id"]] = line["amount"] or 0.0
    products = env["product.product"].browse({key[2] for key in groups})
    product_properties = {
        product.id: product.product_tmpl_id.pms_property_ids.ids for product in products
    }

    def _pricelists_for(property_id, product_id):
        allowed = product_properties.get(product_id) or []
        if property_id and allowed and property_id not in allowed:
            return env["product.pricelist"]
        return pricelists.filtered(
            lambda p: not property_id
            or not p.pms_property_ids
            or property_id in p.pms_property_ids.ids
        )

    Item = env["product.pricelist.item"].with_context(tracking_disable=True)
    base_vals, room_type_vals = [], []
    for (property_id, board_id, product_id, guest_type), by_room_type in groups.items():
        amounts = Counter(by_room_type.values())
        generic = amounts.most_common(1)[0][0]
        common = {
            "applied_on": "0_product_variant",
            "product_id": product_id,
            "compute_price": "fixed",
            "board_service_tmpl_id": template_of[board_id].id,
            "board_guest_type": guest_type,
            "pms_property_ids": [(6, 0, [property_id] if property_id else [])],
        }
        for pricelist in _pricelists_for(property_id, product_id):
            base_vals.append(
                dict(common, pricelist_id=pricelist.id, fixed_price=generic)
            )
            for room_type_id, amount in by_room_type.items():
                if amount != generic and room_type_id:
                    room_type_vals.append(
                        dict(
                            common,
                            pricelist_id=pricelist.id,
                            fixed_price=amount,
                            pms_room_type_ids=[(6, 0, [room_type_id])],
                        )
                    )
    for chunk in range(0, len(base_vals), 2000):
        Item.create(base_vals[chunk : chunk + 2000])
    for chunk in range(0, len(room_type_vals), 2000):
        Item.create(room_type_vals[chunk : chunk + 2000])
    _logger.info(
        "Board prices: %s rules, %s of them by room type",
        len(base_vals) + len(room_type_vals),
        len(room_type_vals),
    )

    if openupgrade.table_exists(cr, "pms_board_service_room_type_line_rule"):
        rules = _fetch(
            cr,
            """
            SELECT rule.*, line.adults, line.children,
                   line.product_id AS line_product_id, copy.pms_room_type_id,
                   copy.pms_property_id AS copy_property_id,
                   copy.pms_board_service_id AS copy_board_id
            FROM pms_board_service_room_type_line_rule rule
            JOIN pms_board_service_room_type_line line
              ON line.id = rule.board_service_room_type_line_id
            JOIN pms_board_service_room_type_rel copy
              ON copy.id = line.pms_board_service_room_type_id
            WHERE rule.active IS NOT FALSE
              AND line.product_id IS NOT NULL
              AND (rule.date_end IS NULL OR rule.date_end >= %s)
            ORDER BY rule.priority, rule.id
            """,
            (today,),
        )
        # The same rule was usually written for every room type: one per
        # (property, board, product, guests, dates, days, amount), with the room
        # types it was written for when those are not all of them.
        merged = {}
        for rule in rules:
            guest_type = _guest_type(rule["adults"], rule["children"])
            if not guest_type or rule["copy_board_id"] not in template_of:
                continue
            key = (
                rule["copy_property_id"],
                rule["copy_board_id"],
                rule["line_product_id"],
                guest_type,
                rule["date_start"],
                rule["date_end"],
                tuple(bool(rule["weekday_" + day]) for day in WEEKDAYS),
                rule["amount"],
            )
            merged.setdefault(key, set()).add(rule["pms_room_type_id"])
        rule_vals = []
        for key, room_type_ids in merged.items():
            property_id, board_id, product_id, guest_type = key[:4]
            date_start, date_end, weekdays, amount = key[4:]
            all_room_types = set(groups.get(key[:4], {}))
            values = {
                "applied_on": "0_product_variant",
                "product_id": product_id,
                "compute_price": "fixed",
                "fixed_price": amount,
                "board_service_tmpl_id": template_of[board_id].id,
                "board_guest_type": guest_type,
                "pms_property_ids": [(6, 0, [property_id] if property_id else [])],
                "date_start_consumption": date_start,
                "date_end_consumption": date_end,
                "pms_room_type_ids": [
                    (
                        6,
                        0,
                        []
                        if all_room_types and room_type_ids >= all_room_types
                        else sorted(r for r in room_type_ids if r),
                    )
                ],
            }
            values.update(
                {
                    "weekday_" + day: checked
                    for day, checked in zip(WEEKDAYS, weekdays)
                }
            )
            for pricelist in _pricelists_for(property_id, product_id):
                rule_vals.append(dict(values, pricelist_id=pricelist.id))
        # In the priority order of the rules: the newest applicable rule wins.
        for chunk in range(0, len(rule_vals), 2000):
            Item.create(rule_vals[chunk : chunk + 2000])
        _logger.info(
            "Board price date rules: %s rules from %s date rules",
            len(rule_vals),
            len(rules),
        )

    # 5. Reservations and the board services of the reservations to come.
    cr.execute(
        """
        UPDATE pms_reservation reservation
        SET board_service_id = legacy.board_service_id,
            board_service_manual = TRUE
        FROM pms_board_service_legacy legacy
        WHERE legacy.legacy_id = reservation.board_service_room_id
        """
    )
    _logger.info("Reservations pointed to their board service: %s", cr.rowcount)
    cr.execute(
        """
        UPDATE pms_service service
        SET board_guest_type = CASE
                WHEN line.adults AND line.children THEN 'all'
                WHEN line.adults THEN 'adults'
                WHEN line.children THEN 'children'
            END
        FROM pms_board_service_room_type_line line, pms_reservation reservation
        WHERE service.board_service_line_id = line.id
          AND service.reservation_id = reservation.id
          AND service.is_board_service
          AND reservation.checkout >= %s
          AND reservation.state != 'cancel'
          AND (line.adults OR line.children)
        """,
        (today,),
    )
    _logger.info("Board services of the stays to come with their guests: %s", cr.rowcount)
    # Without a line: the guests the product was for in the copy of the
    # reservation; when the copy has it for both, the guests whose count the
    # service charges per day, and the adults when both counts are the same.
    cr.execute(
        """
        WITH candidates AS (
            SELECT service.id AS service_id,
                   reservation.adults, reservation.children,
                   ARRAY_AGG(DISTINCT CASE
                       WHEN line.adults AND line.children THEN 'all'
                       WHEN line.adults THEN 'adults'
                       WHEN line.children THEN 'children'
                   END) AS guest_types,
                   (SELECT MAX(sl.day_qty) FROM pms_service_line sl
                     WHERE sl.service_id = service.id) AS day_qty
            FROM pms_service service
            JOIN pms_reservation reservation ON reservation.id = service.reservation_id
            JOIN pms_board_service_room_type_line line
              ON line.pms_board_service_room_type_id = reservation.board_service_room_id
             AND line.product_id = service.product_id
             AND (line.adults OR line.children)
            WHERE service.is_board_service
              AND service.board_service_line_id IS NULL
              AND service.board_guest_type IS NULL
              AND reservation.checkout >= %s
              AND reservation.state != 'cancel'
            GROUP BY service.id, reservation.adults, reservation.children
        )
        UPDATE pms_service service
        SET board_guest_type = CASE
                WHEN array_length(candidates.guest_types, 1) = 1
                    THEN candidates.guest_types[1]
                WHEN candidates.day_qty = candidates.children
                     AND candidates.children != candidates.adults THEN 'children'
                ELSE 'adults'
            END
        FROM candidates
        WHERE candidates.service_id = service.id
        """,
        (today,),
    )
    _logger.info("Board services without line, guests inferred: %s", cr.rowcount)
    env.invalidate_all()
