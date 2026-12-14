import { registry } from "@web/core/registry";

function frame() {
    return document.querySelector(".o-cap-PreviewDialog iframe.o-cap-PreviewDialog-frame");
}

/**
 * Press Escape the way a user does after clicking inside the preview: the
 * keydown is dispatched in the iframe document (events never cross document
 * boundaries, so without a listener inside the iframe the dialog stays open).
 * Waits for the iframe document to be fully loaded first, as the dialog binds
 * its listener on the iframe `load` event.
 */
async function pressEscapeInsideFrame() {
    for (let i = 0; i < 100 && frame()?.contentDocument?.readyState !== "complete"; i++) {
        await new Promise((resolve) => setTimeout(resolve, 50));
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
    const doc = frame().contentDocument;
    const target = doc.activeElement || doc.body;
    target.dispatchEvent(
        new doc.defaultView.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })
    );
}

/**
 * Activate an element inside the preview iframe with the native DOM API.
 * The tour's simulated pointer (`run: "click"`) remembers the last element it
 * touched; once that element's iframe is gone (dialog closed with Escape) the
 * next simulated pointer action never completes, so in-iframe interactions
 * use native focus/click instead.
 */
function clickInsideFrame(selector) {
    return () => {
        const el = frame().contentDocument.querySelector(selector);
        el.focus();
        el.click();
    };
}

function openPreview(name) {
    // Odoo 18: images show as thumbnails with "Preview" in their actions
    // menu; other files show as cards with a Preview button.
    if (/\.(png|jpe?g|gif|webp|bmp)$/i.test(name)) {
        return [
            {
                content: `Hover ${name}`,
                trigger: `.o-mail-Chatter .o-mail-AttachmentImage[title='${name}']`,
                run: "hover",
            },
            {
                content: `Open the actions of ${name}`,
                trigger: `.o-mail-AttachmentImage[title='${name}'] button[title='Actions']`,
                run: "click",
            },
            {
                content: `Preview ${name}`,
                trigger: ".o-dropdown--menu .dropdown-item:contains(Preview)",
                run: "click",
            },
            {
                content: "The preview dialog is open",
                trigger: `.o-cap-PreviewDialog .modal-title:contains(${name})`,
            },
        ];
    }
    return [
        {
            content: `Hover ${name}`,
            trigger: `.o-mail-Chatter .o-mail-AttachmentCard:contains(${name})`,
            run: "hover",
        },
        {
            content: `Preview ${name}`,
            trigger: `.o-mail-AttachmentCard:contains(${name}) button.o-cap-Attachment-preview`,
            run: "click",
        },
        {
            content: "The preview dialog is open",
            trigger: `.o-cap-PreviewDialog .modal-title:contains(${name})`,
        },
    ];
}

const dialogClosed = {
    content: "The dialog is closed",
    trigger: "body:not(:has(.o-cap-PreviewDialog))",
};

registry.category("web_tour.tours").add("chatter_attachment_preview_iframe_tour", {
    steps: () => [
        // -- Escape after clicking inside the iframe -------------------------
        ...openPreview("cap_iframe_notes.txt"),
        {
            content: "The text is rendered inside the iframe",
            trigger: ":iframe #o-cap-text-body:contains(Escape me)",
        },
        {
            content: "Click inside the iframe (focus moves into it)",
            trigger: ":iframe #o-cap-text-body",
            run() {
                frame().focus();
                const doc = frame().contentDocument;
                doc.body.setAttribute("tabindex", "-1");
                doc.body.focus();
                if (document.activeElement !== frame() || doc.activeElement !== doc.body) {
                    throw new Error("focus did not move inside the preview iframe");
                }
            },
        },
        {
            content: "Press Escape inside the iframe",
            trigger: ":iframe #o-cap-text-body",
            run: pressEscapeInsideFrame,
        },
        dialogClosed,

        // -- Markdown entry inside an archive, then Escape -------------------
        ...openPreview("cap_iframe_bundle.zip"),
        {
            content: "The synthesized docs/ folder row is listed",
            trigger: ":iframe .o_cap_zip_dir .o_cap_zip_name:contains(docs)",
        },
        {
            content: "Open the README.md entry",
            trigger: ":iframe a.o_cap_zip_name:contains(README.md)",
            run: clickInsideFrame("a.o_cap_zip_name[href*='README.md']"),
        },
        {
            content: "The archive markdown entry is rendered as Markdown",
            trigger: ":iframe #o-cap-md-body h1:contains(Archive Readme)",
        },
        {
            content: "Raw HTML is neutralised, bold is rendered",
            trigger: ":iframe #o-cap-md-body strong:contains(bold):not(:has(script))",
        },
        {
            content: "The script did not run",
            trigger: ":iframe #o-cap-md-body",
            run() {
                if (frame().contentWindow.capXss) {
                    throw new Error("script from the archive markdown was executed");
                }
            },
        },
        {
            content: "The Back link to the archive is kept",
            trigger: ":iframe a.o_cap_md_back:contains(Back)",
        },
        {
            content: "Escape inside the navigated iframe",
            trigger: ":iframe #o-cap-md-body h1",
            run: pressEscapeInsideFrame,
        },
        dialogClosed,

        // -- Entry -> Back -> Escape -----------------------------------------
        ...openPreview("cap_iframe_bundle.zip"),
        {
            content: "Open the spec.txt entry",
            trigger: ":iframe a.o_cap_zip_name:contains(spec.txt)",
            run: clickInsideFrame("a.o_cap_zip_name[href*='spec.txt']"),
        },
        {
            content: "The entry is shown",
            trigger: ":iframe #o-cap-text-body:contains(the spec)",
        },
        {
            content: "Go back to the listing",
            trigger: ":iframe a.o_cap_text_back",
            run: clickInsideFrame("a.o_cap_text_back"),
        },
        {
            content: "The listing is shown again",
            trigger: ":iframe a.o_cap_zip_name:contains(README.md)",
        },
        {
            content: "Escape after navigating back",
            trigger: ":iframe .o_cap_zip_wrap",
            run: pressEscapeInsideFrame,
        },
        dialogClosed,

        // -- <img> that the browser cannot decode -----------------------------
        ...openPreview("cap_iframe_undecodable.png"),
        {
            content: "The broken image is replaced by the download notice",
            trigger: ":iframe #o-cap-img-fallback:not([hidden]):contains(cannot be displayed)",
        },
        {
            content: "No broken <img> is left and the notice offers a download",
            trigger: ":iframe body:not(:has(#o-cap-img)) #o-cap-img-fallback a[href*='download=true']",
        },
        {
            content: "Close the dialog",
            trigger: ".o-cap-PreviewDialog .modal-footer button.btn-primary:contains(Close)",
            run: "click",
        },
        dialogClosed,

        // -- a real image is left alone ----------------------------------------
        ...openPreview("cap_iframe_photo.png"),
        {
            content: "The real image loads and the fallback stays hidden",
            trigger: ":iframe body:has(#o-cap-img-fallback[hidden]) img#o-cap-img",
            async run() {
                const doc = frame().contentDocument;
                for (let i = 0; i < 100 && !doc.getElementById("o-cap-img")?.complete; i++) {
                    await new Promise((resolve) => setTimeout(resolve, 50));
                }
                const img = doc.getElementById("o-cap-img");
                if (!img?.naturalWidth || !doc.getElementById("o-cap-img-fallback").hidden) {
                    throw new Error("the real image did not load");
                }
            },
        },
        {
            content: "Close with the X button",
            trigger: ".o-cap-PreviewDialog .btn-close",
            run: "click",
        },
        dialogClosed,
    ],
});
