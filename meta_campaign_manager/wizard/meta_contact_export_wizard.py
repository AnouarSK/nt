import base64
import io
from datetime import datetime, time, timedelta

import pytz
import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import UserError

SEGMENTS = [
    ('reabo_30', "Base client — Réabo 30 jours (fin d'abonnement)"),
    ('reabo_120', "Base client — Réabo 120 jours (fin d'abonnement)"),
    ('non_frequentant', "Base client — Non fréquentants"),
    ('anniversaire', "Base client — Anniversaires"),
    ('rdv_jour', "Base prospect — RDV du jour"),
    ('rdv_veille', "Base prospect — RDV de la veille (hors inscrits)"),
    ('rdv_7j', "Base prospect — RDV des 7 derniers jours (hors inscrits)"),
    ('meta_leads', "Base prospect — Leads campagnes Meta (hors inscrits, faux numéros, hors cible)"),
]

# Plage proposée par défaut pour chaque segment : (début, fin) en jours par rapport à aujourd'hui
DEFAULT_RANGES = {
    'reabo_30': (0, 30),
    'reabo_120': (0, 120),
    'non_frequentant': (-20, 0),
    'anniversaire': (0, 0),
    'rdv_jour': (0, 0),
    'rdv_veille': (-1, -1),
    'rdv_7j': (-7, -1),
    'meta_leads': (-30, 0),
}

# « Hors cible » = qualification « Non intéressé »
META_EXCLUDED_QUALIFICATIONS = ('faux_numero', 'non_interesse')


class MetaContactExportWizard(models.TransientModel):
    _name = 'meta.contact.export.wizard'
    _description = "Export ciblé des contacts (numéros de téléphone)"

    segment = fields.Selection(SEGMENTS, string="Segment", required=True, default='reabo_30')
    date_from = fields.Date(string="Du", required=True)
    date_to = fields.Date(string="Au", required=True)
    company_ids = fields.Many2many(
        'res.company', string="Clubs",
        help="Laisser vide pour tous les clubs.")
    campaign_ids = fields.Many2many(
        'meta.campaign', string="Campagnes Meta",
        help="Laisser vide pour toutes les campagnes.")
    segment_help = fields.Char(compute='_compute_segment_help')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        res.update(self._range_for(res.get('segment') or 'reabo_30'))
        return res

    @api.model
    def _range_for(self, segment):
        today = fields.Date.context_today(self)
        start, end = DEFAULT_RANGES[segment]
        return {'date_from': today + timedelta(days=start), 'date_to': today + timedelta(days=end)}

    @api.onchange('segment')
    def _onchange_segment(self):
        if self.segment:
            self.update(self._range_for(self.segment))

    @api.depends('segment')
    def _compute_segment_help(self):
        texts = {
            'reabo_30': "Abonnements en cours dont la date de fin est dans la plage, client pas encore réabonné.",
            'reabo_120': "Abonnements en cours dont la date de fin est dans la plage, client pas encore réabonné.",
            'non_frequentant': "Adhérents actifs sans aucune visite enregistrée dans Odoo sur la plage. "
                               "Attention : les passages aux boîtiers ne sont pas encore collectés, seules "
                               "les visites saisies manuellement sont prises en compte.",
            'anniversaire': "Adhérents actifs dont l'anniversaire tombe dans la plage.",
            'rdv_jour': "RDV dont la date est dans la plage (hors RDV annulés ou reportés).",
            'rdv_veille': "RDV dont la date est dans la plage, hors inscrits (et hors RDV annulés ou reportés).",
            'rdv_7j': "RDV dont la date est dans la plage, hors inscrits (et hors RDV annulés ou reportés).",
            'meta_leads': "Leads Meta entrés ou réactivés dans la plage, hors inscrits, faux numéros et "
                          "hors cible (qualification « Non intéressé »).",
        }
        for w in self:
            w.segment_help = texts.get(w.segment, '')

    # ------------------------------------------------------------------
    # Sélection des contacts
    # ------------------------------------------------------------------

    def _utc_bounds(self):
        """Plage [date_from 00:00, date_to 23:59:59] du fuseau de l'utilisateur, en UTC naïf."""
        tz = pytz.timezone(self.env.user.tz or 'Africa/Casablanca')
        start = tz.localize(datetime.combine(self.date_from, time.min)).astimezone(pytz.utc)
        end = tz.localize(datetime.combine(self.date_to, time.max)).astimezone(pytz.utc)
        return start.replace(tzinfo=None), end.replace(tzinfo=None)

    def _company_domain(self, fname='company_id'):
        return [(fname, 'in', self.company_ids.ids)] if self.company_ids else []

    def _active_subscriptions(self):
        return self.env['sale.order'].sudo().search(
            [('is_subscription', '=', True), ('subscription_state', '=', '3_progress')]
            + self._company_domain())

    def _rows_reabo(self):
        SaleOrder = self.env['sale.order'].sudo()
        orders = SaleOrder.search(
            [('is_subscription', '=', True), ('subscription_state', '=', '3_progress'),
             ('end_date', '>=', self.date_from), ('end_date', '<=', self.date_to)]
            + self._company_domain())
        # Client déjà réabonné : un autre abonnement confirmé se termine après celui-ci
        renewed = set()
        if orders:
            later = SaleOrder.search([
                ('is_subscription', '=', True), ('state', '=', 'sale'),
                ('partner_id', 'in', orders.partner_id.ids), ('end_date', '>', self.date_to),
            ])
            renewed = set(later.partner_id.ids)
        return [(o.partner_id.name, o.partner_id.phone) for o in orders
                if o.partner_id.id not in renewed]

    def _rows_non_frequentant(self):
        start, end = self._utc_bounds()
        partners = self._active_subscriptions().partner_id
        visited = self.env['partner.visite'].sudo().search([
            ('partner_id', 'in', partners.ids),
            ('date_entree', '>=', start), ('date_entree', '<=', end),
        ]).partner_id
        return [(p.name, p.phone) for p in partners - visited]

    def _rows_anniversaire(self):
        if (self.date_to - self.date_from).days > 366:
            raise UserError(_("Pour les anniversaires, la plage ne peut pas dépasser un an."))
        days = {((self.date_from + timedelta(days=i)).month, (self.date_from + timedelta(days=i)).day)
                for i in range((self.date_to - self.date_from).days + 1)}
        partners = self._active_subscriptions().partner_id.filtered(
            lambda p: p.birth_date and (p.birth_date.month, p.birth_date.day) in days)
        return [(p.name, p.phone) for p in partners]

    def _rows_rdv(self, exclude_inscrits):
        start, end = self._utc_bounds()
        domain = [
            ('action', '=', 'rendez_vous'),
            ('date_prochain_action', '>=', start), ('date_prochain_action', '<=', end),
            ('rdv_status', 'not in', ('annule', 'reporte')),
        ] + self._company_domain()
        if exclude_inscrits:
            domain.append(('rdv_status', '!=', 'inscrit'))
        rdvs = self.env['historique.prospection'].sudo().search(domain)
        if exclude_inscrits:
            rdvs = rdvs.filtered(lambda r: not (r.lead_id and r.lead_id.won_status == 'won'))
        rows = []
        for r in rdvs:
            lead, partner = r.lead_id, r.partner_id or r.lead_id.partner_id
            rows.append((
                (lead.contact_name or lead.name) if lead else partner.name,
                (lead.phone if lead else False) or partner.phone,
            ))
        return rows

    def _rows_meta_leads(self):
        start, end = self._utc_bounds()
        domain = [
            ('meta_campaign_id', '!=', False),
            ('last_entry_date', '>=', start), ('last_entry_date', '<=', end),
            ('won_status', '!=', 'won'),
            ('last_qualification', 'not in', META_EXCLUDED_QUALIFICATIONS),
        ]
        if self.campaign_ids:
            domain.append(('meta_campaign_id', 'in', self.campaign_ids.ids))
        leads = self.env['crm.lead'].sudo().with_context(active_test=False).search(domain)
        # Inscrit via un RDV même si la piste n'a pas été passée en « Gagné »
        leads = leads.filtered(lambda l: not l.rdv_ids.filtered(lambda r: r.rdv_status == 'inscrit'))
        return [(l.contact_name or l.name, l.phone or l.partner_id.phone) for l in leads]

    def _get_rows(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_("La date de début doit être antérieure à la date de fin."))
        handlers = {
            'reabo_30': self._rows_reabo,
            'reabo_120': self._rows_reabo,
            'non_frequentant': self._rows_non_frequentant,
            'anniversaire': self._rows_anniversaire,
            'rdv_jour': lambda: self._rows_rdv(exclude_inscrits=False),
            'rdv_veille': lambda: self._rows_rdv(exclude_inscrits=True),
            'rdv_7j': lambda: self._rows_rdv(exclude_inscrits=True),
            'meta_leads': self._rows_meta_leads,
        }
        # Seuls les numéros sont exportés (normalisés, sans doublon)
        Partner = self.env['res.partner']
        phones = {Partner._normalize_phone(phone) for _name, phone in handlers[self.segment]() if phone}
        return sorted(p for p in phones if p)

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def action_export(self):
        self.ensure_one()
        phones = self._get_rows()
        if not phones:
            raise UserError(_("Aucun contact ne correspond à ces critères."))

        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {'in_memory': True})
        sheet = workbook.add_worksheet('Contacts')
        header = workbook.add_format({'bold': True, 'bg_color': '#1F3864', 'font_color': 'white'})
        sheet.write(0, 0, 'Téléphone', header)
        sheet.set_column(0, 0, 16)
        for i, phone in enumerate(phones, start=1):
            sheet.write_string(i, 0, phone)
        sheet.freeze_panes(1, 0)
        workbook.close()

        filename = "export_%s_%s_%s.xlsx" % (
            self.segment, self.date_from.strftime('%Y%m%d'), self.date_to.strftime('%Y%m%d'))
        attachment = self.env['ir.attachment'].sudo().create({
            'name': filename,
            'datas': base64.b64encode(buffer.getvalue()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'res_model': 'meta.contact.export.log',
        })
        log = self.env['meta.contact.export.log'].sudo().create({
            'user_id': self.env.user.id,
            'segment': self.segment,
            'date_from': self.date_from,
            'date_to': self.date_to,
            'company_ids': [(6, 0, self.company_ids.ids)],
            'campaign_ids': [(6, 0, self.campaign_ids.ids)],
            'line_count': len(phones),
            'attachment_id': attachment.id,
        })
        attachment.res_id = log.id
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }


class MetaContactExportLog(models.Model):
    _name = 'meta.contact.export.log'
    _description = "Journal des exports ciblés"
    _order = 'create_date desc, id desc'

    create_date = fields.Datetime(string="Date de l'export", readonly=True)
    user_id = fields.Many2one('res.users', string="Exporté par", readonly=True)
    segment = fields.Selection(SEGMENTS, string="Segment", readonly=True)
    date_from = fields.Date(string="Du", readonly=True)
    date_to = fields.Date(string="Au", readonly=True)
    company_ids = fields.Many2many('res.company', string="Clubs", readonly=True)
    campaign_ids = fields.Many2many('meta.campaign', string="Campagnes Meta", readonly=True)
    line_count = fields.Integer(string="Nombre de contacts", readonly=True)
    attachment_id = fields.Many2one('ir.attachment', string="Fichier", readonly=True, ondelete='set null')

    def action_download(self):
        self.ensure_one()
        if not self.attachment_id:
            raise UserError(_("Le fichier de cet export n'est plus disponible."))
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % self.attachment_id.id,
            'target': 'self',
        }
