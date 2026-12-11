import {PosStore} from "@point_of_sale/app/services/pos_store";
import {ReservationListPopup} from "@pos_pms_link/app/components/popups/reservation_list_popup/reservation_list_popup.esm";
import {makeAwaitable} from "@point_of_sale/app/utils/make_awaitable_dialog";
import {patch} from "@web/core/utils/patch";

patch(PosStore.prototype, {
    async selectPmsReservation() {
        const reservations = await this.data.call(
            "pms.reservation",
            "get_pos_reservations",
            [this.config.id]
        );
        return await makeAwaitable(this.dialog, ReservationListPopup, {
            reservations,
        });
    },
    /**
     * Loads the reservation and its service lines of today in the POS models.
     * The quantity served in the orders of this POS is not counted by the
     * server: it is taken from the local orders.
     */
    async loadPmsReservation(reservationId) {
        const orderUuids = this.models["pos.order"].map((order) => order.uuid);
        return await this.data.callRelated(
            "pms.reservation",
            "load_reservation_from_pos",
            [reservationId, this.config.id, orderUuids],
            {},
            false,
            true
        );
    },
    getPmsServiceLinePendingQty(serviceLine) {
        const localQty = this.models["pos.order.line"]
            .filter(
                (line) =>
                    line.pms_service_line_id?.id === serviceLine.id &&
                    line.order_id?.state !== "cancel"
            )
            .reduce((qty, line) => qty + line.qty, 0);
        return serviceLine.day_qty - serviceLine._pos_served_qty - localQty;
    },
    async addPmsReservationServices(reservationId) {
        const records = await this.loadPmsReservation(reservationId);
        const reservation = records["pms.reservation"][0];
        for (const serviceLine of records["pms.service.line"]) {
            const qty = this.getPmsServiceLinePendingQty(serviceLine);
            if (qty <= 0 || !serviceLine.product_id) {
                continue;
            }
            await this.addLineToCurrentOrder(
                {
                    product_tmpl_id: serviceLine.product_id.product_tmpl_id,
                    product_id: serviceLine.product_id,
                    qty,
                    price_unit: 0,
                    pms_service_line_id: serviceLine,
                    customer_note: `RESERVATION: ${reservation.name} ROOMS: ${reservation.rooms}`,
                },
                {},
                false
            );
        }
    },
});
