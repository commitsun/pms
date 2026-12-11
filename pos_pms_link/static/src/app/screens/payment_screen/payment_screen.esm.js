import {PaymentScreen} from "@point_of_sale/app/screens/payment_screen/payment_screen";
import {_t} from "@web/core/l10n/translation";
import {ask} from "@point_of_sale/app/utils/make_awaitable_dialog";
import {patch} from "@web/core/utils/patch";

patch(PaymentScreen.prototype, {
    async selectPmsReservation() {
        const reservation = await this.pos.selectPmsReservation();
        if (!reservation) {
            return;
        }
        const confirmed = await ask(this.dialog, {
            title: _t("Pay order with reservation ?"),
            body: _t(
                "This operation will add all the products in the order to the reservation. RESERVATION: %(reservation)s PARTNER : %(partner)s ROOM: %(rooms)s",
                {
                    reservation: reservation.name,
                    partner: reservation.partner_name,
                    rooms: reservation.rooms,
                }
            ),
        });
        if (!confirmed) {
            return;
        }
        const records = await this.pos.loadPmsReservation(reservation.id);
        if (
            !(await this.addNewPaymentLine(
                this.pos.config.pay_on_reservation_method_id
            ))
        ) {
            return;
        }
        this.currentOrder.paid_on_reservation = true;
        this.currentOrder.pms_reservation_id = records["pms.reservation"][0];
        await this.validateOrder(false);
    },
});
