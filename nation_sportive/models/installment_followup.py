# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import _, models
from odoo.exceptions import AccessError


class AccountMoveLineInstallmentFollowup(models.Model):
    _inherit = 'account.move.line'

    def action_open_installment_payment_wizard(self):
        """Ouvre le wizard de validation d'échéance (bouton dans la liste
        « Échéances à venir »). Réservé au groupe Contrôle caisse (Siège) —
        le bouton est aussi masqué côté vue, mais ce contrôle serveur reste
        la garantie réelle (l'attribut groups= sur le bouton n'est qu'un
        masquage visuel, contournable via l'API)."""
        self.ensure_one()
        if not self.env.su and not self.env.user.has_group('nation_sportive.group_nation_sportive_controle_caisse'):
            raise AccessError(_(
                "Seul le groupe « Contrôle caisse (Siège) » peut valider une échéance."
            ))
        return {
            'type': 'ir.actions.act_window',
            'name': "Valider l'échéance",
            'res_model': 'installment.payment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_line_id': self.id},
        }
