import { ImageField } from "@web/views/fields/image/image_field";
import { ContactImageField } from "@web/views/fields/contact_image/contact_image_field";
import { BinaryField } from "@web/views/fields/binary/binary_field";
import { CameraDialog } from "./camera_dialog";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { onWillStart } from "@odoo/owl";

// Photos de personnes : uniquement par la caméra, pas d'envoi de fichier depuis le poste.
const NO_MANUAL_UPLOAD_MODELS = ["res.partner", "sale.order.family.member"];
// Profil réclamation : garde le droit de supprimer la photo d'une personne.
const PHOTO_DELETE_GROUP = "nation_sportive.group_nation_sportive_superviseur_caisse_reclamations";

patch(ImageField.prototype, {
    /**
     * Lifecycle setup for ImageField.
     * Usage: extends the default setup to inject the dialog service and detect camera support.
     * Impact: adds a dialog service instance to the field and sets `hasCameraSupport` boolean flag.
     */
    setup() {
        super.setup(...arguments);
        this.dialog = useService("dialog");
        this.hasCameraSupport = !!(
            navigator.mediaDevices && navigator.mediaDevices.getUserMedia
        );
        this.canDeletePersonPhoto = false;
        onWillStart(async () => {
            this.canDeletePersonPhoto = await user.hasGroup(PHOTO_DELETE_GROUP);
        });
    },

    /**
     * Opens the camera widget dialog for capturing a photo.
     * Usage: triggered by clicking the camera button inside an ImageField.
     * Impact: displays the CameraDialog and updates the record field with base64 data on save.
     */
    openCameraDialog() {
        this.dialog.add(CameraDialog, {
            onPhotoSaved: (base64Data) => {
                this.state.isValid = true;
                this.props.record.update({ [this.props.name]: base64Data });
            },
        });
    },

    /**
     * Usage: used by the ImageField / ContactImageField templates.
     * Impact: false on person photos, hiding the file upload button (camera only).
     */
    get manualUploadAllowed() {
        return !NO_MANUAL_UPLOAD_MODELS.includes(this.props.record.resModel);
    },
});

patch(ContactImageField.prototype, {
    /**
     * Lifecycle setup for ContactImageField.
     * Usage: extends the default setup to inject the dialog service and detect camera support.
     * Impact: adds a dialog service instance to the field and sets `hasCameraSupport` boolean flag.
     */
    setup() {
        super.setup(...arguments);
        this.dialog = useService("dialog");
        this.hasCameraSupport = !!(
            navigator.mediaDevices && navigator.mediaDevices.getUserMedia
        );
    },

    /**
     * Opens the camera widget dialog for capturing a photo.
     * Usage: triggered by clicking the camera button inside a ContactImageField.
     * Impact: displays the CameraDialog and updates the record field with base64 data on save.
     */
    openCameraDialog() {
        this.dialog.add(CameraDialog, {
            onPhotoSaved: (base64Data) => {
                this.state.isValid = true;
                this.props.record.update({ [this.props.name]: base64Data });
            },
        });
    },
});

patch(BinaryField.prototype, {
    /**
     * Lifecycle setup for BinaryField.
     * Usage: extends the default setup to inject the dialog service and detect camera support.
     * Impact: adds a dialog service instance to the field and sets `hasCameraSupport` boolean flag.
     */
    setup() {
        super.setup(...arguments);
        this.dialog = useService("dialog");
        this.hasCameraSupport = !!(
            navigator.mediaDevices && navigator.mediaDevices.getUserMedia
        );
    },

    /**
     * Opens the camera widget dialog for capturing a photo.
     * Usage: triggered by clicking the camera button inside a BinaryField.
     * Impact: displays the CameraDialog, saves base64 data, and automatically sets a generated filename.
     */
    openCameraDialog() {
        this.dialog.add(CameraDialog, {
            onPhotoSaved: (base64Data) => {
                const filename = `camera_capture_${new Date().getTime()}.png`;
                this.update({ data: base64Data, name: filename });
            },
        });
    },
});
