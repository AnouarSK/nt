# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, models


class SaleOrderInvoiceViaParent(models.Model):
    """Vente par la filiale, facture créée par la société mère."""
    _inherit = 'sale.order'

    @api.model
    def default_get(self, fields_list):
        """Force la société du devis sur la filiale (jamais sur la société mère).
        Quand l'utilisateur est affecté à plusieurs sociétés dont une société mère
        (sans parent_id) et une filiale (avec parent_id), on sélectionne la filiale.
        """
        res = super().default_get(fields_list)
        if 'company_id' not in fields_list:
            return res
        current = self.env.company
        # Si la société courante est déjà une filiale, rien à faire
        if current.parent_id:
            # res['company_id'] = current.id
            res['subscription_club_id']  = current.id
            return res
        # Chercher une filiale parmi les sociétés accessibles à l'utilisateur
        filiale = self.env.companies.filtered(lambda c: c.parent_id)
        if filiale:
            res['company_id'] = filiale[0].id
            res['subscription_club_id']  = filiale[0].id
        return res

    def _prepare_invoice(self):
        """Si la société (filiale) a « Facturer via la société mère », la facture
        est créée dans la société mère au lieu de la société de la commande.
        """
        vals = super()._prepare_invoice()
        company = self.company_id
        if company.invoice_via_parent and company.parent_id:
            # Facture émise par la société mère
            vals['company_id'] = company.parent_id.id
            # Ne pas forcer le journal : la société mère utilisera son journal par défaut
            vals.pop('journal_id', None)
        return vals
