import { Component, useState, useRef, onMounted, onWillUnmount } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { loadBundle } from "@web/core/assets";

/**
 * CameraDialog
 *
 * Full lifecycle:
 *   "camera"  → live video stream, capture button, optional front/rear toggle
 *   "preview" → shows captured still; Retake / Edit+Crop / Use Photo
 *   "edit"    → interactive canvas: drag-pan, scroll/pinch-zoom, rule-of-thirds overlay
 *
 * On confirm: calls props.onPhotoSaved(base64String) then closes.
 * The base64 string is a raw PNG — no data-URL prefix.
 */
export class CameraDialog extends Component {
    static template = "odz_camera_widget.CameraDialog";
    static components = { Dialog };
    static props = {
        close: Function,
        onPhotoSaved: Function,
    };

    /**
     * Component setup lifecycle hook.
     * Usage: initializes state and binds references.
     * Impact: sets up reactive state variables and sets hooks for mount/unmount to handle the camera stream.
     */
    setup() {
        this.videoRef    = useRef("video");
        this.snapCanvas  = useRef("snapCanvas");
        this.editImage   = useRef("editImage"); // used for cropper

        this.state = useState({
            mode: "camera",        // "camera" | "preview" | "edit"
            errorMsg: null,
            facingMode: "user",    // "user" = front, "environment" = rear
            hasRearCamera: false,
            capturedDataUrl: null,
        });

        this._stream       = null;
        this.cropper       = null;

        onMounted(async () => {
            await this._startCamera();
            await this._detectRearCamera();
        });

        onWillUnmount(() => {
            this._stopStream();
        });
    }

    // -------------------------------------------------------------------------
    // Camera management
    // -------------------------------------------------------------------------

    /**
     * Detects if the device has a rear-facing camera.
     * Usage: called during component mount before starting the camera.
     * Impact: updates the component state to show/hide the toggle camera button.
     */
    async _detectRearCamera() {
        try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            this.state.hasRearCamera = devices.filter(d => d.kind === "videoinput").length >= 2;
        } catch (_) { /* ignore */ }
    }

    /**
     * Requests camera access and starts the video stream.
     * Usage: called on component mount and when toggling front/rear cameras.
     * Impact: prompts user for camera permissions and binds the stream to the video element.
     */
    async _startCamera() {
        this._stopStream();
        this.state.errorMsg = null;
        try {
            this._stream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: this.state.facingMode, width: { ideal: 1280 }, height: { ideal: 720 } },
                audio: false,
            });
            const video = this.videoRef.el;
            if (video) {
                video.srcObject = this._stream;
                await video.play().catch(() => {});
            }
        } catch (_err) {
            this.state.errorMsg = _t(
                "Camera access denied or unavailable. Please allow camera permission in your browser and try again."
            );
        }
    }

    /**
     * Stops the active video stream tracks.
     * Usage: called on unmount and when taking a picture/switching cameras to free up hardware resources.
     * Impact: ends the camera feed and turns off the hardware camera indicator.
     */
    _stopStream() {
        this._stream?.getTracks().forEach(t => t.stop());
        this._stream = null;
    }

    // -------------------------------------------------------------------------
    // User actions
    // -------------------------------------------------------------------------

    /**
     * Toggles the active camera between user (front) and environment (rear).
     * Usage: triggered by the switch camera button in the camera view.
     * Impact: restarts the video stream with the newly selected camera facing mode.
     */
    async onToggleCamera() {
        this.state.facingMode = this.state.facingMode === "user" ? "environment" : "user";
        await this._startCamera();
    }

    /**
     * Captures the current frame from the video stream onto a hidden canvas.
     * Usage: triggered by the capture (shutter) button.
     * Impact: stops the live feed and switches the component to preview mode showing the captured snapshot.
     */
    onCapture() {
        const video = this.videoRef.el;
        if (!video || !video.videoWidth) return;

        const canvas = this.snapCanvas.el;
        canvas.width  = video.videoWidth;
        canvas.height = video.videoHeight;
        canvas.getContext("2d").drawImage(video, 0, 0);

        this.state.capturedDataUrl = canvas.toDataURL("image/png");
        this._stopStream();

        // Reset edit transform
        this.state.zoom = 1;
        this.state.panX = 0;
        this.state.panY = 0;
        this.state.mode = "edit";
        setTimeout(() => this._initEditCanvas(), 30);
    }

    /**
     * Discards the captured photo and returns to the live camera view.
     * Usage: triggered by the "Retake" button in preview or edit modes.
     * Impact: clears the captured data, destroys the cropper (if any), and restarts the camera feed.
     */
    onRetake() {
        this.state.capturedDataUrl = null;
        this._editImage = null;
        this.state.mode = "camera";
        this._startCamera();
    }

    /**
     * Switches from the preview view to the edit view and initializes the cropper.
     * Usage: triggered by the "Edit / Crop" button in preview mode.
     * Impact: changes component mode to 'edit' and mounts the CropperJS instance on the image.
     */
    onOpenEdit() {
        this.state.mode = "edit";
        // Load image onto edit canvas after OWL renders it
        setTimeout(() => this._initEditCanvas(), 30);
    }

    /**
     * Confirms the final image (either cropped or raw snapshot) and sends it back.
     * Usage: triggered by the "Use Photo" or "Save Photo" buttons.
     * Impact: generates base64 PNG data, calls the onPhotoSaved prop callback, and closes the dialog.
     */
    onConfirm() {
        let base64;
        if (this.state.mode === "edit" && this.cropper) {
            // Export the cropped area
            const canvas = this.cropper.getCroppedCanvas({
                maxWidth: 1920,
                maxHeight: 1920,
            });
            base64 = canvas.toDataURL("image/png").split(",")[1];
        } else {
            // Export the raw snapshot
            base64 = this.state.capturedDataUrl?.split(",")[1];
        }
        if (!base64) return;
        this.props.onPhotoSaved(base64);
        this.props.close();
    }

    // -------------------------------------------------------------------------
    // Edit canvas / Cropper
    // -------------------------------------------------------------------------

    /**
     * Initializes the CropperJS instance on the edit canvas.
     * Usage: called shortly after switching to edit mode so the DOM has time to render the image element.
     * Impact: enables interactive cropping, zooming, panning, and rotation on the captured photo.
     */
    async _initEditCanvas() {
        const imgEl = this.editImage.el;
        if (!imgEl) return;

        // Cropper.js n'est pas livré avec le module : on charge celui d'Odoo (html_editor) à la demande
        if (!window.Cropper) {
            await loadBundle("html_editor.assets_image_cropper");
        }
        if (!this.editImage.el) return;
        
        if (this.cropper) {
            this.cropper.destroy();
        }

        // Initialize Cropper.js on the image element
        this.cropper = new window.Cropper(imgEl, {
            viewMode: 1,
            dragMode: 'move',
            autoCropArea: 0.8,
            restore: false,
            guides: true,
            center: true,
            highlight: false,
            cropBoxMovable: true,
            cropBoxResizable: true,
            toggleDragModeOnDblclick: false,
        });
    }

    /**
     * Zooms the cropper view inwards.
     * Usage: triggered by the Zoom In button in edit mode.
     * Impact: enlarges the image within the cropper container.
     */
    onZoomIn()  { this.cropper?.zoom(0.1); }

    /**
     * Zooms the cropper view outwards.
     * Usage: triggered by the Zoom Out button in edit mode.
     * Impact: shrinks the image within the cropper container.
     */
    onZoomOut() { this.cropper?.zoom(-0.1); }

    /**
     * Resets the cropper to its original unedited state.
     * Usage: triggered by the Reset button in edit mode.
     * Impact: undoes all pan, zoom, crop, and rotation modifications.
     */
    onResetEdit() { this.cropper?.reset(); }

    /**
     * Rotates the image in the cropper by 90 degrees clockwise.
     * Usage: triggered by the Rotate button in edit mode.
     * Impact: visually and physically rotates the cropped image output by 90 degrees.
     */
    onRotate() { this.cropper?.rotate(90); }
}
