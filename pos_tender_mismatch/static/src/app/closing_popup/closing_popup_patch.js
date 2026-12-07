import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { parseFloat } from "@web/views/fields/parsers";
import { useEffect } from "@odoo/owl";
import { ask } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { ClosePosPopup } from "@point_of_sale/app/components/popups/closing_popup/closing_popup";

const { DateTime } = luxon;

patch(ClosePosPopup.prototype, {
    setup() {
        super.setup(...arguments);
        this.notification = useService("notification");
        this.state.tm = {
            checked: false,
            loading: false,
            mismatches: [],
            suggestions: [],
            canFix: false,
        };
        // Any change in the counted amounts invalidates a previous check.
        useEffect(
            () => {
                this.state.tm.checked = false;
                this.state.tm.mismatches = [];
                this.state.tm.suggestions = [];
            },
            () => [Object.values(this.state.payments).map((p) => p.counted).join("|")]
        );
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
            if (pm.type === "bank" && pm.tm_require_count && state.payments[pm.id]) {
                // Methods with sales must be typed in; methods without sales start at 0
                // but stay editable so a fully mis-keyed method can still be counted.
                state.payments[pm.id].counted = pm.number !== 0 ? "" : "0";
            }
        }
        return state;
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
    tmHasDifference() {
        if (!Object.keys(this.state.payments).length) {
            return false;
        }
        const max = this.getMaxDifference();
        return Number.isFinite(max) && !this.pos.currency.isZero(max);
    },
    async confirm() {
        if (!this.state.tm.checked && this.tmHasDifference() && (await this.tmDetect())) {
            // Let the user review the suggestions; clicking Close again closes anyway.
            return;
        }
        return super.confirm(...arguments);
    },
    async tmDetect() {
        this.state.tm.loading = true;
        try {
            const counted = {};
            for (const [id, payment] of Object.entries(this.state.payments)) {
                if (this.env.utils.isValidFloat(payment.counted)) {
                    counted[id] = parseFloat(payment.counted);
                }
            }
            const result = await this.pos.data.call("pos.session", "tm_find_mismatches", [
                this.pos.session.id,
                counted,
            ]);
            Object.assign(this.state.tm, {
                checked: true,
                mismatches: result.mismatches || [],
                suggestions: result.suggestions || [],
                canFix: Boolean(result.can_fix),
            });
            return this.state.tm.suggestions.length > 0;
        } catch (error) {
            // Detection must never block the closing of the register.
            console.warn("POS Tender Mismatch: detection failed", error);
            this.state.tm.checked = true;
            return false;
        } finally {
            this.state.tm.loading = false;
        }
    },
    async tmRecheck() {
        this.state.tm.checked = false;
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
                        amount: this.env.utils.formatCurrency(suggestion.total),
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
        await this.tmRecheck();
    },
    tmRefreshProps(data) {
        if (!data) {
            return;
        }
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
        this.render(true);
    },
    tmFormatTime(isoString) {
        if (!isoString) {
            return "";
        }
        return DateTime.fromISO(isoString, { zone: "utc" }).toLocal().toFormat("HH:mm");
    },
});
