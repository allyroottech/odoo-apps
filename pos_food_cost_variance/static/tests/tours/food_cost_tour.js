import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as ReceiptScreen from "@point_of_sale/../tests/pos/tours/utils/receipt_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import { registry } from "@web/core/registry";

const CLOSE_BTN = ".modal .modal-footer button:contains(Close Register)";

function sellBurger() {
    return [
        ProductScreen.clickDisplayedProduct("Food Burger"),
        ProductScreen.clickPayButton(),
        PaymentScreen.clickPaymentMethod("Bank"),
        PaymentScreen.clickValidate(),
        ReceiptScreen.clickNextOrder(),
    ].flat();
}

function closeAndLeave() {
    return [
        { trigger: `${CLOSE_BTN}:not(:disabled)`, run: "click", expectUnloadPage: true },
        { trigger: "button:contains(backend)", run: "click", expectUnloadPage: true },
        { trigger: "body", expectUnloadPage: true },
    ];
}

// Waste of 2 burgers from the POS, then a blind spot count at closing.
registry.category("web_tour.tours").add("pos_food_cost_waste_and_spot_count", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            sellBurger(),
            ProductScreen.clickControlButtonMore(),
            { content: "open waste popup", trigger: ".food-waste-button", run: "click" },
            { trigger: ".food-waste-search", run: "edit Food Burger" },
            { trigger: ".food-waste-products button:contains(Food Burger)", run: "click" },
            { trigger: ".food-waste-qty", run: "edit 2" },
            { trigger: ".food-waste-reason:contains(Dropped)", run: "click" },
            { trigger: ".food-waste-confirm:not(:disabled)", run: "click" },
            { content: "waste logged", trigger: ".o_notification:contains(Waste logged)" },
            Chrome.clickMenuOption("Close Register"),
            ProductScreen.closeWithCashAmount("0"),
            { content: "two ingredients to count", trigger: ".food-spot-count .food-spot-item:eq(1)" },
            { content: "cannot close before counting", trigger: `${CLOSE_BTN}:disabled` },
            { content: "no expected quantity shown (blind)", trigger: ".food-spot-count:not(:contains(Expected))" },
            { trigger: ".food-spot-item:eq(0) .food-spot-input", run: "edit 3" },
            { content: "still blocked with one count missing", trigger: `${CLOSE_BTN}:disabled` },
            { trigger: ".food-spot-item:eq(1) .food-spot-input", run: "edit 4" },
            closeAndLeave(),
        ].flat(),
});

// The spot count can be skipped when it is not required.
registry.category("web_tour.tours").add("pos_food_cost_skip_spot_count", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            sellBurger(),
            Chrome.clickMenuOption("Close Register"),
            ProductScreen.closeWithCashAmount("0"),
            { trigger: ".food-spot-skip", run: "click" },
            { trigger: ".food-spot-skipped" },
            closeAndLeave(),
        ].flat(),
});

// A required spot count has no skip button.
registry.category("web_tour.tours").add("pos_food_cost_required_spot_count", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            sellBurger(),
            Chrome.clickMenuOption("Close Register"),
            ProductScreen.closeWithCashAmount("0"),
            { trigger: ".food-spot-count:contains(Required) .food-spot-item:eq(1)" },
            { content: "no skip button", trigger: ".food-spot-count:not(:has(.food-spot-skip))" },
            { trigger: ".food-spot-item:eq(0) .food-spot-input", run: "edit 1" },
            { trigger: ".food-spot-item:eq(1) .food-spot-input", run: "edit 1" },
            closeAndLeave(),
        ].flat(),
});
