# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class InstallmentPaymentWizard(models.TransientModel):
    _name = 'installment.payment.wizard'
    _description = "Valider une échéance : créer le paiement associé"

    move_line_id = fields.Many2one('account.move.line', string="Échéance", required=True, readonly=True)
    move_id = fields.Many2one(related='move_line_id.move_id', string="Facture", readonly=True)
    # Le partenaire de la FACTURE (toujours renseigné) plutôt que celui de la ligne
    # d'échéance elle-même (move_line_id.partner_id peut être vide sur certaines
    # écritures, notamment issues de migrations).
    partner_id = fields.Many2one(related='move_id.partner_id', string="Client", readonly=True)
    date_maturity = fields.Date(related='move_line_id.date_maturity', string="Date d'échéance", readonly=True)
    company_id = fields.Many2one(related='move_line_id.company_id', string="Société", readonly=True)
    currency_id = fields.Many2one(related='move_line_id.company_currency_id', readonly=True)

    amount = fields.Monetary("Montant à encaisser", required=True, currency_field='currency_id')
    payment_date = fields.Date("Date de paiement", required=True, default=fields.Date.context_today)
    journal_id = fields.Many2one(
        'account.journal', string="Journal", required=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
    )
    payment_method_line_id = fields.Many2one(
        'account.payment.method.line', string="Moyen de paiement", required=True,
        domain="[('journal_id', '=', journal_id)]",
    )
    previous_payment_info = fields.Char(
        "Moyen de paiement déduit de",
        compute='_compute_previous_payment_info',
        help="Indique de quelle échéance précédente (sur la même facture) le moyen de "
             "paiement par défaut a été repris.",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line_id = res.get('move_line_id')
        if not line_id:
            return res
        line = self.env['account.move.line'].browse(line_id)
        if 'amount' in fields_list and not res.get('amount'):
            res['amount'] = abs(line.amount_residual)
        journal, method_line = self._get_previous_installment_payment_method(line)
        if journal and 'journal_id' in fields_list:
            res['journal_id'] = journal.id
        if method_line and 'payment_method_line_id' in fields_list:
            res['payment_method_line_id'] = method_line.id
        return res

    def _get_previous_installment_payment_method(self, line):
        """Cherche, sur la MÊME facture, l'échéance précédente (date d'échéance antérieure)
        déjà payée, et retourne le journal / moyen de paiement du paiement qui l'a réglée."""
        prev_line = self.env['account.move.line'].search([
            ('move_id', '=', line.move_id.id),
            ('display_type', '=', 'payment_term'),
            ('id', '!=', line.id),
            ('date_maturity', '<', line.date_maturity),
            ('reconciled', '=', True),
        ], order='date_maturity desc', limit=1)
        if not prev_line:
            return self.env['account.journal'], self.env['account.payment.method.line']
        partials = prev_line.matched_debit_ids | prev_line.matched_credit_ids
        counterpart_lines = (
            partials.mapped('credit_move_id') | partials.mapped('debit_move_id')
        ) - prev_line
        payment = counterpart_lines.mapped('move_id.origin_payment_id')[:1]
        if payment:
            return payment.journal_id, payment.payment_method_line_id
        return self.env['account.journal'], self.env['account.payment.method.line']

    @api.depends('move_line_id')
    def _compute_previous_payment_info(self):
        for w in self:
            if not w.move_line_id:
                w.previous_payment_info = ''
                continue
            journal, method_line = w._get_previous_installment_payment_method(w.move_line_id)
            if journal:
                w.previous_payment_info = _(
                    "Moyen de paiement repris de l'échéance précédente réglée via « %s ».",
                ) % (method_line.name or journal.name)
            else:
                w.previous_payment_info = _(
                    "Aucune échéance précédente payée trouvée sur cette facture : "
                    "merci de choisir le moyen de paiement manuellement."
                )

    def action_confirm(self):
        self.ensure_one()
        if self.amount <= 0:
            raise UserError(_("Le montant doit être strictement positif."))
        line = self.move_line_id
        if line.reconciled:
            raise UserError(_("Cette échéance est déjà payée."))
        if not self.journal_id or not self.payment_method_line_id:
            raise UserError(_("Merci de renseigner le journal et le moyen de paiement."))

        payment = self.env['account.payment'].sudo().create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.partner_id.id,
            'amount': self.amount,
            'date': self.payment_date,
            'journal_id': self.journal_id.id,
            'payment_method_line_id': self.payment_method_line_id.id,
            'company_id': self.company_id.id,
            'memo': _("Échéance du %(date)s — %(invoice)s", date=self.date_maturity, invoice=self.move_id.name),
        })
        payment.action_post()

        # Réconciliation ciblée précisément sur CETTE échéance (pas l'auto-matching FIFO
        # de toute la facture), pour respecter le choix explicite de l'utilisateur.
        receivable_lines = payment.move_id.line_ids.filtered(
            lambda l: l.account_id == line.account_id and not l.reconciled
        )
        (line + receivable_lines).sudo().reconcile()

        # Réévaluer l'activation de l'abonnement (comme le paiement standard) : payer une
        # échéance en retard doit réactiver l'abonnement sans attendre une autre action.
        self.env.flush_all()
        self.env.invalidate_all()
        orders = line.move_id.sudo().invoice_line_ids.sale_line_ids.order_id.filtered('is_subscription')
        if orders:
            orders._refresh_x_subscription_active()

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': payment.id,
        }
