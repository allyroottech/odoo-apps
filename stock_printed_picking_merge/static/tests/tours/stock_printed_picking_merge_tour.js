import { registry } from "@web/core/registry";

const ALERT = "div[name='printed_merge_alert']";

registry.category("web_tour.tours").add("stock_printed_picking_merge_tour", {
    steps: () => [
        {
            content: "Reprint warning is shown",
            trigger: `${ALERT}:visible:contains(added after this transfer was printed)`,
        },
        {
            content: "Both products are on the one transfer",
            trigger: ".o_field_x2many_list:contains(SPPM Tour A):contains(SPPM Tour B)",
        },
        {
            content: "Back to the transfer list",
            trigger: ".o_breadcrumb .o_back_button, .o_breadcrumb li.breadcrumb-item a",
            run: "click",
        },
        {
            content: "Open the filter menu",
            trigger: ".o_searchview_dropdown_toggler",
            run: "click",
        },
        {
            content: "Apply Changed After Printing",
            trigger: ".o_filter_menu .o-dropdown-item:contains(Changed After Printing)",
            run: "click",
        },
        {
            content: "The changed transfer is listed",
            trigger: ".o_list_view .o_data_row:contains(SPPM Tour Customer)",
        },
        {
            content: "Only that transfer is listed",
            trigger: ".o_list_view:not(:has(.o_data_row:nth-child(2)))",
        },
    ],
});
