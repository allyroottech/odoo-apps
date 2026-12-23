import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as FeedbackScreen from "@point_of_sale/../tests/pos/tours/utils/feedback_screen_util";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import { registry } from "@web/core/registry";

const APPLE = "SPG Apple";
const OIL = "SPG Oil";

function start() {
    return [Chrome.startPoS(), Dialog.confirm("Open Register")].flat();
}

function payByBank() {
    return [
        ProductScreen.clickPayButton(),
        PaymentScreen.clickPaymentMethod("Bank"),
        PaymentScreen.clickValidate(),
        FeedbackScreen.clickNextOrder(),
    ].flat();
}

function shelfWarning(price) {
    return {
        content: `the line warns that the shelf shows ${price}`,
        trigger: `.orderline .o_shelf_overcharge:contains(${price})`,
    };
}

function noShelfWarning() {
    return {
        content: "no line warns about the shelf price",
        trigger: ".order-container:not(:has(.o_shelf_overcharge))",
    };
}

function lineAction(text) {
    return {
        content: `the line says: ${text}`,
        trigger: `.orderline .o_shelf_action:contains(${text})`,
    };
}

registry.category("web_tour.tours").add("pos_shelf_price_honor_tour", {
    steps: () =>
        [
            start(),
            ProductScreen.clickDisplayedProduct(APPLE),
            ProductScreen.totalAmountIs("2.50"),
            shelfWarning("2.00"),
            {
                content: "open the shelf price from the warning",
                trigger: ".orderline .o_shelf_overcharge",
                run: "click",
            },
            Dialog.is({ title: "Shelf Price" }),
            {
                content: "charge the shelf price",
                trigger: ".modal .o_shelf_charge_shelf",
                run: "click",
            },
            ProductScreen.totalAmountIs("2.00"),
            lineAction("Shelf price charged"),
            noShelfWarning(),
            // The same product again: a new line at the till price, warned again
            ProductScreen.clickDisplayedProduct(APPLE),
            ProductScreen.totalAmountIs("4.50"),
            shelfWarning("2.00"),
            {
                content: "open the shelf price of the new line",
                trigger: ".orderline .o_shelf_overcharge",
                run: "click",
            },
            {
                content: "charge the shelf price",
                trigger: ".modal .o_shelf_charge_shelf",
                run: "click",
            },
            ProductScreen.totalAmountIs("4.00"),
            noShelfWarning(),
            payByBank(),
        ].flat(),
});

registry.category("web_tour.tours").add("pos_shelf_price_complaint_tour", {
    steps: () =>
        [
            start(),
            ProductScreen.clickDisplayedProduct(APPLE),
            ProductScreen.totalAmountIs("2.50"),
            ProductScreen.clickControlButton("Shelf Price"),
            {
                content: "type the price seen on the shelf",
                trigger: ".modal .o_shelf_seen_price",
                run: "edit 2",
            },
            {
                content: "the customer pays the shelf price less the bonus",
                trigger: ".modal .o_shelf_complaint_pays:contains(1.50)",
            },
            {
                content: "settle the complaint",
                trigger: ".modal .o_shelf_settle_complaint:enabled",
                run: "click",
            },
            ProductScreen.totalAmountIs("1.50"),
            lineAction("Price complaint"),
            payByBank(),
        ].flat(),
});

registry.category("web_tour.tours").add("pos_shelf_price_restricted_tour", {
    steps: () =>
        [
            start(),
            ProductScreen.clickDisplayedProduct(APPLE),
            shelfWarning("2.00"),
            {
                content: "open the shelf price from the warning",
                trigger: ".orderline .o_shelf_overcharge",
                run: "click",
            },
            {
                content: "the cashier may not charge the shelf price",
                trigger: ".modal:not(:has(.o_shelf_charge_shelf)) .o_shelf_price_compare:contains(Ask a manager)",
            },
            {
                content: "nor settle a complaint",
                trigger: ".modal .o_shelf_settle_complaint:disabled",
            },
            {
                content: "close",
                trigger: ".modal .modal-footer .btn-secondary",
                run: "click",
            },
            ProductScreen.totalAmountIs("2.50"),
            payByBank(),
        ].flat(),
});

registry.category("web_tour.tours").add("pos_shelf_price_mrp_cap_tour", {
    steps: () =>
        [
            start(),
            ProductScreen.clickDisplayedProduct(OIL),
            ProductScreen.totalAmountIs("4.50"),
            lineAction("Charged at the MRP"),
            payByBank(),
        ].flat(),
});

registry.category("web_tour.tours").add("pos_shelf_price_mrp_warn_tour", {
    steps: () =>
        [
            start(),
            ProductScreen.clickDisplayedProduct(OIL),
            ProductScreen.totalAmountIs("5.00"),
            {
                content: "the line warns it costs more than the MRP",
                trigger: ".orderline .o_shelf_above_mrp:contains(4.50)",
            },
            ProductScreen.clickControlButton("Shelf Price"),
            {
                content: "charge the MRP",
                trigger: ".modal .o_shelf_charge_mrp",
                run: "click",
            },
            ProductScreen.totalAmountIs("4.50"),
            lineAction("Charged at the MRP"),
            payByBank(),
        ].flat(),
});
