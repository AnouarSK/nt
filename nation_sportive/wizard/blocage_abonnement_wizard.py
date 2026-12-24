# -*- coding: utf-8 -*-
from odoo import fields, models


class NationSportiveBlocageAbonnementWizard(models.TransientModel):
    _name = 'nation.sportive.blocage.abonnement.wizard'
    _description = "Blocage d'abonnement : saisie du motif"

    order_ids = fields.Many2many('sale.order', string='Abonnements', readonly=True)
    motif = fields.Text(string='Motif du blocage', required=True)

    def action_confirm(self):
        self.ensure_one()
        self.order_ids.action_bloquer_abonnement(motif=self.motif)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
