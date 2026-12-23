import { Component, proxy, useProps, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { complaintBonus } from "@pos_shelf_price_guard/app/shelf_price";

/**
 * Shelf price of the selected line: charge the shelf price, settle a price
 * complaint (customer pays the price seen on the shelf, less a bonus), or
 * charge the MRP.
 */
export class ShelfPriceDialog extends Component {
    static template = "pos_shelf_price_guard.ShelfPriceDialog";
    static components = { Dialog };
    props = useProps({
        line: t.object(),
        close: t.function(),
    });

    setup() {
        this.pos = usePos();
        const info = this.info;
        this.state = proxy({ seen: info?.shelf !== undefined ? String(info.shelf) : "" });
    }

    get line() {
        return this.props.line;
    }

    get info() {
        return this.pos.getShelfLineInfo(this.line);
    }

    get title() {
        return _t("Shelf Price: %(product)s", { product: this.line.getFullProductName() });
    }

    get canCharge() {
        return this.pos.canChargeShelfPrice();
    }

    get tillPrice() {
        return this.info?.till ?? this.pos.getShelfShownPrice(this.line);
    }

    format(amount) {
        return this.pos.formatCurrency(amount);
    }

    /** Price typed for the complaint, or null when it is not a valid amount. */
    get seenPrice() {
        // A number input: its value is a plain number whatever the language.
        const value = this.state.seen === "" ? NaN : Number(this.state.seen);
        return Number.isFinite(value) && value >= 0 ? this.pos.currency.round(value) : null;
    }

    get complaint() {
        const seen = this.seenPrice;
        const till = this.tillPrice;
        if (seen === null || this.pos.currency.comp(seen, till) >= 0) {
            return null;
        }
        const difference = this.pos.currency.round(till - seen);
        const bonus = Math.min(
            complaintBonus(this.pos.shelfPrice.bonus, difference, (v) => this.pos.currency.round(v)),
            seen
        );
        return { seen, difference, bonus, pays: this.pos.currency.round(seen - bonus) };
    }

    chargeShelf() {
        const info = this.info;
        this.pos.chargeShelfPrice(this.line, {
            shelfPrice: info.shelf,
            charge: info.shelf,
            action: "honored",
        });
        this.props.close();
    }

    settleComplaint() {
        const complaint = this.complaint;
        if (!complaint || !this.canCharge) {
            return;
        }
        this.pos.chargeShelfPrice(this.line, {
            shelfPrice: complaint.seen,
            charge: complaint.pays,
            action: "complaint",
            bonus: complaint.bonus,
        });
        this.props.close();
    }

    chargeMrp() {
        this.pos.capLineAtMrp(this.line);
        this.props.close();
    }
}
