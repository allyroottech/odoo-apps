import { Component, onWillStart, proxy, signal, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatCurrency } from "@web/core/currency";
import { scanBarcode } from "@web/core/barcode/barcode_dialog";
import { isBarcodeScannerSupported } from "@web/core/barcode/barcode_video_scanner";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/**
 * Shelf audit on a phone or with a scanner: scan a label (camera or scanner
 * typing into the barcode field), see the till price, and say what the
 * shelf shows.
 */
export class ShelfAuditScanner extends Component {
    static template = "pos_shelf_price_guard.ShelfAuditScanner";
    props = useProps(standardActionServiceProps);
    barcodeInput = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.auditId = this.props.action?.params?.audit_id || this.props.action?.context?.active_id;
        this.cameraSupported = isBarcodeScannerSupported();
        this.state = proxy({ audit: null, lineId: null, barcode: "", seen: "", wrongMode: false });
        onWillStart(() => this.reload());
    }

    async reload() {
        this.state.audit = await this.orm.call("shelf.audit", "get_scanner_data", [[this.auditId]]);
    }

    get line() {
        return this.state.audit?.lines.find((line) => line.id === this.state.lineId) || null;
    }

    get todoLines() {
        return (this.state.audit?.lines || []).filter((line) => line.result === "todo");
    }

    get doneLines() {
        return (this.state.audit?.lines || []).filter((line) => line.result !== "todo").reverse();
    }

    format(amount) {
        return formatCurrency(amount, this.state.audit.currency_id);
    }

    resultLabel(result) {
        return this.state.audit.result_labels[result] || result;
    }

    formatAccuracy(value) {
        return value.toFixed(this.state.audit.accuracy_digits);
    }

    async scanWithCamera() {
        let barcode;
        try {
            barcode = await scanBarcode(this.env);
        } catch (error) {
            this.notification.add(error?.message || _t("The camera could not read a barcode."), {
                type: "warning",
            });
            return;
        }
        await this.openBarcode(barcode);
    }

    async onBarcodeKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            await this.openBarcode(this.state.barcode);
        }
    }

    async openBarcode(barcode) {
        this.state.barcode = "";
        if (!barcode) {
            return;
        }
        const res = await this.orm.call("shelf.audit", "scan_barcode", [[this.auditId], barcode]);
        if (res.error) {
            this.notification.add(res.error, { type: "warning" });
            return;
        }
        await this.reload();
        this.openLine(res.line_id);
    }

    openLine(lineId) {
        this.state.lineId = lineId;
        this.state.wrongMode = false;
        this.state.seen = "";
    }

    async record(result) {
        const args = [[this.auditId], this.state.lineId, result];
        if (result === "wrong") {
            // A number input: its value is a plain number whatever the language.
            const value = this.state.seen === "" ? NaN : Number(this.state.seen);
            if (!Number.isFinite(value) || value < 0) {
                this.notification.add(_t("Enter the price shown on the shelf."), { type: "warning" });
                return;
            }
            args.push(value);
        }
        this.state.audit = await this.orm.call("shelf.audit", "record_result", args);
        this.state.lineId = null;
        this.state.wrongMode = false;
        this.barcodeInput()?.focus();
    }

    async finish() {
        await this.orm.call("shelf.audit", "action_done", [[this.auditId]]);
        await this.openAudit();
    }

    async openAudit() {
        // Back to the audit form the scanner was opened from; after a page reload, open it again.
        if (this.env.config.breadcrumbs.length > 1) {
            await this.action.restore();
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "shelf.audit",
            res_id: this.auditId,
            views: [[false, "form"]],
        });
    }
}

registry.category("actions").add("pos_shelf_price_guard.shelf_audit_scanner", ShelfAuditScanner);
