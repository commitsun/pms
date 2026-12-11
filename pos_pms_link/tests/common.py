from datetime import timedelta

from odoo import fields


def create_pms_reservation(env, company, partner_name="Reservation guest", code="POS"):
    """A reservation staying today, in a new property of ``company`` with
    three rooms"""
    env = env(su=True)
    availability_plan = env["pms.availability.plan"].create(
        {"name": f"{code} availability plan"}
    )
    pricelist = env["product.pricelist"].create(
        {"name": f"{code} pricelist", "availability_plan_id": availability_plan.id}
    )
    pms_property = env["pms.property"].create(
        {
            "name": f"{code} hotel",
            "company_id": company.id,
            "default_pricelist_id": pricelist.id,
        }
    )
    room_type_class = env["pms.room.type.class"].create(
        {"name": f"{code} room type class", "default_code": f"{code}C"}
    )
    room_type = env["pms.room.type"].create(
        {
            "pms_property_ids": [pms_property.id],
            "name": f"{code} double",
            "default_code": f"{code}D",
            "class_id": room_type_class.id,
        }
    )
    env["pms.room"].create(
        [
            {
                "pms_property_id": pms_property.id,
                "name": f"{code} {number}",
                "short_name": f"R{number}",
                "room_type_id": room_type.id,
                "capacity": 2,
            }
            for number in (101, 102, 103)
        ]
    )
    sale_channel = env["pms.sale.channel"].create(
        {"name": f"{code} door", "channel_type": "direct"}
    )
    today = fields.Date.context_today(env.user)
    return env["pms.reservation"].create(
        {
            "checkin": today,
            "checkout": today + timedelta(days=2),
            "room_type_id": room_type.id,
            "partner_id": env["res.partner"].create({"name": partner_name}).id,
            "pms_property_id": pms_property.id,
            "pricelist_id": pricelist.id,
            "sale_channel_origin_id": sale_channel.id,
        }
    )


def create_pms_service(reservation, product, day_qty):
    """A service of ``reservation`` with a line of today"""
    return (
        reservation.env["pms.service"]
        .sudo()
        .create(
            {
                "reservation_id": reservation.id,
                "product_id": product.id,
                "is_board_service": False,
                "service_line_ids": [
                    (
                        0,
                        0,
                        {
                            "date": fields.Date.context_today(reservation),
                            "day_qty": day_qty,
                            "price_unit": product.lst_price,
                        },
                    )
                ],
            }
        )
    )
