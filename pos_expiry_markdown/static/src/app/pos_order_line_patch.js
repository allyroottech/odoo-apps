import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";

const { DateTime } = luxon;

// Set while the markdown itself changes the discount (see set_discount).
let applyingMarkdown = false;

patch(PosOrderline.prototype, {
    /**
     * Apply (or remove) the expiry markdown of the line's lots.
     *
     * A higher discount already on a line without markdown (manual, or from
     * another program) is kept. A markdown is replaced when the lot changes.
     */
    setExpiryMarkdown({ discount, date }) {
        const hadMarkdown = Boolean(this.expiry_markdown_pct);
        if (!discount) {
            if (hadMarkdown) {
                this._setMarkdownDiscount(0, false, 0);
            }
            return;
        }
        if (!hadMarkdown && this.get_discount() > discount) {
            return;
        }
        this._setMarkdownDiscount(discount, date, discount);
    },

    _setMarkdownDiscount(markdownPct, date, discount) {
        this.expiry_markdown_pct = markdownPct;
        this.expiry_markdown_date = date || false;
        applyingMarkdown = true;
        try {
            this.set_discount(discount);
        } finally {
            applyingMarkdown = false;
        }
    },

    /** A discount changed by hand replaces the markdown: it is no longer one. */
    set_discount(discount) {
        super.set_discount(...arguments);
        if (!applyingMarkdown && this.expiry_markdown_pct && this.discount !== this.expiry_markdown_pct) {
            this.expiry_markdown_pct = 0;
            this.expiry_markdown_date = false;
        }
    },

    /** "Near-expiry markdown (date 12/16/2026)", shown on the line and the receipt. */
    getExpiryMarkdownLabel() {
        if (!this.expiry_markdown_pct) {
            return "";
        }
        // Odoo 18 keeps date fields as "YYYY-MM-DD" strings in the POS.
        const date = this.expiry_markdown_date ? DateTime.fromISO(String(this.expiry_markdown_date)) : null;
        return date?.isValid
            ? _t("Near-expiry markdown (date %(date)s)", { date: date.toLocaleString(DateTime.DATE_SHORT) })
            : _t("Near-expiry markdown");
    },

    /** The line component and the receipt render this data, not the line itself. */
    getDisplayData() {
        return { ...super.getDisplayData(...arguments), expiryMarkdownLabel: this.getExpiryMarkdownLabel() };
    },
});
