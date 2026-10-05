# -*- coding: utf-8 -*-
"""
Fix wkhtmltopdf UTF-8 encoding issue on this server.

wkhtmltopdf 0.12.x sometimes ignores <meta charset="utf-8"> and decodes
the HTML as Latin-1, turning é into Ã©, etc.

The --encoding utf-8 flag forces UTF-8 decoding at the binary level.
"""
from odoo import models


class IrActionsReportEncodingFix(models.Model):
    _inherit = 'ir.actions.report'

    def _build_wkhtmltopdf_args(
        self,
        paperformat_id,
        landscape,
        specific_paperformat_args=None,
        set_viewport_size=False,
    ):
        args = super()._build_wkhtmltopdf_args(
            paperformat_id,
            landscape,
            specific_paperformat_args=specific_paperformat_args,
            set_viewport_size=set_viewport_size,
        )
        # Prepend --encoding utf-8 so it applies as a global option
        # before any page-specific arguments.
        if '--encoding' not in args:
            args = ['--encoding', 'utf-8'] + args
        return args
