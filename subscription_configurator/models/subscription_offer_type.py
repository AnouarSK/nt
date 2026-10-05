# -*- coding: utf-8 -*-
from odoo import fields, models


class SubscriptionOfferType(models.Model):
    _name = 'subscription.offer.type'
    _description = "Type d'offre (Local, Multiclub, etc.)"
    _order = 'sequence, name'

    name = fields.Char("Nom", required=True, translate=True)
    code = fields.Char("Code", help="Ex: local, multiclub, ufc_card")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    brand_ids = fields.Many2many(
        'subscription.brand',
        'subscription_brand_offer_type_rel',
        'offer_type_id',
        'brand_id',
        string="Marques concernées",
        help="Laisser vide = disponible pour toutes les marques.",
    )
    zone_ids = fields.Many2many(
        'subscription.zone',
        'subscription_offer_type_zone_rel',
        'offer_type_id',
        'zone_id',
        string="Zones d'accès",
        help="Zones (espaces / salles) accessibles avec ce type d'offre. Définir les zones par club dans la fiche société.",
    )

