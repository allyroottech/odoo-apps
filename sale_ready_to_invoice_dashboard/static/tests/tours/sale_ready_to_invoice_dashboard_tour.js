import { registry } from "@web/core/registry";
import { stepUtils } from "@web_tour/tour_service/tour_utils";

const MODULE = "sale_ready_to_invoice_dashboard";

registry.category("web_tour.tours").add("sale_ready_to_invoice_dashboard_tour", {
    steps: () => [
        stepUtils.showAppsMenuItem(),
        {
            content: "Open the Ready to Invoice app",
            trigger: `.o_app[data-menu-xmlid="${MODULE}.sale_order_ready_to_invoice_menu_root"]`,
            run: "click",
        },
        {
            content: "Aging filter is pre-applied",
            trigger: ".o_searchview_facet:contains(Delivered, Not Invoiced)",
        },
        {
            content: "Own delivered, not invoiced order is shown with its delivery date",
            trigger: ".o_kanban_view .o_kanban_record:contains(RTI Tour Customer A) .o_field_widget[name=fully_delivery_date]",
        },
        {
            content: "Other salesperson's order is not in the own view",
            trigger: ".o_kanban_view:not(:has(.o_kanban_record:contains(RTI Tour Customer B)))",
        },
        {
            content: "Open All Salespersons",
            trigger: `[data-menu-xmlid="${MODULE}.sale_order_ready_to_invoice_all_menu"]`,
            run: "click",
        },
        {
            content: "Kanban is grouped by salesperson",
            trigger: ".o_kanban_renderer.o_kanban_grouped .o_kanban_group:contains(RTI Tour Seller B) .o_kanban_record:contains(RTI Tour Customer B)",
        },
        {
            content: "Own group is there too",
            trigger: ".o_kanban_renderer.o_kanban_grouped .o_kanban_group:contains(RTI Tour Seller A) .o_kanban_record:contains(RTI Tour Customer A)",
        },
        {
            content: "Recent (not yet 7 days old) order hidden by the aging filter",
            trigger: ".o_kanban_renderer:not(:has(.o_kanban_record:contains(RTI Tour Customer Recent)))",
        },
        {
            content: "Remove the aging filter",
            trigger: ".o_searchview_facet:contains(Delivered, Not Invoiced) .o_facet_remove",
            run: "click",
        },
        {
            content: "Recent order now visible",
            trigger: ".o_kanban_renderer .o_kanban_record:contains(RTI Tour Customer Recent)",
        },
        {
            content: "Switch to list view",
            trigger: ".o_switch_view.o_list",
            run: "click",
        },
        {
            content: "List view loads, grouped by salesperson too",
            trigger: ".o_list_view .o_group_header:contains(RTI Tour Seller A)",
        },
    ],
});
