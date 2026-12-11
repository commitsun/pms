import {CashMovePopup} from "@point_of_sale/app/components/popups/cash_move_popup/cash_move_popup";
import {PartnerList} from "@point_of_sale/app/screens/partner_list/partner_list";
import {_t} from "@web/core/l10n/translation";
import {makeAwaitable} from "@point_of_sale/app/utils/make_awaitable_dialog";
import {patch} from "@web/core/utils/patch";

patch(CashMovePopup.prototype, {
    setup() {
        super.setup(...arguments);
        this.state.cashMovePartner = null;
        this.state.noCashMovePartner = false;
    },
    get showCashMovePartner() {
        return this.pos.config.cash_move_partner;
    },
    async selectCashMovePartner() {
        const partner = await makeAwaitable(this.dialog, PartnerList, {
            partner: this.state.cashMovePartner,
        });
        if (partner !== undefined) {
            this.state.cashMovePartner = partner;
        }
    },
    toggleNoCashMovePartner() {
        this.state.noCashMovePartner = !this.state.noCashMovePartner;
        if (this.state.noCashMovePartner) {
            this.state.cashMovePartner = null;
        }
    },
    isValidCashMove() {
        return (
            super.isValidCashMove() &&
            (!this.showCashMovePartner ||
                this.state.noCashMovePartner ||
                Boolean(this.state.cashMovePartner))
        );
    },
    getMessage() {
        const message = [
            super.getMessage(...arguments),
            `${_t("Reason")}: ${this.state.reason.trim()}`,
        ];
        if (this.state.cashMovePartner) {
            message.push(`${_t("Partner")}: ${this.state.cashMovePartner.name}`);
        }
        return message.join(" - ");
    },
    _prepareTryCashInOutPayload() {
        const result = super._prepareTryCashInOutPayload(...arguments);
        if (this.state.cashMovePartner) {
            result[result.length - 1] = {
                ...result[result.length - 1],
                cash_move_partner_id: this.state.cashMovePartner.id,
            };
        }
        return result;
    },
});
