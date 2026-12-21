import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as ReceiptScreen from "@point_of_sale/../tests/pos/tours/utils/receipt_screen_util";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import { registry } from "@web/core/registry";

const CHEESE = "Markdown Cheese";
const YOGURT = "Markdown Yogurt";

function addLot(product, lot) {
    return [ProductScreen.clickDisplayedProduct(product), ProductScreen.enterExistingLotNumber(lot)].flat();
}

/** Type another lot over the lot of the selected line (one lot per line). */
function changeLotOfSelectedLine(lot) {
    return [
        ProductScreen.clickReview(),
        {
            content: "click the lot icon of the selected line",
            trigger: ".orderline.selected .line-lot-icon",
            run: "click",
        },
        ProductScreen.enterExistingLotNumber(lot),
        { ...ProductScreen.back(), isActive: ["mobile"] },
    ].flat();
}

function markdownShown(count) {
    if (!count) {
        return [
            {
                content: "no line shows a near-expiry markdown",
                trigger: ".order-container:not(:has(.expiry-markdown))",
            },
        ];
    }
    return [
        {
            content: `${count} line(s) show the near-expiry markdown`,
            trigger: `.order-container .orderline .expiry-markdown:contains(Near-expiry markdown):count(${count})`,
        },
    ];
}

function setDiscount(...digits) {
    return ProductScreen.clickNumpad("%", ...digits);
}

function payByBank() {
    return [
        ProductScreen.clickPayButton(),
        PaymentScreen.clickPaymentMethod("Bank"),
        PaymentScreen.clickValidate(),
    ].flat();
}

registry.category("web_tour.tours").add("pos_expiry_markdown_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            // 1 day left: -50 %
            addLot(CHEESE, "MD-1"),
            ProductScreen.totalAmountIs("5.00"),
            markdownShown(1),
            // Blocked lot: refused, the line is removed
            addLot(CHEESE, "MD-0"),
            Dialog.is({ title: "Lot cannot be sold" }),
            Dialog.confirm(),
            ProductScreen.checkOrderlinesNumber(1),
            ProductScreen.totalAmountIs("5.00"),
            // Fresh lot, then changed to a lot with 5 days left: -20 %
            addLot(CHEESE, "MD-30"),
            ProductScreen.totalAmountIs("15.00"),
            markdownShown(1),
            changeLotOfSelectedLine("MD-5"),
            ProductScreen.totalAmountIs("13.00"),
            markdownShown(2),
            // Lot not loaded by the POS (backroom): typed, found on the server
            ProductScreen.clickDisplayedProduct(YOGURT),
            ProductScreen.enterLotNumber("MD-BACK", "lot"),
            ProductScreen.totalAmountIs("15.00"),
            markdownShown(3),
            payByBank(),
            {
                content: "the receipt shows the markdown",
                trigger: ".pos-receipt .expiry-markdown:contains(Near-expiry markdown):count(3)",
            },
            ReceiptScreen.clickNextOrder(),
        ].flat(),
});

registry.category("web_tour.tours").add("pos_expiry_markdown_manual_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            // A higher manual discount is kept when the lot gets a smaller markdown
            addLot(CHEESE, "MD-30"),
            setDiscount("6", "0"),
            ProductScreen.totalAmountIs("4.00"),
            changeLotOfSelectedLine("MD-5"),
            ProductScreen.totalAmountIs("4.00"),
            markdownShown(0),
            // A markdown changed by hand becomes a manual discount
            addLot(CHEESE, "MD-1"),
            ProductScreen.totalAmountIs("9.00"),
            markdownShown(1),
            setDiscount("1", "0"),
            ProductScreen.totalAmountIs("13.00"),
            markdownShown(0),
            payByBank(),
            ReceiptScreen.clickNextOrder(),
        ].flat(),
});

registry.category("web_tour.tours").add("pos_expiry_markdown_disabled_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            addLot(CHEESE, "MD-1"),
            ProductScreen.totalAmountIs("10.00"),
            markdownShown(0),
            payByBank(),
            ReceiptScreen.clickNextOrder(),
        ].flat(),
});
