# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from datetime import datetime, time

from odoo import api, fields, models


class CaisseSuiviWizard(models.TransientModel):
    _name = 'caisse.suivi.wizard'
    _description = "Suivi de caisse (supervision) : mouvements, encaissements et CA"

    caisse_id = fields.Many2one('caisse.caisse', "Caisse", required=True)
    company_id = fields.Many2one('res.company', related='caisse_id.company_id', readonly=True)
    currency_id = fields.Many2one('res.currency', related='caisse_id.company_id.currency_id', readonly=True)
    date_from = fields.Date("Du", required=True, default=fields.Date.context_today)
    date_to = fields.Date("Au", required=True, default=fields.Date.context_today)

    session_ids = fields.Many2many('caisse.session', compute='_compute_report', string="Sessions")
    movement_ids = fields.Many2many('caisse.movement', compute='_compute_report', string="Mouvements")
    payment_ids = fields.Many2many('account.payment', compute='_compute_report', string="Encaissements")
    order_ids = fields.Many2many('sale.order', compute='_compute_report', string="Devis payés (ventes)")
    method_line_ids = fields.One2many(
        'caisse.suivi.method.line', 'wizard_id',
        compute='_compute_report', string="Détail par moyen de paiement",
    )

    total_ca_vendu = fields.Monetary(
        "Chiffre d'affaires vendu (ventes payées)",
        compute='_compute_report', currency_field='currency_id',
        help="Total TTC des commandes confirmées ayant reçu au moins un paiement (même partiel). "
             "Un devis confirmé sans aucun paiement n'est pas compté comme une vente.",
    )
    total_encaisse = fields.Monetary(
        "Total encaissé (paiements)",
        compute='_compute_report', currency_field='currency_id',
        help="Total des paiements réellement encaissés dans cette caisse sur la période (hors paiements annulés/rejetés).",
    )
    total_in = fields.Monetary("Total entrées", compute='_compute_report', currency_field='currency_id')
    total_out = fields.Monetary("Total sorties", compute='_compute_report', currency_field='currency_id')
    total_net = fields.Monetary("Solde net (entrées − sorties)", compute='_compute_report', currency_field='currency_id')
    session_count = fields.Integer("Nombre de sessions", compute='_compute_report')
    movement_count = fields.Integer("Nombre de mouvements", compute='_compute_report')
    payment_count = fields.Integer("Nombre d'encaissements", compute='_compute_report')
    order_count = fields.Integer("Nombre de devis confirmés", compute='_compute_report')

    @api.depends('caisse_id', 'date_from', 'date_to')
    def _compute_report(self):
        Session = self.env['caisse.session']
        Movement = self.env['caisse.movement']
        Payment = self.env['account.payment']
        Order = self.env['sale.order']
        for w in self:
            # valeurs par défaut (toujours assignées)
            w.session_ids = Session
            w.movement_ids = Movement
            w.payment_ids = Payment
            w.order_ids = Order
            w.method_line_ids = [(5, 0, 0)]
            w.total_ca_vendu = 0.0
            w.total_encaisse = 0.0
            w.total_in = 0.0
            w.total_out = 0.0
            w.total_net = 0.0
            w.session_count = 0
            w.movement_count = 0
            w.payment_count = 0
            w.order_count = 0
            if not (w.caisse_id and w.date_from and w.date_to):
                continue

            dt_from = datetime.combine(w.date_from, time.min)
            dt_to = datetime.combine(w.date_to, time.max)

            sessions = Session.search([
                ('caisse_id', '=', w.caisse_id.id),
                ('date_open', '>=', dt_from),
                ('date_open', '<=', dt_to),
            ], order='date_open')

            # On ignore les mouvements liés à un paiement annulé / rejeté :
            # le détail affiché correspond exactement aux montants comptés.
            valid = sessions.mapped('movement_ids').filtered(
                lambda m: not (m.payment_id and m.payment_id.state in ('canceled', 'rejected'))
            )
            # Encaissements : uniquement les paiements réellement validés (ni annulés ni rejetés)
            payments = valid.mapped('payment_id').filtered(
                lambda p: p.state not in ('canceled', 'rejected')
            )
            # Devis confirmés (exclut brouillon, envoyé et annulé)
            orders = Order.search([
                ('caisse_session_id', 'in', sessions.ids),
                ('state', 'in', ('sale', 'done')),
            ])
            # CA vendu = uniquement les commandes ayant reçu AU MOINS un paiement (même partiel).
            # Un devis confirmé sans aucun paiement n'est PAS une vente.
            paid_order_ids = set(
                valid.filtered(lambda m: m.payment_id and m.sale_order_id).mapped('sale_order_id').ids
            )
            orders_paid = orders.filtered(lambda o: o.id in paid_order_ids)

            in_moves = valid.filtered(lambda m: m.movement_type == 'in')
            total_in = sum(in_moves.mapped('amount'))
            total_out = sum(valid.filtered(lambda m: m.movement_type == 'out').mapped('amount'))
            encaissements = in_moves.filtered(lambda m: m.payment_id)
            total_encaisse = sum(encaissements.mapped('amount'))

            # Détail des encaissements par moyen de paiement : regroupement par nom de
            # journal réel, sans conversion — un journal type='cash' n'est pas forcément
            # une caisse physique, on affiche donc son nom tel quel plutôt que de le
            # forcer artificiellement en « Espèce ».
            methods = {}
            for m in encaissements:
                key = m.journal_id.name if m.journal_id else 'Sans journal'
                methods.setdefault(key, {'amount': 0.0, 'count': 0})
                methods[key]['amount'] += m.amount
                methods[key]['count'] += 1
            method_cmds = [(5, 0, 0)] + [
                (0, 0, {'method_name': k, 'amount': v['amount'], 'count': v['count']})
                for k, v in sorted(methods.items(), key=lambda kv: -kv[1]['amount'])
            ]

            w.session_ids = sessions
            w.movement_ids = valid
            w.payment_ids = payments
            w.order_ids = orders_paid
            w.method_line_ids = method_cmds
            w.total_in = total_in
            w.total_out = total_out
            w.total_net = total_in - total_out
            w.total_encaisse = total_encaisse
            w.total_ca_vendu = sum(orders_paid.mapped('amount_total'))
            w.session_count = len(sessions)
            w.movement_count = len(valid)
            w.payment_count = len(payments)
            w.order_count = len(orders_paid)

    def action_print(self):
        """Exporte le suivi (synthèse + encaissements + ventes) en PDF."""
        self.ensure_one()
        return self.env.ref('nation_sportive.action_report_caisse_suivi').report_action(self)


class CaisseSuiviMethodLine(models.TransientModel):
    _name = 'caisse.suivi.method.line'
    _description = "Détail des encaissements par moyen de paiement"
    _order = 'amount desc'

    wizard_id = fields.Many2one('caisse.suivi.wizard', ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id', readonly=True)
    method_name = fields.Char("Moyen de paiement", readonly=True)
    amount = fields.Monetary("Montant encaissé", currency_field='currency_id', readonly=True)
    count = fields.Integer("Nombre d'encaissements", readonly=True)
