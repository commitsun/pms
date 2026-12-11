import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as ReceiptScreen from "@point_of_sale/../tests/pos/tours/utils/receipt_screen_util";
import {registry} from "@web/core/registry";

function selectReservation(partnerName) {
    return [
        {
            content: `select the reservation of ${partnerName}`,
            trigger: `.modal .reservation-line:contains("${partnerName}")`,
            run: "click",
        },
        {
            content: "set the reservation",
            trigger: ".modal .set-reservation:enabled",
            run: "click",
        },
    ];
}

registry.category("web_tour.tours").add("pos_pms_link_pay_on_reservation", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.clickControlButton("Reservation"),
            selectReservation("Tour guest"),
            ProductScreen.selectedOrderlineHas("Tour breakfast", "2", "0.00"),
            ProductScreen.clickDisplayedProduct("Whiteboard Pen"),
            ProductScreen.clickPayButton(),
            {
                content: "pay on a reservation",
                trigger: ".paymentmethods .pay-on-reservation",
                run: "click",
            },
            selectReservation("Tour guest"),
            Dialog.confirm(),
            ReceiptScreen.isShown(),
            {
                content: "the receipt is signed by the guest",
                trigger: ".pos-receipt .reservation-signature:contains('Tour guest')",
            },
        ].flat(),
});

registry.category("web_tour.tours").add("pos_pms_link_reservation_payment_removed", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.clickDisplayedProduct("Whiteboard Pen"),
            ProductScreen.clickPayButton(),
            PaymentScreen.clickInvoiceButton(),
            {
                content: "pay on a reservation",
                trigger: ".paymentmethods .pay-on-reservation",
                run: "click",
            },
            selectReservation("Tour guest"),
            Dialog.confirm(),
            Dialog.cancel({title: "Please select the Customer"}),
            {
                content: "remove the payment on the reservation",
                trigger:
                    ".paymentlines .paymentline:has(.payment-name:contains('Reservation')) .delete-button",
                run: "click",
            },
            PaymentScreen.clickInvoiceButton(),
            PaymentScreen.clickPaymentMethod("Cash"),
            PaymentScreen.clickValidate(),
            ReceiptScreen.isShown(),
            {
                content: "the receipt is not signed",
                trigger: ".pos-receipt:not(:has(.reservation-signature))",
            },
        ].flat(),
});
