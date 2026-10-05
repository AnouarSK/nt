# -*- coding: utf-8 -*-
from odoo import fields, models


class SubscriptionZone(models.Model):
    _name = 'subscription.zone'
    _description = 'Zone (salle / espace) affectée à un club'
    _order = 'company_id, sequence, name'

    name = fields.Char('Nom de la zone', required=True)
    code = fields.Char('Code', help="Ex: MUSCULATION, CARDIO, PISCINE")
    company_id = fields.Many2one(
        'res.company',
        string='Club (société)',
        required=True,
        ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text('Description')
