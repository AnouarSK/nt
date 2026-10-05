# -*- coding: utf-8 -*-
# Utilise les champs natifs Odoo : signature (Image), signed_by (Char), signed_on (Datetime)
from odoo import models, _
from odoo.exceptions import UserError


class SaleOrderSignature(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        for order in self:
            has_subscription_line = any(
                l.product_template_id and l.product_template_id.recurring_invoice
                for l in order.order_line
            )
            if has_subscription_line and not order.signature:
                raise UserError(
                    _("Impossible de confirmer la commande « %s » : le contrat d'adhésion "
                      "n'a pas encore été signé. Veuillez d'abord faire signer le contrat.")
                    % order.name
                )
        return super().action_confirm()

    def action_open_signature_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Signature du Contrat',
            'res_model': 'contract.signature.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_sale_order_id': self.id,
                'dialog_size': 'xl',
            },
        }

    def action_print_contract(self):
        self.ensure_one()
        # Interdire l'impression si le paiement n'est pas effectué
        invoices = self.invoice_ids.filtered(lambda m: m.state == 'posted' and m.move_type == 'out_invoice')
        is_paid = bool(invoices) and all(m.payment_state in ('paid', 'reversed') for m in invoices)
        if not is_paid:
            raise UserError(_("Impossible d'imprimer le contrat : le paiement n'est pas encore effectué."))
        return self.env.ref(
            'nation_sportive.action_report_contract_adhesion'
        ).report_action(self)
