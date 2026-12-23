import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";

const ACTION_LABELS = {
    honored: () => _t("Shelf price charged"),
    complaint: () => _t("Price complaint: shelf price charged"),
    mrp_capped: () => _t("Charged at the MRP"),
};

patch(PosOrderline.prototype, {
    /** "Shelf price charged", shown on the order line and the receipt. */
    getShelfActionLabel() {
        const label = ACTION_LABELS[this.shelf_action];
        return label ? label() : "";
    },

    getDisplayData() {
        return { ...super.getDisplayData(...arguments), shelfActionLabel: this.getShelfActionLabel() };
    },
});
