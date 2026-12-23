import { patch } from "@web/core/utils/patch";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";

patch(ControlButtons.prototype, {
    get showShelfPriceButton() {
        return Boolean(this.pos.shelfPrice?.enabled && this.currentOrder?.getSelectedOrderline());
    },

    clickShelfPrice() {
        const line = this.currentOrder?.getSelectedOrderline();
        this.props.close?.();
        this.pos.openShelfPriceDialog(line);
    },
});
