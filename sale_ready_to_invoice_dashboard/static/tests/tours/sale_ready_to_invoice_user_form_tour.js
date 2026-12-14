import { registry } from "@web/core/registry";

// Odoo 18 renders one selection per category on the Access Rights tab,
// labelled with the category name, under its parent category's section.
const SALES_SECTION = ".o_inner_group:has(.o_horizontal_separator:contains(Sales))";
const SELECT = `${SALES_SECTION} .o_wrap_field:has(label:contains(Ready to Invoice)) select`;

function expectLabel(expected) {
    return function () {
        const label = this.anchor.selectedOptions[0]?.textContent.trim() || "";
        if (label !== expected) {
            throw new Error(`Ready to Invoice is "${label}", expected "${expected}"`);
        }
    };
}

registry.category("web_tour.tours").add("sale_ready_to_invoice_user_form_tour", {
    steps: () => [
        {
            content: "Open the Access Rights tab",
            trigger: ".o_form_view .o_notebook .nav-link[name=access_rights]",
            run: "click",
        },
        {
            content: "Ready to Invoice is listed in the Sales section, not granted",
            trigger: SELECT,
            run: expectLabel(""),
        },
        {
            content: "Grant See All Salespersons",
            trigger: `${SELECT}:has(option:contains(See All Salespersons))`,
            run() {
                const option = [...this.anchor.options].find(
                    (opt) => opt.textContent.trim() === "See All Salespersons"
                );
                this.anchor.value = option.value;
                this.anchor.dispatchEvent(new Event("change", { bubbles: true }));
            },
        },
        {
            content: "Save",
            trigger: ".o_form_button_save:visible",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_saved",
        },
        {
            content: "Selection kept after save",
            trigger: SELECT,
            run: expectLabel("See All Salespersons"),
        },
    ],
});
