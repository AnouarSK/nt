# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplateAccess(models.Model):
    _inherit = 'product.template'

    access_scope = fields.Selection([
        ('local', 'Local (1 club)'),
        ('brand', 'Multiclub (même marque)'),
        ('multi_brand', 'Multi-marque'),
        ('all', 'Tous les clubs'),
    ], string="Périmètre d'accès",
        help="Définit les clubs accessibles avec cet abonnement.",
    )
    access_brand_ids = fields.Many2many(
        'res.company',
        'product_template_access_brand_rel',
        'product_tmpl_id',
        'company_id',
        string="Marques autorisées",
        help="Sociétés mères dont les clubs sont accessibles (périmètre Multi-marque).",
    )
    club_access_type = fields.Selection(
        [
            ('local', 'Local'),
            ('multiclub', 'Multiclub'),
        ],
        string="Type d'accès clubs",
        default='local',
        help="Indicateur simple : Local = une société, Multiclub = plusieurs clubs. "
             "Le détail (tous les clubs, même marque, multi-marque) est défini par le champ "
             "« Périmètre d'accès » ; s'il est vide, Multiclub est traité comme accès réseau complet.",
    )
    subscription_segment = fields.Selection(
        [
            ('standard', 'Standard'),
            ('kids', 'Kids'),
            ('family', 'Famille'),
        ],
        string="Segment d'abonnement",
        default='standard',
        help="Segment métier de l'abonnement pour les règles de contrôle d'accès.",
    )
    family_member_max = fields.Integer(
        string="Nombre max. de personnes (famille)",
        default=4,
        help="Nombre maximum de personnes autorisées sur cet abonnement famille (payeur "
             "compris). C'est un plafond : on peut saisir moins de membres que cette limite "
             "sur le devis.",
    )

    # --- Produit assurance (obligatoire avec tout abonnement) ---
    is_assurance = fields.Boolean(
        string="Produit assurance",
        default=False,
        help="Cocher pour marquer ce produit comme assurance. Sa présence sera exigée dans toute commande contenant un abonnement.",
    )

    # --- Offre avec limite de temps (ex : offre matinale) ---
    is_time_limited = fields.Boolean(
        string="Offre avec limite de temps",
        default=False,
        help="Cocher pour restreindre les entrées à une plage horaire (ex : offre matinale 06h00–12h00).",
    )
    entry_time_start = fields.Float(
        string="Heure d'entrée début",
        default=6.0,
        help="Heure à partir de laquelle les entrées sont autorisées (format HH:MM).",
    )
    entry_time_end = fields.Float(
        string="Heure d'entrée fin",
        default=12.0,
        help="Heure limite d'entrée (format HH:MM).",
    )
