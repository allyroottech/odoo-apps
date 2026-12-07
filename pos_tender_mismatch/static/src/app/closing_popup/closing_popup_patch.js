import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { ask } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { ClosePosPopup } from "@point_of_sale/app/components/popups/closing_popup/closing_popup";

const { DateTime } = luxon;

patch(ClosePosPopup.prototype, {
    setup() {
        super.setup(...arguments);
        this.notification = useService("notification");
        // Counted values of the last check. Deliberately not reactive: when nothing is
        // found, the standard closing flow must not see any extra re-render.
        this.tmCheckedSnapshot = null;
        // `this.state` is a reactive proxy: nested keys added here are tracked too.
        this.state.tm = {
            snapshot: null, // counted values the displayed suggestions belong to
            mismatches: [],
            suggestions: [],
            canFix: false,
        };
    },

    // ---------------------------------------------------------------------
    // Counted totals: don't pre-fill the expected amount for manual methods
    // ---------------------------------------------------------------------
    tmRequiresCount(pmId) {
        const pm = this.props.non_cash_payment_methods.find((p) => p.id === pmId);
        return Boolean(pm && pm.type === "bank" && pm.tm_require_count);
    },
    tmIsBlankCount(payment) {
        return Boolean(
            payment && typeof payment.counted === "string" && payment.counted.trim() === ""
        );
    },
    tmIsMissingCount(pmId) {
        // Only methods with the feature enabled; others keep the standard behaviour.
        return this.tmRequiresCount(pmId) && this.tmIsBlankCount(this.state.payments[pmId]);
    },
    getInitialState() {
        const state = super.getInitialState(...arguments);
        for (const pm of this.props.non_cash_payment_methods) {
            if (
                pm.type === "bank" &&
                pm.tm_require_count &&
                pm.number !== 0 &&
                state.payments[pm.id]
            ) {
                // Methods with sales must be typed in; methods without sales keep the
                // standard pre-filled 0 but still get an input (see validPms).
                state.payments[pm.id].counted = "";
            }
        }
        return state;
    },
    get validPms() {
        const standard = new Set(super.validPms);
        return this.props.non_cash_payment_methods.filter(
            (pm) =>
                standard.has(pm) ||
                (pm.type === "bank" && pm.tm_require_count && pm.number === 0)
        );
    },
    handlePaymentCountBlur(paymentId) {
        // Keep an untouched required count empty instead of formatting it to 0.
        if (this.tmIsMissingCount(paymentId)) {
            return;
        }
        return super.handlePaymentCountBlur(...arguments);
    },
    getDifference(paymentId) {
        if (this.tmIsMissingCount(paymentId)) {
            return 0;
        }
        return super.getDifference(...arguments);
    },
    canConfirm() {
        return (
            !this.props.non_cash_payment_methods.some(
                (pm) =>
                    pm.type === "bank" &&
                    pm.tm_require_count &&
                    this.tmIsBlankCount(this.state.payments[pm.id])
            ) && super.canConfirm(...arguments)
        );
    },

    // ---------------------------------------------------------------------
    // Detection
    // ---------------------------------------------------------------------
    tmCountedSnapshot() {
        return Object.entries(this.state.payments)
            .map(([id, p]) => `${id}:${p.counted}`)
            .join("|");
    },
    get tmShowPanel() {
        const tm = this.state.tm;
        return tm.suggestions.length > 0 && tm.snapshot === this.tmCountedSnapshot();
    },
    tmHasDifference() {
        if (!Object.keys(this.state.payments).length) {
            return false;
        }
        const max = this.getMaxDifference();
        return Number.isFinite(max) && !this.pos.currency.isZero(max);
    },
    async confirm() {
        if (
            this.tmCheckedSnapshot !== this.tmCountedSnapshot() &&
            this.tmHasDifference() &&
            (await this.tmDetect())
        ) {
            // Let the user review the suggestions; clicking Close again closes anyway.
            return;
        }
        return super.confirm(...arguments);
    },
    async tmDetect() {
        const snapshot = this.tmCountedSnapshot();
        let result = {};
        try {
            const counted = {};
            for (const [id, payment] of Object.entries(this.state.payments)) {
                if (this.pos.isValidFloat(payment.counted)) {
                    counted[id] = this.pos.parseCurrency(payment.counted);
                }
            }
            result = await this.pos.data.call("pos.session", "tm_find_mismatches", [
                this.pos.session.id,
                counted,
            ]);
        } catch (error) {
            // Detection must never block the closing of the register.
            console.warn("POS Tender Mismatch: detection failed", error);
        }
        this.tmCheckedSnapshot = snapshot;
        const suggestions = result?.suggestions || [];
        // Only touch reactive state when there is a panel to show or to clear, so that a
        // check finding nothing leaves the standard closing flow strictly unchanged.
        if (suggestions.length || this.state.tm.suggestions.length) {
            Object.assign(this.state.tm, {
                snapshot,
                mismatches: result?.mismatches || [],
                suggestions,
                canFix: Boolean(result?.can_fix),
            });
        }
        return suggestions.length > 0;
    },
    async tmRecheck() {
        await this.tmDetect();
    },

    // ---------------------------------------------------------------------
    // Correction
    // ---------------------------------------------------------------------
    async tmApplyFix(suggestion) {
        if (
            !(await ask(this.dialog, {
                title: _t("Correct payment method"),
                body: _t(
                    "Change %(count)s payment(s) totalling %(amount)s from %(from)s to %(to)s?",
                    {
                        count: suggestion.payment_ids.length,
                        amount: this.pos.formatCurrency(suggestion.total),
                        from: suggestion.from_method_name,
                        to: suggestion.to_method_name,
                    }
                ),
                confirmLabel: _t("Correct"),
                cancelLabel: _t("Cancel"),
            }))
        ) {
            return;
        }
        let data;
        try {
            data = await this.pos.data.call("pos.session", "tm_apply_fix", [
                this.pos.session.id,
                suggestion.payment_ids,
                suggestion.to_method_id,
                false,
            ]);
        } catch (error) {
            this.notification.add(
                error?.data?.message || _t("The payment method could not be corrected."),
                { type: "danger" }
            );
            return;
        }
        this.tmRefreshProps(data);
        this.notification.add(_t("Payment method corrected."), { type: "success" });
        // Re-running the check updates reactive state, which re-renders the popup
        // with the refreshed expected amounts.
        await this.tmRecheck();
    },
    tmRefreshProps(data) {
        if (!data) {
            return;
        }
        // Update the existing objects in place: the template reads them on next render.
        if (data.orders_details) {
            Object.assign(this.props.orders_details, data.orders_details);
        }
        if (data.default_cash_details && this.props.default_cash_details) {
            Object.assign(this.props.default_cash_details, data.default_cash_details);
        }
        for (const fresh of data.non_cash_payment_methods || []) {
            const current = this.props.non_cash_payment_methods.find((pm) => pm.id === fresh.id);
            if (current) {
                Object.assign(current, fresh);
            }
        }
    },
    tmFormatTime(isoString) {
        if (!isoString) {
            return "";
        }
        return DateTime.fromISO(isoString, { zone: "utc" }).toLocal().toFormat("HH:mm");
    },
});
