import { registry } from "@web/core/registry";

const ALERT = "div[name='delivery_extra_alert']";

registry.category("web_tour.tours").add("sale_delivery_extra_control_tour", {
    steps: () => [
        {
            content: "Warning about products not on the sales order",
            trigger: `${ALERT}:visible:contains(not on the sales order)`,
        },
        {
            content: "Click Add to Sales Order",
            trigger: ".o_form_view .o_statusbar_buttons button[name='action_add_extras_to_sale_order']",
            run: "click",
        },
        {
            content: "Confirm",
            trigger: ".modal-footer button.btn-primary",
            run: "click",
        },
        {
            content: "Warning and button are gone",
            trigger: `.o_form_view:not(:has(${ALERT}:visible)):not(:has(button[name='action_add_extras_to_sale_order']))`,
        },
    ],
});
