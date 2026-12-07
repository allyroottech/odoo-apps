import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as FeedbackScreen from "@point_of_sale/../tests/pos/tours/utils/feedback_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import { negate } from "@point_of_sale/../tests/generic_helpers/utils";
import { registry } from "@web/core/registry";

const BANK_COUNT_INPUT =
    ".close-pos-popup .cash-count-inputs div:has(> label:contains('Bank Count')) input";
const CLOSE_BTN = ".modal .modal-footer button:contains(Close Register)";

// Odoo 20 inputs commit their value asynchronously (debounced setValue): wait until the
// overview shows the typed amounts before clicking, like the core closing tours do.
function countsApplied() {
    return [
        ...ProductScreen.cashDifferenceIs("-5.10"),
        {
            content: "bank difference of +5.10 rendered",
            trigger:
                ".payment-methods-overview div.text-danger:contains(Difference):contains(5.10):not(:contains(-))",
        },
    ];
}

function sellDeskOrganizer(paymentMethod) {
    return [
        ProductScreen.clickDisplayedProduct("Desk Organizer"),
        ProductScreen.clickPayButton(),
        PaymentScreen.clickPaymentMethod(paymentMethod),
        PaymentScreen.clickValidate(),
        FeedbackScreen.clickNextOrder(),
        ProductScreen.isShown(),
    ].flat();
}

function closeAndLeave() {
    return [
        { trigger: `${CLOSE_BTN}:not(:disabled)`, run: "click", expectUnloadPage: true },
        { content: "back on the login screen", trigger: ".screen-login .open-register-btn" },
    ];
}

// Card payment recorded as Cash: detected at closing and fixed by a manager.
registry.category("web_tour.tours").add("pos_tender_mismatch_detect_and_fix", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            sellDeskOrganizer("Cash"),
            Chrome.clickMenuOption("Close Register"),
            ProductScreen.closeWithCashAmount("0"),
            {
                content: "bank has no sales: its count input is still shown, starting at 0",
                trigger: `${BANK_COUNT_INPUT}:value(0)`,
            },
            { trigger: BANK_COUNT_INPUT, run: "edit 5.10" },
            countsApplied(),
            { trigger: `${CLOSE_BTN}:not(:disabled)`, run: "click" },
            {
                content: "suggestion shown",
                trigger: ".tm-panel .tm-suggestion:contains(Cash):contains(Bank)",
            },
            { trigger: ".tm-panel .tm-fix", run: "click" },
            Dialog.confirm("Correct"),
            { content: "panel gone after fix", trigger: ".close-pos-popup:not(:has(.tm-panel))" },
            ProductScreen.cashDifferenceIs("0.00"),
            closeAndLeave(),
        ].flat(),
});

// A POS user without correction rights sees the suggestion but cannot fix it.
registry.category("web_tour.tours").add("pos_tender_mismatch_no_rights", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            sellDeskOrganizer("Cash"),
            Chrome.clickMenuOption("Close Register"),
            ProductScreen.closeWithCashAmount("0"),
            { trigger: BANK_COUNT_INPUT, run: "edit 5.10" },
            countsApplied(),
            { trigger: `${CLOSE_BTN}:not(:disabled)`, run: "click" },
            { trigger: ".tm-panel .tm-suggestion:contains(Manager needed)" },
            { trigger: negate(".tm-panel .tm-fix") },
            Dialog.discard(),
            ProductScreen.isShown(),
        ].flat(),
});

// No mismatch: closing behaves exactly like standard Odoo once the bank total is typed.
registry.category("web_tour.tours").add("pos_tender_mismatch_clean_close", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            sellDeskOrganizer("Bank"),
            Chrome.clickMenuOption("Close Register"),
            { content: "bank count not pre-filled: close is blocked", trigger: `${CLOSE_BTN}:disabled` },
            { trigger: BANK_COUNT_INPUT, run: "edit 5.10" },
            closeAndLeave(),
        ].flat(),
});

// Feature disabled on the method: standard Odoo behaviour (bank total pre-filled).
registry.category("web_tour.tours").add("pos_tender_mismatch_disabled_method", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            sellDeskOrganizer("Bank"),
            Chrome.clickMenuOption("Close Register"),
            { trigger: `${BANK_COUNT_INPUT}:value(5.10)` },
            closeAndLeave(),
        ].flat(),
});
