# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models
from odoo.exceptions import UserError


class CaisseCloseWizard(models.TransientModel):
    _name = 'caisse.close.wizard'
    _description = "Assistant de fermeture de caisse"

    session_id = fields.Many2one('caisse.session', "Session", required=True, readonly=True)
    amount_expected = fields.Monetary(
        "Montant attendu (total)",
        related='session_id.amount_expected_total',
        currency_field='currency_id',
        help="Montant attendu (tous moyens de paiement) : ouverture + entrées − sorties. À confronter au montant compté.",
    )
    amount_close = fields.Monetary(
        "Montant compté (total)",
        required=True,
        currency_field='currency_id',
        help="Saisissez le montant total compté/constaté à la fermeture (tous moyens de paiement).",
    )
    difference_reason = fields.Char(
        "Motif de l'écart",
        help="Explication de l'écart entre le montant attendu et le montant compté (ex: erreur de caisse, billet non encaissé).",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'session_id' in res and res.get('session_id'):
            session = self.env['caisse.session'].browse(res['session_id'])
            if session.exists():
                res.setdefault('amount_close', session.amount_expected_total)
        return res
    currency_id = fields.Many2one(related='session_id.currency_id')
    difference = fields.Monetary(
        "Écart",
        compute='_compute_difference',
        currency_field='currency_id',
    )

    @api.depends('amount_expected', 'amount_close')
    def _compute_difference(self):
        for w in self:
            w.difference = (w.amount_close or 0) - (w.amount_expected or 0)

    def action_confirm_close(self):
        for wizard in self:
            if wizard.session_id.state != 'open':
                raise UserError("Cette session est déjà fermée.")
            wizard.session_id.write({
                'state': 'closed',
                'date_close': fields.Datetime.now(),
                'amount_close': wizard.amount_close,
                'difference_reason': wizard.difference_reason or '',
            })
        return {'type': 'ir.actions.act_window_close'}
