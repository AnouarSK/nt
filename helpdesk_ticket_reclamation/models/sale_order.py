# -*- coding: utf-8 -*-

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    helpdesk_ticket_ids = fields.One2many(
        comodel_name='helpdesk.ticket',
        inverse_name='sale_order_id',
        string='Tickets helpdesk',
    )
    helpdesk_ticket_count = fields.Integer(
        string='Nombre de tickets',
        compute='_compute_helpdesk_ticket_count',
    )

    @api.depends('helpdesk_ticket_ids')
    def _compute_helpdesk_ticket_count(self):
        for order in self:
            order.helpdesk_ticket_count = len(order.helpdesk_ticket_ids)

    def action_view_helpdesk_tickets(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'helpdesk.helpdesk_ticket_action_main_tree'
        )
        action = dict(action)
        action['domain'] = [('sale_order_id', '=', self.id)]
        action['context'] = {
            **self.env.context,
            'default_sale_order_id': self.id,
            'default_partner_id': self.partner_id.id,
        }
        return action
