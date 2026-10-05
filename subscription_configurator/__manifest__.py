# -*- coding: utf-8 -*-
{
    'name': 'Configurateur d\'abonnements',
    'version': '19.0.1.0',
    'category': 'Sales',
    'summary': 'Configurateur abonnements par marque, type, durée, variante. Packs, options, plan de paiement (1/3/4 fois), abonnement famille (payeur/rattachés).',
    'description': """
Configurateur d'abonnements (Vente)
===================================
- Catalogue par marque (City Club, Unique Fitness, UFC Gym) : type (Local/Multiclub), durée, variante (Standard, Essai, Famille, Kids).
- Grille de prix par combinaison marque × type × durée × variante.
- Options : carnets coaching, assurances, réédition carte, transfert (prix par marque si besoin).
- Packs prédéfinis (ex. 24 mois Multi + 10 séances = prix pack).
- Plan de paiement : 1 fois, 3 fois ou 4 fois avec dates d'échéance libres.
- Abonnement Famille : lien Payeur / Rattachés (suspension des rattachés si défaut du payeur).
    """,
    'author': 'KJR TELECOM',
    'website': 'https://www.kjr-telecom.com',
    'depends': [
        'sales_team',
        'sale_management',
        'nation_sportive',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/subscription_configurator_data.xml',
        'views/subscription_brand_views.xml',
        'views/subscription_zone_views.xml',
        'views/subscription_offer_type_views.xml',
        'views/subscription_duration_views.xml',
        'views/subscription_variant_views.xml',
        'views/subscription_price_grid_views.xml',
        'views/subscription_option_views.xml',
        'views/subscription_pack_views.xml',
        'views/sale_order_views.xml',
        'wizard/subscription_configurator_wizard_views.xml',
        'views/subscription_configurator_menus.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
