import {Component, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";
import {normalize} from "@web/core/l10n/utils";

export class ReservationListPopup extends Component {
    static template = "pos_pms_link.ReservationListPopup";
    static components = {Dialog};
    static props = {
        reservations: Array,
        getPayload: Function,
        close: Function,
    };

    setup() {
        this.title = _t("Reservations");
        this.state = useState({
            query: "",
            selectedReservationId: null,
            detailIsShown: false,
        });
    }

    get reservations() {
        const words = normalize(this.state.query.trim()).split(/\s+/).filter(Boolean);
        if (!words.length) {
            return this.props.reservations;
        }
        return this.props.reservations.filter((reservation) => {
            const searchString = normalize(
                [reservation.name, reservation.rooms, reservation.partner_name]
                    .filter(Boolean)
                    .join(" ")
            );
            return words.every((word) => searchString.includes(word));
        });
    }

    get selectedReservation() {
        return this.props.reservations.find(
            (reservation) => reservation.id === this.state.selectedReservationId
        );
    }

    clickReservation(reservation) {
        this.state.selectedReservationId =
            this.state.selectedReservationId === reservation.id ? null : reservation.id;
    }

    showDetails() {
        this.state.detailIsShown = true;
    }

    back() {
        if (this.state.detailIsShown) {
            this.state.detailIsShown = false;
        } else {
            this.props.close();
        }
    }

    confirm() {
        this.props.getPayload(this.selectedReservation);
        this.props.close();
    }
}
