# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SubscriptionPack(models.Model):
    _name = 'subscription.pack'
    _description = 'Pack spécial (ex. 24 mois Multi + 10 séances)'
    _order = 'sequence, name'

    name = fields.Char('Nom du pack', required=True, translate=True)
    code = fields.Char('Code')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    brand_id = fields.Many2one('subscription.brand', string='Marque', ondelete='restrict')
    list_price = fields.Monetary('Prix pack (DH)', required=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    product_id = fields.Many2one(
        'product.product',
        string='Produit pack',
        domain=[('sale_ok', '=', True)],
        ondelete='set null',
        help="Produit à ajouter en ligne (prix du pack).",
    )
    description = fields.Html('Description / contenu du pack')
