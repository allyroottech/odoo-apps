import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { formatCurrency } from "@web/core/currency";
import { Orderline } from "@point_of_sale/app/components/orderline/orderline";
import { shelfPos } from "@pos_shelf_price_guard/app/shelf_price";

const ACTION_LABELS = {
    honored: () => _t("Shelf price charged"),
    complaint: () => _t("Price complaint: shelf price charged"),
    mrp_capped: () => _t("Charged at the MRP"),
};

patch(Orderline.prototype, {
    /** Shelf and MRP warnings of the line, on the order screen only. */
    get shelfPriceInfo() {
        const pos = shelfPos.store;
        if (this.props.mode !== "display" || !pos?.getShelfLineInfo) {
            return null;
        }
        const info = pos.getShelfLineInfo(this.line);
        if (!info || !(info.overcharge || info.aboveMrp)) {
            return null;
        }
        const currencyId = this.line.currency.id;
        return {
            ...info,
            shelfText: info.overcharge ? formatCurrency(info.shelf, currencyId) : "",
            mrpText: info.aboveMrp ? formatCurrency(info.mrp, currencyId) : "",
        };
    },

    /** "Shelf price charged", shown on the order line. */
    get shelfActionLabel() {
        const label = ACTION_LABELS[this.line.shelf_action];
        return label ? label() : "";
    },

    onClickShelfPrice() {
        shelfPos.store?.openShelfPriceDialog(this.line);
    },
});
