# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

import base64
import io
from collections import OrderedDict
from datetime import datetime, time

from odoo import api, fields, models


def _payment_mode_key(journal):
    """Classe un journal dans l'un des 4 modes de paiement demandés pour la synthèse
    caisses : chèque, espèce, TPE (carte bancaire), autres. Détection par type de
    journal puis par nom (les journaux « … Migration » sont inclus dans leur mode
    réel : cette synthèse est une consolidation financière globale, contrairement au
    champ is_cheque_journal du paiement qui exclut ces journaux du seul workflow de
    contrôle physique des chèques)."""
    if not journal or journal.type == 'cash':
        return 'espece'
    name = (journal.name or '').lower()
    if 'chèque' in name or 'cheque' in name:
        return 'cheque'
    if 'carte' in name or 'tpe' in name:
        return 'tpe'
    return 'autres'


class CaisseSyntheseWizard(models.TransientModel):
    _name = 'caisse.synthese.wizard'
    _description = "Synthèse caisses (toutes caisses) : consolidation par jour et par mode de paiement"

    date_from = fields.Date(
        "Du", required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
    )
    date_to = fields.Date("Au", required=True, default=fields.Date.context_today)
    company_ids = fields.Many2many(
        'res.company', string="Clubs",
        domain=[('id', '!=', 1)],
        help="Laisser vide pour consolider tous les clubs.",
    )
    currency_id = fields.Many2one(
        'res.currency', compute='_compute_currency_id',
        help="Technique : devise de la société courante, utilisée pour l'affichage des montants.",
    )

    day_line_ids = fields.One2many(
        'caisse.synthese.day.line', 'wizard_id',
        compute='_compute_report', string="Détail par jour",
    )
    caisse_line_ids = fields.One2many(
        'caisse.synthese.caisse.line', 'wizard_id',
        compute='_compute_report', string="Détail par caisse",
    )

    amount_vendu = fields.Monetary(
        "Total vendu (CA)",
        compute='_compute_report', currency_field='currency_id',
        help="Total TTC des commandes confirmées ayant reçu au moins un paiement (même "
             "partiel) sur la période — même définition que le Suivi de caisse. Un devis "
             "confirmé sans aucun paiement n'est pas compté. Distinct du total encaissé : "
             "une commande payée en plusieurs fois compte pour son montant total une "
             "seule fois ici, mais chaque paiement compte séparément dans l'encaissé.",
    )
    amount_espece = fields.Monetary("Espèce", compute='_compute_report', currency_field='currency_id')
    amount_cheque = fields.Monetary("Chèque", compute='_compute_report', currency_field='currency_id')
    amount_tpe = fields.Monetary("TPE (carte bancaire)", compute='_compute_report', currency_field='currency_id')
    amount_autres = fields.Monetary("Autres", compute='_compute_report', currency_field='currency_id')
    amount_total = fields.Monetary(
        "Total encaissé (toutes caisses)",
        compute='_compute_report', currency_field='currency_id',
        help="Somme des encaissements réels (Espèce + Chèque + TPE + Autres) sur la "
             "période — distinct du total vendu (CA), cf. son aide.",
    )
    caisse_count = fields.Integer("Nombre de caisses", compute='_compute_report')
    movement_count = fields.Integer("Nombre d'encaissements", compute='_compute_report')
    order_count = fields.Integer("Nombre de ventes", compute='_compute_report')

    def _compute_currency_id(self):
        for w in self:
            w.currency_id = self.env.company.currency_id

    @api.depends('date_from', 'date_to', 'company_ids')
    def _compute_report(self):
        Movement = self.env['caisse.movement']
        for w in self:
            w.day_line_ids = [(5, 0, 0)]
            w.caisse_line_ids = [(5, 0, 0)]
            w.amount_vendu = 0.0
            w.amount_espece = 0.0
            w.amount_cheque = 0.0
            w.amount_tpe = 0.0
            w.amount_autres = 0.0
            w.amount_total = 0.0
            w.caisse_count = 0
            w.movement_count = 0
            w.order_count = 0
            if not (w.date_from and w.date_to):
                continue

            dt_from = datetime.combine(w.date_from, time.min)
            dt_to = datetime.combine(w.date_to, time.max)
            domain = [
                ('date', '>=', dt_from),
                ('date', '<=', dt_to),
                ('movement_type', '=', 'in'),
                # Uniquement les encaissements réels (paiements) : une synthèse "par mode
                # de paiement" n'a pas de sens pour un mouvement d'espèce manuel sans
                # paiement (ex. fond de caisse à l'ouverture).
                ('payment_id', '!=', False),
            ]
            if w.company_ids:
                domain.append(('company_id', 'in', w.company_ids.ids))
            # sudo() sur la lecture de l'état du paiement : le Superviseur Caisse n'a pas
            # forcément accès à l'app Comptabilité (droits sur account.payment), mais doit
            # pouvoir consulter cette synthèse consolidée basée sur les mouvements de
            # caisse (auxquels il a déjà accès).
            movements = Movement.search(domain).filtered(
                lambda m: m.payment_id.sudo().state not in ('canceled', 'rejected')
            )

            by_day = OrderedDict()
            by_caisse = OrderedDict()
            totals = {'espece': 0.0, 'cheque': 0.0, 'tpe': 0.0, 'autres': 0.0}

            def _bucket_day(day):
                return by_day.setdefault(
                    day, {'espece': 0.0, 'cheque': 0.0, 'tpe': 0.0, 'autres': 0.0, 'vendu': 0.0, 'count': 0}
                )

            def _bucket_caisse(caisse, company):
                return by_caisse.setdefault(
                    caisse,
                    {'company_id': company, 'espece': 0.0, 'cheque': 0.0, 'tpe': 0.0,
                     'autres': 0.0, 'vendu': 0.0, 'count': 0},
                )

            # Total vendu (CA) : les commandes confirmées ayant reçu au moins un paiement
            # (même partiel) sur la période — même définition que le Suivi de caisse. Une
            # commande payée en plusieurs fois ne compte qu'UNE fois pour son montant
            # total (contrairement à l'encaissé, où chaque paiement compte séparément) :
            # on l'attribue donc au jour/caisse de son PREMIER paiement dans cette période,
            # pour éviter de la compter deux fois dans la répartition par jour/par caisse.
            first_payment_by_order = {}
            for m in movements:
                mode = _payment_mode_key(m.journal_id)
                totals[mode] += m.amount

                day = fields.Datetime.context_timestamp(w, m.date).date()
                _bucket_day(day)[mode] += m.amount
                _bucket_day(day)['count'] += 1

                caisse = m.caisse_id
                _bucket_caisse(caisse, m.company_id)[mode] += m.amount
                _bucket_caisse(caisse, m.company_id)['count'] += 1

                if m.sale_order_id and (
                    m.sale_order_id not in first_payment_by_order
                    or m.date < first_payment_by_order[m.sale_order_id][0]
                ):
                    first_payment_by_order[m.sale_order_id] = (m.date, day, caisse, m.company_id)

            orders_paid = self.env['sale.order'].sudo().browse(
                [o.id for o in first_payment_by_order]
            ).filtered(lambda o: o.state in ('sale', 'done'))
            amount_vendu = 0.0
            for order in orders_paid:
                amount_vendu += order.amount_total
                _, day, caisse, company = first_payment_by_order[order]
                _bucket_day(day)['vendu'] += order.amount_total
                _bucket_caisse(caisse, company)['vendu'] += order.amount_total

            day_cmds = [(5, 0, 0)] + [
                (0, 0, {
                    'date': day,
                    'amount_vendu': v['vendu'],
                    'amount_espece': v['espece'],
                    'amount_cheque': v['cheque'],
                    'amount_tpe': v['tpe'],
                    'amount_autres': v['autres'],
                    'amount_total': v['espece'] + v['cheque'] + v['tpe'] + v['autres'],
                    'movement_count': v['count'],
                })
                for day, v in sorted(by_day.items())
            ]
            caisse_cmds = [(5, 0, 0)] + [
                (0, 0, {
                    'caisse_id': caisse.id,
                    'company_id': v['company_id'].id,
                    'amount_vendu': v['vendu'],
                    'amount_espece': v['espece'],
                    'amount_cheque': v['cheque'],
                    'amount_tpe': v['tpe'],
                    'amount_autres': v['autres'],
                    'amount_total': v['espece'] + v['cheque'] + v['tpe'] + v['autres'],
                    'movement_count': v['count'],
                })
                for caisse, v in sorted(
                    by_caisse.items(),
                    key=lambda kv: -(kv[1]['espece'] + kv[1]['cheque'] + kv[1]['tpe'] + kv[1]['autres']),
                )
            ]

            w.day_line_ids = day_cmds
            w.caisse_line_ids = caisse_cmds
            w.amount_vendu = amount_vendu
            w.amount_espece = totals['espece']
            w.amount_cheque = totals['cheque']
            w.amount_tpe = totals['tpe']
            w.amount_autres = totals['autres']
            w.amount_total = sum(totals.values())
            w.caisse_count = len(by_caisse)
            w.movement_count = len(movements)
            w.order_count = len(orders_paid)

    def action_export_xlsx(self):
        """Exporte la synthèse en Excel : un onglet par page de l'écran (Résumé, Par
        jour, Par caisse), pour permettre l'analyse/l'archivage hors Odoo."""
        self.ensure_one()
        import xlsxwriter  # noqa: PLC0415 (import différé, comme le fait Odoo lui-même)

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})

        fmt_title = workbook.add_format({'bold': True, 'font_size': 14})
        fmt_header = workbook.add_format({'bold': True, 'bg_color': '#EEEEEE', 'border': 1})
        fmt_money = workbook.add_format({'num_format': '#,##0.00'})
        fmt_money_bold = workbook.add_format({'num_format': '#,##0.00', 'bold': True})
        fmt_date = workbook.add_format({'num_format': 'dd/mm/yyyy'})

        period_label = '%s au %s' % (
            self.date_from.strftime('%d/%m/%Y') if self.date_from else '',
            self.date_to.strftime('%d/%m/%Y') if self.date_to else '',
        )
        clubs_label = ', '.join(self.company_ids.mapped('name')) if self.company_ids else 'Tous les clubs'

        # --- Onglet "Résumé" ---
        ws = workbook.add_worksheet('Résumé')
        ws.set_column('A:A', 28)
        ws.set_column('B:B', 20)
        ws.write(0, 0, 'Synthèse caisses', fmt_title)
        ws.write(1, 0, 'Période')
        ws.write(1, 1, period_label)
        ws.write(2, 0, 'Clubs')
        ws.write(2, 1, clubs_label)

        row = 4
        ws.write(row, 0, 'Total vendu (CA)', fmt_header)
        ws.write(row, 1, self.amount_vendu, fmt_money_bold)
        row += 1
        ws.write(row, 0, 'Nombre de ventes', fmt_header)
        ws.write(row, 1, self.order_count)
        row += 2

        ws.write(row, 0, 'Total encaissé', fmt_header)
        ws.write(row, 1, self.amount_total, fmt_money_bold)
        row += 1
        for label, value in [
            ('Espèce', self.amount_espece),
            ('Chèque', self.amount_cheque),
            ('TPE (carte bancaire)', self.amount_tpe),
            ('Autres', self.amount_autres),
        ]:
            ws.write(row, 0, label)
            ws.write(row, 1, value, fmt_money)
            row += 1
        row += 1
        ws.write(row, 0, 'Nombre de caisses')
        ws.write(row, 1, self.caisse_count)
        row += 1
        ws.write(row, 0, "Nombre d'encaissements")
        ws.write(row, 1, self.movement_count)

        # --- Onglet "Par jour" ---
        ws_day = workbook.add_worksheet('Par jour')
        headers_day = [
            'Date', 'Total vendu (CA)', 'Espèce', 'Chèque', 'TPE', 'Autres',
            'Total encaissé', "Nb encaissements",
        ]
        for col, header in enumerate(headers_day):
            ws_day.write(0, col, header, fmt_header)
        for col, width in enumerate([14, 16, 14, 14, 14, 14, 16, 16]):
            ws_day.set_column(col, col, width)
        for r, line in enumerate(self.day_line_ids, start=1):
            if line.date:
                ws_day.write_datetime(r, 0, line.date, fmt_date)
            else:
                ws_day.write(r, 0, '')
            ws_day.write(r, 1, line.amount_vendu, fmt_money)
            ws_day.write(r, 2, line.amount_espece, fmt_money)
            ws_day.write(r, 3, line.amount_cheque, fmt_money)
            ws_day.write(r, 4, line.amount_tpe, fmt_money)
            ws_day.write(r, 5, line.amount_autres, fmt_money)
            ws_day.write(r, 6, line.amount_total, fmt_money)
            ws_day.write(r, 7, line.movement_count)

        # --- Onglet "Par caisse" ---
        ws_caisse = workbook.add_worksheet('Par caisse')
        headers_caisse = [
            'Caisse', 'Club', 'Total vendu (CA)', 'Espèce', 'Chèque', 'TPE', 'Autres',
            'Total encaissé', "Nb encaissements",
        ]
        for col, header in enumerate(headers_caisse):
            ws_caisse.write(0, col, header, fmt_header)
        for col, width in enumerate([22, 18, 16, 14, 14, 14, 14, 16, 16]):
            ws_caisse.set_column(col, col, width)
        for r, line in enumerate(self.caisse_line_ids, start=1):
            ws_caisse.write(r, 0, line.caisse_id.name or '')
            ws_caisse.write(r, 1, line.company_id.name or '')
            ws_caisse.write(r, 2, line.amount_vendu, fmt_money)
            ws_caisse.write(r, 3, line.amount_espece, fmt_money)
            ws_caisse.write(r, 4, line.amount_cheque, fmt_money)
            ws_caisse.write(r, 5, line.amount_tpe, fmt_money)
            ws_caisse.write(r, 6, line.amount_autres, fmt_money)
            ws_caisse.write(r, 7, line.amount_total, fmt_money)
            ws_caisse.write(r, 8, line.movement_count)

        workbook.close()
        output.seek(0)
        data = output.read()
        output.close()

        attachment = self.env['ir.attachment'].create({
            'name': 'Synthese_caisses_%s_%s.xlsx' % (
                self.date_from.strftime('%Y%m%d') if self.date_from else 'x',
                self.date_to.strftime('%Y%m%d') if self.date_to else 'x',
            ),
            'type': 'binary',
            'datas': base64.b64encode(data),
            'res_model': self._name,
            'res_id': self.id,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }


class CaisseSyntheseDayLine(models.TransientModel):
    _name = 'caisse.synthese.day.line'
    _description = "Synthèse caisses : ligne de détail par jour"
    _order = 'date'

    wizard_id = fields.Many2one('caisse.synthese.wizard', ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id', readonly=True)
    date = fields.Date("Date", readonly=True)
    amount_vendu = fields.Monetary("Total vendu (CA)", currency_field='currency_id', readonly=True)
    amount_espece = fields.Monetary("Espèce", currency_field='currency_id', readonly=True)
    amount_cheque = fields.Monetary("Chèque", currency_field='currency_id', readonly=True)
    amount_tpe = fields.Monetary("TPE", currency_field='currency_id', readonly=True)
    amount_autres = fields.Monetary("Autres", currency_field='currency_id', readonly=True)
    amount_total = fields.Monetary("Total encaissé", currency_field='currency_id', readonly=True)
    movement_count = fields.Integer("Nombre d'encaissements", readonly=True)


class CaisseSyntheseCaisseLine(models.TransientModel):
    _name = 'caisse.synthese.caisse.line'
    _description = "Synthèse caisses : ligne de détail par caisse"
    _order = 'amount_total desc'

    wizard_id = fields.Many2one('caisse.synthese.wizard', ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id', readonly=True)
    caisse_id = fields.Many2one('caisse.caisse', "Caisse", readonly=True)
    company_id = fields.Many2one('res.company', "Club", readonly=True)
    amount_vendu = fields.Monetary("Total vendu (CA)", currency_field='currency_id', readonly=True)
    amount_espece = fields.Monetary("Espèce", currency_field='currency_id', readonly=True)
    amount_cheque = fields.Monetary("Chèque", currency_field='currency_id', readonly=True)
    amount_tpe = fields.Monetary("TPE", currency_field='currency_id', readonly=True)
    amount_autres = fields.Monetary("Autres", currency_field='currency_id', readonly=True)
    amount_total = fields.Monetary("Total encaissé", currency_field='currency_id', readonly=True)
    movement_count = fields.Integer("Nombre d'encaissements", readonly=True)
