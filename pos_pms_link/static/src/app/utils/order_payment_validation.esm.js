import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import {patch} from "@web/core/utils/patch";

patch(OrderPaymentValidation.prototype, {
    async validateOrder() {
        // The payment on the reservation can be removed after choosing it
        const reservationMethod = this.pos.config.pay_on_reservation_method_id;
        if (
            this.order.paid_on_reservation &&
            !this.paymentLines.some(
                (payment) => payment.payment_method_id.id === reservationMethod.id
            )
        ) {
            this.order.paid_on_reservation = false;
            this.order.pms_reservation_id = false;
        }
        return super.validateOrder(...arguments);
    },
});
