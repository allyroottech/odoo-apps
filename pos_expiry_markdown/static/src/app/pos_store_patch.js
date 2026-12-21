import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import {
    daysBetween,
    decideLineMarkdown,
    getTier,
    todayIn,
} from "@pos_expiry_markdown/app/expiry_markdown";

const { DateTime } = luxon;
const REFRESH_INTERVAL = 60 * 60 * 1000; // hourly: lots received since the POS started
/** Data of a POS without markdown (a new object: lots get merged into it). */
const emptyData = () => ({ enabled: false, tz: "UTC", rules: {}, product_rules: {}, lots: {} });

patch(PosStore.prototype, {
    /** Start from the cached data (offline start), then load fresh data hourly. */
    async afterProcessServerData() {
        await super.afterProcessServerData(...arguments);
        this.expiryMarkdown = this.readExpiryMarkdownCache();
        this.expiryMarkdownGs1Dates = {};
        if (this.config.expiry_markdown_enabled) {
            this.loadExpiryMarkdownData();
            this.expiryMarkdownTimer = setInterval(
                () => this.loadExpiryMarkdownData(),
                REFRESH_INTERVAL
            );
        }
    },

    /** localStorage key of the cached data, per POS and database. */
    get expiryMarkdownCacheKey() {
        return `pos-expiry-markdown-${this.config.id}-${odoo.info?.db}`;
    },

    /** Data cached by the last successful load, if any. */
    readExpiryMarkdownCache() {
        try {
            const cached = JSON.parse(localStorage.getItem(this.expiryMarkdownCacheKey));
            return cached?.enabled ? cached : emptyData();
        } catch {
            return emptyData();
        }
    },

    /** Load lots and rules; on failure (offline) keep the last data received. */
    async loadExpiryMarkdownData() {
        try {
            const data = await this.data.call("pos.config", "get_expiry_markdown_data", [
                this.config.id,
            ]);
            this.expiryMarkdown = data.enabled ? data : emptyData();
            localStorage.setItem(this.expiryMarkdownCacheKey, JSON.stringify(this.expiryMarkdown));
        } catch {
            // Offline: the cached data stays in use.
        }
    },

    /** Merge lots fetched for one product into the loaded data. */
    mergeExpiryMarkdownLots(productId, data) {
        if (!data?.enabled) {
            return;
        }
        Object.assign(this.expiryMarkdown.rules, data.rules);
        const key = String(productId);
        this.expiryMarkdown.lots[key] = {
            ...(this.expiryMarkdown.lots[key] || {}),
            ...(data.lots[key] || {}),
        };
    },

    /**
     * Date and rule of each lot: loaded data first, then the server (lots
     * received since the POS started), then the date read from a GS1 barcode.
     */
    async getExpiryMarkdownLotInfos(product, lotNames) {
        const productKey = String(product.id);
        const ruleId = this.expiryMarkdown.product_rules[productKey];
        const known = () => this.expiryMarkdown.lots[productKey] || {};
        const missing = lotNames.filter((name) => !known()[name]);
        if (missing.length && ruleId) {
            try {
                const data = await this.data.call("pos.config", "get_expiry_markdown_lots", [
                    this.config.id,
                    product.id,
                    missing,
                ]);
                this.mergeExpiryMarkdownLots(product.id, data);
            } catch {
                // Offline: GS1 dates below, otherwise no markdown.
            }
        }
        return lotNames.map((lotName) => {
            const info = known()[lotName];
            if (info) {
                return { lotName, ...info };
            }
            const rule = this.expiryMarkdown.rules[ruleId];
            const gs1Date = rule && this.expiryMarkdownGs1Dates[lotName]?.[rule.date_field];
            return { lotName, date: gs1Date || null, rule_id: gs1Date ? ruleId : null };
        });
    },

    /** Markdown of a line for its lots ({blocked, discount, date, daysLeft, lotName}). */
    async getExpiryMarkdown(product, lotNames) {
        const today = todayIn(this.expiryMarkdown.tz);
        const infos = await this.getExpiryMarkdownLotInfos(product, lotNames);
        return decideLineMarkdown(
            infos.map((info) => {
                const rule = this.expiryMarkdown.rules[info.rule_id];
                const daysLeft = rule && info.date ? daysBetween(today, info.date) : null;
                return {
                    lotName: info.lotName,
                    date: info.date,
                    daysLeft,
                    tier: daysLeft === null ? null : getTier(rule, daysLeft),
                };
            })
        );
    },

    /**
     * Apply the markdown of the lots of ``line``; a blocked lot removes the line.
     *
     * @returns {Promise<boolean>} false when the line was removed
     */
    async applyExpiryMarkdown(line) {
        if (
            !this.config.expiry_markdown_enabled ||
            !line?.order_id ||
            line.refunded_orderline_id ||
            !["lot", "serial"].includes(line.product_id.tracking)
        ) {
            return true;
        }
        const lotNames = line.pack_lot_ids.map((lot) => lot.lot_name).filter(Boolean);
        const markdown = lotNames.length
            ? await this.getExpiryMarkdown(line.product_id, lotNames)
            : decideLineMarkdown([]);
        if (markdown.blocked) {
            const product = line.product_id.display_name; // read before the line is deleted
            line.order_id.removeOrderline(line);
            this.dialog.add(AlertDialog, {
                title: _t("Lot cannot be sold"),
                body: _t(
                    "Lot %(lot)s of %(product)s cannot be sold any more (date %(date)s).",
                    {
                        lot: markdown.lotName,
                        product,
                        date: DateTime.fromISO(markdown.date).toLocaleString(DateTime.DATE_SHORT),
                    }
                ),
            });
            return false;
        }
        line.setExpiryMarkdown(markdown);
        return true;
    },

    /** A new line (popup, automatic lot, barcode) gets its markdown at once. */
    async addLineToCurrentOrder(vals, opts = {}, configure = true) {
        const line = await super.addLineToCurrentOrder(...arguments);
        if (line && !(await this.applyExpiryMarkdown(line))) {
            return;
        }
        return line;
    },
});
