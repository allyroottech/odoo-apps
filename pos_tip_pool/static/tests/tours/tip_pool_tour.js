import { registry } from "@web/core/registry";

function adjust(name, amount, reason) {
    return [
        {
            content: `edit the adjustment of ${name}`,
            trigger: `.o_field_one2many[name=member_ids] .o_data_row:contains(${name}) td[name=adjustment]`,
            run: "click",
        },
        {
            content: `type the adjustment of ${name}`,
            trigger: `.o_field_one2many[name=member_ids] .o_selected_row:contains(${name}) td[name=adjustment] input`,
            run: `edit ${amount}`,
        },
        {
            content: `type the reason of ${name}`,
            trigger: `.o_field_one2many[name=member_ids] .o_selected_row:contains(${name}) td[name=adjustment_reason] input`,
            run: `edit ${reason}`,
        },
    ];
}

registry.category("web_tour.tours").add("pos_tip_pool_tour", {
    steps: () => [
        {
            content: "create a pool",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "the sharing rules of the company are offered",
            trigger: ".o_form_view .o_field_widget[name=policy_id] input",
            run: "edit Dining Room",
        },
        {
            content: "pick the sharing rule",
            trigger: ".o-autocomplete--dropdown-item:contains(Dining Room)",
            run: "click",
        },
        {
            content: "the points of sale come from the rule",
            trigger: ".o_form_view .o_field_widget[name=pos_config_ids] .o_tag",
        },
        {
            content: "compute it",
            trigger: ".o_form_view .o_statusbar_buttons button[name=action_compute]",
            run: "click",
        },
        {
            content: "open the staff",
            trigger: ".o_form_view .o_notebook .nav-link[name=staff]",
            run: "click",
        },
        {
            content: "the staff and their shares are shown",
            trigger: ".o_field_one2many[name=member_ids] .o_data_row:contains(Alice):contains(15.00)",
        },
        ...adjust("Alice", "1", "Closed alone"),
        ...adjust("Bob", "-1", "Left early"),
        {
            content: "save",
            trigger: ".o_form_view .o_form_button_save",
            run: "click",
        },
        {
            content: "the totals follow the adjustments",
            trigger: ".o_field_one2many[name=member_ids] .o_data_row:contains(Alice):contains(16.00)",
        },
        {
            content: "sign off",
            trigger: ".o_form_view .o_statusbar_buttons button[name=action_sign_off]",
            run: "click",
        },
        {
            content: "confirm",
            trigger: ".modal .modal-footer .btn-primary",
            run: "click",
        },
        {
            content: "the pool is signed off and locked",
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current:contains(Signed Off)",
        },
        {
            content: "the pay out button shows",
            trigger: ".o_form_view .o_statusbar_buttons button[name=action_payout]",
        },
    ],
});
