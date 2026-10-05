# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import models


class SaleOrderLineMigrationFix(models.Model):
    _inherit = 'sale.order.line'

    def _get_deferred_date(self, last_invoiced_date=None, next_invoice_date=None):
        """Protection pour les abonnements migrés depuis l'ancien système : ces
        commandes n'ont jamais eu de plan récurrent Odoo (plan_id vide), la donnée ayant
        été reprise telle quelle sans passer par le flux normal de création. Le calcul
        natif (sale_subscription) utilise `self.order_id.plan_id.billing_period`, qui
        vaut `False` quand plan_id est vide (cf. sale.subscription.plan.billing_period) :
        la soustraction `date - False` plante alors avec un TypeError, dès qu'on modifie
        la commande (ex : date de début modifiée par la Superviseure Réclamations), ce
        qui déclenche un recalcul de la quantité facturée des lignes.
        On applique ici la même protection que fait déjà Odoo pour next_invoice_date
        manquant juste au-dessus dans ce même calcul : impossible de déterminer la
        période exacte sans plan récurrent, on renvoie simplement (False, False) plutôt
        que de planter."""
        self.ensure_one()
        if not (last_invoiced_date and next_invoice_date) and not self.order_id.plan_id:
            return False, False
        return super()._get_deferred_date(
            last_invoiced_date=last_invoiced_date, next_invoice_date=next_invoice_date
        )
