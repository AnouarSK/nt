# -*- coding: utf-8 -*-
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
from odoo import api, models


class NationSportiveDashboard(models.AbstractModel):
    _name = 'nation.sportive.dashboard'
    _description = 'Données tableau de bord Nation Sportive'

    @api.model
    def get_data(self, period='month', company_id=None):
        today = date.today()
        cr = self.env.cr

        # Période filtre
        if period == 'today':
            date_from = today
        elif period == 'week':
            date_from = today - timedelta(days=today.weekday())
        elif period == 'quarter':
            qm = ((today.month - 1) // 3) * 3 + 1
            date_from = today.replace(month=qm, day=1)
        elif period == 'year':
            date_from = today.replace(month=1, day=1)
        else:
            date_from = today.replace(day=1)

        co_where = 'AND company_id = %(co)s' if company_id else ''
        params = {'co': company_id, 'date_from': date_from, 'today': today,
                  'twelve_ago': (today - relativedelta(months=11)).replace(day=1)}

        # ── 1. Métriques abonnements — UNE seule requête ─────────────────
        cr.execute(f"""
            SELECT
                COUNT(*) FILTER (WHERE subscription_state = '3_progress')   AS nb_actifs,
                COUNT(*) FILTER (WHERE subscription_state = '6_churn')       AS nb_churn,
                COUNT(*) FILTER (WHERE subscription_state = '4_paused')      AS nb_paused,
                COUNT(*)                                                      AS total,
                COUNT(*) FILTER (WHERE date_order::date >= %(date_from)s
                                   AND date_order::date <= %(today)s)         AS nb_nouveaux
            FROM sale_order
            WHERE is_subscription = true {co_where}
        """, params)
        row = cr.fetchone()
        nb_actifs, nb_churn, nb_paused, total, nb_nouveaux = (int(v or 0) for v in row)
        taux_retention = round((nb_actifs / total * 100), 1) if total else 0
        taux_churn     = round((nb_churn  / total * 100), 1) if total else 0

        # ── 2. RFID — UNE requête ─────────────────────────────────────────
        cr.execute("SELECT COUNT(*), COUNT(rfid_code) FROM res_partner WHERE active = true")
        total_partners, rfid_assigned = cr.fetchone()
        taux_rfid = round((rfid_assigned / total_partners * 100), 1) if total_partners else 0

        # ── 3. Nouveaux abonnements 12 mois ──────────────────────────────
        cr.execute(f"""
            SELECT DATE_TRUNC('month', date_order)::date, COUNT(*)
            FROM sale_order
            WHERE is_subscription = true
              AND date_order >= %(twelve_ago)s {co_where}
            GROUP BY 1 ORDER BY 1
        """, params)
        hist_map = {str(r[0]): int(r[1]) for r in cr.fetchall()}
        historique = []
        for i in range(11, -1, -1):
            d = (today - relativedelta(months=i)).replace(day=1)
            historique.append({
                'label': d.strftime('%b %Y'),
                'short': d.strftime("%b'%y"),
                'val':   hist_map.get(str(d), 0),
                'current': (i == 0),
            })

        # ── 4. Top clubs par actifs + santé ─────────────────────────────
        cr.execute(f"""
            SELECT rc.name,
                   COUNT(*) FILTER (WHERE so.subscription_state='3_progress') AS actifs,
                   COUNT(*) FILTER (WHERE so.subscription_state='6_churn')    AS churnes,
                   COUNT(*)                                                    AS total
            FROM sale_order so
            JOIN res_company rc ON so.company_id = rc.id
            WHERE so.is_subscription = true
            GROUP BY rc.name
            ORDER BY actifs DESC
            LIMIT 10
        """, params)
        clubs = []
        for r in cr.fetchall():
            t = int(r[3]) or 1
            clubs.append({
                'name':    r[0],
                'actifs':  int(r[1]),
                'churnes': int(r[2]),
                'total':   t,
                'sante':   round(int(r[1]) / t * 100, 1),
            })

        # ── 5. Clubs list pour le filtre (léger) ────────────────────────
        cr.execute("SELECT id, name FROM res_company ORDER BY name")
        companies = [{'id': r[0], 'name': r[1]} for r in cr.fetchall()]

        return {
            'nb_actifs':       nb_actifs,
            'nb_churn':        nb_churn,
            'nb_paused':       nb_paused,
            'total':           total,
            'nb_nouveaux':     nb_nouveaux,
            'taux_retention':  taux_retention,
            'taux_churn':      taux_churn,
            'taux_rfid':       taux_rfid,
            'rfid_assigned':   int(rfid_assigned),
            'total_partners':  int(total_partners),
            'historique':      historique,
            'clubs':           clubs,
            'companies':       companies,
            'today':           today.strftime('%A %d %B %Y'),
            'period':          period,
        }
