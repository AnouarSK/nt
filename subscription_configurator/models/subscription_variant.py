# -*- coding: utf-8 -*-
from odoo import fields, models


class SubscriptionVariant(models.Model):
    _name = 'subscription.variant'
    _description = 'Variante (Standard, Séance essai, Famille, Kids…)'
    _order = 'sequence, name'

    name = fields.Char('Nom', required=True, translate=True)
    code = fields.Char('Code', help="Ex: standard, trial, family, kids_12")
    variant_type = fields.Selection([
        ('standard', 'Standard'),
        ('trial', 'Séance d\'essai'),
        ('family', 'Famille (multi-profils)'),
        ('kids', 'Kids'),
    ], string='Type', default='standard')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

