import { registry } from "@web/core/registry";

const BANNER = "div[name='warning_duplicate_contact']";
const SIMILAR = "div[name='warning_similar_email_contact']";

registry.category("web_tour.tours").add("partner_duplicate_warning_banner", {
    steps: () => [
        {
            content: "Duplicate banner is shown with both reasons",
            trigger: `${BANNER}:visible:contains(Potential duplicate contact):contains(Same Email and Phone)`,
        },
        {
            content: "Similar-email banner is hidden",
            trigger: `.o_form_view:not(:has(${SIMILAR}:visible))`,
        },
        {
            content: "Banner links to the original contact",
            trigger: `${BANNER} a.o_form_uri:visible:contains(PDW Original)`,
            run: "click",
        },
        {
            content: "Original contact is opened",
            trigger: ".o_breadcrumb .active:contains(PDW Original)",
        },
        {
            content: "Original contact has no banner",
            trigger: `.o_form_view:not(:has(${BANNER}:visible))`,
        },
    ],
});

registry.category("web_tour.tours").add("partner_duplicate_warning_new_contact", {
    steps: () => [
        {
            content: "No banner on an empty new contact",
            trigger: `.o_form_view:not(:has(${BANNER}:visible))`,
        },
        // The name is left empty on purpose: it is not needed for the live
        // (onchange) check, and typing it would trigger partner_autocomplete
        // when that module is installed.
        {
            content: "Type a near-duplicate email (domain typo)",
            trigger: "[name='email'] input",
            run: "edit pdw.typo@exmaple.com && click .o_form_view",
        },
        {
            content: "Similar-email banner appears",
            trigger: `${SIMILAR}:visible:contains(Possible typo):contains(PDW Typo Target)`,
        },
        {
            content: "Fix the email to the exact duplicate",
            trigger: "[name='email'] input",
            run: "edit pdw.typo@example.com && click .o_form_view",
        },
        {
            content: "Duplicate banner appears (Same Email)",
            trigger: `${BANNER}:visible:contains(Same Email):contains(PDW Typo Target)`,
        },
        {
            content: "Similar banner disappears",
            trigger: `.o_form_view:not(:has(${SIMILAR}:visible))`,
        },
        {
            content: "Discard the unsaved contact (nothing is blocked, nothing saved)",
            trigger: ".o_form_button_cancel",
            run: "click",
        },
        {
            content: "Form is no longer dirty",
            trigger: "body:not(:has(.o_form_button_cancel:visible))",
        },
    ],
});
