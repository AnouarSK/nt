# -*- coding: utf-8 -*-
from odoo import api, models


class ReportPartnerCityclubCard(models.AbstractModel):
    _name = 'report.nation_sportive.report_res_partner_cityclub_card'
    _description = 'Rapport carte client (PDF)'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['res.partner'].sudo().browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'res.partner',
            'docs': docs,
        }
