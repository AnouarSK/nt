from odoo import api, fields, models
from odoo.exceptions import ValidationError


class WizardVisiteMembre(models.TransientModel):
    _name = 'wizard.visite.membre'
    _inherit = 'ns.prospection.action.mixin'
    _description = 'Wizard Visite Commerciale Membre'

    partner_id = fields.Many2one('res.partner', string='Membre', readonly=True)
    mode = fields.Selection([
        ('membre', 'Visite du membre'),
        ('famille', 'Prospect famille'),
    ], string='Type', default='membre', required=True)

    # Champs prospect famille
    civilite = fields.Selection([('mr', 'Monsieur'), ('mme', 'Madame')], string='Civilité')
    first_name = fields.Char('Prénom')
    last_name = fields.Char('Nom')
    sans_telephone = fields.Boolean('Pas de téléphone', default=False)
    phone_famille = fields.Char('Téléphone')
    acquisition_source = fields.Many2one('acquisition.source', "Source d'acquisition")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_id = self.env.context.get('active_id')
        if active_id and self.env.context.get('active_model', 'res.partner') == 'res.partner':
            res['partner_id'] = active_id
            partner = self.env['res.partner'].browse(active_id)
            if partner.company_id and not res.get('company_id'):
                res['company_id'] = partner.company_id.id
        if not res.get('company_id'):
            res['company_id'] = self.env.company.id
        return res

    @api.constrains('mode', 'last_name', 'phone_famille', 'sans_telephone')
    def _check_famille_fields(self):
        for rec in self:
            if rec.mode != 'famille':
                continue
            if not rec.last_name:
                raise ValidationError("Le nom du prospect famille est obligatoire.")
            if not rec.sans_telephone and not rec.phone_famille:
                raise ValidationError(
                    "Le téléphone est obligatoire. "
                    "Cochez « Pas de téléphone » si le prospect n'en a pas."
                )

    def action_valider(self):
        self.ensure_one()
        if self.mode == 'famille':
            return self._valider_famille()
        vals, rdv_vals = self._ns_line_vals()
        vals['partner_id'] = self.partner_id.id
        self.env['historique.prospection'].ns_register_action(
            vals, source_line=self.source_line_id, rdv_vals=rdv_vals)
        return {'type': 'ir.actions.act_window_close'}

    def _valider_famille(self):
        first = (self.first_name or '').strip()
        last = (self.last_name or '').strip()
        full_name = ' '.join(n for n in [first, last] if n) or '/'

        lead = self.env['crm.lead'].create({
            'name': full_name,
            'first_name': first or False,
            'last_name': last or False,
            'civilite': self.civilite or False,
            'phone': self.phone_famille if not self.sans_telephone else False,
            'sans_telephone': self.sans_telephone,
            'company_id': self.company_id.id,
            'type': 'opportunity',
            'prospect_source': 'recommandation',
            'acquisition_source': self.acquisition_source.id if self.acquisition_source else False,
        })

        vals, rdv_vals = self._ns_line_vals()
        vals['lead_id'] = lead.id
        self.env['historique.prospection'].ns_register_action(vals, rdv_vals=rdv_vals)

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'crm.lead',
            'res_id': lead.id,
            'view_mode': 'form',
            'target': 'current',
        }
