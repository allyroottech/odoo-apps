import { patch } from "@web/core/utils/patch";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";

patch(ControlButtons.prototype, {
    get showShelfPriceButton() {
        return Boolean(this.pos.shelfPrice?.enabled && this.currentOrder?.get_selected_orderline());
    },

    clickShelfPrice() {
        const line = this.currentOrder?.get_selected_orderline();
        this.props.close?.();
        this.pos.openShelfPriceDialog(line);
    },
});
