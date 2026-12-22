# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.
"""Tableau de bord « Pilotage du chiffre d'affaires » (profil Top Management).

Définitions (identiques sur tout l'écran) :

* CA vendu    : montant TTC des commandes confirmées (state = 'sale') dont la date de
                commande (= date de confirmation dans Odoo) tombe dans la période.
                Les commandes migrées de l'ancien système (legacy_id renseigné) sont
                exclues. Club = société de la commande, vendeur = vendeur de la commande.
* CA encaissé : somme des encaissements réels de caisse (caisse.movement entrant lié à
                un paiement non annulé / non rejeté) — même règle que la Synthèse et le
                Suivi de caisse. Club = club de la caisse, vendeur = vendeur de la
                commande payée.

Historique de l'ancien système (option « Historique », active par défaut) :

* vendu    : commandes migrées (legacy_id renseigné) de montant > 0. Elles n'ont pas de
             vendeur : elles apparaissent sous « Ancien système ».
* encaissé : paiements migrés (sans session de caisse), rattachés au club via
             paiement → facture migrée (legacy_sub_id) → commande migrée. Ce chemin coûte
             ~4 s par année : il est pré-calculé une fois pour toutes dans la table de
             cumuls nation.sportive.ca.legacy (jour × club × journal), car l'historique ne
             bouge plus.

Les jours sont découpés sur le fuseau des clubs (Africa/Casablanca), quel que soit le
fuseau de l'utilisateur, pour que tout le monde voie les mêmes chiffres.
"""
from datetime import date, datetime, time, timedelta

import logging

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.tools.sql import column_exists
from odoo.exceptions import AccessError, UserError

from ..wizard.caisse_synthese_wizard import _payment_mode_key

_logger = logging.getLogger(__name__)

CLUB_TZ = 'Africa/Casablanca'
ALLOWED_GROUPS = (
    'nation_sportive.group_nation_sportive_top_management',
    'base.group_system',
)
MODES = [
    ('espece', 'Espèces'),
    ('cheque', 'Chèque'),
    ('tpe', 'TPE / Carte'),
    ('autres', 'Autres'),
]
MAX_RANGE_DAYS = 3 * 366
LEGACY_USER = -1  # « vendeur » des ventes de l'ancien système
# Sources du CA vendu, dans l'ordre fixe d'affichage (la couleur suit la source, pas le rang).
# Règle appliquée à chaque vente, première condition vraie :
#   1. RDV d'origine pris par le call center                       → RDV Call center
#   2. Réabonnement : RDV / prospect « réabonnement », ou client ayant déjà acheté
#      un jour précédent (y compris dans l'ancien système)          → Réabonnement
#   3. Ancien système, nouveau client (pas d'autre information)     → Historique · nouveau client
#   4. Source du prospect Meta                                     → Lead Meta / digital
#   5. Source du prospect Recommandation (bouche à oreille, parrainage) → Recommandation
#   6. Source walk-in, ou vente sans prospect ni RDV               → Passage (walk-in)
#   7. Tout le reste (RDV club, appel entrant, affichage, SMS…)    → Autres canaux
SOURCES = [
    ('rdv_call', "RDV Call center"),
    ('reabo', "Réabonnement"),
    ('passage', "Passage (walk-in)"),
    ('recommandation', "Recommandation"),
    ('meta', "Lead Meta / digital"),
    ('autre', "Autres canaux"),
    ('legacy_new', "Historique · nouveau client"),
]
SOURCE_HELP = {
    'rdv_call': "Vente rattachée à un RDV pris par le call center.",
    'reabo': "Client ayant déjà acheté un jour précédent, ou RDV / prospect « réabonnement ».",
    'passage': "Client venu au club sans prospect ni RDV enregistré (ou source walk-in).",
    'recommandation': "Prospect venu par bouche à oreille ou parrainage.",
    'meta': "Prospect issu des campagnes Meta (Facebook / Instagram).",
    'autre': "RDV club, appel entrant, affichage, SMS, presse, conventions…",
    'legacy_new': "Vente de l'ancien système à un nouveau client : la source n'y était pas enregistrée.",
}
# Encaissements valides (même règle que le CA encaissé), toutes dates confondues, par commande.
PAID_BY_ORDER_SQL = """
    SELECT m.sale_order_id, SUM(m.amount) AS paid
      FROM caisse_movement m
      JOIN account_payment p ON p.id = m.payment_id
     WHERE m.movement_type = 'in'
       AND p.state NOT IN ('canceled', 'rejected')
       AND m.sale_order_id IS NOT NULL
     GROUP BY m.sale_order_id
"""


LEGACY_DAY = f"(so.date_order AT TIME ZONE 'UTC' AT TIME ZONE '{CLUB_TZ}')::date"


class NationSportiveCaLegacyMixin(models.AbstractModel):
    """Socle des tables de cumuls figés de l'historique (ancien système).
    Chaque table se remplit automatiquement à l'installation / mise à jour du module si elle
    est vide ; recalcul manuel : env['<modèle>']._rebuild()."""
    _name = 'nation.sportive.ca.legacy.mixin'
    _description = "Socle des cumuls de l'historique (ancien système)"

    _rebuild_columns = ()  # colonnes remplies par _rebuild_select
    _rebuild_select = ''   # SELECT … produisant ces colonnes

    def init(self):
        super().init()
        if self._abstract:
            return
        cr = self.env.cr
        ready = all(
            column_exists(cr, table, column)
            for table, column in (('sale_order', 'legacy_id'), ('account_move', 'legacy_sub_id'),
                                  ('account_payment', 'caisse_session_id'))
        )
        if not ready:
            return
        cr.execute(f"SELECT 1 FROM {self._table} LIMIT 1")
        if not cr.fetchone():
            self._rebuild()

    @api.model
    def _rebuild(self):
        cr = self.env.cr
        # Pas de parallélisme : le conteneur PostgreSQL n'a que 64 Mo de mémoire partagée.
        cr.execute("SET LOCAL max_parallel_workers_per_gather = 0")
        cr.execute(f"DELETE FROM {self._table}")
        cr.execute(f"INSERT INTO {self._table} ({', '.join(self._rebuild_columns)}) {self._rebuild_select}")
        _logger.info("%s : %s lignes de cumul", self._description, cr.rowcount)


class NationSportiveCaLegacy(models.Model):
    """Encaissements migrés, par jour × club × journal (club via facture → commande migrée)."""
    _name = 'nation.sportive.ca.legacy'
    _inherit = 'nation.sportive.ca.legacy.mixin'
    _description = "Historique encaissé (ancien système) — cumuls par jour / club / journal"
    _log_access = False

    date = fields.Date(required=True, index=True)
    company_id = fields.Many2one('res.company', "Club", required=True, index=True, ondelete='cascade')
    journal_id = fields.Many2one('account.journal', "Journal", ondelete='set null')
    nb = fields.Integer("Nb paiements")
    amount = fields.Float("Montant")

    _rebuild_columns = ('date', 'company_id', 'journal_id', 'nb', 'amount')
    _rebuild_select = """
        SELECT p.date, so.company_id, p.journal_id, COUNT(*), SUM(p.amount)
          FROM account_payment p
          JOIN account_move_line pl ON pl.move_id = p.move_id
          JOIN account_partial_reconcile apr ON apr.credit_move_id = pl.id
          JOIN account_move_line il ON il.id = apr.debit_move_id
          JOIN account_move m ON m.id = il.move_id AND m.legacy_sub_id IS NOT NULL
          JOIN sale_order so ON so.legacy_id = m.legacy_sub_id
         WHERE p.caisse_session_id IS NULL
           AND p.payment_type = 'inbound'
           AND p.state NOT IN ('draft', 'canceled', 'rejected')
         GROUP BY 1, 2, 3
    """


class NationSportiveCaLegacySale(models.Model):
    """Ventes migrées par jour × club × source. L'ancien système n'a pas de source : on ne
    distingue que le réabonnement (le client avait déjà acheté un jour précédent) du nouveau
    client — même règle que pour les ventes Odoo."""
    _name = 'nation.sportive.ca.legacy.sale'
    _inherit = 'nation.sportive.ca.legacy.mixin'
    _description = "Historique vendu par source (ancien système) — cumuls par jour / club"
    _log_access = False

    date = fields.Date(required=True, index=True)
    company_id = fields.Many2one('res.company', "Club", required=True, index=True, ondelete='cascade')
    src = fields.Char("Source", required=True)
    nb = fields.Integer("Nb ventes")
    amount = fields.Float("Montant")

    _rebuild_columns = ('date', 'company_id', 'src', 'nb', 'amount')
    _rebuild_select = f"""
        WITH first_day AS (
            SELECT partner_id, MIN(date_trunc('day', date_order)) AS d
              FROM sale_order WHERE state = 'sale' AND amount_total > 0 GROUP BY 1
        )
        SELECT {LEGACY_DAY}, so.company_id,
               CASE WHEN date_trunc('day', so.date_order) > f.d THEN 'reabo' ELSE 'legacy_new' END,
               COUNT(*), SUM(so.amount_total)
          FROM sale_order so
          JOIN first_day f ON f.partner_id = so.partner_id
         WHERE so.legacy_id IS NOT NULL AND so.state = 'sale' AND so.amount_total > 0
         GROUP BY 1, 2, 3
    """


class NationSportiveCaLegacyProduct(models.Model):
    """Produits vendus dans l'ancien système, par jour × club × produit. Les lignes migrées
    n'ont pas de price_total : montant = prix unitaire TTC × quantité."""
    _name = 'nation.sportive.ca.legacy.product'
    _inherit = 'nation.sportive.ca.legacy.mixin'
    _description = "Historique des produits vendus (ancien système) — cumuls par jour / club / produit"
    _log_access = False

    date = fields.Date(required=True, index=True)
    company_id = fields.Many2one('res.company', "Club", required=True, index=True, ondelete='cascade')
    product_tmpl_id = fields.Many2one('product.template', "Produit", required=True, ondelete='cascade')
    qty = fields.Float("Quantité")
    nb = fields.Integer("Nb ventes")
    amount = fields.Float("Montant")

    _rebuild_columns = ('date', 'company_id', 'product_tmpl_id', 'qty', 'nb', 'amount')
    _rebuild_select = f"""
        SELECT {LEGACY_DAY}, so.company_id, pp.product_tmpl_id,
               SUM(sol.product_uom_qty), COUNT(DISTINCT so.id),
               SUM(COALESCE(sol.price_total, sol.price_unit * sol.product_uom_qty))
          FROM sale_order_line sol
          JOIN sale_order so ON so.id = sol.order_id
          JOIN product_product pp ON pp.id = sol.product_id
         WHERE so.legacy_id IS NOT NULL AND so.state = 'sale' AND so.amount_total > 0
           AND sol.display_type IS NULL
         GROUP BY 1, 2, 3
    """


class SaleOrderCaDashboard(models.Model):
    _inherit = 'sale.order'

    ns_amount_encaisse = fields.Monetary(
        "Encaissé (caisse)", compute='_compute_ns_amount_encaisse', currency_field='currency_id',
        help="Total des encaissements de caisse valides (hors paiements annulés / rejetés) "
             "rattachés à cette commande, toutes dates confondues.",
    )
    ns_amount_reste = fields.Monetary(
        "Reste à encaisser", compute='_compute_ns_amount_encaisse', currency_field='currency_id',
        help="Montant TTC de la commande moins le total encaissé en caisse.",
    )

    def _compute_ns_amount_encaisse(self):
        paid = {}
        ids = [i for i in self.ids if isinstance(i, int)]
        if ids:
            self.env['caisse.movement'].flush_model()
            self.env['account.payment'].flush_model(['state'])
            self.env.cr.execute(
                f"SELECT * FROM ({PAID_BY_ORDER_SQL}) t WHERE t.sale_order_id = ANY(%s)", [ids]
            )
            paid = dict(self.env.cr.fetchall())
        for order in self:
            amount = float(paid.get(order.id, 0.0))
            order.ns_amount_encaisse = amount
            order.ns_amount_reste = order.amount_total - amount


class NationSportiveCaDashboard(models.AbstractModel):
    _name = 'nation.sportive.ca.dashboard'
    _description = "Tableau de bord CA vendu / encaissé (Top Management)"

    # ------------------------------------------------------------------
    # Outils
    # ------------------------------------------------------------------
    def _check_access(self):
        user = self.env.user
        if not any(user.has_group(g) for g in ALLOWED_GROUPS):
            raise AccessError(_("Ce tableau de bord est réservé au Top Management."))

    @api.model
    def _today(self):
        return datetime.now(pytz.timezone(CLUB_TZ)).date()

    @api.model
    def _utc_bounds(self, date_from, date_to):
        """Bornes UTC naïves [début du 1er jour, début du lendemain du dernier jour[."""
        tz = pytz.timezone(CLUB_TZ)
        start = tz.localize(datetime.combine(date_from, time.min)).astimezone(pytz.utc)
        stop = tz.localize(datetime.combine(date_to + timedelta(days=1), time.min)).astimezone(pytz.utc)
        return start.replace(tzinfo=None), stop.replace(tzinfo=None)

    @api.model
    def _company_filter(self, company_id, alias):
        if company_id:
            return f'AND {alias}.company_id = %(company_id)s'
        return ''

    # ------------------------------------------------------------------
    # Requêtes
    # ------------------------------------------------------------------
    @api.model
    def _with_history(self):
        return bool(self.env.context.get('ns_ca_history'))

    @api.model
    def _query_vendu(self, date_from, date_to, company_id=None, group_by=('company', 'user')):
        start, stop = self._utc_bounds(date_from, date_to)
        cols = {
            'company': 'so.company_id',
            'user': f'CASE WHEN so.legacy_id IS NOT NULL THEN {LEGACY_USER} ELSE so.user_id END',
            'day': f"(so.date_order AT TIME ZONE 'UTC' AT TIME ZONE '{CLUB_TZ}')::date",
        }
        keys = [cols[g] for g in group_by]
        select_keys = ', '.join(keys) + ', ' if keys else ''
        group_clause = 'GROUP BY ' + ', '.join(str(i + 1) for i in range(len(keys))) if keys else ''
        # Ventes migrées à 0 (≈ 121 000 lignes sans facture) : pas du chiffre d'affaires.
        legacy_clause = ('(so.legacy_id IS NULL OR so.amount_total > 0)'
                         if self._with_history() else 'so.legacy_id IS NULL')
        self.env.cr.execute(f"""
            SELECT {select_keys} COUNT(*), COALESCE(SUM(so.amount_total), 0)
              FROM sale_order so
             WHERE so.state = 'sale'
               AND {legacy_clause}
               AND so.date_order >= %(start)s AND so.date_order < %(stop)s
               {self._company_filter(company_id, 'so')}
             {group_clause}
        """, {'start': start, 'stop': stop, 'company_id': company_id})
        return self.env.cr.fetchall()

    @api.model
    def _query_encaisse(self, date_from, date_to, company_id=None, group_by=('company', 'user')):
        start, stop = self._utc_bounds(date_from, date_to)
        keys = list(group_by)
        select_keys = ', '.join(f'e."{k}"' for k in keys) + ', ' if keys else ''
        group_clause = 'GROUP BY ' + ', '.join(str(i + 1) for i in range(len(keys))) if keys else ''
        legacy_part = ''
        if self._with_history():
            legacy_part = f"""
                UNION ALL
                SELECT l.company_id, {LEGACY_USER}, l.journal_id, l.date, l.nb, l.amount
                  FROM nation_sportive_ca_legacy l
                 WHERE l.date >= %(date_from)s AND l.date <= %(date_to)s
                   {self._company_filter(company_id, 'l')}
            """
        self.env.cr.execute(f"""
            SELECT {select_keys} COALESCE(SUM(e.nb), 0), COALESCE(SUM(e.amount), 0)
              FROM (
                SELECT m.company_id AS company, so.user_id AS "user", m.journal_id AS journal,
                       (m.date AT TIME ZONE 'UTC' AT TIME ZONE '{CLUB_TZ}')::date AS day,
                       1 AS nb, m.amount AS amount
                  FROM caisse_movement m
                  JOIN account_payment p ON p.id = m.payment_id
             LEFT JOIN sale_order so ON so.id = m.sale_order_id
                 WHERE m.movement_type = 'in'
                   AND p.state NOT IN ('canceled', 'rejected')
                   AND m.date >= %(start)s AND m.date < %(stop)s
                   {self._company_filter(company_id, 'm')}
                {legacy_part}
              ) e
             {group_clause}
        """, {'start': start, 'stop': stop, 'date_from': date_from, 'date_to': date_to,
              'company_id': company_id})
        return self.env.cr.fetchall()

    @api.model
    def _totals(self, date_from, date_to, company_id=None):
        nb, vendu = self._query_vendu(date_from, date_to, company_id, group_by=())[0]
        nb_enc, encaisse = self._query_encaisse(date_from, date_to, company_id, group_by=())[0]
        return {
            'vendu': float(vendu),
            'encaisse': float(encaisse),
            'nb_ventes': int(nb),
            'nb_encaissements': int(nb_enc),
        }

    @api.model
    def _unpaid_orders(self, date_from, date_to, company_id=None):
        """Ventes de la période (même périmètre que le CA vendu) pas encore entièrement
        encaissées. Retourne [(order_id, reste)]."""
        start, stop = self._utc_bounds(date_from, date_to)
        self.env.cr.execute(f"""
            SELECT so.id, so.amount_total - COALESCE(pay.paid, 0)
              FROM sale_order so
         LEFT JOIN ({PAID_BY_ORDER_SQL}) pay ON pay.sale_order_id = so.id
             WHERE so.state = 'sale'
               AND so.legacy_id IS NULL
               AND so.date_order >= %(start)s AND so.date_order < %(stop)s
               AND so.amount_total - COALESCE(pay.paid, 0) > 0.005
               {self._company_filter(company_id, 'so')}
        """, {'start': start, 'stop': stop, 'company_id': company_id})
        return self.env.cr.fetchall()

    @api.model
    def _history_until(self):
        """Dernier jour couvert par l'historique migré (pour l'affichage)."""
        self.env.cr.execute("SELECT MAX(date) FROM nation_sportive_ca_legacy")
        last = self.env.cr.fetchone()[0]
        return fields.Date.to_string(last) if last else False

    @api.model
    def _parse_args(self, date_from, date_to, company_id):
        today = self._today()
        date_from = fields.Date.to_date(date_from) if date_from else today.replace(day=1)
        date_to = fields.Date.to_date(date_to) if date_to else today
        if date_from > date_to:
            date_from, date_to = date_to, date_from
        if (date_to - date_from).days > MAX_RANGE_DAYS:
            raise UserError(_("L'intervalle est limité à 3 ans."))
        return date_from, date_to, (int(company_id) if company_id else None)

    @api.model
    def action_open_unpaid(self, date_from=None, date_to=None, company_id=None):
        """Liste des ventes de la période non entièrement encaissées."""
        self._check_access()
        date_from, date_to, company_id = self._parse_args(date_from, date_to, company_id)
        ids = [r[0] for r in self._unpaid_orders(date_from, date_to, company_id)]
        if date_from == date_to:
            period = date_from.strftime('%d/%m/%Y')
        else:
            period = f"{date_from.strftime('%d/%m/%Y')} → {date_to.strftime('%d/%m/%Y')}"
        return {
            'type': 'ir.actions.act_window',
            'name': _("Ventes non soldées · %s", period),
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'views': [
                (self.env.ref('nation_sportive.view_sale_order_ns_reste_list').id, 'list'),
                (False, 'form'),
            ],
            'domain': [('id', 'in', ids)],
            'context': {'create': False, 'edit': False, 'delete': False},
            'target': 'current',
        }

    # ------------------------------------------------------------------
    # Blocs de l'écran
    # ------------------------------------------------------------------
    @api.model
    def _pulse(self, company_id):
        """Jour / mois / année en cours, comparés à la même durée de la période précédente."""
        today = self._today()
        month_start = today.replace(day=1)
        year_start = today.replace(month=1, day=1)
        prev_month = month_start - relativedelta(months=1)
        prev_month_end = min(prev_month + relativedelta(day=today.day), month_start - timedelta(days=1))
        prev_year_today = today - relativedelta(years=1)
        specs = [
            ('day', "Aujourd'hui", today, today,
             today - timedelta(days=1), today - timedelta(days=1), "vs hier"),
            ('month', "Ce mois", month_start, today,
             prev_month, prev_month_end, "vs même période mois dernier"),
            ('year', "Cette année", year_start, today,
             year_start - relativedelta(years=1), prev_year_today, "vs même période an dernier"),
        ]
        res = []
        for key, label, df, dt, pdf, pdt, cmp_label in specs:
            res.append({
                'key': key,
                'label': label,
                'date_from': fields.Date.to_string(df),
                'date_to': fields.Date.to_string(dt),
                'current': self._totals(df, dt, company_id),
                'previous': self._totals(pdf, pdt, company_id),
                'compare_label': cmp_label,
            })
        return res

    @api.model
    def _series(self, date_from, date_to, company_id):
        """Évolution vendu / encaissé : par jour jusqu'à 62 jours, par mois au-delà.
        Pour un seul jour, on montre les 14 jours qui se terminent ce jour-là (contexte)."""
        if date_from == date_to:
            date_from = date_to - timedelta(days=13)
        by_month = (date_to - date_from).days > 62
        vendu = {r[0]: float(r[2]) for r in self._query_vendu(date_from, date_to, company_id, ('day',))}
        enc = {r[0]: float(r[2]) for r in self._query_encaisse(date_from, date_to, company_id, ('day',))}
        buckets = []
        if by_month:
            cur = date_from.replace(day=1)
            while cur <= date_to:
                nxt = cur + relativedelta(months=1)
                buckets.append((cur, max(cur, date_from), min(nxt - timedelta(days=1), date_to)))
                cur = nxt
        else:
            cur = date_from
            while cur <= date_to:
                buckets.append((cur, cur, cur))
                cur += timedelta(days=1)
        points = []
        for key, b_from, b_to in buckets:
            v = e = 0.0
            d = b_from
            while d <= b_to:
                v += vendu.get(d, 0.0)
                e += enc.get(d, 0.0)
                d += timedelta(days=1)
            points.append({
                'key': fields.Date.to_string(key),
                'date_from': fields.Date.to_string(b_from),
                'date_to': fields.Date.to_string(b_to),
                'vendu': v,
                'encaisse': e,
            })
        return {
            'granularity': 'month' if by_month else 'day',
            'date_from': fields.Date.to_string(date_from),
            'date_to': fields.Date.to_string(date_to),
            'points': points,
        }

    @api.model
    def _breakdown(self, date_from, date_to, company_id):
        """Ventilation club → vendeurs (et liste à plat des vendeurs)."""
        rows = {}

        def bucket(co, user):
            return rows.setdefault((co, user), {
                'vendu': 0.0, 'encaisse': 0.0, 'nb_ventes': 0, 'nb_encaissements': 0,
            })

        for co, user, nb, amount in self._query_vendu(date_from, date_to, company_id):
            b = bucket(co, user)
            b['vendu'] += float(amount)
            b['nb_ventes'] += int(nb)
        for co, user, nb, amount in self._query_encaisse(date_from, date_to, company_id):
            b = bucket(co, user)
            b['encaisse'] += float(amount)
            b['nb_encaissements'] += int(nb)

        co_ids = {k[0] for k in rows if k[0]}
        user_ids = {k[1] for k in rows if k[1] and k[1] > 0}
        co_names = {c.id: c.name for c in self.env['res.company'].sudo().browse(co_ids)}
        user_names = {
            u.id: u.name
            for u in self.env['res.users'].sudo().with_context(active_test=False).browse(user_ids)
        }
        user_names[LEGACY_USER] = _("Ancien système (historique)")

        clubs = {}
        sellers = []
        for (co, user), vals in rows.items():
            club = clubs.setdefault(co, {
                'id': co or 0,
                'name': co_names.get(co, _("Sans club")),
                'vendu': 0.0, 'encaisse': 0.0, 'nb_ventes': 0, 'nb_encaissements': 0,
                'sellers': [],
            })
            for k in ('vendu', 'encaisse', 'nb_ventes', 'nb_encaissements'):
                club[k] += vals[k]
            seller = dict(
                vals,
                id=user or 0,
                key=f'{co or 0}-{user or 0}',
                name=user_names.get(user, _("Sans vendeur")),
                club_id=co or 0,
                club_name=club['name'],
            )
            club['sellers'].append(seller)
            sellers.append(seller)

        club_list = sorted(clubs.values(), key=lambda c: (-c['vendu'], -c['encaisse'], c['name']))
        for club in club_list:
            club['sellers'].sort(key=lambda s: (-s['vendu'], -s['encaisse'], s['name']))
        sellers.sort(key=lambda s: (-s['vendu'], -s['encaisse'], s['name']))
        return club_list, sellers

    @api.model
    def _sources(self, date_from, date_to, company_id):
        start, stop = self._utc_bounds(date_from, date_to)
        params = {'start': start, 'stop': stop, 'date_from': date_from, 'date_to': date_to,
                  'company_id': company_id}
        legacy_part = ''
        if self._with_history():
            legacy_part = f"""
                UNION ALL
                SELECT l.src, l.nb, l.amount
                  FROM nation_sportive_ca_legacy_sale l
                 WHERE l.date >= %(date_from)s AND l.date <= %(date_to)s
                   {self._company_filter(company_id, 'l')}
            """
        self.env.cr.execute(f"""
            SELECT t.src, SUM(t.nb), SUM(t.amount) FROM (
                SELECT CASE
                         WHEN h.rdv_origine = 'call_center' THEN 'rdv_call'
                         WHEN h.rdv_type = 'reabonnement' OR h.rdv_origine = 'reabonnement'
                              OR l.prospect_source = 'reabonnement'
                              OR EXISTS (SELECT 1 FROM sale_order o
                                          WHERE o.partner_id = so.partner_id AND o.state = 'sale'
                                            AND o.amount_total > 0
                                            AND o.date_order < date_trunc('day', so.date_order)) THEN 'reabo'
                         WHEN l.prospect_source = 'meta' THEN 'meta'
                         WHEN l.prospect_source = 'recommandation' THEN 'recommandation'
                         WHEN l.prospect_source = 'walk_in'
                              OR (so.opportunity_id IS NULL AND so.rdv_id IS NULL) THEN 'passage'
                         ELSE 'autre'
                       END AS src,
                       1 AS nb, so.amount_total AS amount
                  FROM sale_order so
             LEFT JOIN historique_prospection h ON h.id = so.rdv_id
             LEFT JOIN crm_lead l ON l.id = so.opportunity_id
                 WHERE so.state = 'sale' AND so.legacy_id IS NULL
                   AND so.date_order >= %(start)s AND so.date_order < %(stop)s
                   {self._company_filter(company_id, 'so')}
                {legacy_part}
            ) t
            GROUP BY 1
        """, params)
        found = {r[0]: (int(r[1]), float(r[2])) for r in self.env.cr.fetchall()}
        total = sum(v[1] for v in found.values())
        res = []
        for key, label in SOURCES:
            nb, amount = found.get(key, (0, 0.0))
            if key == 'legacy_new' and not nb:
                continue
            res.append({
                'key': key, 'label': label, 'help': SOURCE_HELP[key],
                'nb': nb, 'amount': amount,
                'share': (amount / total * 100) if total else 0.0,
            })
        return res

    @api.model
    def _products(self, date_from, date_to, company_id):
        start, stop = self._utc_bounds(date_from, date_to)
        params = {'start': start, 'stop': stop, 'date_from': date_from, 'date_to': date_to,
                  'company_id': company_id}
        legacy_part = ''
        if self._with_history():
            legacy_part = f"""
                UNION ALL
                SELECT l.product_tmpl_id, l.qty, l.nb, l.amount
                  FROM nation_sportive_ca_legacy_product l
                 WHERE l.date >= %(date_from)s AND l.date <= %(date_to)s
                   {self._company_filter(company_id, 'l')}
            """
        self.env.cr.execute(f"""
            SELECT t.tmpl, SUM(t.qty), SUM(t.nb), SUM(t.amount) FROM (
                SELECT pp.product_tmpl_id AS tmpl, sol.product_uom_qty AS qty,
                       1 AS nb,
                       COALESCE(sol.price_total, sol.price_unit * sol.product_uom_qty) AS amount
                  FROM sale_order_line sol
                  JOIN sale_order so ON so.id = sol.order_id
                  JOIN product_product pp ON pp.id = sol.product_id
                 WHERE so.state = 'sale' AND so.legacy_id IS NULL AND sol.display_type IS NULL
                   AND so.date_order >= %(start)s AND so.date_order < %(stop)s
                   {self._company_filter(company_id, 'so')}
                {legacy_part}
            ) t
            GROUP BY 1
        """, params)
        rows = self.env.cr.fetchall()
        templates = self.env['product.template'].sudo().with_context(active_test=False).browse(
            [r[0] for r in rows])
        names = {t.id: t.display_name for t in templates.exists()}
        total = sum(float(r[3] or 0) for r in rows)
        res = [{
            'id': tmpl,
            'name': names.get(tmpl, _("Produit supprimé")),
            'qty': float(qty or 0),
            'nb': int(nb or 0),
            'amount': float(amount or 0),
            'share': (float(amount or 0) / total * 100) if total else 0.0,
        } for tmpl, qty, nb, amount in rows]
        res.sort(key=lambda p: (-p['amount'], -p['qty'], p['name']))
        return res

    @api.model
    def _modes(self, date_from, date_to, company_id):
        totals = dict.fromkeys((m[0] for m in MODES), 0.0)
        counts = dict.fromkeys((m[0] for m in MODES), 0)
        rows = self._query_encaisse(date_from, date_to, company_id, ('journal',))
        journals = self.env['account.journal'].sudo().browse([r[0] for r in rows if r[0]])
        journal_by_id = {j.id: j for j in journals}
        for journal_id, nb, amount in rows:
            mode = _payment_mode_key(journal_by_id.get(journal_id))
            totals[mode] += float(amount)
            counts[mode] += int(nb)
        return [
            {'key': k, 'label': label, 'amount': totals[k], 'count': counts[k]}
            for k, label in MODES
        ]

    # ------------------------------------------------------------------
    # Point d'entrée appelé par le client
    # ------------------------------------------------------------------
    @api.model
    def get_data(self, date_from=None, date_to=None, company_id=None, history=True):
        self._check_access()
        if history:
            self = self.with_context(ns_ca_history=True)
        today = self._today()
        date_from, date_to, company_id = self._parse_args(date_from, date_to, company_id)
        unpaid = self._unpaid_orders(date_from, date_to, company_id)

        length = (date_to - date_from).days + 1
        prev_to = date_from - timedelta(days=1)
        prev_from = prev_to - timedelta(days=length - 1)

        clubs, sellers = self._breakdown(date_from, date_to, company_id)
        self.env.cr.execute("SELECT id, name FROM res_company WHERE parent_id IS NOT NULL ORDER BY name")
        companies = [{'id': r[0], 'name': r[1]} for r in self.env.cr.fetchall()]
        currency = self.env.company.currency_id

        return {
            'today': fields.Date.to_string(today),
            'date_from': fields.Date.to_string(date_from),
            'date_to': fields.Date.to_string(date_to),
            'company_id': company_id,
            'history': bool(history),
            'history_until': self._history_until(),
            'currency': currency.symbol or currency.name,
            'pulse': self._pulse(company_id),
            'totals': self._totals(date_from, date_to, company_id),
            'previous': dict(
                self._totals(prev_from, prev_to, company_id),
                date_from=fields.Date.to_string(prev_from),
                date_to=fields.Date.to_string(prev_to),
            ),
            'unpaid': {
                'count': len(unpaid),
                'amount': float(sum(r[1] for r in unpaid)),
            },
            'series': self._series(date_from, date_to, company_id),
            'modes': self._modes(date_from, date_to, company_id),
            'sources': self._sources(date_from, date_to, company_id),
            'products': self._products(date_from, date_to, company_id),
            'clubs': clubs,
            'sellers': sellers,
            'companies': companies,
        }
