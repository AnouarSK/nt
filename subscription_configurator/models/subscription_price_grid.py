# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SubscriptionPriceGrid(models.Model):
    _name = 'subscription.price.grid'
    _description = 'Grille de prix abonnement (marque × type × durée × variante)'
    _rec_name = 'display_name'

    brand_id = fields.Many2one('subscription.brand', string='Marque', required=True, ondelete='cascade')
    offer_type_id = fields.Many2one('subscription.offer.type', string="Type d'offre", required=True, ondelete='cascade')
    plan_id = fields.Many2one('sale.subscription.plan', string='Plan (durée)', required=True, ondelete='cascade')
    variant_id = fields.Many2one('subscription.variant', string='Variante', required=True, ondelete='cascade')
    list_price = fields.Monetary('Prix (DH)', required=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    display_name = fields.Char(compute='_compute_display_name', store=True)

    _sql_constraints = [
        (
            'unique_grid',
            'UNIQUE(brand_id, offer_type_id, plan_id, variant_id, company_id)',
            'Cette combinaison marque / type / durée / variante existe déjà.',
        ),
    ]

    @api.depends('brand_id', 'offer_type_id', 'plan_id', 'variant_id')
    def _compute_display_name(self):
        for r in self:
            parts = []
            if r.brand_id:
                parts.append(r.brand_id.name)
            if r.offer_type_id:
                parts.append(r.offer_type_id.name)
            if r.plan_id:
                parts.append(r.plan_id.name)
            if r.variant_id:
                parts.append(r.variant_id.name)
            r.display_name = ' / '.join(parts) if parts else 'Prix'

    @api.model
    def get_price(self, brand_id, offer_type_id, plan_id, variant_id, company_id=None):
        domain = [
            ('brand_id', '=', brand_id),
            ('offer_type_id', '=', offer_type_id),
            ('plan_id', '=', plan_id),
            ('variant_id', '=', variant_id),
            ('active', '=', True),
        ]
        # Essayer d'abord avec la société, sinon sans filtre société (grille partagée)
        if company_id:
            row = self.search(domain + [('company_id', '=', company_id)], limit=1)
        else:
            row = self.browse()
        if not row:
            row = self.search(domain, limit=1)
        return row.list_price if row else 0.0
