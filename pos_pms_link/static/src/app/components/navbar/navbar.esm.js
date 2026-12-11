import {Navbar} from "@point_of_sale/app/components/navbar/navbar";
import {patch} from "@web/core/utils/patch";

patch(Navbar.prototype, {
    get showCloseSession() {
        return this.pos.config.close_session_allowed || super.showCloseSession;
    },
});
