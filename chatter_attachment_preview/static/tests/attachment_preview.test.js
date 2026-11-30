import {
    click,
    contains,
    defineMailModels,
    openDiscuss,
    openFormView,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import { describe, expect, mockUserAgent, test } from "@odoo/hoot";
import { animationFrame, queryOne } from "@odoo/hoot-dom";
import { isMobileOS } from "@web/core/browser/feature_detection";

describe.current.tags("desktop");
defineMailModels();

async function setupChannelWith(attachments) {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({ channel_type: "channel", name: "cap" });
    const attachmentIds = pyEnv["ir.attachment"].create(attachments);
    pyEnv["mail.message"].create({
        attachment_ids: attachmentIds,
        body: "<p>Test</p>",
        model: "discuss.channel",
        res_id: channelId,
        message_type: "comment",
    });
    return { channelId, attachmentIds };
}

test("preview button opens the preview dialog (chatter)", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "CAP partner" });
    const attachmentId = pyEnv["ir.attachment"].create({
        name: "report.docx",
        mimetype: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        res_id: partnerId,
        res_model: "res.partner",
    });
    pyEnv["mail.message"].create({
        attachment_ids: [attachmentId],
        body: "<p>See attached</p>",
        model: "res.partner",
        res_id: partnerId,
        message_type: "comment",
    });
    await start();
    await openFormView("res.partner", partnerId);
    await click(
        ".o-mail-Chatter .o-mail-AttachmentContainer[title='report.docx'] button.o-cap-Attachment-preview[title='Preview']"
    );
    await contains(".o-cap-PreviewDialog .modal-title:text('report.docx')");
    // The v19 mock server does not serialize `raw_access_token` (the real
    // server does): the token in the iframe URL is checked by the tour.
    await contains(
        `.o-cap-PreviewDialog iframe.o-cap-PreviewDialog-frame[data-src^='/chatter_attachment_preview/preview/${attachmentId}']`
    );
    await contains(
        `.o-cap-PreviewDialog a.o-cap-PreviewDialog-download[href*='/web/content/${attachmentId}?'][href*='download=true']`
    );
    await click(".o-cap-PreviewDialog .modal-footer button:text('Close')");
    await contains(".o-cap-PreviewDialog", { count: 0 });
});

test("preview button is shown for binary files but not for URL attachments", async () => {
    const { channelId } = await setupChannelWith([
        { name: "notes.txt", mimetype: "text/plain" },
        { name: "Odoo", type: "url", url: "https://www.odoo.com" },
    ]);
    await start();
    await openDiscuss(channelId);
    await contains(".o-mail-AttachmentContainer", { count: 2 });
    await contains(".o-mail-AttachmentContainer[title='notes.txt'] .o-cap-Attachment-preview");
    await contains(".o-mail-AttachmentContainer[title='Odoo'] .o-cap-Attachment-preview", {
        count: 0,
    });
    // core buttons are still there, untouched
    await contains(".o-mail-AttachmentContainer[title='notes.txt'] [title='Download']");
});

test("clicking preview does not open the core file viewer", async () => {
    const { channelId } = await setupChannelWith([{ name: "pic.png", mimetype: "image/png" }]);
    await start();
    await openDiscuss(channelId);
    await click(".o-mail-AttachmentContainer[title='pic.png'] .o-cap-Attachment-preview");
    await contains(".o-cap-PreviewDialog");
    await contains(".o-FileViewer", { count: 0 });
});

test("Preview is the first action of the mobile actions menu", async () => {
    const { channelId } = await setupChannelWith([{ name: "notes.txt", mimetype: "text/plain" }]);
    await start();
    await openDiscuss(channelId);
    mockUserAgent("android");
    expect(isMobileOS()).toBe(true);
    await click(".o-mail-AttachmentContainer [title='Actions']");
    await contains(".dropdown-item:first:text('Preview')");
    await contains(".dropdown-item:text('Download')");
    await contains(".dropdown-item .fa-eye");
    await click(".dropdown-item:text('Preview')");
    await contains(".o-cap-PreviewDialog .modal-title:text('notes.txt')");
});

// -- Escape while focus is inside the preview iframe ------------------------
// Hoot never loads the real preview route (iframe `src` is neutralised), so
// the iframe content is provided through `srcdoc`, which is same-origin and
// fires real `load` events just like a navigation inside the preview.

async function openPreviewFrame() {
    const { channelId } = await setupChannelWith([{ name: "notes.txt", mimetype: "text/plain" }]);
    await start();
    await openDiscuss(channelId);
    await click(".o-mail-AttachmentContainer[title='notes.txt'] .o-cap-Attachment-preview");
    await contains(".o-cap-PreviewDialog iframe.o-cap-PreviewDialog-frame");
    return queryOne(".o-cap-PreviewDialog iframe.o-cap-PreviewDialog-frame");
}

async function navigateFrame(iframe, html) {
    await new Promise((resolve) => {
        iframe.addEventListener("load", resolve, { once: true });
        iframe.srcdoc = html;
    });
    await animationFrame();
    return iframe.contentDocument;
}

function pressKeyIn(doc, key) {
    const target = doc.querySelector("[tabindex]") || doc.body;
    target.focus();
    const ev = new doc.defaultView.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
    target.dispatchEvent(ev);
    return ev;
}

test("Escape inside the preview iframe closes the dialog", async () => {
    const iframe = await openPreviewFrame();
    const doc = await navigateFrame(iframe, "<pre tabindex='0'>hello</pre>");
    pressKeyIn(doc, "a");
    pressKeyIn(doc, "Enter");
    await animationFrame();
    await contains(".o-cap-PreviewDialog");
    const ev = pressKeyIn(doc, "Escape");
    expect(ev.defaultPrevented).toBe(true);
    await contains(".o-cap-PreviewDialog", { count: 0 });
});

test("Escape still closes the dialog after navigating inside the iframe", async () => {
    const iframe = await openPreviewFrame();
    // archive listing -> entry -> "Back" to the listing
    const listing = await navigateFrame(iframe, "<a tabindex='0' href='#'>README.md</a>");
    const entry = await navigateFrame(iframe, "<a tabindex='0' href='#'>← Back</a><h1>Readme</h1>");
    expect(entry).not.toBe(listing);
    await contains(".o-cap-PreviewDialog");
    const back = await navigateFrame(iframe, "<a tabindex='0' href='#'>README.md</a>");
    pressKeyIn(back, "Escape");
    await contains(".o-cap-PreviewDialog", { count: 0 });
});

test("Escape inside a nested iframe of the preview (PDF viewer) closes the dialog", async () => {
    const iframe = await openPreviewFrame();
    const doc = await navigateFrame(
        iframe,
        `<iframe class="o_cap_view" srcdoc="<div tabindex='0'>pdf page</div>"></iframe>`
    );
    const nestedDoc = doc.querySelector("iframe").contentDocument;
    expect(nestedDoc.body.textContent).toBe("pdf page");
    pressKeyIn(nestedDoc, "Escape");
    await contains(".o-cap-PreviewDialog", { count: 0 });
});

test("an Escape already handled inside the iframe does not close the dialog", async () => {
    const iframe = await openPreviewFrame();
    const doc = await navigateFrame(iframe, "<input tabindex='0'/>");
    doc.querySelector("input").addEventListener("keydown", (ev) => ev.preventDefault());
    pressKeyIn(doc, "Escape");
    await animationFrame();
    await contains(".o-cap-PreviewDialog");
});
