import unicodedata

from markupsafe import Markup, escape

from odoo import _, api, fields, models, tools
from odoo.exceptions import RedirectWarning, UserError, ValidationError

from .historique_prospection import QUALIFICATIONS

PROSPECT_SOURCES = [
    ('meta', 'Meta'),
    ('appel_entrant', 'Appel entrant'),
    ('organique', 'Organique'),
    ('recommandation', 'Recommandation'),
    ('walk_in', 'Walk-in club'),
    ('reabonnement', 'Réabonnement'),
    ('autre', 'Autre'),
]

class CrmLead(models.Model):
    _inherit = 'crm.lead'

    legacy_id = fields.Integer('ID source (migration)', copy=False, index=True)

    _sql_constraints = [
        ('unique_legacy_id', 'UNIQUE(legacy_id)', ''),
    ]
    
    # Suppression du required=True défini par bi_partner_firstname_lastname
    # L'obligation est gérée uniquement dans la vue XML
    first_name = fields.Char("Prénom", required=False)
    last_name = fields.Char("Nom", required=False)

    birth_date = fields.Date("Date de naissance")
    civilite = fields.Selection([('mr', 'Monsieur'), ('mme', 'Madame')], "Civilité")
    acquisition_source = fields.Many2one("acquisition.source", "Source d'acquisition")
    interests = fields.Many2many("sport.interest", string="Centres d'intérêt", required=True)
    cin = fields.Char("CIN", help="Carte d'Identité Nationale")
    phone = fields.Char("Téléphone")
    sans_telephone = fields.Boolean(
        "Pas de téléphone",
        default=False,
        help="Cocher si le prospect n'a pas de numéro (ex : enfant, membre de famille).",
    )
    city = fields.Char("Ville")
    historique_prospection_ids = fields.One2many('historique.prospection', 'lead_id', string='Historique de prospection')
    # statut_marital = fields.Selection([('celibataire', 'Célibataire'), ('marie', 'Marié'), ('veuf', 'Veuf'), ('divorce', 'Divorcé')], "Statut marital")
    # nombre_enfants = fields.Integer("Nombre d'enfant(s)")
    telephone_secondaire = fields.Char("Téléphone secondaire")

    prospect_source = fields.Selection(
        PROSPECT_SOURCES, string="Source du prospect", required=True, default='autre',
        tracking=True, index=True,
        help="Source de la dernière entrée du prospect (l'historique des changements est dans le chatter).",
    )
    submission_count = fields.Integer(
        "Nb soumissions / réactivations", default=1, readonly=True, copy=False,
        help="Incrémenté à chaque nouvelle soumission (Meta) ou réactivation du même prospect.",
    )
    last_entry_date = fields.Datetime(
        "Dernière entrée / réactivation", default=fields.Datetime.now, readonly=True,
        copy=False, index=True,
    )
    last_qualification = fields.Selection(
        QUALIFICATIONS, string="Dernière qualification Call Center", default='nouveau',
        readonly=True, copy=False, tracking=True, index=True,
    )
    next_followup_date = fields.Datetime(
        "Prochaine relance", compute='_compute_next_followup_date', store=True, index=True,
    )
    priority_user_id = fields.Many2one(
        'res.users', string="Téléconseiller prioritaire", readonly=True, copy=False, tracking=True,
        help="Premier téléconseiller ayant pris un RDV, prioritaire pendant 15 jours.",
    )
    priority_end_date = fields.Datetime("Fin de priorité", readonly=True, copy=False)
    rdv_ids = fields.One2many(
        'historique.prospection', 'lead_id', string="Rendez-vous",
        domain=[('action', '=', 'rendez_vous')],
    )
    ns_personne_differente = fields.Boolean(
        "Personne différente", copy=False,
        help="À cocher si une fiche existe déjà avec ce téléphone / e-mail mais qu'il s'agit "
             "d'une autre personne (ex : enfant utilisant le numéro d'un parent).",
    )
    ns_doublon_justification = fields.Text("Justification (personne différente)", copy=False)

    @api.depends('historique_prospection_ids.relance_ouverte', 'historique_prospection_ids.date_prochain_action')
    def _compute_next_followup_date(self):
        for lead in self:
            dates = lead.historique_prospection_ids.filtered('relance_ouverte').mapped('date_prochain_action')
            lead.next_followup_date = min(dates) if dates else False

    @api.constrains('phone', 'sans_telephone')
    def _check_phone_required(self):
        for rec in self:
            if not rec.sans_telephone and not rec.phone:
                raise ValidationError(
                    "Le téléphone est obligatoire. "
                    "Cochez « Pas de téléphone » si le prospect n'en a pas."
                )
    
    def _prepare_customer_values(self, partner_name, is_company=False, parent_id=False):
        """Surcharge pour copier birth_date, civilite, acquisition_source, interests, cin et city vers le partenaire."""
        res = super()._prepare_customer_values(partner_name, is_company=is_company, parent_id=parent_id)
        if not is_company:
            res.update({
                'birth_date': self.birth_date if self.birth_date else False,
                'civilite': self.civilite if self.civilite else False,
                'acquisition_source_id': self.acquisition_source.id if self.acquisition_source else False,
                'interest_ids': [(6, 0, self.interests.ids)],
                'cin': self.cin or False,
                'city': self.city or False,
                'telephone_secondaire': self.telephone_secondaire or False,
                'ns_club_id': self.company_id.id if self.company_id else self.env.company.id,
            })
        return res

    def _apply_lead_normalizations(self, vals):
        Partner = self.env['res.partner']
        if vals.get('phone'):
            vals['phone'] = Partner._normalize_phone(vals['phone'])
        if vals.get('telephone_secondaire'):
            vals['telephone_secondaire'] = Partner._normalize_phone(vals['telephone_secondaire'])
        if vals.get('city'):
            vals['city'] = Partner._normalize_city(vals['city'])

    # ------------------------------------------------------------------
    # Anti-doublon (R1) et réactivation (R2)
    # ------------------------------------------------------------------

    @api.model
    def _ns_find_same_person(self, phones, email):
        """Fiche prospect (y compris archivée / perdue) ayant le même téléphone ou e-mail."""
        Partner = self.env['res.partner']
        phones = list({Partner._normalize_phone(p) for p in phones if p})
        email = tools.email_normalize(email) if email else False
        domain = []
        if phones:
            domain = ['|', ('phone', 'in', phones), ('telephone_secondaire', 'in', phones)]
        if email:
            domain = ['|'] + domain + [('email_normalized', '=', email)] if domain else [('email_normalized', '=', email)]
        if not domain:
            return self.browse()
        return self.sudo().with_context(active_test=False).search(
            domain, order='active desc, create_date desc', limit=1)

    def _ns_find_existing_partner(self):
        """R7 : contact déjà existant pour cette personne (même téléphone ou e-mail ET
        même nom — un téléphone partagé en famille ne suffit pas)."""
        self.ensure_one()
        Partner = self.env['res.partner'].sudo()
        domain = []
        if self.phone:
            domain = [('phone', '=', Partner._normalize_phone(self.phone))]
        if self.email_normalized:
            domain = (['|'] + domain if domain else []) + [('email_normalized', '=', self.email_normalized)]
        if not domain:
            return Partner
        full_name = ' '.join(n for n in (self.first_name, self.last_name) if n)
        name = ' '.join((full_name or self.name or '').lower().split())
        for partner in Partner.search(domain + [('is_company', '=', False)], limit=20):
            if ' '.join((partner.name or '').lower().split()) == name:
                return partner
        return Partner

    # ------------------------------------------------------------------
    # Rattachement automatique à un client existant (CIN / téléphone)
    # ------------------------------------------------------------------

    @staticmethod
    def _ns_name_key(name):
        """Nom comparable : sans accents, sans casse, ordre des mots ignoré
        (« ALAMI Mohamed » == « Mohamed Alami »)."""
        name = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode()
        return frozenset(name.lower().split())

    def _ns_match_customer(self):
        """Client existant correspondant à la piste.
        Retourne (partenaire, motif, autres_candidats) :
        - CIN identique : rattachement direct (identifiant unique de la personne) ;
        - téléphone identique : rattachement au client de même nom en priorité, sinon au
          premier trouvé ; les autres fiches au même numéro (famille) sont renvoyées dans
          autres_candidats pour que l'agent puisse corriger le contact."""
        self.ensure_one()
        Partner = self.env['res.partner'].sudo()
        # Personnes physiques uniquement, hors comptes du personnel (utilisateurs internes)
        base = [('is_company', '=', False), '|', ('user_ids', '=', False), ('user_ids.share', '=', True)]
        cin = Partner._normalize_cin(self.cin)
        if cin:
            partner = Partner.search(base + [('cin', '=', cin)], limit=1)
            if partner:
                return partner, _("CIN"), Partner
        phones = list({Partner._normalize_phone(p) for p in (self.phone, self.telephone_secondaire) if p})
        if not phones:
            return Partner, False, Partner
        candidates = Partner.search(
            base + ['|', ('phone', 'in', phones), ('telephone_secondaire', 'in', phones)], limit=20)
        if not candidates:
            return Partner, False, Partner
        lead_name = ' '.join(n for n in (self.first_name, self.last_name) if n) or self.contact_name
        lead_key = self._ns_name_key(lead_name)
        same_name = candidates.filtered(lambda p: lead_key and self._ns_name_key(p.name) == lead_key)
        partner = same_name[:1] or candidates[:1]
        return partner, _("téléphone"), candidates - partner

    def _ns_customer_link_values(self, partner):
        """Valeurs pour rattacher la piste au client : le contact + les informations
        connues du client sur les champs encore vides de la piste. Si le téléphone saisi
        diffère de celui du client, il est conservé en téléphone secondaire (la fiche
        client garde son numéro, rien n'est perdu)."""
        self.ensure_one()
        Partner = self.env['res.partner']
        vals = {'partner_id': partner.id}
        for fname in ('first_name', 'last_name', 'birth_date', 'civilite', 'cin', 'city'):
            if not self[fname] and partner[fname]:
                vals[fname] = partner[fname]
        if not self.interests and partner.interest_ids:
            vals['interests'] = [(6, 0, partner.interest_ids.ids)]
        typed = Partner._normalize_phone(self.phone) if self.phone else False
        if partner.phone and typed and typed != Partner._normalize_phone(partner.phone):
            vals['phone'] = partner.phone
            if not self.telephone_secondaire:
                vals['telephone_secondaire'] = typed
        # Sans cela, l'inverse standard d'Odoo écraserait l'e-mail du client par celui de la piste
        if partner.email and self.email_from != partner.email:
            vals['email_from'] = partner.email
        return vals

    @api.onchange('cin', 'phone', 'telephone_secondaire')
    def _onchange_ns_link_existing_customer(self):
        """Saisie d'une piste par un téléconseiller / commercial : dès que le CIN ou le
        téléphone correspond à un client existant, la piste est rattachée à ce contact."""
        if self.partner_id:
            return
        partner, reason, others = self._ns_match_customer()
        if not partner:
            return
        self.update(self._ns_customer_link_values(partner))
        message = _("Piste rattachée au contact « %(name)s » (même %(reason)s).",
                    name=partner.name, reason=reason)
        if others:
            message += " " + _("Ce numéro est aussi utilisé par : %(names)s — corrigez le champ "
                               "Contact s'il s'agit d'une autre personne.",
                               names=', '.join(others.mapped('name')))
        return {'warning': {
            'type': 'notification',
            'title': _("Client existant trouvé"),
            'message': message,
        }}

    def _ns_link_existing_customers(self):
        """Même rattachement côté serveur, pour les pistes créées hors formulaire
        (import Meta, assistants...)."""
        for lead in self.filtered(lambda l: not l.partner_id):
            partner, reason, _others = lead._ns_match_customer()
            if partner:
                lead.write(lead._ns_customer_link_values(partner))
                lead.message_post(body=_("Piste rattachée automatiquement au client existant "
                                         "« %(name)s » (même %(reason)s).",
                                         name=partner.name, reason=reason))

    @api.model
    def _ns_check_duplicate(self, vals):
        if vals.get('ns_personne_differente'):
            if not (vals.get('ns_doublon_justification') or '').strip():
                raise UserError(_("Indiquez pourquoi il s'agit d'une personne différente."))
            return
        existing = self._ns_find_same_person(
            [vals.get('phone'), vals.get('telephone_secondaire')], vals.get('email_from'))
        if not existing:
            return
        state = _("archivée / perdue") if not existing.active else _("active")
        message = _(
            "Une fiche existe déjà pour ce téléphone / e-mail : « %(name)s » (%(state)s, club %(club)s, "
            "agent %(agent)s).\nOuvrez-la (et utilisez « Réactiver » si besoin) au lieu de créer un doublon.\n"
            "S'il s'agit réellement d'une autre personne, cochez « Personne différente » avec une justification.",
            name=existing.name, state=state,
            club=existing.company_id.name or '-', agent=existing.user_id.name or '-',
        )
        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'crm.lead',
            'res_id': existing.id,
            'views': [(False, 'form')],
            'target': 'current',
        }
        raise RedirectWarning(message, action, _("Ouvrir la fiche existante"))

    def _ns_reactivate(self, source, note=False):
        """Nouvelle soumission / nouveau contact d'un prospect existant : on met à jour la
        même fiche et on la remet dans la file du jour, sans créer de doublon."""
        now = fields.Datetime.now()
        today = fields.Date.context_today(self)
        source_label = dict(PROSPECT_SOURCES).get(source, source)
        for lead in self.sudo():
            if not lead.active:
                lead.action_restore()
            lead.write({
                'submission_count': lead.submission_count + 1,
                'last_entry_date': now,
                'prospect_source': source,
                'last_qualification': 'nouveau',
            })
            priority_active = lead.priority_user_id and lead.priority_end_date and lead.priority_end_date >= now
            user = lead.priority_user_id if priority_active else lead.user_id
            lead.activity_schedule(
                'mail.mail_activity_data_call',
                date_deadline=today,
                summary=_("Nouvelle entrée : à contacter"),
                user_id=(user if user and user.active else self.env.user).id,
            )
            body = Markup("<b>%s</b><br/>") % _("Prospect réactivé") + escape(
                _("Source : %(source)s — soumission n° %(count)s", source=source_label, count=lead.submission_count))
            if note:
                body += Markup("<br/>") + escape(note)
            lead.message_post(body=body)
        return True

    def action_open_reactivation(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Réactiver le prospect"),
            'res_model': 'wizard.reactivation.prospect',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_lead_id': self.id},
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._apply_lead_normalizations(vals)
            if not self.env.su and not self.env.context.get('ns_skip_dedup'):
                self._ns_check_duplicate(vals)
            if 'first_name' in vals or 'last_name' in vals:
                first_name = (vals.get('first_name') or '').strip()
                last_name = (vals.get('last_name') or '').strip()
                # Si last_name contient plusieurs mots, c'est le nom complet
                # (cas d'import où le nom complet est dans la colonne "Nom")
                if ' ' in last_name:
                    full_name = last_name
                else:
                    full_name = ' '.join(n for n in [first_name, last_name] if n)
                if full_name:
                    split = self.get_reverse_name(full_name)
                    vals['first_name'] = split.get('first_name') or False
                    vals['last_name'] = split.get('last_name') or False
                    vals['name'] = full_name
                else:
                    vals['first_name'] = False
                    vals['last_name'] = False
                    vals['name'] = '/'
        leads = super().create(vals_list)
        for lead in leads.filtered('ns_personne_differente'):
            lead.message_post(body=Markup("<b>%s</b><br/>") % _("Créé malgré une fiche au même téléphone / e-mail")
                              + escape(lead.ns_doublon_justification or ''))
        leads._ns_link_existing_customers()
        return leads

    def write(self, vals):
        self._apply_lead_normalizations(vals)
        return super().write(vals)

    @api.depends('partner_id', 'first_name', 'last_name')
    def _compute_contact_name(self):
        """Le nom du contact suit le prénom / nom de la piste (à défaut, celui du contact lié)."""
        super()._compute_contact_name()
        for lead in self:
            full_name = ' '.join(n for n in (lead.first_name, lead.last_name) if n)
            if full_name:
                lead.contact_name = full_name

    def action_set_won(self):
        """Bloque le passage en Gagné si aucun devis confirmé n'est associé."""
        for lead in self:
            confirmed = lead.order_ids.filtered(lambda o: o.state in ('sale', 'done'))
            if not confirmed:
                raise UserError(
                    "Impossible de marquer « %s » comme Gagné : "
                    "aucun devis confirmé n'est associé à cette opportunité.\n\n"
                    "Confirmez d'abord un devis (bouton « Confirmer la commande »)."
                    % lead.name
                )
        return super().action_set_won()

    