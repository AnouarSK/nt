# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SubscriptionOffer(models.Model):
    _name = 'subscription.offer'
    _description = "Offre d'abonnement"
    _order = 'sequence, name'

    name = fields.Char(
        string="Nom de l'offre",
        required=True,
        help="Ex : Local Standard 12 mois, Multiclub Famille 24 mois",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    product_tmpl_id = fields.Many2one(
        'product.template',
        string="Produit",
        required=True,
        domain="[('recurring_invoice', '=', True)]",
        help="Produit d'abonnement à ajouter à la commande.",
    )
    plan_id = fields.Many2one(
        'sale.subscription.plan',
        string="Plan récurrent",
        required=True,
        help="Durée de l'abonnement (1 mois, 12 mois, etc.).",
    )
    payment_term_id = fields.Many2one(
        'account.payment.term',
        string="Condition de paiement",
        help="Si renseigné, appliqué automatiquement (ex : Paiement en 4 fois).",
    )

    # Champs liés au produit (lecture seule, info)
    access_scope = fields.Selection(
        related='product_tmpl_id.access_scope',
        string="Périmètre d'accès",
        readonly=True,
    )
    club_access_type = fields.Selection(
        related='product_tmpl_id.club_access_type',
        string="Type d'accès",
        readonly=True,
    )
    is_time_limited = fields.Boolean(
        related='product_tmpl_id.is_time_limited',
        string="Offre avec limite de temps",
        readonly=True,
    )
    entry_time_start = fields.Float(
        related='product_tmpl_id.entry_time_start',
        string="Heure d'entrée début",
        readonly=True,
    )
    entry_time_end = fields.Float(
        related='product_tmpl_id.entry_time_end',
        string="Heure d'entrée fin",
        readonly=True,
    )
