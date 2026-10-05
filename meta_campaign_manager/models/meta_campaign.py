import base64
import csv
import io
from odoo import models, fields, api, _
from odoo.exceptions import UserError

from odoo.addons.nation_sportive.models.historique_prospection import QUALIFICATIONS

META_NO_PERMISSION_MARKER = 'facebook.com/business/help'


class MetaCampaign(models.Model):
    _name = 'meta.campaign'
    _description = 'Compagne publicitaire Meta'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(string='Nom', required=True, tracking=True)
    canal = fields.Selection([
        ('facebook', 'Facebook'),
        ('instagram', 'Instagram'),
        ('whatsapp', 'WhatsApp'),
        ('autre', 'Autre'),
    ], string='Canal', required=True, tracking=True)
    date = fields.Date(string='Date', required=True)
    marque = fields.Selection(
        [
            ('city_club', 'City Club'),
            ('ufc_gym', 'UFC Gym'),
            ('unique', 'Unique'),
        ],
        string="Marque", tracking=True)
    fichier = fields.Binary(string='Fichier CSV', attachment=True)
    fichier_name = fields.Char(string='Nom du fichier')
    statut = fields.Selection([
        ('brouillon', 'Brouillon'),
        ('actif', 'Actif'),
        ('cloture', 'Clôturé'),
    ], string='Statut', default='brouillon', tracking=True, required=True)
    line_ids = fields.One2many('meta.campaign.line', 'campaign_id', string='Lignes leads')

    # --- Compteurs leads (store=True, invalidés par changements sur les lignes) ---
    total_leads_count = fields.Integer(
        string='Total leads', compute='_compute_lead_counts', store=True)
    assigned_leads_count = fields.Integer(
        string='Leads affectés', compute='_compute_lead_counts', store=True)
    unassigned_leads_count = fields.Integer(
        string='Leads non affectés', compute='_compute_lead_counts', store=True)

    # --- Compteurs traitement & activités (store=False, toujours à jour) ---
    # Un compteur par qualification Call Center (dernière qualification de la piste)
    nouveau_count = fields.Integer(
        string='Nouveau / À contacter', compute='_compute_activity_counts')
    sans_reponse_count = fields.Integer(
        string='Sans réponse', compute='_compute_activity_counts')
    injoignable_count = fields.Integer(
        string='Injoignable / Messagerie', compute='_compute_activity_counts')
    faux_numero_count = fields.Integer(
        string='Faux numéro', compute='_compute_activity_counts')
    a_rappeler_count = fields.Integer(
        string='À rappeler', compute='_compute_activity_counts')
    non_interesse_count = fields.Integer(
        string='Non intéressé', compute='_compute_activity_counts')
    interesse_sans_rdv_count = fields.Integer(
        string='Intéressé - sans RDV', compute='_compute_activity_counts')
    rdv_pris_count = fields.Integer(
        string='RDV Club pris', compute='_compute_activity_counts')
    appels_count = fields.Integer(
        string='Appels', compute='_compute_activity_counts')
    visites_count = fields.Integer(
        string='Visites', compute='_compute_activity_counts')
    rdv_count = fields.Integer(
        string='Rendez-vous', compute='_compute_activity_counts')
    converti_count = fields.Integer(
        string='Convertis (Gagnés)', compute='_compute_activity_counts')
    perdu_count = fields.Integer(
        string='Perdus', compute='_compute_activity_counts')

    @api.depends('line_ids', 'line_ids.affectation_status')
    def _compute_lead_counts(self):
        for campaign in self:
            lines = campaign.line_ids
            campaign.total_leads_count = len(lines)
            campaign.assigned_leads_count = len(
                lines.filtered(lambda l: l.affectation_status == 'affecte'))
            campaign.unassigned_leads_count = len(
                lines.filtered(lambda l: l.affectation_status == 'non_affecte'))

    def _compute_activity_counts(self):
        for campaign in self:
            leads = campaign.line_ids.mapped('crm_lead_id')
            for qualification, _label in QUALIFICATIONS:
                campaign[f'{qualification}_count'] = len(
                    leads.filtered(lambda l: l.last_qualification == qualification))
            crm_lead_ids = leads.ids
            if not crm_lead_ids:
                campaign.appels_count = 0
                campaign.visites_count = 0
                campaign.rdv_count = 0
                campaign.converti_count = 0
                campaign.perdu_count = 0
                continue

            historiques = self.env['historique.prospection'].search([
                ('lead_id', 'in', crm_lead_ids),
            ])
            campaign.appels_count = len(
                historiques.filtered(lambda h: h.action == 'appel'))
            campaign.visites_count = len(
                historiques.filtered(lambda h: h.action == 'visite'))
            campaign.rdv_count = len(
                historiques.filtered(lambda h: h.action == 'rendez_vous'))

            # Convertis / Perdus — recherche avec active_test=False pour inclure les archivés
            leads = self.env['crm.lead'].with_context(active_test=False).search([
                ('id', 'in', crm_lead_ids),
            ])
            # Converti = un paiement a été créé (rapproché) sur une facture liée à une
            # commande de ce lead. Ne dépend pas du passage manuel de l'opportunité en
            # "Gagné" (won_status), qui n'est pas systématique — notamment pour les leads
            # Call Center dont l'inscription est confirmée en caisse, pas dans le CRM.
            leads_with_payment = leads.filtered(
                lambda l: l.order_ids.invoice_ids.reconciled_payment_ids
            )
            campaign.converti_count = len(leads_with_payment)
            campaign.perdu_count = len(leads.filtered(
                lambda l: l.won_status == 'lost' and l not in leads_with_payment))

    def action_import_csv(self):
        self.ensure_one()
        if not self.fichier:
            raise UserError(_("Veuillez d'abord uploader un fichier CSV."))

        csv_data = base64.b64decode(self.fichier)

        # Détection de l'encodage par le BOM
        if csv_data[:2] in (b'\xff\xfe', b'\xfe\xff'):
            csv_text = csv_data.decode('utf-16')
        elif csv_data[:3] == b'\xef\xbb\xbf':
            csv_text = csv_data.decode('utf-8-sig')
        else:
            try:
                csv_text = csv_data.decode('utf-8')
            except UnicodeDecodeError:
                csv_text = csv_data.decode('latin-1')

        csv_text = csv_text.replace('\r\n', '\n').replace('\r', '\n')

        first_line = csv_text.split('\n')[0] if csv_text else ''
        delimiter = '\t' if '\t' in first_line else ','

        reader = csv.DictReader(io.StringIO(csv_text), delimiter=delimiter)

        existing_meta_ids = set(self.line_ids.mapped('meta_lead_id'))

        created = 0
        skipped = 0
        lines_to_create = []

        def val(key):
            value = (row.get(key) or '').strip()
            # Export Meta fait sans accès au compte publicitaire : le nom d'annonce /
            # campagne est remplacé par un message d'erreur contenant ce lien d'aide.
            return '' if META_NO_PERMISSION_MARKER in value else value

        for row in reader:
            meta_lead_id = row.get('id', '').strip()
            if meta_lead_id in existing_meta_ids:
                skipped += 1
                continue

            is_organic_raw = row.get('is_organic', '').strip().lower()
            is_organic = is_organic_raw in ('1', 'true', 'yes', 'oui')

            created_time = False
            created_time_raw = row.get('created_time', '').strip()
            if created_time_raw:
                for fmt in ('%Y-%m-%dT%H:%M:%S+%f', '%Y-%m-%d %H:%M:%S',
                            '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d'):
                    try:
                        from datetime import datetime
                        created_time = datetime.strptime(
                            created_time_raw[:19], fmt[:len(created_time_raw[:19])])
                        break
                    except ValueError:
                        continue

            lines_to_create.append({
                'campaign_id': self.id,
                'meta_lead_id': meta_lead_id,
                'created_time': created_time,
                'ad_id': val('ad_id'),
                'ad_name': val('ad_name'),
                'adset_id': val('adset_id'),
                'adset_name': val('adset_name'),
                'meta_campaign_id': val('campaign_id'),
                'campaign_name': val('campaign_name'),
                'form_id': val('form_id'),
                'form_name': val('form_name'),
                'is_organic': is_organic,
                'platform': val('platform'),
                'votre_ville': val('votre_ville'),
                'full_name': val('full_name'),
                'phone_number': val('phone_number'),
                'email': val('email'),
                'lead_status': val('lead_status'),
            })
            existing_meta_ids.add(meta_lead_id)
            created += 1

        if lines_to_create:
            self.env['meta.campaign.line'].create(lines_to_create)

        msg = _("%d leads importés avec succès.") % created
        if skipped:
            msg += _(" %d doublon(s) ignoré(s).") % skipped
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import terminé'),
                'message': msg,
                'type': 'success',
                'sticky': False,
            },
        }

    def action_open_assignment_wizard(self):
        self.ensure_one()
        unassigned = self.line_ids.filtered(
            lambda l: l.affectation_status == 'non_affecte')
        if not unassigned:
            raise UserError(_("Tous les leads de cette campagne sont déjà affectés."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Affecter les leads'),
            'res_model': 'meta.lead.assignment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_campaign_id': self.id,
            },
        }

    def action_cancel_assignments(self):
        self.ensure_one()
        if not self.env.user.has_group('nation_sportive.group_meta_campaign_manager'):
            raise UserError(_("Accès refusé : réservé aux responsables campagnes Meta."))
        assigned = self.line_ids.filtered(
            lambda l: l.affectation_status == 'affecte')
        if not assigned:
            raise UserError(_("Aucun lead affecté à annuler."))
        assigned.action_unassign()

    def action_set_actif(self):
        self.write({'statut': 'actif'})

    def action_set_cloture(self):
        self.write({'statut': 'cloture'})

    def action_set_brouillon(self):
        self.write({'statut': 'brouillon'})
