/** @odoo-module */
import { Component, useRef, useState, onMounted, onWillUnmount } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { session } from "@web/session";
import { _t } from "@web/core/l10n/translation";

export class WebcamDialog extends Component {
    static template = "legion_webcam_image.WebcamDialog";
    static components = { Dialog };
    static props = {
        mode: { type: Boolean, optional: true },
        onWebcamCallback: { type: Function, optional: true },
        close: Function,
    };

    setup() {
        this.state = useState({ snapshot: "" });
        this.video = useRef("video");
        this.saveButton = useRef("saveButton");
        this.selectCamera = useRef("selectCamera");
        this.streamStarted = false;

        onMounted(() => this._mounted());
        onWillUnmount(() => this.stopVideo());
    }

    async _mounted() {
        await this.initSelectCamera();
        await this.startVideo();
    }

    async initSelectCamera() {
        try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            const videoDevices = devices.filter((d) => d.kind === "videoinput");

            // Clear existing options
            this.selectCamera.el.innerHTML = '<option value="">Select camera</option>';

            videoDevices.forEach((videoDevice, index) => {
                const opt = document.createElement("option");
                opt.value = videoDevice.deviceId || "";
                opt.innerHTML = videoDevice.label || `Camera ${index + 1}`;
                this.selectCamera.el.appendChild(opt);
            });
        } catch (err) {
            console.error("enumerateDevices error", err);
        }
    }

    async onChangeDevice(ev) {
        const device = ev.target.value;
        if (device) {
            this.stopVideo();
            await this.startVideo(device);
        }
    }

    takeSnapshot(videoEl) {
        const canvas = document.createElement("canvas");
        canvas.width = videoEl.videoWidth;
        canvas.height = videoEl.videoHeight;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(videoEl, 0, 0);
        return canvas.toDataURL("image/jpeg");
    }

    async handleStream(stream) {
        return new Promise((resolve, reject) => {
            try {
                if (stream && stream.getVideoTracks().length) {
                    const deviceId = stream.getVideoTracks()[0].getSettings().deviceId;
                    if (deviceId && this.selectCamera.el) {
                        this.selectCamera.el.value = deviceId;
                    }
                }

                if (this.video.el) {
                    this.video.el.srcObject = stream;

                    const onLoaded = () => {
                        this.streamStarted = true;
                        this.video.el.removeEventListener("loadedmetadata", onLoaded);
                        resolve();
                    };

                    this.video.el.addEventListener("canplay", () => {
                        this.video.el.play().catch((err) => console.error("Play error:", err));
                    }, { once: true });

                    this.video.el.addEventListener("loadedmetadata", onLoaded, { once: true });
                }
            } catch (e) {
                reject(e);
            }
        });
    }

    async startVideo(device = null) {
        try {
            const config = {
                width: { ideal: session.am_webcam_width || 1280 },
                height: { ideal: session.am_webcam_height || 720 },
            };

            if (device) {
                config.deviceId = { exact: device };
            }

            const videoStream = await navigator.mediaDevices.getUserMedia({ video: config });
            await this.handleStream(videoStream);
        } catch (e) {
            console.error("getUserMedia error:", e);
            alert("Unable to access camera. Please check permissions.");
        }
    }

    stopVideo() {
        this.streamStarted = false;
        if (this.video.el && this.video.el.srcObject) {
            this.video.el.srcObject.getTracks().forEach((track) => track.stop());
            this.video.el.srcObject = null;
        }
    }

    getBody() {
        return _t("You can set default photo size and quality in general settings");
    }

    getTitle() {
        return _t("Webcam Capture");
    }

    async onwebcam(base64, mimetype) {
        if (this.props.onWebcamCallback) {
            await this.props.onWebcamCallback(base64);
        }
    }

    // Handlers
    _onClickCancel(ev) {
        ev.stopPropagation();
        ev.preventDefault();
        this.stopVideo();
        this.props.close();
    }

    _onWebcamSnapshot() {
        if (this.video.el && this.streamStarted) {
            this.state.snapshot = this.takeSnapshot(this.video.el);
        }
    }

    async _onWebcamSave(ev) {
        if (!this.state.snapshot) {
            return;
        }
        await this.onwebcam(this.state.snapshot.split(",")[1], "image/jpeg");
        this._onClickCancel(ev);
    }

    _onFlipCamera() {
        // Flip between available cameras
        const select = this.selectCamera.el;
        if (!select || select.options.length <= 1) {
            return;
        }

        const currentIndex = select.selectedIndex;
        let nextIndex = currentIndex + 1;

        // Skip the "Select camera" option (index 0) if present
        if (nextIndex >= select.options.length) {
            nextIndex = select.options[0].value === "" ? 1 : 0;
        }

        select.selectedIndex = nextIndex;
        const device = select.value;

        if (device) {
            this.stopVideo();
            this.startVideo(device);
        }
    }
}

export default WebcamDialog;