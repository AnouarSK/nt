# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import models

# Report technique (Print > Carte Client sur res.partner) : cf. report/res_partner_card_report.xml
CARD_REPORT_NAME = 'nation_sportive.report_res_partner_cityclub_card'


class IrActionsReportCardPrint(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        """Verrouille l'impression de la carte membre (cf. res.partner._check_can_print_card /
        _mark_card_printed) : abonnement en cours requis, une seule impression par code RFID.
        Contrôle posé ici plutôt que sur un bouton dédié : la carte est imprimable depuis
        le menu Imprimer natif (form ou liste, sélection multiple), ce hook couvre donc
        tous les chemins d'impression de ce report en un seul endroit."""
        report = self._get_report(report_ref)
        partners = None
        if report.report_name == CARD_REPORT_NAME and res_ids:
            ids = [res_ids] if isinstance(res_ids, int) else res_ids
            partners = self.env['res.partner'].browse(ids)
            partners._check_can_print_card()
        result = super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        if partners is not None:
            partners._mark_card_printed()
        return result
