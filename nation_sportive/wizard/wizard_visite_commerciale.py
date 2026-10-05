from odoo import api, fields, models


class WizardVisiteCommerciale(models.TransientModel):
    _name = 'wizard.visite.commerciale'
    _inherit = 'ns.prospection.action.mixin'
    _description = 'Wizard Visite Commerciale'

    lead_id = fields.Many2one('crm.lead', string='Opportunité', required=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_id = self.env.context.get('active_id')
        if active_id and self.env.context.get('active_model', 'crm.lead') == 'crm.lead':
            res['lead_id'] = active_id
            lead = self.env['crm.lead'].browse(active_id)
            if lead.company_id and not res.get('company_id'):
                res['company_id'] = lead.company_id.id
        return res

    def action_valider(self):
        self.ensure_one()
        vals, rdv_vals = self._ns_line_vals()
        vals['lead_id'] = self.lead_id.id
        self.env['historique.prospection'].ns_register_action(
            vals, source_line=self.source_line_id, rdv_vals=rdv_vals)
        if self.lead_id.active:
            self.lead_id.sudo().write({'company_id': self.company_id.id})
        return {'type': 'ir.actions.act_window_close'}
