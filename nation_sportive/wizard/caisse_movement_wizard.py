# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class CaisseMovementWizard(models.TransientModel):
    _name = 'caisse.movement.wizard'
    _description = "Versement ou retrait en caisse"

    session_id = fields.Many2one(
        'caisse.session',
        "Session de caisse",
        required=True,
        readonly=True,
        domain="[('state', '=', 'open')]",
    )
    movement_type = fields.Selection([
        ('in', 'Versement'),
        ('out', 'Retrait'),
    ], string="Type", required=True, default='in')
    amount = fields.Monetary(
        "Montant",
        required=True,
        currency_field='currency_id',
    )
    reason = fields.Char("Motif", required=True)
    currency_id = fields.Many2one(related='session_id.currency_id')

    @api.constrains('amount')
    def _check_amount_positive(self):
        for w in self:
            if w.amount <= 0:
                raise ValidationError("Le montant doit être strictement positif.")

    def action_confirm(self):
        self.ensure_one()
        if self.session_id.state != 'open':
            raise UserError("Cette session est déjà fermée.")
        self.env['caisse.movement'].create({
            'session_id': self.session_id.id,
            'movement_type': self.movement_type,
            'amount': self.amount,
            'reason': self.reason or (
                "Versement manuel" if self.movement_type == 'in' else "Retrait manuel"
            ),
        })
        return {'type': 'ir.actions.act_window_close'}
