import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("pos_shelf_audit_scanner_tour", {
    steps: () => [
        {
            content: "open the scanner from the audit",
            trigger: ".o_form_view button[name='action_open_scanner']",
            run: "click",
        },
        {
            content: "scan a label with a scanner (typed barcode)",
            trigger: ".o_shelf_audit_scanner .o_shelf_audit_barcode",
            run: "edit SPG-APPLE && press Enter",
        },
        {
            content: "the till price is shown",
            trigger: ".o_shelf_audit_card .o_shelf_audit_till:contains(2.50)",
        },
        {
            content: "the shelf shows another price",
            trigger: ".o_shelf_audit_card .o_shelf_audit_wrong",
            run: "click",
        },
        {
            content: "type the price on the label",
            trigger: ".o_shelf_audit_card .o_shelf_audit_seen",
            run: "edit 2",
        },
        {
            content: "save",
            trigger: ".o_shelf_audit_card .o_shelf_audit_save_wrong",
            run: "click",
        },
        {
            content: "one label checked, accuracy 0 %",
            trigger: ".o_shelf_audit_scanner .o_shelf_audit_checked:contains(1)",
        },
        {
            content: "a second label",
            trigger: ".o_shelf_audit_scanner .o_shelf_audit_barcode",
            run: "edit SPG-OIL && press Enter",
        },
        {
            content: "the label is right",
            trigger: ".o_shelf_audit_card .o_shelf_audit_correct",
            run: "click",
        },
        {
            content: "accuracy 50 %",
            trigger: ".o_shelf_audit_scanner .o_shelf_audit_accuracy:contains(50.0)",
        },
        {
            content: "finish the audit",
            trigger: ".o_shelf_audit_scanner .o_shelf_audit_finish",
            run: "click",
        },
        {
            content: "back on the finished audit",
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current:contains(Done)",
        },
    ],
});

registry.category("web_tour.tours").add("pos_shelf_label_shop_tour", {
    steps: () => [
        {
            content: "the shop shows its labels to print",
            trigger: ".o_form_view .oe_stat_button:contains(To Print)",
            run: "click",
        },
        {
            content: "the label of the apple is to print",
            trigger: ".o_list_view .o_data_row:contains(SPG Apple)",
        },
        {
            content: "select all",
            trigger: ".o_list_view thead .o_list_record_selector input",
            run: "click",
        },
        {
            content: "print",
            trigger: ".o_control_panel button[name='action_print'], .o_list_buttons button[name='action_print'], button[name='action_print']",
            run: "click",
        },
        {
            content: "the print dialog counts the copies",
            trigger: ".modal .o_field_widget[name='label_count']:contains(1)",
        },
        {
            content: "cancel",
            trigger: ".modal .modal-footer button:contains(Cancel)",
            run: "click",
        },
        {
            content: "the dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});
