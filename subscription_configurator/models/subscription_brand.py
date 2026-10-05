# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SubscriptionBrand(models.Model):
    _name = 'subscription.brand'
    _description = 'Marque (club)'
    _order = 'sequence, name'

    name = fields.Char('Nom', required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', string='Société', default=lambda self: self.env.company)

