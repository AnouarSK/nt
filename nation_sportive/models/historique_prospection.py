from datetime import timedelta

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

CALL_ACTIONS = ('appel', 'email', 'sms')

QUALIFICATIONS = [
    ('nouveau', 'Nouveau / À contacter'),
    ('sans_reponse', 'Sans réponse'),
    ('injoignable', 'Injoignable / Messagerie'),
    ('faux_numero', 'Faux numéro'),
    ('a_rappeler', 'À rappeler'),
    ('non_interesse', 'Non intéressé'),
    ('interesse_sans_rdv', 'Intéressé - sans RDV'),
    ('rdv_pris', 'RDV Club pris'),
]

# L'état historique (Abouti / Non abouti / VNI / À réaliser) est conservé et déduit
# automatiquement : les compteurs des campagnes Meta reposent dessus.
QUALIFICATION_ETAT = {
    'nouveau': 'brouillon',
    'sans_reponse': 'annule',
    'injoignable': 'annule',
    'faux_numero': 'annule',
    'a_rappeler': 'realise',
    'non_interesse': 'realise',
    'interesse_sans_rdv': 'realise',
    'rdv_pris': 'realise',
}

RDV_STATUS = [
    ('planifie', 'Planifié'),
    ('no_show', 'No Show'),
    ('vni', 'VNI'),
    ('inscrit', 'Inscrit'),
    ('reporte', 'Reporté'),
    ('annule', 'Annulé'),
]

RDV_STATUS_ETAT = {
    'planifie': 'brouillon',
    'inscrit': 'realise',
    'vni': 'vni',
    'no_show': 'annule',
    'reporte': 'annule',
    'annule': 'annule',
}

# Qualifications qui clôturent la piste (perdue) avec le motif correspondant.
LOST_QUALIFICATIONS = {
    'faux_numero': 'nation_sportive.lost_reason_faux_numero',
    'non_interesse': 'nation_sportive.lost_reason_non_interesse',
}

# Qualifications après lesquelles aucune relance n'a de sens (piste close, ou la suite
# est le rendez-vous lui-même).
NO_RELANCE_QUALIFICATIONS = ('faux_numero', 'non_interesse', 'rdv_pris')

ACTION_ACTIVITY_TYPE = {
    'appel': 'mail.mail_activity_data_call',
    'email': 'mail.mail_activity_data_email',
    'rendez_vous': 'mail.mail_activity_data_meeting',
    'visite': 'mail.mail_activity_data_todo',
    'sms': 'mail.mail_activity_data_todo',
}

TELECONSEILLER_GROUPS = (
    'nation_sportive.group_nation_sportive_teleconseiller',
    'nation_sportive.group_nation_sportive_superviseur_call_center',
)

SUPERVISOR_GROUPS = (
    'nation_sportive.group_nation_sportive_superviseur_call_center',
    'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations',
)

PRIORITY_DAYS = 15


def ns_is_supervisor(env):
    return env.su or any(env.user.has_group(g) for g in SUPERVISOR_GROUPS)


class HistoriqueProspection(models.Model):
    _name = 'historique.prospection'
    _description = 'Historique de prospection'
    _order = 'date_visite desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    legacy_id = fields.Integer('ID source (migration)', copy=False, index=True)

    _sql_constraints = [
        ('unique_legacy_id', 'UNIQUE(legacy_id)', ''),
    ]
    lead_id = fields.Many2one('crm.lead', string='Opportunité', required=False, ondelete='cascade', index=True)
    partner_id = fields.Many2one('res.partner', string='Membre', required=False, ondelete='cascade', index=True)
    date_visite = fields.Datetime(string='Date', required=True, default=fields.Datetime.now)
    notes = fields.Text(string='Notes', required=False)
    company_id = fields.Many2one('res.company', string='Club', store=True)
    action = fields.Selection([
        ('visite', 'Visite'), ('appel', 'Appel'), ('email', 'Email'),
        ('sms', 'SMS'), ('rendez_vous', 'Rendez-vous'),
    ], string='Action', tracking=True)
    date_prochain_action = fields.Datetime(
        string='Prochaine relance / Date RDV',
        tracking=True,
        help="Appel : date et heure de la prochaine relance. Rendez-vous : date et heure du RDV.",
    )
    etat = fields.Selection([
        ('brouillon', 'A Réaliser'), ('realise', 'Abouti'),
        ('annule', 'Non Abouti'), ('vni', 'VNI'),
    ], string='État', default='brouillon', tracking=True)
    statut_supp = fields.Selection([
        ('ne_repond_pas', 'Ne répond pas / messagerie'),
        ('non_abouti_faux_numero', 'Non abouti (faux numéro)'),
    ], string='Statut supplémentaire (ancien)')

    qualification = fields.Selection(QUALIFICATIONS, string='Qualification', tracking=True, index=True)
    pris_par_id = fields.Many2one(
        'res.users', string='Pris par', default=lambda self: self.env.user,
        tracking=True, index=True,
        help="Utilisateur ayant réellement réalisé l'action ou fixé le rendez-vous.",
    )
    relance_ouverte = fields.Boolean(
        string='Relance en attente', copy=False, index=True,
        help="Une relance est planifiée sur cette ligne et n'a pas encore été traitée.",
    )
    activity_id = fields.Many2one('mail.activity', string='Activité liée', copy=False, ondelete='set null')

    # --- Rendez-vous Club (action = rendez_vous) ---
    rdv_type = fields.Selection([
        ('prospect', 'Prospect'),
        ('reabonnement', 'Réabonnement'),
        ('autre', 'Autre'),
    ], string='Type / motif RDV', tracking=True)
    rdv_origine = fields.Selection([
        ('call_center', 'Call Center'),
        ('club', 'Club'),
        ('reabonnement', 'Réabonnement'),
        ('autre', 'Autre'),
    ], string='Origine RDV', tracking=True)
    rdv_status = fields.Selection(RDV_STATUS, string='Statut RDV', tracking=True, index=True)
    commercial_club_id = fields.Many2one(
        'res.users', string='Commercial club', tracking=True,
        help="Commercial qui reçoit / traite la visite au club.",
    )
    visite_honoree = fields.Boolean(string='Visite honorée', compute='_compute_visite_honoree', store=True)
    sale_order_id = fields.Many2one('sale.order', string='Vente liée', copy=False, ondelete='set null', tracking=True)
    vendeur_id = fields.Many2one(related='sale_order_id.user_id', string='Commercial vendeur', store=True)
    rdv_reporte_from_id = fields.Many2one(
        'historique.prospection', string='RDV reporté d\'origine', copy=False, ondelete='set null')
    lead_prospect_source = fields.Selection(
        related='lead_id.prospect_source', string='Source du prospect', store=True)

    can_edit_owner = fields.Boolean(compute='_compute_can_edit_owner')

    @api.depends('rdv_status')
    def _compute_visite_honoree(self):
        for rec in self:
            rec.visite_honoree = rec.rdv_status in ('vni', 'inscrit')

    def _compute_can_edit_owner(self):
        value = ns_is_supervisor(self.env)
        for rec in self:
            rec.can_edit_owner = value

    @api.constrains('lead_id', 'partner_id')
    def _check_link(self):
        for rec in self:
            if not rec.lead_id and not rec.partner_id:
                raise ValidationError(_("Un historique doit être lié à une opportunité ou à un membre."))

    @api.constrains('qualification', 'date_prochain_action')
    def _check_a_rappeler(self):
        for rec in self:
            if rec.qualification == 'a_rappeler' and not rec.date_prochain_action:
                raise ValidationError(_("« À rappeler » : la date et l'heure de la prochaine relance sont obligatoires."))

    @api.constrains('action', 'rdv_status', 'company_id', 'date_prochain_action')
    def _check_rdv(self):
        for rec in self:
            if rec.action == 'rendez_vous' and rec.rdv_status == 'planifie':
                if not rec.company_id:
                    raise ValidationError(_("Le club du rendez-vous est obligatoire."))
                if not rec.date_prochain_action:
                    raise ValidationError(_("La date et l'heure du rendez-vous sont obligatoires."))
            if rec.action == 'visite' and rec.rdv_status not in (False, 'vni', 'inscrit'):
                raise ValidationError(_("Une visite sans RDV ne peut être que « VNI » ou « Inscrit »."))

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.model
    def _ns_fill_etat(self, vals):
        if 'etat' in vals:
            return
        if vals.get('rdv_status'):
            vals['etat'] = RDV_STATUS_ETAT[vals['rdv_status']]
        elif vals.get('qualification'):
            vals['etat'] = QUALIFICATION_ETAT[vals['qualification']]

    @api.model_create_multi
    def create(self, vals_list):
        supervisor = ns_is_supervisor(self.env)
        for vals in vals_list:
            if not supervisor or not vals.get('pris_par_id'):
                vals['pris_par_id'] = self.env.user.id
            if vals.get('action') == 'rendez_vous' and not vals.get('rdv_status') and not vals.get('legacy_id'):
                vals['rdv_status'] = 'planifie'
            self._ns_fill_etat(vals)
        return super().create(vals_list)

    def write(self, vals):
        if 'pris_par_id' in vals and not ns_is_supervisor(self.env):
            if any(rec.pris_par_id.id != vals['pris_par_id'] for rec in self):
                raise AccessError(_("Seule une superviseure peut modifier « Pris par »."))
        if 'rdv_status' in vals or 'qualification' in vals:
            self._ns_fill_etat(vals)
        return super().write(vals)

    # ------------------------------------------------------------------
    # Enregistrement d'une action (point d'entrée des assistants)
    # ------------------------------------------------------------------

    def _ns_target(self):
        self.ensure_one()
        return self.lead_id or self.partner_id

    @api.model
    def ns_register_action(self, vals, source_line=None, rdv_vals=None):
        """Enregistre une action de prospection :
        - clôt les relances en attente du même prospect / membre (activités marquées faites) ;
        - qualifie la ligne planifiée d'origine (ancienne ligne « À réaliser ») ou crée une
          nouvelle ligne — chaque tentative reste ainsi visible dans l'historique ;
        - crée relance / rendez-vous et leurs activités liées, et trace dans le chatter."""
        if vals.get('lead_id'):
            target_domain = [('lead_id', '=', vals['lead_id'])]
        else:
            target_domain = [('partner_id', '=', vals['partner_id'])]
        self.search(target_domain + [('relance_ouverte', '=', True)])._ns_close_activity(_("Traité"))
        if source_line:
            source_line._ns_close_activity(_("Traité"))

        if (source_line and not source_line.qualification and source_line.etat == 'brouillon'
                and source_line.action in CALL_ACTIONS):
            source_line.write(dict(vals, date_visite=fields.Datetime.now()))
            line = source_line
        else:
            line = self.create(vals)
        line._ns_after_register()

        if rdv_vals:
            rdv = self.create(dict(
                rdv_vals,
                lead_id=vals.get('lead_id'),
                partner_id=vals.get('partner_id'),
                action='rendez_vous',
            ))
            rdv._ns_after_register()
        return line

    def _ns_after_register(self):
        self.ensure_one()
        if self.action == 'rendez_vous':
            if self.rdv_status == 'planifie' and self.date_prochain_action:
                self._ns_schedule_activity(_("Rendez-vous club"), self.commercial_club_id or self.pris_par_id)
            self._ns_update_priority()
        elif self.date_prochain_action and self.qualification not in NO_RELANCE_QUALIFICATIONS:
            self.relance_ouverte = True
            self._ns_schedule_activity(_("Relance"), self.pris_par_id)

        if self.lead_id and self.qualification:
            lead = self.lead_id.sudo()
            lead.last_qualification = self.qualification
            if self.qualification in LOST_QUALIFICATIONS and lead.active:
                reason = self.env.ref(LOST_QUALIFICATIONS[self.qualification], raise_if_not_found=False)
                lead.action_set_lost(lost_reason_id=reason.id if reason else False)

        title = _("Rendez-vous enregistré") if self.action == 'rendez_vous' else _("Visite commerciale enregistrée")
        self._ns_post_summary(title)

    def _ns_local_dt(self, value):
        return fields.Datetime.context_timestamp(self, value) if value else value

    def _ns_schedule_activity(self, summary, user):
        self.ensure_one()
        target = self._ns_target()
        when = self._ns_local_dt(self.date_prochain_action)
        user = user if user and user.active else self.env.user
        activity = target.sudo().activity_schedule(
            ACTION_ACTIVITY_TYPE.get(self.action, 'mail.mail_activity_data_todo'),
            date_deadline=when.date(),
            summary="%s %s" % (summary, when.strftime('%H:%M')),
            note=self.notes or '',
            user_id=user.id,
        )
        self.activity_id = activity.id

    def _ns_close_activity(self, feedback):
        for rec in self:
            activity = rec.activity_id
            rec.sudo().write({'relance_ouverte': False, 'activity_id': False})
            if activity.exists():
                activity.sudo().action_feedback(feedback=feedback)

    def _ns_update_priority(self):
        """R6 : le premier téléconseiller ayant fixé un RDV reste prioritaire pendant
        15 jours à compter de la date de ce RDV ; un RDV pris par un autre pendant cette
        période ne remplace pas l'attribution."""
        self.ensure_one()
        lead = self.lead_id.sudo()
        user = self.pris_par_id
        if not lead or not self.date_prochain_action or not user:
            return
        if not any(user.has_group(g) for g in TELECONSEILLER_GROUPS):
            return
        if lead.priority_user_id and lead.priority_end_date and lead.priority_end_date >= fields.Datetime.now():
            return
        lead.write({
            'priority_user_id': user.id,
            'priority_end_date': self.date_prochain_action + timedelta(days=PRIORITY_DAYS),
        })

    def _ns_apporteur(self, at_date):
        self.ensure_one()
        lead = self.lead_id
        if lead.priority_user_id and lead.priority_end_date and at_date and lead.priority_end_date >= at_date:
            return lead.priority_user_id
        return self.pris_par_id

    def _ns_post_summary(self, title):
        self.ensure_one()
        labels = {
            'action': dict(self._fields['action'].selection),
            'qualification': dict(QUALIFICATIONS),
            'rdv_status': dict(RDV_STATUS),
        }
        lines = [Markup("<b>%s</b>") % title]
        if self.action:
            lines.append(Markup("Action : ") + escape(labels['action'].get(self.action, self.action)))
        if self.company_id:
            lines.append(Markup("Club : ") + escape(self.company_id.name))
        if self.qualification:
            lines.append(Markup("Qualification : ") + escape(labels['qualification'][self.qualification]))
        if self.rdv_status:
            lines.append(Markup("Statut RDV : ") + escape(labels['rdv_status'][self.rdv_status]))
        if self.date_prochain_action:
            label = "Date RDV : " if self.action == 'rendez_vous' else "Prochaine relance : "
            lines.append(Markup(label) + escape(self._ns_local_dt(self.date_prochain_action).strftime('%d/%m/%Y %H:%M')))
        if self.pris_par_id:
            lines.append(Markup("Par : ") + escape(self.pris_par_id.name))
        if self.notes:
            lines.append(Markup("Notes : ") + escape(self.notes))
        self._ns_target().sudo().message_post(body=Markup("<br/>").join(lines))

    # ------------------------------------------------------------------
    # Boutons
    # ------------------------------------------------------------------

    def action_qualifier(self):
        self.ensure_one()
        if self.lead_id:
            wizard_model, active_model, active_id = 'wizard.visite.commerciale', 'crm.lead', self.lead_id.id
        else:
            wizard_model, active_model, active_id = 'wizard.visite.membre', 'res.partner', self.partner_id.id
        return {
            'type': 'ir.actions.act_window',
            'name': _("Qualifier"),
            'res_model': wizard_model,
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_model': active_model,
                'active_id': active_id,
                'default_source_line_id': self.id,
                'default_action': self.action if self.action in CALL_ACTIONS else 'appel',
                'default_company_id': self.company_id.id,
            },
        }

    def _ns_set_rdv_status(self, status):
        for rec in self:
            if rec.action != 'rendez_vous':
                raise UserError(_("Cette action ne concerne que les rendez-vous."))
            vals = {'rdv_status': status}
            if status in ('no_show', 'vni', 'inscrit') and not rec.commercial_club_id:
                vals['commercial_club_id'] = self.env.user.id
            rec.write(vals)
            rec._ns_close_activity(dict(RDV_STATUS)[status])
            rec._ns_post_summary(_("Rendez-vous : statut mis à jour"))
        return True

    def action_rdv_no_show(self):
        return self._ns_set_rdv_status('no_show')

    def action_rdv_vni(self):
        return self._ns_set_rdv_status('vni')

    def action_rdv_inscrit(self):
        return self._ns_set_rdv_status('inscrit')

    def action_rdv_annule(self):
        return self._ns_set_rdv_status('annule')

    def action_rdv_reporter(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Reporter le rendez-vous"),
            'res_model': 'wizard.rdv.reporter',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_rdv_id': self.id},
        }

    def action_creer_vente(self):
        """R7 / R10 : la vente utilise la fiche existante de la personne et le RDV
        d'origine est lié automatiquement à la commande."""
        self.ensure_one()
        partner = self.partner_id
        lead = self.lead_id.sudo()
        if not partner and lead:
            partner = lead.partner_id or lead._ns_find_existing_partner()
            if partner and not lead.partner_id:
                lead.partner_id = partner.id
            if not partner:
                lead._handle_partner_assignment(create_missing=True)
                partner = lead.partner_id
        context = {
            'default_partner_id': partner.id,
            'default_rdv_id': self.id,
            'default_company_id': self.company_id.id,
        }
        if lead:
            context['default_opportunity_id'] = lead.id
        return {
            'type': 'ir.actions.act_window',
            'name': _("Nouvelle vente"),
            'res_model': 'sale.order',
            'view_mode': 'form',
            'target': 'current',
            'context': context,
        }

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------

    @api.model
    def _cron_rdv_a_statuer(self):
        """R11 : un RDV dont la date est passée doit être statué. Si son activité n'est
        plus ouverte, on en recrée une « RDV à statuer » pour le commercial club (à défaut
        la personne qui a pris le RDV)."""
        lines = self.search([
            ('action', '=', 'rendez_vous'),
            ('rdv_status', '=', 'planifie'),
            ('date_prochain_action', '<', fields.Datetime.now()),
            ('activity_id', '=', False),
        ])
        today = fields.Date.context_today(self)
        for line in lines:
            target = line._ns_target()
            user = next((u for u in (line.commercial_club_id, line.pris_par_id, line.create_uid) if u and u.active), None)
            if not target or not user:
                continue
            activity = target.sudo().activity_schedule(
                'mail.mail_activity_data_todo',
                date_deadline=today,
                summary=_("RDV à statuer"),
                note=_("Le rendez-vous du %s doit être statué : No Show, VNI, Inscrit, Reporté ou Annulé.")
                % line._ns_local_dt(line.date_prochain_action).strftime('%d/%m/%Y %H:%M'),
                user_id=user.id,
            )
            line.activity_id = activity.id
