from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.crm_lead import PROSPECT_SOURCES


class WizardRdvReporter(models.TransientModel):
    _name = 'wizard.rdv.reporter'
    _description = 'Reporter un rendez-vous'

    rdv_id = fields.Many2one('historique.prospection', string='Rendez-vous', required=True)
    new_date = fields.Datetime(string='Nouvelle date / heure', required=True)
    notes = fields.Text(string='Motif / notes')

    def action_valider(self):
        self.ensure_one()
        rdv = self.rdv_id
        if rdv.action != 'rendez_vous' or rdv.rdv_status != 'planifie':
            raise UserError(_("Seul un rendez-vous planifié peut être reporté."))
        rdv._ns_set_rdv_status('reporte')
        new_rdv = self.env['historique.prospection'].create({
            'lead_id': rdv.lead_id.id,
            'partner_id': rdv.partner_id.id,
            'company_id': rdv.company_id.id,
            'action': 'rendez_vous',
            'rdv_status': 'planifie',
            'date_prochain_action': self.new_date,
            'rdv_type': rdv.rdv_type,
            'rdv_origine': rdv.rdv_origine,
            'commercial_club_id': rdv.commercial_club_id.id,
            'rdv_reporte_from_id': rdv.id,
            'notes': self.notes or rdv.notes,
        })
        new_rdv._ns_after_register()
        return {'type': 'ir.actions.act_window_close'}


class WizardReactivationProspect(models.TransientModel):
    _name = 'wizard.reactivation.prospect'
    _description = 'Réactiver un prospect existant'

    lead_id = fields.Many2one('crm.lead', string='Prospect', required=True)
    source = fields.Selection(PROSPECT_SOURCES, string='Source de cette entrée', required=True, default='appel_entrant')
    note = fields.Text(string='Note')

    def action_valider(self):
        self.ensure_one()
        self.lead_id._ns_reactivate(self.source, self.note)
        return {'type': 'ir.actions.act_window_close'}
