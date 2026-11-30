import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("chatter_attachment_preview_tour", {
    steps: () => [
        {
            content: "Wait for the attachment in the chatter",
            trigger: ".o-mail-Chatter .o-mail-AttachmentContainer:contains(cap_tour_notes.txt)",
            run: "hover",
        },
        {
            content: "Click the Preview (eye) button",
            trigger:
                ".o-mail-AttachmentContainer:contains(cap_tour_notes.txt) .o-mail-AttachmentButtons button.o-cap-Attachment-preview",
            run: "click",
        },
        {
            content: "The preview dialog opens with the attachment name as title",
            trigger: ".o-cap-PreviewDialog .modal-title:contains(cap_tour_notes.txt)",
        },
        {
            content: "The iframe points at the preview route, with the attachment access token",
            trigger:
                ".o-cap-PreviewDialog iframe.o-cap-PreviewDialog-frame[src*='/chatter_attachment_preview/preview/'][src*='?access_token=']",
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
            trigger: ".o-mail-Chatter .o-mail-AttachmentContainer:contains(cap_tour_readme.md)",
            run: "hover",
        },
        {
            content: "Preview the markdown attachment",
            trigger:
                ".o-mail-AttachmentContainer:contains(cap_tour_readme.md) .o-mail-AttachmentButtons button.o-cap-Attachment-preview",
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
