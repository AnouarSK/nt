{
    'name': 'Web Camera Plus',
    'version': '19.0.1.0.0',
    'summary': 'Capture images directly from your webcam or device camera into any Odoo image field',
    'description': """
        Adds a camera capture button to every image field in Odoo.
        - Opens live camera preview in a modal dialog
        - Supports cropping / editing before saving
        - Works on desktop (webcam) and mobile (front/rear camera toggle)
        - Captured image is saved directly into the field (base64)
    """,
    'author': 'OdooDevZone',
    'category': 'Extra Tools',
    'license': 'OPL-1',
    'price': 7.00,
    'currency': 'USD',
    'depends': ['web'],
    'assets': {
        'web.assets_backend': [
            # 'odz_camera_widget/static/src/lib/cropper.min.css',
            # 'odz_camera_widget/static/src/lib/cropper.min.js',
            'odz_camera_widget/static/src/scss/camera_widget.scss',
            'odz_camera_widget/static/src/components/camera_dialog.xml',
            'odz_camera_widget/static/src/components/camera_dialog.js',
            'odz_camera_widget/static/src/components/image_field_patch.xml',
            'odz_camera_widget/static/src/components/image_field_patch.js',
        ],
    },
    "images": ["static/description/poster.png"],
    'installable': True,
    'auto_install': False,
    'application': False,
}
