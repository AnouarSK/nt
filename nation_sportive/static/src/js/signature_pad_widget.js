/** @odoo-module **/

import { Component, useRef, useState, onMounted, onWillUpdateProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * SignaturePadField — OWL field widget for capturing a hand-drawn signature.
 * Registered as widget="signature_pad" on Binary fields.
 *
 * Supports mouse and touch (pointer events) for tablet use.
 */
export class SignaturePadField extends Component {
    static template = "nation_sportive.SignaturePadField";
    static props = { ...standardFieldProps };

    setup() {
        this.canvasRef = useRef("sig_canvas");
        this.state = useState({ isEmpty: true, isDrawing: false });
        this._lastPos = null;
        this._ctx = null;

        onMounted(() => this._initCanvas());

        onWillUpdateProps((nextProps) => {
            // If the field value is cleared externally, reset the canvas
            if (!nextProps.value && !this.state.isEmpty) {
                this._clearCanvas();
            }
        });
    }

    // -------------------------------------------------------------------------
    // Private helpers
    // -------------------------------------------------------------------------

    _initCanvas() {
        const canvas = this.canvasRef.el;
        if (!canvas) return;

        // Match canvas resolution to its CSS-rendered size for crisp rendering
        const rect = canvas.getBoundingClientRect();
        canvas.width = rect.width || 680;
        canvas.height = rect.height || 220;

        const ctx = canvas.getContext("2d");
        this._ctx = ctx;

        // White background
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        // Pen style
        ctx.strokeStyle = "#0f3460";
        ctx.lineWidth = 2.5;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";

        // Load existing value (e.g. after record reload)
        if (this.props.value) {
            const img = new Image();
            img.onload = () => {
                ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
                this.state.isEmpty = false;
            };
            img.src = "data:image/png;base64," + this.props.value;
        }
    }

    _getPointerPos(e) {
        const canvas = this.canvasRef.el;
        const rect = canvas.getBoundingClientRect();
        const scaleX = canvas.width / rect.width;
        const scaleY = canvas.height / rect.height;
        const source = e.touches ? e.touches[0] : e;
        return {
            x: (source.clientX - rect.left) * scaleX,
            y: (source.clientY - rect.top) * scaleY,
        };
    }

    _clearCanvas() {
        const canvas = this.canvasRef.el;
        if (!canvas) return;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        this.state.isEmpty = true;
    }

    _saveToField() {
        const canvas = this.canvasRef.el;
        if (!canvas) return;
        const dataURL = canvas.toDataURL("image/png");
        const base64 = dataURL.split(",")[1];
        this.props.record.update({ [this.props.name]: base64 });
        this.state.isEmpty = false;
    }

    // -------------------------------------------------------------------------
    // Pointer event handlers (works for both mouse and touch)
    // -------------------------------------------------------------------------

    onPointerDown(e) {
        e.preventDefault();
        const canvas = this.canvasRef.el;
        canvas.setPointerCapture(e.pointerId);
        this.state.isDrawing = true;
        this._lastPos = this._getPointerPos(e);

        // Draw a dot on tap/click
        const ctx = this.canvasRef.el.getContext("2d");
        ctx.beginPath();
        ctx.arc(this._lastPos.x, this._lastPos.y, ctx.lineWidth / 2, 0, Math.PI * 2);
        ctx.fillStyle = ctx.strokeStyle;
        ctx.fill();
    }

    onPointerMove(e) {
        e.preventDefault();
        if (!this.state.isDrawing || !this._lastPos) return;

        const ctx = this.canvasRef.el.getContext("2d");
        const pos = this._getPointerPos(e);

        ctx.beginPath();
        ctx.moveTo(this._lastPos.x, this._lastPos.y);
        ctx.lineTo(pos.x, pos.y);
        ctx.stroke();

        this._lastPos = pos;
    }

    onPointerUp(e) {
        e.preventDefault();
        if (this.state.isDrawing) {
            this.state.isDrawing = false;
            this._lastPos = null;
            this._saveToField();
        }
    }

    // -------------------------------------------------------------------------
    // User actions
    // -------------------------------------------------------------------------

    clearSignature() {
        this._clearCanvas();
        this.props.record.update({ [this.props.name]: false });
    }
}

registry.category("fields").add("signature_pad", {
    component: SignaturePadField,
    supportedTypes: ["binary"],
});
