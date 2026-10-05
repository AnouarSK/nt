# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

import unicodedata

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class Caisse(models.Model):
    _name = 'caisse.caisse'
    _inherit = ['mail.thread']
    _description = 'Caisse'

    name = fields.Char("Nom de la caisse", readonly=True, tracking=True, default='/')
    active = fields.Boolean(default=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, tracking=True, required=True)
    session_ids = fields.One2many('caisse.session', 'caisse_id', string="Sessions")
    movement_ids = fields.One2many(
        'caisse.movement',
        compute='_compute_movement_ids',
        string="Mouvements",
    )

    def _compute_movement_ids(self):
        for caisse in self:
            caisse.movement_ids = self.env['caisse.movement'].search([
                ('session_id.caisse_id', '=', caisse.id),
            ])

    @api.model_create_multi
    def create(self, vals_list):
        """Seuls les utilisateurs du groupe « Peut créer des caisses » (Admin, Superviseurs) peuvent créer une caisse.
        Le nom est attribué automatiquement : « Caisse 1 », « Caisse 2 », … par société."""
        if not self.env.su:
            if not self.env.user._is_internal():
                raise AccessError("Seuls les utilisateurs internes peuvent créer une caisse.")
            if not (
                self.env.user.has_group('base.group_system')
                or self.env.user.has_group('nation_sportive.group_nation_sportive_can_create_caisse')
            ):
                raise AccessError(
                    "Vous n'avez pas le droit de créer une caisse. Seuls l'Administrateur opérationnel et les Superviseurs caisse peuvent le faire."
                )
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == '/':
                company_id = vals.get('company_id', self.env.company.id)
                company = self.env['res.company'].sudo().browse(company_id)
                existing_count = self.sudo().search_count([('company_id', '=', company_id)])
                vals['name'] = 'Caisse %s %d' % (company.name, existing_count + 1)
        return super().create(vals_list)


class CaisseSession(models.Model):
    _name = 'caisse.session'
    _inherit = ['mail.thread']
    _description = 'Session de caisse (ouverture / fermeture)'
    _order = 'date_open desc'

    name = fields.Char(compute='_compute_name', store=True, readonly=True)
    caisse_id = fields.Many2one('caisse.caisse', "Caisse", required=True, ondelete='restrict', tracking=True)
    user_id = fields.Many2one('res.users', "Caissier", required=True, default=lambda self: self.env.user, tracking=True)
    state = fields.Selection([
        ('open', 'Ouverte'),
        ('closed', 'Clôturé'),
        ('validated', 'Validé'),
    ], string="État", required=True, default='open', copy=False, tracking=True)
    date_open = fields.Datetime("Date d'ouverture", required=True, default=fields.Datetime.now, tracking=True)
    date_close = fields.Datetime("Date de fermeture", readonly=True, tracking=True)
    amount_open = fields.Monetary("Montant d'ouverture", required=True, default=0, currency_field='currency_id', tracking=True)
    amount_close = fields.Monetary("Montant de fermeture", readonly=True, currency_field='currency_id', tracking=True)
    amount_expected = fields.Monetary(
        "Montant attendu (espèce)",
        compute='_compute_amount_expected',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help="Ouverture + entrées espèce − sorties espèce (sans journal ou journal caisse).",
    )
    amount_expected_total = fields.Monetary(
        "Total attendu",
        compute='_compute_amount_expected_total',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help="Ouverture + toutes les entrées − toutes les sorties (tous moyens de paiement). Informatif uniquement.",
    )
    difference = fields.Monetary(
        "Écart",
        compute='_compute_difference',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    difference_reason = fields.Char("Motif de l'écart", help="Explication de l'écart entre montant attendu et montant de fermeture.", tracking=True)
    company_id = fields.Many2one('res.company', related='caisse_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    movement_ids = fields.One2many('caisse.movement', 'session_id', "Mouvements", copy=False)
    journal_summary_ids = fields.One2many(
        'caisse.session.journal.summary',
        'session_id',
        string="Montants par journal",
        readonly=True,
    )
    sale_order_ids = fields.Many2many(
        'sale.order',
        string="Devis / Commandes",
        compute='_compute_sale_order_ids',
        help="Commandes ou devis liés aux mouvements de cette session.",
    )
    sale_order_count = fields.Integer("Nombre de devis/commandes", compute='_compute_sale_order_ids')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'caisse_id' in fields_list and not res.get('caisse_id'):
            # Si le caissier n'a qu'une seule caisse dans ses sociétés, la pré-sélectionner
            caisses = self.env['caisse.caisse'].search([
                ('company_id', 'in', self.env.companies.ids),
            ], limit=2)
            if len(caisses) == 1:
                res['caisse_id'] = caisses.id
        return res

    @api.depends('caisse_id', 'user_id', 'date_open')
    def _compute_name(self):
        for s in self:
            if s.date_open:
                s.name = "%s - %s (%s)" % (
                    s.caisse_id.name or '',
                    s.user_id.name or '',
                    s.date_open.strftime('%d/%m/%Y %H:%M') if s.date_open else '',
                )
            else:
                s.name = "%s - %s" % (s.caisse_id.name or '', s.user_id.name or '')

    @api.depends('amount_open', 'movement_ids.movement_type', 'movement_ids.amount', 'movement_ids.journal_id', 'movement_ids.payment_id.state')
    def _compute_amount_expected(self):
        """Montant attendu espèce uniquement : ouverture + entrées/sorties sans journal ou journal type caisse.
        Les mouvements liés à un paiement annulé/rejeté sont ignorés."""
        for s in self:
            total = s.amount_open or 0.0
            for m in s.movement_ids:
                if m.payment_id and m.payment_id.state in ('canceled', 'rejected'):
                    continue
                if not m.journal_id or m.journal_id.type == 'cash':
                    if m.movement_type == 'in':
                        total += m.amount
                    else:
                        total -= m.amount
            s.amount_expected = total

    @api.depends('amount_open', 'movement_ids.movement_type', 'movement_ids.amount', 'movement_ids.payment_id.state')
    def _compute_amount_expected_total(self):
        """Total attendu (tous moyens de paiement) : utilisé pour fermeture et écart.
        Les mouvements liés à un paiement annulé/rejeté sont ignorés."""
        for s in self:
            total = s.amount_open or 0.0
            for m in s.movement_ids:
                if m.payment_id and m.payment_id.state in ('canceled', 'rejected'):
                    continue
                if m.movement_type == 'in':
                    total += m.amount
                else:
                    total -= m.amount
            s.amount_expected_total = total

    @api.depends('amount_expected', 'amount_close')
    def _compute_difference(self):
        for s in self:
            if s.state in ('closed', 'validated') and s.amount_close is not False:
                s.difference = s.amount_close - s.amount_expected_total
            else:
                s.difference = 0.0

    def _update_journal_summary(self):
        """Recalcule les lignes « Montants par journal » : Espèce (ouverture + sans journal + journaux type caisse) puis une ligne par autre journal.
        Les mouvements liés à un paiement annulé/rejeté sont ignorés (paiement annulé après coup)."""
        Summary = self.env['caisse.session.journal.summary']
        for session in self:
            session.journal_summary_ids.unlink()
            # Espèce = montant d'ouverture + mouvements sans journal ou journal type caisse
            by_key = {
                'espece': {
                    'journal_id': None,
                    'amount_in': session.amount_open or 0.0,
                    'amount_out': 0.0,
                },
            }
            for m in session.movement_ids:
                if m.payment_id and m.payment_id.state in ('canceled', 'rejected'):
                    continue
                j = m.journal_id
                if not j or j.type == 'cash':
                    key = 'espece'
                else:
                    key = j.id
                if key not in by_key:
                    by_key[key] = {
                        'journal_id': j,
                        'amount_in': 0.0,
                        'amount_out': 0.0,
                    }
                if m.movement_type == 'in':
                    by_key[key]['amount_in'] += m.amount
                else:
                    by_key[key]['amount_out'] += m.amount
            # Ordre : Espèce en premier, puis les autres par id de journal
            other_keys = [k for k in by_key if k != 'espece']
            order_keys = (['espece'] if 'espece' in by_key else []) + sorted(other_keys)
            Summary.create([
                {
                    'session_id': session.id,
                    'journal_id': by_key[k]['journal_id'].id if by_key[k]['journal_id'] else False,
                    'amount_in': by_key[k]['amount_in'],
                    'amount_out': by_key[k]['amount_out'],
                }
                for k in order_keys
            ])

    def action_update_journal_summary(self):
        """Recalcule les montants par journal (bouton dans la vue)."""
        self._update_journal_summary()

    def action_recompute_totals(self):
        """Force le recalcul de tous les montants dérivés des mouvements actuels :
        montants par journal, montant attendu (espèce), montant attendu (total) et écart.
        Utile quand un paiement a été corrigé après coup (montant, journal…) et que les
        totaux affichés sur la session restent figés sur les anciennes valeurs.
        Ne touche pas au montant compté (amount_close) : c'est une valeur saisie
        manuellement à la fermeture, pas une donnée dérivée des mouvements."""
        can_force_closed = self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_cloture'
        )
        if not can_force_closed and any(s.state != 'open' for s in self):
            raise AccessError(
                "Seule la responsable clôture caisse peut recalculer les totaux "
                "d'une session déjà fermée."
            )
        self._update_journal_summary()
        self._compute_amount_expected()
        self._compute_amount_expected_total()
        self._compute_difference()

    @api.depends('movement_ids.sale_order_id')
    def _compute_sale_order_ids(self):
        for s in self:
            orders = s.movement_ids.mapped('sale_order_id').filtered(None)
            s.sale_order_ids = orders
            s.sale_order_count = len(orders)

    def action_view_sale_orders(self):
        """Smart button : ouvrir les devis/commandes associés à cette session."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': "Devis / Commandes",
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.sale_order_ids.ids)],
            'context': {'create': False},
        }

    def action_versement(self):
        """Ouvre le wizard de versement (entrée d'argent en caisse)."""
        self.ensure_one()
        return {
            'name': "Versement en caisse",
            'type': 'ir.actions.act_window',
            'res_model': 'caisse.movement.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_session_id': self.id, 'default_movement_type': 'in'},
        }

    def action_retrait(self):
        """Ouvre le wizard de retrait (sortie d'argent de la caisse)."""
        self.ensure_one()
        return {
            'name': "Retrait de caisse",
            'type': 'ir.actions.act_window',
            'res_model': 'caisse.movement.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_session_id': self.id, 'default_movement_type': 'out'},
        }

    def action_close(self):
        """Ferme la session et enregistre le montant de fermeture."""
        for session in self:
            if session.state != 'open':
                raise UserError("Cette session est déjà fermée.")
            session.write({
                'state': 'closed',
                'date_close': fields.Datetime.now(),
                'amount_close': session.amount_expected_total,
            })
        return True

    def action_close_wizard(self):
        """Ouvre le wizard de fermeture pour saisir le montant de fermeture."""
        return {
            'name': "Fermer la caisse",
            'type': 'ir.actions.act_window',
            'res_model': 'caisse.close.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_session_id': self.id},
        }

    def action_validate(self):
        """Passe la session de Clôturé à Validé (validation définitive). Réservé au Superviseur caisse (Siège) – Clôture / Rapprochement."""
        if not self.env.user.has_group('nation_sportive.group_nation_sportive_superviseur_caisse_cloture'):
            raise UserError(
                "Seul le groupe « Superviseur caisse (Siège) – Clôture / Rapprochement » peut valider une session de caisse."
            )
        for session in self:
            if session.state != 'closed':
                raise UserError("Seule une session clôturée peut être validée.")
            session.state = 'validated'
        return True

    def write(self, vals):
        """Après fermeture, la session devient non-modifiable pour tous sauf Superviseur clôture (ou superuser).
        Le passage à 'validated' (y compris via le statusbar, pas seulement le bouton Valider)
        est lui aussi réservé à ce groupe, quel que soit l'état de départ."""
        is_supervisor = self.env.su or self.env.user.has_group('nation_sportive.group_nation_sportive_superviseur_caisse_cloture')
        if vals.get('state') == 'validated' and not is_supervisor:
            raise AccessError(
                "Seul le groupe « Superviseur caisse (Siège) – Clôture / Rapprochement » peut valider une session de caisse."
            )
        if not is_supervisor:
            locked = self.filtered(lambda s: s.state in ('closed', 'validated'))
            if locked:
                raise AccessError("Cette session de caisse est verrouillée après fermeture.")
        return super().write(vals)

    def _get_report_amount_by_journal(self):
        """Pour le PDF récap : Espèce (sans journal + journaux type caisse) puis une ligne par autre journal."""
        self.ensure_one()
        from collections import defaultdict
        by_key = defaultdict(lambda: {'name': '', 'amount_in': 0.0, 'amount_out': 0.0})
        for m in self.movement_ids:
            j = m.journal_id
            if not j or j.type == 'cash':
                key = 'espece'
                name = 'Espece'
            else:
                key = j.id
                name = j.name or ''
            by_key[key]['name'] = name
            if m.movement_type == 'in':
                by_key[key]['amount_in'] += m.amount
            else:
                by_key[key]['amount_out'] += m.amount
        order_keys = (['espece'] if 'espece' in by_key else []) + sorted([k for k in by_key if k != 'espece'])
        return [by_key[k] for k in order_keys]

    def _get_report_movements_sorted(self):
        """Mouvements triés par date (pour le PDF récap)."""
        return self.movement_ids.sorted(key=lambda m: (m.date, m.id))

    def _format_report_amount(self, amount):
        """Format monétaire pour le PDF (espace normal au lieu de nbsp pour éviter les problèmes d'encodage)."""
        self.ensure_one()
        if amount is None or amount is False:
            return ''
        from odoo.tools import misc
        formatted = misc.format_amount(
            self.env, float(amount), self.currency_id, lang_code=self.env.lang
        )
        return formatted.replace('\u00a0', ' ').replace('\N{NO-BREAK SPACE}', ' ')

    def _get_report_data(self):
        """Données du rapport en ASCII pour contourner les soucis d'encodage PDF."""
        self.ensure_one()

        def to_ascii(value):
            if not value:
                return ''
            text = str(value).replace('\u00a0', ' ')
            return unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')

        def fmt_date(dt):
            if not dt:
                return ''
            if hasattr(dt, 'strftime'):
                return dt.strftime('%d/%m/%Y %H:%M')
            return str(dt)
        by_journal = []
        for row in self._get_report_amount_by_journal():
            by_journal.append({
                'name': to_ascii(row['name'] or 'Non renseigne / Manuel'),
                'amount_in': '%.2f' % row['amount_in'],
                'amount_out': '%.2f' % row['amount_out'],
                'total': '%.2f' % (row['amount_in'] - row['amount_out']),
            })
        movements = []
        for m in self._get_report_movements_sorted():
            movements.append({
                'date': fmt_date(m.date),
                'journal_name': to_ascii(m.journal_id.name if m.journal_id else '-'),
                'reason': to_ascii(m.reason or '-'),
                'amount': self._format_report_amount(m.amount),
                'is_out': m.movement_type == 'out',
            })
        return {
            'session_name': to_ascii(self.name or ''),
            'state': self.state or 'open',
            'company_name': to_ascii(self.company_id.name or ''),
            'company_street': to_ascii(self.company_id.partner_id.street or ''),
            'company_street2': to_ascii(self.company_id.partner_id.street2 or ''),
            'company_zip': to_ascii(self.company_id.partner_id.zip or ''),
            'company_city': to_ascii(self.company_id.partner_id.city or ''),
            'company_country': to_ascii(self.company_id.partner_id.country_id.name or ''),
            'company_phone': to_ascii(self.company_id.phone or ''),
            'company_email': to_ascii(self.company_id.email or ''),
            'caisse_name': to_ascii(self.caisse_id.name or ''),
            'user_name': to_ascii(self.user_id.name or ''),
            'date_open': fmt_date(self.date_open),
            'date_close': fmt_date(self.date_close) if self.date_close else '',
            'amount_open': self._format_report_amount(self.amount_open),
            'amount_expected': self._format_report_amount(self.amount_expected),
            'amount_expected_total': self._format_report_amount(self.amount_expected_total),
            'amount_close': self._format_report_amount(self.amount_close) if self.amount_close is not False else '',
            'difference': self._format_report_amount(self.difference) if self.state in ('closed', 'validated') else '',
            'difference_reason': to_ascii((self.difference_reason or '').strip()),
            'show_close_section': self.state in ('closed', 'validated'),
            'by_method': by_journal,
            'movements': movements,
        }

    @api.constrains('caisse_id', 'state')
    def _check_one_open_session_per_caisse(self):
        for session in self:
            if session.state != 'open':
                continue
            other = self.search([
                ('caisse_id', '=', session.caisse_id.id),
                ('state', '=', 'open'),
                ('id', '!=', session.id),
            ], limit=1)
            if other:
                raise ValidationError(
                    "Une session est déjà ouverte pour la caisse '%s'. Fermez-la avant d'en ouvrir une autre."
                    % session.caisse_id.name
                )


class CaisseMovement(models.Model):
    _name = 'caisse.movement'
    _description = 'Mouvement de caisse (abonnements vendus / paiements)'
    _order = 'date desc, id desc'

    session_id = fields.Many2one('caisse.session', "Session", required=True, ondelete='cascade')
    caisse_id = fields.Many2one(related='session_id.caisse_id', store=True)
    company_id = fields.Many2one('res.company', related='session_id.company_id', store=True)
    user_id = fields.Many2one(related='session_id.user_id', store=True)
    date = fields.Datetime("Date", required=True, default=fields.Datetime.now)
    movement_type = fields.Selection([
        ('in', 'Entrée'),
        ('out', 'Sortie'),
    ], string="Type", required=True, default='in')
    amount = fields.Monetary("Montant", required=True, currency_field='currency_id')
    amount_display = fields.Monetary(
        "Montant (affiché)",
        compute='_compute_amount_display',
        store=True,
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(related='session_id.currency_id')
    # Lien vers la vente (abonnement) et le paiement
    sale_order_id = fields.Many2one('sale.order', "Commande / Abonnement", ondelete='set null')
    payment_id = fields.Many2one('account.payment', "Paiement", ondelete='set null', readonly=True)
    journal_id = fields.Many2one(
        'account.journal',
        "Journal",
        ondelete='set null',
        help="Journal (caisse, banque) utilisé pour le paiement.",
    )
    payment_method_line_id = fields.Many2one(
        'account.payment.method.line',
        "Moyen de paiement",
        ondelete='set null',
        help="Renseigné automatiquement pour les mouvements issus d'un paiement.",
    )
    reason = fields.Char("Motif / Référence")
    note = fields.Text("Note")

    @api.depends('movement_type', 'amount')
    def _compute_amount_display(self):
        for m in self:
            if m.movement_type == 'out':
                m.amount_display = -m.amount
            else:
                m.amount_display = m.amount

    @api.constrains('session_id', 'amount')
    def _check_session_open(self):
        can_force_closed = self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_cloture'
        )
        for m in self:
            if m.session_id.state != 'open' and not can_force_closed:
                raise ValidationError("Vous ne pouvez pas ajouter un mouvement sur une session fermée.")
            if m.amount <= 0:
                raise ValidationError("Le montant doit être strictement positif.")

    @api.model_create_multi
    def create(self, vals_list):
        movements = super().create(vals_list)
        for session in movements.session_id:
            session._update_journal_summary()
        return movements

    def write(self, vals):
        if not self.env.su and not self.env.user.has_group('nation_sportive.group_nation_sportive_superviseur_caisse_cloture'):
            if any(m.session_id.state != 'open' for m in self):
                raise AccessError("Cette session de caisse est fermée : modification du mouvement interdite.")
        sessions = self.mapped('session_id')
        res = super().write(vals)
        for session in sessions:
            session._update_journal_summary()
        return res

    def unlink(self):
        if not self.env.su and not self.env.user.has_group('nation_sportive.group_nation_sportive_superviseur_caisse_cloture'):
            if any(m.session_id.state != 'open' for m in self):
                raise AccessError("Cette session de caisse est fermée : suppression du mouvement interdite.")
        sessions = self.mapped('session_id')
        res = super().unlink()
        for session in sessions:
            session._update_journal_summary()
        return res


class CaisseSessionJournalSummary(models.Model):
    _name = 'caisse.session.journal.summary'
    _description = 'Récapitulatif des montants par journal (session de caisse)'

    session_id = fields.Many2one('caisse.session', "Session", required=True, ondelete='cascade')
    journal_id = fields.Many2one('account.journal', "Journal", ondelete='set null')
    journal_display = fields.Char(
        "Moyen de paiement",
        compute='_compute_journal_display',
        help="Espèce (sans journal ou journal caisse) ou nom du journal (banque, carte…).",
    )
    amount_in = fields.Monetary("Entrées", currency_field='currency_id')
    amount_out = fields.Monetary("Sorties", currency_field='currency_id')
    amount_net = fields.Monetary(
        "Solde",
        compute='_compute_amount_net',
        store=True,
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(related='session_id.currency_id')

    @api.depends('journal_id')
    def _compute_journal_display(self):
        for r in self:
            r.journal_display = "Espèce" if not r.journal_id else r.journal_id.name

    @api.depends('amount_in', 'amount_out')
    def _compute_amount_net(self):
        for r in self:
            r.amount_net = (r.amount_in or 0) - (r.amount_out or 0)
