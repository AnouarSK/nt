# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    # Ne garder que l'option "delivered"
    advance_payment_method = fields.Selection(
        selection=[('delivered', "Delivered quantities")],
        required=True,
        default='delivered',
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # Sécurité : forcer la valeur même si un contexte essaie autre chose
        res['advance_payment_method'] = 'delivered'
        return res

    @api.constrains('advance_payment_method')
    def _check_advance_payment_method_delivered_only(self):
        for wiz in self:
            if wiz.advance_payment_method != 'delivered':
                raise UserError(_("Seule l'option « Delivered quantities » est autorisée."))

