import {ControlButtons} from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import {patch} from "@web/core/utils/patch";

patch(ControlButtons.prototype, {
    async onClickPmsReservation() {
        const reservation = await this.pos.selectPmsReservation();
        if (reservation) {
            await this.pos.addPmsReservationServices(reservation.id);
        }
    },
});
