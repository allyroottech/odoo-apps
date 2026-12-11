import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { ClosePosPopup } from "@point_of_sale/app/components/popups/closing_popup/closing_popup";
import { foodErrorMessage } from "@pos_food_cost_variance/app/waste_popup/waste_popup";

/**
 * Blind spot count at closing: the server picks a few risky ingredients, the
 * cashier counts them without seeing what Odoo expects, and the count is
 * applied right before the session is closed.
 */
patch(ClosePosPopup.prototype, {
    setup() {
        super.setup(...arguments);
        this.foodNotification = useService("notification");
        this.state.food = {
            enabled: (this.pos.config.food_spot_count_size || 0) > 0,
            loading: false,
            loaded: false,
            error: "",
            required: false,
            canSkip: false,
            items: [],
            counts: {},
            skipped: false,
            submitted: false,
        };
        if (this.state.food.enabled) {
            this.foodLoadSpotCount();
        }
    },

    async foodLoadSpotCount() {
        const food = this.state.food;
        food.loading = true;
        try {
            const result = await this.pos.data.call("pos.session", "food_get_spot_count", [
                this.pos.session.id,
            ]);
            food.required = result.required;
            food.canSkip = result.can_skip;
            // Already applied or skipped (closing retried): nothing to enter again.
            food.submitted = result.done || result.skipped;
            food.skipped = result.skipped;
            food.items = result.items;
            food.counts = Object.fromEntries(result.items.map((item) => [item.product_id, ""]));
            food.loaded = true;
        } catch (error) {
            food.error = foodErrorMessage(error);
        } finally {
            food.loading = false;
        }
    },

    /** A typed, non-negative number (an empty input is not a count of 0). */
    foodIsValidCount(value) {
        return (
            typeof value === "string" &&
            value.trim() !== "" &&
            this.env.utils.isValidFloat(value) &&
            this.env.utils.parseValidFloat(value) >= 0
        );
    },

    get foodHasItems() {
        return this.state.food.enabled && this.state.food.items.length > 0;
    },

    foodIsComplete() {
        const food = this.state.food;
        if (!food.enabled || food.submitted || food.skipped) {
            return true;
        }
        if (food.loading) {
            return false;
        }
        if (!food.loaded) {
            // Could not load the spot count: only a required count blocks closing.
            return !food.required;
        }
        return food.items.every((item) => this.foodIsValidCount(food.counts[item.product_id]));
    },

    foodSkip() {
        if (this.state.food.canSkip) {
            this.state.food.skipped = true;
        }
    },

    canConfirm() {
        return super.canConfirm(...arguments) && this.foodIsComplete();
    },

    async closeSession() {
        const food = this.state.food;
        if (food.enabled && food.loaded && !food.submitted && (food.items.length || food.skipped)) {
            // Push unsynced orders first: their usage must be known when the count is applied.
            const synced = await this.pos.pushOrdersWithClosingPopup();
            if (!synced) {
                return;
            }
            try {
                await this.pos.data.call("pos.session", "food_submit_spot_count", [this.pos.session.id], {
                    counts: food.skipped
                        ? []
                        : food.items.map((item) => ({
                              product_id: item.product_id,
                              qty: this.env.utils.parseValidFloat(food.counts[item.product_id]),
                          })),
                    skipped: food.skipped,
                });
                food.submitted = true;
            } catch (error) {
                this.foodNotification.add(
                    _t("The spot count could not be saved: %s", foodErrorMessage(error)),
                    { type: "danger" }
                );
                return;
            }
        }
        return super.closeSession(...arguments);
    },
});
