import { registry } from "@web/core/registry";

// The access rights widget renders one selection per res.groups.privilege,
// labelled with the privilege name, under its category's section title.
const SALES_SECTION = ".o_inner_group:has(.o_horizontal_separator:contains(Sales))";
const TOGGLER = `${SALES_SECTION} .o_wrap_label:has(label:contains(Ready to Invoice)) + .o_wrap_input input.o_select_menu_toggler`;

function expectValue(expected) {
    return function () {
        if (this.anchor.value !== expected) {
            throw new Error(`Ready to Invoice is "${this.anchor.value}", expected "${expected}"`);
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
            content: "Ready to Invoice is listed in the Sales section, set to No",
            trigger: TOGGLER,
            run: expectValue("No"),
        },
        {
            content: "Open the Ready to Invoice dropdown",
            trigger: TOGGLER,
            run: "click",
        },
        {
            content: "'No' is one of the choices",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains(No)",
        },
        {
            content: "Grant See All Salespersons",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains(See All Salespersons)",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save:visible",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_saved .o_field_widget[name=group_ids]",
        },
        {
            content: "Selection kept after save",
            trigger: TOGGLER,
            run: expectValue("See All Salespersons"),
        },
    ],
});
