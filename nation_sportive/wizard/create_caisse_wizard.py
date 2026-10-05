# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models


class CreateCaisseWizard(models.TransientModel):
    _name = 'create.caisse.wizard'
    _description = "Créer une caisse pour un club"

    company_id = fields.Many2one(
        'res.company',
        string="Club / Société",
        required=True,
        help="Société (club) pour laquelle créer la caisse.",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'company_id' not in res and self.env.context.get('active_model') == 'res.company' and self.env.context.get('active_id'):
            res['company_id'] = self.env.context['active_id']
        return res

    def action_create_caisse(self):
        self.ensure_one()
        return self.company_id.action_create_caisse()
