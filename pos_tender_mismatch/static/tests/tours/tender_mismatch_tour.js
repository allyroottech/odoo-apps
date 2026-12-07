import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as ReceiptScreen from "@point_of_sale/../tests/pos/tours/utils/receipt_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import { negate } from "@point_of_sale/../tests/generic_helpers/utils";
import { registry } from "@web/core/registry";

const BANK_COUNT_INPUT = ".close-pos-popup div.mb-3:has(> span:contains('Bank Count')) input";
const CLOSE_BTN = ".modal .modal-footer button:contains(Close Register)";

function sellDeskOrganizer(paymentMethod) {
    return [
        ProductScreen.clickDisplayedProduct("Desk Organizer"),
        ProductScreen.clickPayButton(),
        PaymentScreen.clickPaymentMethod(paymentMethod),
        PaymentScreen.clickValidate(),
        ReceiptScreen.clickNextOrder(),
    ].flat();
}

function closeAndLeave() {
    return [
        { trigger: CLOSE_BTN, run: "click", expectUnloadPage: true },
        { trigger: "button:contains(backend)", run: "click", expectUnloadPage: true },
        { trigger: "body", expectUnloadPage: true },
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
            { trigger: `${CLOSE_BTN}:not(:disabled)`, run: "click" },
            { content: "suggestion shown", trigger: ".tm-panel .tm-suggestion:contains(Cash):contains(Bank)" },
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
            { trigger: `${CLOSE_BTN}:disabled` },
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
