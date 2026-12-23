import { patch } from "@web/core/utils/patch";
import { roundPrecision } from "@web/core/utils/numbers";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { ShelfPriceDialog } from "@pos_shelf_price_guard/app/shelf_price_dialog";
import { shelfPos, shelfPriceForQty } from "@pos_shelf_price_guard/app/shelf_price";

const MINUTE = 60 * 1000;
const emptyData = () => ({ enabled: false, labels: {}, mrp: {}, mrp_mode: "off" });

patch(PosStore.prototype, {
    /** Start from the cached shelf prices (offline start), then reload them as the till is set to. */
    async afterProcessServerData() {
        await super.afterProcessServerData(...arguments);
        shelfPos.store = this;
        this.shelfPrice = this.readShelfPriceCache();
        await this.loadShelfPriceData();
        this.scheduleShelfPriceRefresh();
    },

    scheduleShelfPriceRefresh() {
        const minutes = this.shelfPrice.refresh_minutes || this.config.shelf_refresh_minutes;
        clearTimeout(this.shelfPriceTimer);
        if (minutes > 0) {
            this.shelfPriceTimer = setTimeout(async () => {
                await this.loadShelfPriceData();
                this.scheduleShelfPriceRefresh();
            }, minutes * MINUTE);
        }
    },

    get shelfPriceCacheKey() {
        return `pos-shelf-price-${this.config.id}-${odoo.info?.db}`;
    },

    readShelfPriceCache() {
        try {
            const cached = JSON.parse(localStorage.getItem(this.shelfPriceCacheKey));
            return cached?.enabled ? cached : emptyData();
        } catch {
            return emptyData();
        }
    },

    /** Load shelf prices; on failure (offline) keep the last ones received. */
    async loadShelfPriceData() {
        try {
            const data = await this.data.call("pos.config", "get_shelf_price_data", [this.config.id]);
            this.shelfPrice = data.enabled ? data : emptyData();
            localStorage.setItem(this.shelfPriceCacheKey, JSON.stringify(this.shelfPrice));
        } catch {
            // Offline: the cached data stays in use.
        }
    },

    /**
     * Shelf and MRP of a line, or null when neither applies.
     *
     * ``till`` is the line's unit price before discount, with or without taxes
     * as shelves show prices; ``overcharge`` when it is above the shelf price.
     * ``aboveMrp`` when the unit price after discount, taxes included, is above the MRP.
     */
    getShelfLineInfo(line) {
        const data = this.shelfPrice;
        if (
            !data?.enabled ||
            !line?.order_id ||
            !line.product_id ||
            line.qty <= 0 ||
            line.refunded_orderline_id ||
            line.combo_parent_id ||
            line.combo_line_ids?.length
        ) {
            return null;
        }
        const productKey = String(line.product_id.id);
        const currency = this.currency;
        const info = {};
        const entry = data.labels[productKey];
        if (entry && line.order_id.pricelist_id?.id === data.pricelist_id) {
            const till = this.getShelfShownPrice(line);
            const shelf = currency.round(shelfPriceForQty(entry, line.qty, data.qty_digits));
            Object.assign(info, { shelf, till, overcharge: currency.comp(till, shelf) > 0 });
        }
        const mrp = data.mrp_mode !== "off" && data.mrp[productKey];
        if (mrp) {
            const incl = currency.round(line.unitPrices.total_included);
            Object.assign(info, { mrp, mrpPrice: incl, aboveMrp: currency.comp(incl, mrp) > 0 });
        }
        return Object.keys(info).length ? info : null;
    },

    /** Whether the cashier may charge the shelf price or settle a complaint. */
    canChargeShelfPrice() {
        return this.shelfPrice?.honor_rights !== "price_control" || !this.accessRight.disablePriceButton;
    },

    /**
     * Set the unit price of ``line`` so that its price (before discount, with or
     * without taxes like ``current``) becomes ``target``.
     */
    _setLineShownPrice(line, target, current, shownPrice) {
        if (current <= 0) {
            return;
        }
        line.price_type = "manual";
        line.setUnitPrice((line.price_unit * target) / current);
        if (this.currency.comp(shownPrice(), target) <= 0) {
            return;
        }
        // Taxes and rounding left the price above the target: search the highest unit price
        // (at the precision of unit prices) whose shown price is not above it.
        const step = line.unitPricePrecision?.precision || this.currency.rounding;
        let low = 0;
        let high = line.price_unit;
        while (high - low > step / 2) {
            const middle = roundPrecision((low + high) / 2, step);
            if (middle === low || middle === high) {
                break;
            }
            line.setUnitPrice(middle);
            if (this.currency.comp(shownPrice(), target) > 0) {
                high = middle;
            } else {
                low = middle;
            }
        }
        line.setUnitPrice(low);
    },

    /** Unit price of a line before discount, with or without taxes as shelves show prices. */
    getShelfShownPrice(line) {
        const unitPrices = line.unitPrices;
        return this.currency.round(
            this.shelfPrice?.tax_included
                ? unitPrices.no_discount_total_included
                : unitPrices.no_discount_total_excluded
        );
    },

    /** Charge the shelf price (or a complaint price) on ``line`` and record it. */
    chargeShelfPrice(line, { shelfPrice, charge, action, bonus = 0 }) {
        const shown = () => this.getShelfShownPrice(line);
        const before = shown();
        this._setLineShownPrice(line, charge, before, shown);
        Object.assign(line, {
            shelf_action: action,
            shelf_price: shelfPrice,
            shelf_till_price: before,
            shelf_bonus: bonus,
        });
    },

    /** Charge the MRP on a line costing more (taxes included, after discount). */
    capLineAtMrp(line) {
        const info = this.getShelfLineInfo(line);
        if (!info?.aboveMrp) {
            return false;
        }
        const before = info.mrpPrice;
        const shown = () => this.currency.round(line.unitPrices.total_included);
        this._setLineShownPrice(line, info.mrp, before, shown);
        Object.assign(line, {
            shelf_action: "mrp_capped",
            shelf_price: info.mrp,
            shelf_till_price: line.shelf_till_price || before,
            shelf_bonus: 0,
        });
        return true;
    },

    capOrderAtMrp(order) {
        if (this.shelfPrice?.mrp_mode !== "cap" || !order) {
            return [];
        }
        return order.lines.filter((line) => this.capLineAtMrp(line));
    },

    async openShelfPriceDialog(line) {
        line = line || this.getOrder()?.getSelectedOrderline();
        if (!line) {
            this.dialog.add(AlertDialog, {
                title: _t("Shelf Price"),
                body: _t("Select the order line of the product first."),
            });
            return;
        }
        this.dialog.add(ShelfPriceDialog, { line });
    },

    /** MRP set to "Charge the MRP": a new line is charged at the MRP at once. */
    async addLineToOrder(vals, order, opts = {}, configure = true) {
        const line = await super.addLineToOrder(...arguments);
        if (line && this.shelfPrice?.mrp_mode === "cap") {
            this.capLineAtMrp(line);
        }
        return line;
    },

    /** Lines whose price went above the MRP since (quantity, pricelist) are capped before paying. */
    async pay() {
        const capped = this.capOrderAtMrp(this.getOrder());
        if (capped.length) {
            this.notification.add(
                _t("%(count)s line(s) charged at the MRP.", { count: capped.length }),
                { type: "info" }
            );
        }
        return super.pay(...arguments);
    },
});
