import { Component, onWillUnmount, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

export class AttachmentPreviewDialog extends Component {
    static template = "chatter_attachment_preview.AttachmentPreviewDialog";
    static components = { Dialog };

    props = useProps({
        attachment: t.object(),
        close: t.function(),
    });

    iframeRef = signal.ref();

    setup() {
        // Removers for the keydown listeners bound inside the (same-origin)
        // preview iframe, and inside the iframes it nests (PDF viewer, …).
        this.frameCleanups = [];
        onWillUnmount(() => this.unbindFrames());
    }

    get previewUrl() {
        const params = new URLSearchParams();
        const token = this.props.attachment.raw_access_token || this.props.attachment.access_token;
        if (token) {
            params.set("access_token", token);
        }
        const query = params.toString();
        return `/chatter_attachment_preview/preview/${this.props.attachment.id}${query ? `?${query}` : ""}`;
    }

    get title() {
        return this.props.attachment.name || _t("Attachment Preview");
    }

    get downloadUrl() {
        return this.props.attachment.downloadUrl;
    }

    /**
     * Keyboard events don't cross document boundaries: once the user clicked
     * inside the preview iframe, Escape is dispatched in the iframe document
     * and the dialog (listening on the main document) never sees it. Bind a
     * listener in the iframe document each time it (re)loads, so Escape keeps
     * closing the dialog after navigating inside the iframe (archive entry,
     * "← Back", …).
     */
    onFrameLoad() {
        this.unbindFrames();
        this.bindFrame(this.iframeRef());
    }

    bindFrame(frame) {
        let doc;
        try {
            doc = frame?.contentDocument;
        } catch {
            return; // cross-origin: not reachable, nothing to bind
        }
        if (!doc) {
            return;
        }
        const onKeydown = (ev) => {
            if (ev.key === "Escape" && !ev.defaultPrevented) {
                ev.preventDefault();
                this.props.close();
            }
        };
        doc.addEventListener("keydown", onKeydown);
        this.frameCleanups.push(() => doc.removeEventListener("keydown", onKeydown));
        // Nested same-origin iframes (PDF viewer, converted Office document).
        for (const nested of doc.querySelectorAll("iframe")) {
            const onNestedLoad = () => this.bindFrame(nested);
            nested.addEventListener("load", onNestedLoad);
            this.frameCleanups.push(() => nested.removeEventListener("load", onNestedLoad));
            if (nested.contentDocument?.readyState === "complete") {
                this.bindFrame(nested);
            }
        }
    }

    unbindFrames() {
        for (const cleanup of this.frameCleanups.splice(0)) {
            try {
                cleanup();
            } catch {
                // the document may already be gone
            }
        }
    }
}
