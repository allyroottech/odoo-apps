import { patch } from "@web/core/utils/patch";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";

patch(OrderSummary.prototype, {
    /** Lot changed on an existing line: its markdown follows the new lot. */
    async editPackLotLines(line) {
        await super.editPackLotLines(...arguments);
        await this.pos.applyExpiryMarkdown(line);
    },
});
