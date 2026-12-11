import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("pos_pms_link_cash_move_partner", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            Chrome.clickMenuOption("Cash In/Out"),
            {
                content: "enter the amount",
                trigger: ".modal .input-amount input",
                run: "edit 12",
            },
            Chrome.fillTextArea(".cash-reason", "Laundry"),
            {
                content: "the cash move needs a partner",
                trigger: ".modal .modal-footer .confirm:disabled",
            },
            {
                content: "choose the partner",
                trigger: ".modal .set-cash-move-partner",
                run: "click",
            },
            {
                content: "select Partner Full",
                trigger: ".modal .partner-list b:contains('Partner Full')",
                run: "click",
            },
            {
                content: "confirm the cash move",
                trigger: ".modal .modal-footer .confirm:enabled",
                run: "click",
            },
            {
                content: "the cash move is done",
                trigger: "body:not(:has(.modal))",
            },
        ].flat(),
});
