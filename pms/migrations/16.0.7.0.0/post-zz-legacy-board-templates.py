# Copyright 2026 Commit [Sun]
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Point the mail templates at the board service of the reservation (temporary).

A reservation no longer has the copy of a board service for its room type
(``board_service_room_id``, with its ``pms_board_service_id``): it has the
board service itself, a product (``board_service_id``). Mail templates written
against the copies, such as reservation confirmations, would no longer render.
Their bodies and subjects are rewritten in every language; the expressions
they use only read the board service, its name or its id, which the product
has too.
"""

import logging

from openupgradelib import openupgrade

_logger = logging.getLogger(__name__)

# In this order: the longer expression first.
REPLACEMENTS = (
    ("board_service_room_id.pms_board_service_id", "board_service_id"),
    ("board_service_room_id", "board_service_id"),
)


@openupgrade.migrate()
def migrate(env, version):
    cr = env.cr
    if not openupgrade.table_exists(cr, "mail_template"):
        return
    rewritten = set()
    for column in ("body_html", "subject"):
        if not openupgrade.column_exists(cr, "mail_template", column):
            continue
        # Translated fields are jsonb: the expressions need no JSON escaping,
        # so they are replaced in the text of the value of every language.
        value = f"{column}::text"
        for old, new in REPLACEMENTS:
            value = f"replace({value}, '{old}', '{new}')"
        cr.execute(
            f"""
            UPDATE mail_template
            SET {column} = ({value})::jsonb
            WHERE {column}::text LIKE '%%board_service_room_id%%'
            RETURNING id
            """
        )
        rewritten.update(row[0] for row in cr.fetchall())
    _logger.info(
        "Mail templates pointed to the board service of the reservation: %s",
        len(rewritten),
    )
