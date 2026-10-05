# -*- coding: utf-8 -*-
from odoo import fields, models


class SubscriptionDuration(models.Model):
    _name = 'subscription.duration'
    _description = 'Durée (1 semaine, 12 mois, etc.)'
    _order = 'duration_months, id'

    name = fields.Char('Libellé', required=True, translate=True)
    code = fields.Char('Code', help="Ex: 1_week, 12_months")
    duration_months = fields.Float(
        'Durée en mois',
        help="1 semaine ≈ 0.25, 1 mois = 1, 3 mois = 3, 12 mois = 12, 24 mois = 24.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    subscription_plan_id = fields.Many2one(
        'sale.subscription.plan',
        string='Plan d\'abonnement lié',
        ondelete='set null',
        help="Optionnel : plan Odoo (sale.subscription.plan) pour calcul des dates de fin.",
    )

