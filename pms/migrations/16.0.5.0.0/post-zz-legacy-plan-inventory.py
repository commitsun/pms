# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Keep the inventory per availability plan (temporary).

The migration of the inventory to ``pms.inventory.rule`` (``post-migration``)
collapses the plans into their minimum per night. A property whose revenue
team works per plan keeps every plan as it was instead, in
``pms.availability.plan.inventory``, read from the copy the pre-migration took
of the rules, and the general rules the collapse created for it are removed,
so that nothing caps its plans twice.

Only the databases that ask for it, before the update, in the system parameter
``pms.legacy_inventory_per_plan``: ``all`` for every property, ``all,-<id>,...``
to leave some properties on the new model, or ``<id>,...`` for some of them.
Without it every property is on the new model.

Named to run after ``post-migration``: the files of a version run in order.
"""
import logging

from openupgradelib import openupgrade

_logger = logging.getLogger(__name__)

LEGACY_QUOTA = openupgrade.get_legacy_name("quota")
LEGACY_MAX_AVAIL = openupgrade.get_legacy_name("max_avail")

# As the collapse reads them: a NULL reached the record as 0 (closed) and every
# negative value meant no limit.
_NORMALIZE = "GREATEST(COALESCE({column}, 0), -1)"

_LOAD = """
    INSERT INTO pms_availability_plan_inventory (
        availability_plan_id, pms_property_id, room_type_id, date,
        quota, max_avail, create_uid, create_date, write_uid, write_date
    )
    SELECT DISTINCT ON (availability_plan_id, pms_property_id, room_type_id, date)
        availability_plan_id, pms_property_id, room_type_id, date,
        {quota}, {max_avail},
        %(uid)s, NOW() AT TIME ZONE 'UTC', %(uid)s, NOW() AT TIME ZONE 'UTC'
    FROM pms_inventory_migration_plan_rule
    WHERE date >= %(cutoff)s
      AND pms_property_id = ANY(%(property_ids)s)
      AND availability_plan_id IS NOT NULL
      AND pms_property_id IS NOT NULL
      AND room_type_id IS NOT NULL
    ORDER BY availability_plan_id, pms_property_id, room_type_id, date, id DESC
    ON CONFLICT DO NOTHING
"""

PARAMETER = "pms.legacy_inventory_per_plan"

_DROP_COLLAPSED = """
    DELETE FROM pms_inventory_rule rule
    WHERE rule.sale_channel_id IS NULL
      AND rule.agency_id IS NULL
      AND rule.pms_property_id IN (
          SELECT DISTINCT pms_property_id FROM pms_availability_plan_inventory
      )
"""


def _properties_per_plan(cr):
    """:return: the ids of the properties that keep their inventory per plan,
    as the system parameter says."""
    cr.execute("SELECT value FROM ir_config_parameter WHERE key = %s", (PARAMETER,))
    row = cr.fetchone()
    tokens = [token.strip() for token in (row and row[0] or "").split(",")]
    excluded = {
        int(token[1:])
        for token in tokens
        if token.startswith("-") and token[1:].isdigit()
    }
    if "all" in tokens:
        cr.execute("SELECT id FROM pms_property")
        property_ids = {property_id for (property_id,) in cr.fetchall()}
    else:
        property_ids = {int(token) for token in tokens if token.isdigit()}
    return sorted(property_ids - excluded)


@openupgrade.migrate()
def migrate(env, version):
    cr = env.cr
    if not openupgrade.column_exists(
        cr, "pms_inventory_migration_plan_rule", LEGACY_QUOTA
    ) or not openupgrade.table_exists(cr, "pms_availability_plan_inventory"):
        _logger.warning("No inventory per plan to keep.")
        return
    property_ids = _properties_per_plan(cr)
    if not property_ids:
        _logger.info("No property keeps its inventory per plan (%s).", PARAMETER)
        return
    cr.execute("SELECT CURRENT_DATE")
    cutoff = cr.fetchone()[0]
    openupgrade.logged_query(
        cr,
        _LOAD.format(
            quota=_NORMALIZE.format(column=LEGACY_QUOTA),
            max_avail=_NORMALIZE.format(column=LEGACY_MAX_AVAIL),
        ),
        {"cutoff": cutoff, "uid": env.uid, "property_ids": property_ids},
    )
    openupgrade.logged_query(cr, _DROP_COLLAPSED)
    cr.execute(
        "SELECT COUNT(DISTINCT pms_property_id) FROM pms_availability_plan_inventory"
    )
    _logger.info(
        "Properties that keep their inventory per plan: %s of %s asked for.",
        cr.fetchone()[0],
        len(property_ids),
    )
