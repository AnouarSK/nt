from odoo import models, fields, api, _
from odoo.exceptions import UserError


class MetaLeadAssignmentWizard(models.TransientModel):
    _name = 'meta.lead.assignment.wizard'
    _description = "Wizard d'affectation des leads Meta aux agents call center"

    campaign_id = fields.Many2one(
        'meta.campaign', string='Campagne', required=True, readonly=True)
    user_ids = fields.Many2many(
        'res.users',
        'meta_lead_assignment_wizard_user_rel',
        'wizard_id',
        'user_id',
        string='Agents Call Center',
        required=True,
        domain=lambda self: [
            ('group_ids', 'in', [
                self.env.ref('nation_sportive.group_nation_sportive_teleconseiller').id
            ])
        ],
    )
    line_ids = fields.Many2many(
        'meta.campaign.line',
        'meta_lead_assignment_wizard_line_rel',
        'wizard_id',
        'line_id',
        string='Leads à affecter',
        domain="[('campaign_id', '=', campaign_id), ('affectation_status', '=', 'non_affecte')]",
    )
    unassigned_count = fields.Integer(
        string='Leads non affectés', compute='_compute_unassigned_count')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        campaign_id = self.env.context.get('default_campaign_id')
        if campaign_id and 'line_ids' in fields_list:
            unassigned = self.env['meta.campaign.line'].search([
                ('campaign_id', '=', campaign_id),
                ('affectation_status', '=', 'non_affecte'),
            ])
            if unassigned:
                res['line_ids'] = [(6, 0, unassigned.ids)]
        return res

    @api.depends('campaign_id')
    def _compute_unassigned_count(self):
        for wizard in self:
            if wizard.campaign_id:
                wizard.unassigned_count = self.env['meta.campaign.line'].search_count([
                    ('campaign_id', '=', wizard.campaign_id.id),
                    ('affectation_status', '=', 'non_affecte'),
                ])
            else:
                wizard.unassigned_count = 0

    def action_select_all(self):
        self.ensure_one()
        unassigned = self.env['meta.campaign.line'].search([
            ('campaign_id', '=', self.campaign_id.id),
            ('affectation_status', '=', 'non_affecte'),
        ])
        self.line_ids = [(6, 0, unassigned.ids)]
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_assign(self):
        self.ensure_one()
        if not self.user_ids:
            raise UserError(_("Veuillez sélectionner au moins un agent call center."))

        # Si aucun lead manuellement sélectionné, prendre tous les non affectés
        lines = self.line_ids or self.env['meta.campaign.line'].search([
            ('campaign_id', '=', self.campaign_id.id),
            ('affectation_status', '=', 'non_affecte'),
        ])
        if not lines:
            raise UserError(_("Aucun lead disponible à affecter pour cette campagne."))

        campaign = self.campaign_id
        canal_map = {
            'facebook': 'Facebook',
            'instagram': 'Instagram',
            'whatsapp': 'WhatsApp',
            'autre': 'Autre',
        }
        source_name = canal_map.get(campaign.canal, campaign.canal)

        # Récupérer ou créer la source UTM
        utm_source = self.env['utm.source'].search(
            [('name', '=', source_name)], limit=1)
        if not utm_source:
            utm_source = self.env['utm.source'].create({'name': source_name})

        # Récupérer ou créer le médium UTM
        utm_medium = self.env['utm.medium'].search(
            [('name', '=', 'Publicité Meta')], limit=1)
        if not utm_medium:
            utm_medium = self.env['utm.medium'].create({'name': 'Publicité Meta'})

        Lead = self.env['crm.lead']
        Partner = self.env['res.partner']
        leads_created = 0
        leads_reactivated = 0
        agent_counts = {user.id: 0 for user in self.user_ids}
        users = self.user_ids.sorted(lambda u: u.id)
        users_count = len(users)
        rr_index = 0

        for line in lines:
            if line.affectation_status == 'affecte':
                continue

            phone = Partner._normalize_phone(line.phone_number) if line.phone_number else False
            existing = Lead._ns_find_same_person([phone], line.email)
            submission_note = _(
                "Campagne : %(campaign)s — Annonce : %(ad)s — Formulaire : %(form)s — Plateforme : %(platform)s"
            ) % {
                'campaign': campaign.name,
                'ad': line.ad_name or '',
                'form': line.form_name or '',
                'platform': line.platform or '',
            }

            # R2 : même prospect (fiche non gagnée) → mise à jour de la fiche existante,
            # remise dans la file du jour, sans doublon.
            if existing and existing.won_status != 'won':
                existing._ns_reactivate('meta', submission_note)
                existing.sudo().meta_campaign_id = campaign.id
                line.write({
                    'affectation_status': 'affecte',
                    'crm_lead_id': existing.id,
                    'user_id': existing.user_id.id,
                })
                leads_reactivated += 1
                continue

            current_user = users[rr_index % users_count]
            rr_index += 1
            lead_vals = {
                'name': line.full_name or _('Lead Meta - %s') % campaign.name,
                'contact_name': line.full_name,
                'phone': phone,
                'email_from': line.email,
                'city': line.votre_ville,
                'user_id': current_user.id,
                'type': 'opportunity',
                'source_id': utm_source.id,
                'medium_id': utm_medium.id,
                'prospect_source': 'meta',
                'meta_campaign_id': campaign.id,
                'description': _("Lead importé depuis la campagne Meta.\n%s") % submission_note,
            }
            # Prospect déjà client (fiche gagnée) : nouvelle opportunité sur la même personne.
            if existing:
                lead_vals.update(
                    partner_id=existing.partner_id.id,
                    submission_count=existing.submission_count + 1,
                )
            crm_lead = Lead.with_context(
                default_campaign_id=False, ns_skip_dedup=True,
            ).create(lead_vals)

            line.write({
                'affectation_status': 'affecte',
                'crm_lead_id': crm_lead.id,
                'user_id': current_user.id,
            })
            agent_counts[current_user.id] += 1
            leads_created += 1

        summary = []
        for u in users:
            if agent_counts.get(u.id, 0):
                summary.append("%s: %s" % (u.name, agent_counts[u.id]))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Affectation terminée'),
                'message': _('%(created)d piste(s) créée(s) et affectée(s), %(reactivated)d prospect(s) existant(s) réactivé(s). %(detail)s') % {
                    'created': leads_created,
                    'reactivated': leads_reactivated,
                    'detail': ', '.join(summary),
                },
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
