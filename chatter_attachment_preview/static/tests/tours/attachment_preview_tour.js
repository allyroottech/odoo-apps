import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("chatter_attachment_preview_tour", {
    steps: () => [
        {
            content: "Wait for the attachment in the chatter",
            trigger: ".o-mail-Chatter .o-mail-AttachmentCard:contains(cap_tour_notes.txt)",
            run: "hover",
        },
        {
            content: "Click the Preview (eye) button",
            trigger:
                ".o-mail-AttachmentCard:contains(cap_tour_notes.txt) button.o-cap-Attachment-preview",
            run: "click",
        },
        {
            content: "The preview dialog opens with the attachment name as title",
            trigger: ".o-cap-PreviewDialog .modal-title:contains(cap_tour_notes.txt)",
        },
        {
            // Odoo 18 sends no attachment token to internal users (they do
            // not need one); portal access with a token is tested in Python.
            content: "The iframe points at the preview route",
            trigger:
                ".o-cap-PreviewDialog iframe.o-cap-PreviewDialog-frame[src*='/chatter_attachment_preview/preview/']",
        },
        {
            content: "The iframe renders the file content",
            trigger: ":iframe #o-cap-text-body:contains(Hello from the preview tour)",
        },
        {
            content: "The footer offers a download link",
            trigger: ".o-cap-PreviewDialog a.o-cap-PreviewDialog-download[href*='download=true']",
        },
        {
            content: "Close the dialog",
            trigger: ".o-cap-PreviewDialog .modal-footer button.btn-primary:contains(Close)",
            run: "click",
        },
        {
            content: "Dialog is closed",
            trigger: "body:not(:has(.o-cap-PreviewDialog))",
        },
        {
            content: "Hover the markdown attachment",
            trigger: ".o-mail-Chatter .o-mail-AttachmentCard:contains(cap_tour_readme.md)",
            run: "hover",
        },
        {
            content: "Preview the markdown attachment",
            trigger:
                ".o-mail-AttachmentCard:contains(cap_tour_readme.md) button.o-cap-Attachment-preview",
            run: "click",
        },
        {
            content: "Markdown is rendered to HTML inside the iframe",
            trigger: ":iframe #o-cap-md-body h1:contains(Tour Title)",
        },
        {
            content: "Inline formatting rendered, raw HTML neutralised",
            trigger: ":iframe #o-cap-md-body strong:contains(bold):not(:has(script))",
        },
        {
            content: "Close with the dialog X button",
            trigger: ".o-cap-PreviewDialog .btn-close",
            run: "click",
        },
        {
            content: "Dialog is closed again",
            trigger: "body:not(:has(.o-cap-PreviewDialog))",
        },
    ],
});
