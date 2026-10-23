/** @odoo-module **/

import { ImageField } from '@web/views/fields/image/image_field';
import { useService } from "@web/core/utils/hooks";
import { patch } from '@web/core/utils/patch';
import WebcamDialog from '@legion_webcam_image/js/webcam_dialog';

// Photos de personnes : uniquement par la webcam, pas d'envoi de fichier depuis le poste.
const NO_MANUAL_UPLOAD_MODELS = ['res.partner', 'sale.order.family.member'];


patch(ImageField.prototype, {

    setup() {
        super.setup();
        this.dialogService = useService("dialog");
    },

    get manualUploadAllowed() {
        return !NO_MANUAL_UPLOAD_MODELS.includes(this.props.record.resModel);
    },

    _openRearCamera(ev) {
        ev.preventDefault();
        ev.stopPropagation();

        this.dialogService.add(WebcamDialog, {
            mode: true,
            onWebcamCallback: (data) => this.onWebcamCallback(data),
        });
    },

    async onWebcamCallback(base64) {
        this.props.record.update({ [this.props.name]: base64 });
    }

});