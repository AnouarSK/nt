# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SubscriptionOption(models.Model):
    _name = 'subscription.option'
    _description = 'Option (carnet coaching, assurance, réédition, transfert)'
    _order = 'sequence, name'

    name = fields.Char('Nom', required=True, translate=True)
    option_type = fields.Selection([
        ('coaching', 'Carnet de coaching'),
        ('insurance', 'Assurance'),
        ('card_reprint', 'Réédition de carte'),
        ('transfer', 'Transfert'),
        ('other', 'Autre'),
    ], string='Type', default='other')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    product_id = fields.Many2one(
        'product.product',
        string='Produit lié',
        domain=[('sale_ok', '=', True)],
        ondelete='set null',
        help="Optionnel : produit à ajouter en ligne de commande.",
    )
    # Prix par défaut (si pas de grille par marque)
    list_price = fields.Float('Prix par défaut (DH)')
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)


class SubscriptionOptionPrice(models.Model):
    _name = 'subscription.option.price'
    _description = 'Prix option par marque'
    _rec_name = 'display_name'

    option_id = fields.Many2one('subscription.option', required=True, ondelete='cascade')
    brand_id = fields.Many2one('subscription.brand', required=True, ondelete='cascade')
    list_price = fields.Monetary('Prix (DH)', required=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    display_name = fields.Char(compute='_compute_display_name', store=True)

    _sql_constraints = [
        (
            'unique_option_brand',
            'UNIQUE(option_id, brand_id, company_id)',
            'Un prix existe déjà pour cette option et cette marque.',
        ),
    ]

    @api.depends('option_id', 'brand_id')
    def _compute_display_name(self):
        for r in self:
            r.display_name = f"{r.option_id.name or ''} / {r.brand_id.name or ''}"

    @api.model
    def get_price(self, option_id, brand_id=None, company_id=None):
        if not brand_id:
            opt = self.env['subscription.option'].browse(option_id)
            return opt.list_price if opt else 0.0
        domain = [
            ('option_id', '=', option_id),
            ('brand_id', '=', brand_id),
            ('company_id', '=', company_id or self.env.company.id),
        ]
        row = self.search(domain, limit=1)
        if row:
            return row.list_price
        opt = self.env['subscription.option'].browse(option_id)
        return opt.list_price if opt else 0.0
