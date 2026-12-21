import { patch } from "@web/core/utils/patch";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";

const { DateTime } = luxon;
const GS1_DATE_TYPES = ["expiration_date", "use_date"];

patch(ProductScreen.prototype, {
    /**
     * Keep the expiry (AI 17) and best-before (AI 15) dates of a scanned GS1
     * barcode, by lot: they give the markdown of a lot the POS does not know
     * while offline.
     */
    async _barcodeGS1Action(parsed_results) {
        const lot = parsed_results.find((element) => element.type === "lot");
        const dates = parsed_results.filter(
            (element) => GS1_DATE_TYPES.includes(element.type) && element.value instanceof Date
        );
        if (lot?.code && dates.length) {
            this.pos.expiryMarkdownGs1Dates[lot.code] = Object.fromEntries(
                dates.map((element) => [element.type, DateTime.fromJSDate(element.value).toISODate()])
            );
        }
        return super._barcodeGS1Action(...arguments);
    },
});
