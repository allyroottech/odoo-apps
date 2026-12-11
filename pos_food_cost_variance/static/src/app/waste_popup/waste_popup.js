import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";

/** Maximal number of products shown in the search results. */
const MAX_RESULTS = 60;

/**
 * Turn an RPC failure into a message for the cashier.
 *
 * @param {Error} error
 * @returns {string}
 */
export function foodErrorMessage(error) {
    if (error instanceof ConnectionLostError) {
        return _t("The Point of Sale is offline. Try again once the connection is back.");
    }
    return error?.data?.message || error?.message || _t("Something went wrong.");
}

/**
 * Log waste of a dish (kit) or of an ingredient. The server posts a standard
 * scrap from the kitchen; kits are exploded into ingredients by Odoo.
 */
export class FoodWastePopup extends Component {
    static template = "pos_food_cost_variance.FoodWastePopup";
    static components = { Dialog };
    static props = { close: Function };

    setup() {
        this.pos = usePos();
        this.notification = useService("notification");
        this.state = useState({
            loading: true,
            saving: false,
            error: "",
            products: [],
            reasons: [],
            search: "",
            productId: null,
            quantity: "1",
            reasonIds: [],
            note: "",
        });
        onWillStart(() => this.load());
    }

    async load() {
        try {
            const data = await this.pos.data.call("pos.session", "food_get_waste_options", [
                this.pos.session.id,
            ]);
            this.state.products = data.products;
            this.state.reasons = data.reasons;
        } catch (error) {
            this.state.error = foodErrorMessage(error);
        } finally {
            this.state.loading = false;
        }
    }

    get filteredProducts() {
        const term = this.state.search.trim().toLowerCase();
        const products = term
            ? this.state.products.filter((p) => p.name.toLowerCase().includes(term))
            : this.state.products;
        return products.slice(0, MAX_RESULTS);
    }

    get selectedProduct() {
        return this.state.products.find((p) => p.id === this.state.productId);
    }

    get parsedQuantity() {
        const value = this.state.quantity;
        return this.env.utils.isValidFloat(value) ? this.env.utils.parseValidFloat(value) : NaN;
    }

    get canConfirm() {
        return Boolean(
            !this.state.saving && this.selectedProduct && this.parsedQuantity > 0
        );
    }

    selectProduct(product) {
        this.state.productId = product.id;
        this.state.error = "";
    }

    toggleReason(reasonId) {
        const ids = this.state.reasonIds;
        const index = ids.indexOf(reasonId);
        if (index >= 0) {
            ids.splice(index, 1);
        } else {
            ids.push(reasonId);
        }
    }

    async confirm() {
        if (!this.canConfirm) {
            return;
        }
        this.state.saving = true;
        this.state.error = "";
        try {
            const result = await this.pos.data.call(
                "pos.session",
                "food_log_waste",
                [this.pos.session.id, this.state.productId, this.parsedQuantity],
                {
                    reason_ids: this.state.reasonIds,
                    note: this.state.note || false,
                }
            );
            this.notification.add(_t("Waste logged (%s).", result.name), { type: "success" });
            this.props.close();
        } catch (error) {
            this.state.error = foodErrorMessage(error);
        } finally {
            this.state.saving = false;
        }
    }
}
