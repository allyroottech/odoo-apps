import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";

const { DateTime } = luxon;

// Set while the markdown itself changes the discount (see setDiscount).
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
        if (!hadMarkdown && this.getDiscount() > discount) {
            return;
        }
        this._setMarkdownDiscount(discount, date, discount);
    },

    _setMarkdownDiscount(markdownPct, date, discount) {
        this.expiry_markdown_pct = markdownPct;
        this.expiry_markdown_date = date || false;
        applyingMarkdown = true;
        try {
            this.setDiscount(discount);
        } finally {
            applyingMarkdown = false;
        }
    },

    /** A discount changed by hand replaces the markdown: it is no longer one. */
    setDiscount(discount) {
        super.setDiscount(...arguments);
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
        const date = this.expiry_markdown_date;
        const dateText = DateTime.isDateTime(date) ? date.toLocaleString(DateTime.DATE_SHORT) : date || "";
        return dateText
            ? _t("Near-expiry markdown (date %(date)s)", { date: dateText })
            : _t("Near-expiry markdown");
    },
});
