# -*- coding: utf-8 -*-

from odoo import fields, models


class HelpdeskTicket(models.Model):
    _inherit = 'helpdesk.ticket'

    solution = fields.Html(
        string='Solution',
        sanitize_attributes=False,
    )
    contact_mode = fields.Selection(
        selection=[
            ('club', 'Club'),
            ('call_center', 'Call Center'),
        ],
        string='Mode de contact',
        tracking=True,
    )
    claim_type = fields.Selection(
        selection=[
            ('subscription_change', 'Modification Abonnement'),
            ('client_record_change', 'Modification Fiche Client'),
            ('card', 'Carte'),
            ('other', 'Autres'),
        ],
        string='Type de Réclamation',
        tracking=True,
    )
    sale_order_id = fields.Many2one(
        comodel_name='sale.order',
        string='Devis / Commande',
        ondelete='set null',
        tracking=True,
    )
