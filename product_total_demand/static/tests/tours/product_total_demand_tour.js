import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("product_total_demand_tour", {
    steps: () => [
        {
            content: "Total Demand button shows 60 (10 direct + 42 in kits + 8 in a table)",
            trigger: "button[name='action_open_total_demand']:contains(Total Demand):contains(60)",
            run: "click",
        },
        {
            content: "Breakdown lists the kit",
            trigger: ".o_field_one2many[name='line_ids'] .o_data_row:contains(PTD Shelf Kit)",
        },
        {
            content: "Direct sales line",
            trigger: ".o_field_one2many[name='line_ids'] .o_data_row:contains(Sold Directly)",
        },
        {
            content: "Total for the last 12 months",
            trigger: ".o_field_widget[name='total_qty']:contains(60)",
        },
        {
            content: "Switch to the last 30 days",
            trigger: ".o_field_widget[name='period'] label:contains(Last 30 days)",
            run: "click",
        },
        {
            content: "The window asks to recompute",
            trigger: "div[name='needs_recompute_alert']:visible:contains(Click Recompute)",
        },
        {
            content: "Line buttons are hidden while the figures are out of date",
            trigger: ".o_field_one2many[name='line_ids']:not(:has(button[name='action_open_sales']))",
        },
        {
            content: "Recompute",
            trigger: "button[name='action_refresh']",
            run: "click",
        },
        {
            content: "Total for the last 30 days (the table was sold 200 days ago)",
            trigger: ".o_field_widget[name='total_qty']:contains(52)",
        },
        {
            content: "Notice is gone",
            trigger: ".o_form_view:not(:has(div[name='needs_recompute_alert']:visible))",
        },
        {
            content: "Table line is gone",
            trigger: ".o_field_one2many[name='line_ids']:not(:has(.o_data_row:contains(PTD Table)))",
        },
        {
            content: "Open the sales behind the kit line",
            trigger: ".o_field_one2many[name='line_ids'] .o_data_row:contains(PTD Shelf Kit):first button[name='action_open_sales']",
            run: "click",
        },
        {
            content: "The sales analysis of the kit opened (not the breakdown)",
            trigger: ".o_breadcrumb .active:contains(Sales of PTD Shelf Kit)",
        },
        {
            content: "It lists the kit's sales",
            trigger: ".o_action.o_list_view .o_data_row:contains(PTD Shelf Kit)",
        },
        {
            content: "Back to the Total Demand window",
            trigger: ".o_breadcrumb .breadcrumb-item a:contains(Total Demand)",
            run: "click",
        },
        {
            content: "It still shows the last 30 days",
            trigger: ".o_field_widget[name='total_qty']:contains(52)",
        },
    ],
});
