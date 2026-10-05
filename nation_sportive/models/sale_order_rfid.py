# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import models


class SaleOrderRFID(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        res = super().action_confirm()
        # for order in self:
        #     order.partner_id._ensure_rfid_code()

        # En confirmation unitaire, rediriger vers la fiche client.
        if len(self) == 1 and self.partner_id:
            return {
                'type': 'ir.actions.act_window',
                'name': "Client",
                'res_model': 'res.partner',
                'view_mode': 'form',
                'res_id': self.partner_id.id,
                'target': 'current',
            }
        return res
