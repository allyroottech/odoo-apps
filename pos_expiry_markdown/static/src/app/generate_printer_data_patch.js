import { patch } from "@web/core/utils/patch";
import { GeneratePrinterData } from "@point_of_sale/app/utils/printer/generate_printer_data";

/** Receipt printed by the POS: mirror of pos.order._order_receipt_generate_line_data. */
patch(GeneratePrinterData.prototype, {
    generateLineData() {
        const data = super.generateLineData(...arguments);
        this.order.lines.forEach((line, index) => {
            data[index].expiry_markdown_label = line.getExpiryMarkdownLabel();
        });
        return data;
    },
});
