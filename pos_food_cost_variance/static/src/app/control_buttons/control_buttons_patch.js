import { patch } from "@web/core/utils/patch";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { FoodWastePopup } from "@pos_food_cost_variance/app/waste_popup/waste_popup";

patch(ControlButtons.prototype, {
    /** Open the waste popup (POS linked to a food cost kitchen only). */
    clickFoodWaste() {
        this.dialog.add(FoodWastePopup, {});
    },
});
