# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Keep the inventory per availability plan (temporary).

The migration of the inventory to ``pms.inventory.rule`` (``post-migration``)
collapses the plans into their minimum per night. A property whose revenue
team works per plan keeps every plan as it was instead, in
``pms.availability.plan.inventory``, read from the copy the pre-migration took
of the rules, and the general rules the collapse created for it are removed,
so that nothing caps its plans twice.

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
      AND availability_plan_id IS NOT NULL
      AND pms_property_id IS NOT NULL
      AND room_type_id IS NOT NULL
    ORDER BY availability_plan_id, pms_property_id, room_type_id, date, id DESC
    ON CONFLICT DO NOTHING
"""

_DROP_COLLAPSED = """
    DELETE FROM pms_inventory_rule rule
    WHERE rule.sale_channel_id IS NULL
      AND rule.agency_id IS NULL
      AND rule.pms_property_id IN (
          SELECT DISTINCT pms_property_id FROM pms_availability_plan_inventory
      )
"""


@openupgrade.migrate()
def migrate(env, version):
    cr = env.cr
    if not openupgrade.column_exists(
        cr, "pms_inventory_migration_plan_rule", LEGACY_QUOTA
    ) or not openupgrade.table_exists(cr, "pms_availability_plan_inventory"):
        _logger.warning("No inventory per plan to keep.")
        return
    cr.execute("SELECT CURRENT_DATE")
    cutoff = cr.fetchone()[0]
    openupgrade.logged_query(
        cr,
        _LOAD.format(
            quota=_NORMALIZE.format(column=LEGACY_QUOTA),
            max_avail=_NORMALIZE.format(column=LEGACY_MAX_AVAIL),
        ),
        {"cutoff": cutoff, "uid": env.uid},
    )
    openupgrade.logged_query(cr, _DROP_COLLAPSED)
