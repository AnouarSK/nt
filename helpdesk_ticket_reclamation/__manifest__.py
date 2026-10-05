{
    'name': 'Helpdesk Ticket - Réclamation et lien devis',
    'version': '19.0.0.0.0',
    'summary': 'Champs réclamation sur les tickets et bouton statistique tickets sur le devis',
    'category': 'Helpdesk',
    'author': 'KJR TELECOM',
    'license': 'LGPL-3',
    'depends': [
        'helpdesk',
        'sale_management',
    ],
    'data': [
        'views/helpdesk_ticket_views.xml',
        'views/sale_order_views.xml',
    ],
    'installable': True,
    'application': False,
}
