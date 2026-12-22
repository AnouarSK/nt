# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models


class MemberHistoryPopup(models.TransientModel):
    _name = 'member.history.popup'
    _description = "Historique multi-club d'un membre (devis, abonnements, paiements)"

    partner_id = fields.Many2one('res.partner', string="Membre", required=True, readonly=True)

    summary_html = fields.Html("Résumé", compute='_compute_history', readonly=True, sanitize=False)
    order_line_ids = fields.One2many(
        'member.history.order.line', 'wizard_id',
        compute='_compute_history', string="Devis / Commandes (tous clubs)",
    )
    payment_line_ids = fields.One2many(
        'member.history.payment.line', 'wizard_id',
        compute='_compute_history', string="Paiements (tous clubs)",
    )
    order_count = fields.Integer(compute='_compute_history')
    payment_count = fields.Integer(compute='_compute_history')
    club_count = fields.Integer(compute='_compute_history')

    @api.depends('partner_id')
    def _compute_history(self):
        for w in self:
            w.order_line_ids = [(5, 0, 0)]
            w.payment_line_ids = [(5, 0, 0)]
            w.summary_html = ''
            w.order_count = w.payment_count = w.club_count = 0
            if not w.partner_id:
                continue

            # sudo() volontaire : la séparation par société empêche un caissier de voir les
            # devis/paiements d'un membre saisis dans un AUTRE club. Ce popup existe précisément
            # pour lever cette limite et donner une vision complète, tous clubs confondus
            # (même logique déjà utilisée par search_partner_ids_by_subscription()).
            #
            # order_line_ids / payment_line_ids ne sont PAS des Many2many vers sale.order /
            # account.payment : un Many2many calculé en sudo() laisse passer la recherche des
            # ID, mais la liste intégrée dans la vue relit ensuite ces enregistrements avec les
            # droits réels de l'utilisateur (pas en sudo) pour les afficher — un caissier
            # retombait donc sur l'AccessError qu'on cherche justement à contourner ici. On
            # copie donc les valeurs utiles dans des lignes techniques dédiées (aucun lien vers
            # sale.order / account.payment), qui n'ont pas cette restriction par société.
            orders = self.env['sale.order'].sudo().search([
                ('partner_id', '=', w.partner_id.id),
            ], order='date_order desc')
            # Abonnements d'un autre client (payeur) dont ce membre fait partie des
            # membres famille.
            family_members = self.env['sale.order.family.member'].sudo().search([
                ('partner_id', '=', w.partner_id.id),
            ])
            member_of = {m.order_id: m for m in family_members if m.order_id not in orders}
            orders = (orders | self.env['sale.order'].sudo().concat(*member_of)).sorted(
                lambda o: o.date_order or fields.Datetime.from_string('1970-01-01'), reverse=True)
            payments = self.env['account.payment'].sudo().search([
                ('partner_id', '=', w.partner_id.id),
                ('payment_type', '=', 'inbound'),
            ], order='date desc')

            w.order_line_ids = [(5, 0, 0)] + [
                (0, 0, {
                    'company_id': o.company_id.id,
                    'currency_id': o.currency_id.id,
                    'name': o.name,
                    'date_order': o.date_order,
                    'plan_name': o.plan_id.name or '',
                    'start_date': o.start_date,
                    'end_date': o.end_date,
                    'amount_total': o.amount_total,
                    'subscription_state': dict(
                        o._fields['subscription_state'].selection or []
                    ).get(o.subscription_state, o.subscription_state or ''),
                    'state': dict(o._fields['state'].selection or []).get(o.state, o.state or ''),
                    'role': w._member_role(o, member_of.get(o)),
                })
                for o in orders
            ]
            w.payment_line_ids = [(5, 0, 0)] + [
                (0, 0, {
                    'company_id': p.company_id.id,
                    'currency_id': p.currency_id.id,
                    'name': p.name,
                    'date': p.date,
                    'amount': p.amount,
                    'journal_name': p.journal_id.name or '',
                    'state': dict(p._fields['state'].selection or []).get(p.state, p.state or ''),
                })
                for p in payments
            ]
            w.order_count = len(orders)
            w.payment_count = len(payments)
            w.club_count = len(orders.company_id)
            w.summary_html = w._build_summary_html(orders, payments, member_of)

    def _member_role(self, order, family_member):
        if not family_member:
            return "Titulaire"
        role = "Membre famille (payeur : %s)" % (order.partner_id.name or '')
        if not family_member.club_access:
            role += " — sans accès club"
        return role

    def _build_summary_html(self, orders, payments, member_of=None):
        self.ensure_one()
        member_of = member_of or {}
        clubs = sorted(set(orders.mapped('company_id.name')))
        parts = ["<p><strong>%s</strong> — %s devis/commande(s) trouvé(s) dans <strong>%s</strong> club(s)%s%s.</p>" % (
            self.partner_id.name,
            len(orders),
            len(clubs),
            (" : " + ', '.join(clubs)) if clubs else '',
            (", dont %s en tant que membre famille" % len(member_of)) if member_of else '',
        )]

        active_subs = orders.filtered(
            lambda o: o.is_subscription and o.subscription_state == '3_progress'
        )
        if active_subs:
            parts.append("<p style='color:#2e7d32;'><strong>Abonnement(s) actif(s) :</strong></p><ul>")
            for o in active_subs:
                parts.append("<li>%s — %s — %s : du %s au %s%s</li>" % (
                    o.company_id.name,
                    o.name,
                    o.plan_id.name or '',
                    o.start_date.strftime('%d/%m/%Y') if o.start_date else '?',
                    o.end_date.strftime('%d/%m/%Y') if o.end_date else '?',
                    (" — %s" % self._member_role(o, member_of[o])) if o in member_of else '',
                ))
            parts.append("</ul>")
        else:
            parts.append("<p style='color:#b71c1c;'><strong>Aucun abonnement actif actuellement.</strong></p>")

        paused_subs = orders.filtered(
            lambda o: o.is_subscription and o.subscription_state == '4_paused'
        )
        if paused_subs:
            parts.append("<p style='color:#e65100;'><strong>Abonnement(s) en pause :</strong> %s</p>" % (
                ', '.join("%s (%s)" % (o.name, o.company_id.name) for o in paused_subs)
            ))

        valid_payments = payments.filtered(lambda p: p.state not in ('canceled', 'rejected'))
        total_paid = sum(valid_payments.mapped('amount'))
        parts.append("<p><strong>Total encaissé (tous clubs) :</strong> %s MAD sur %s paiement(s).</p>" % (
            '{:,.2f}'.format(total_paid), len(valid_payments)
        ))

        return ''.join(parts)


class MemberHistoryOrderLine(models.TransientModel):
    _name = 'member.history.order.line'
    _description = "Historique multi-club : ligne devis/commande (copie en lecture, sans lien réel vers sale.order — cf. member.history.popup)"
    _order = 'date_order desc'

    wizard_id = fields.Many2one('member.history.popup', ondelete='cascade')
    currency_id = fields.Many2one('res.currency', readonly=True)
    company_id = fields.Many2one('res.company', string="Club", readonly=True)
    name = fields.Char(string="Devis / Commande", readonly=True)
    date_order = fields.Datetime(string="Date", readonly=True)
    plan_name = fields.Char(string="Plan", readonly=True)
    start_date = fields.Date(string="Date de début", readonly=True)
    end_date = fields.Date(string="Date de fin", readonly=True)
    amount_total = fields.Monetary(string="Total", currency_field='currency_id', readonly=True)
    subscription_state = fields.Char(string="État abonnement", readonly=True)
    state = fields.Char(string="État devis", readonly=True)
    role = fields.Char(string="Rôle", readonly=True)


class MemberHistoryPaymentLine(models.TransientModel):
    _name = 'member.history.payment.line'
    _description = "Historique multi-club : ligne paiement (copie en lecture, sans lien réel vers account.payment — cf. member.history.popup)"
    _order = 'date desc'

    wizard_id = fields.Many2one('member.history.popup', ondelete='cascade')
    currency_id = fields.Many2one('res.currency', readonly=True)
    company_id = fields.Many2one('res.company', string="Club", readonly=True)
    name = fields.Char(string="Paiement", readonly=True)
    date = fields.Datetime(string="Date", readonly=True)
    amount = fields.Monetary(string="Montant", currency_field='currency_id', readonly=True)
    journal_name = fields.Char(string="Journal", readonly=True)
    state = fields.Char(string="État", readonly=True)
