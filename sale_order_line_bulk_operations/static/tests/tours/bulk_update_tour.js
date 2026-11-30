import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("sale_order_line_bulk_update_tour", {
    steps: () => [
        {
            content: "Wait for the Sale Order Lines list",
            trigger: ".o_list_view .o_data_row:contains('Bulk Tour Product')",
        },
        {
            content: "Select every line",
            trigger: "thead .o_list_record_selector input",
            run: "click",
        },
        {
            content: "Open the bulk update wizard",
            trigger: ".o_control_panel button:contains('Bulk Update Lines')",
            run: "click",
        },
        {
            content: "Wizard dialog has a meaningful title",
            trigger: ".modal .modal-title:contains('Update Multiple Lines')",
        },
        {
            content: "Two lines are pre-selected",
            trigger: ".modal div[name='line_count']:contains('2')",
        },
        {
            content: "Filter counter counts the selected lines, not the whole database",
            trigger: ".modal div[name='line_filter_domain']:contains('2 record(s)')",
        },
        {
            content: "Type the new unit price",
            trigger: ".modal div[name='price_value'] input",
            run: "edit 150",
        },
        {
            content: "Preview",
            trigger: ".modal button[name='action_preview']",
            run: "click",
        },
        {
            content: "Both lines are eligible",
            trigger: ".modal div[name='eligible_line_count']:contains('2')",
        },
        {
            content: "Preview dialog is titled, not the generic 'Odoo'",
            trigger: ".modal .modal-title:contains('Preview Changes'):not(:contains('Odoo'))",
        },
        {
            content: "Go back to the selection step",
            trigger: ".modal button[name='action_back']",
            run: "click",
        },
        {
            content: "Back step keeps the wizard title",
            trigger: ".modal:has(button[name='action_preview']) .modal-title:contains('Update Multiple Lines')",
        },
        {
            content: "Preview again",
            trigger: ".modal button[name='action_preview']",
            run: "click",
        },
        {
            content: "Preview dialog title again",
            trigger: ".modal:has(button[name='action_apply']) .modal-title:contains('Preview Changes')",
        },
        {
            content: "Apply",
            trigger: ".modal button[name='action_apply']",
            run: "click",
        },
        {
            content: "Confirmation dialog is titled",
            trigger: ".modal:contains('This will update') .modal-title:contains('Apply Changes')",
        },
        {
            content: "Confirm",
            trigger: ".modal:contains('This will update') .modal-footer button.btn-primary",
            run: "click",
        },
        {
            content: "History record is shown",
            trigger: ".o_form_view div[name='name']:contains('BULK/')",
        },
        {
            content: "Operation completed with two changes",
            trigger: ".o_form_view div[name='applied_line_count']:contains('2')",
        },
    ],
});
