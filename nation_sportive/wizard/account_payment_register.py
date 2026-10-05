# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)
from odoo.exceptions import UserError
from odoo.tools.misc import clean_context


class AccountPaymentRegisterCaisse(models.TransientModel):
    _inherit = 'account.payment.register'

    caisse_session_id = fields.Many2one(
        'caisse.session',
        string="Session de caisse",
        domain="[('state', '=', 'open'), ('company_id', '=', caisse_company_id)]",
        help="Enregistrer ce paiement comme entrée en caisse (abonnement vendu).",
    )
    caisse_company_id = fields.Many2one(
        'res.company',
        string="Société (caisse)",
        compute='_compute_caisse_company_id',
        help="Société du club pour filtrer les sessions de caisse.",
    )

    # Détails du chèque : affichés uniquement quand le journal sélectionné est
    # un journal « Chèque » (détection par nom, pour couvrir tous les clubs).
    is_cheque_journal = fields.Boolean(compute='_compute_is_cheque_journal')
    cheque_bearer_name = fields.Char(string="Nom du porteur du chèque")
    cheque_number = fields.Char(string="Numéro de chèque")
    cheque_description = fields.Char(string="Description du chèque")
    cheque_date = fields.Date(string="Date du chèque")

    @api.depends('journal_id')
    def _compute_is_cheque_journal(self):
        for wiz in self:
            name = (wiz.journal_id.name or '').lower()
            wiz.is_cheque_journal = (
                ('chèque' in name or 'cheque' in name) and 'migration' not in name
            )

    @api.depends('line_ids')
    def _compute_caisse_company_id(self):
        """Détermine la société pour filtrer les sessions de caisse.
        Utilise la société du club (commande de vente) plutôt que la société de la facture,
        car avec invoice_via_parent la facture est sous la société mère (CHAZAL)
        alors que la session de caisse est ouverte dans le club.
        """
        for wiz in self:
            company = False
            if wiz.line_ids:
                move = wiz.line_ids[0].move_id
                if move.exists() and move.is_invoice():
                    for line in move.invoice_line_ids:
                        if hasattr(line, 'sale_line_ids') and line.sale_line_ids:
                            company = line.sale_line_ids[0].order_id.company_id
                            break
            if not company:
                company = self.env.company
            wiz.caisse_company_id = company

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'caisse_session_id' not in res:
            line_ids = []
            if res.get('line_ids'):
                for cmd in res['line_ids']:
                    if isinstance(cmd, (list, tuple)) and len(cmd) == 3 and cmd[0] == 6:
                        line_ids = cmd[2]
                        break

            # Priorité 1 : session de la commande de vente liée
            if line_ids:
                move = self.env['account.move.line'].browse(line_ids[0]).move_id
                if move.is_invoice():
                    for line in move.invoice_line_ids:
                        if hasattr(line, 'sale_line_ids') and line.sale_line_ids:
                            order = line.sale_line_ids[0].order_id
                            if order.caisse_session_id and order.caisse_session_id.state == 'open':
                                res['caisse_session_id'] = order.caisse_session_id.id
                                break

            # Priorité 2 : session ouverte du caissier dans son club (société courante)
            if not res.get('caisse_session_id'):
                open_session = self.env['caisse.session'].search([
                    ('user_id', '=', self.env.user.id),
                    ('state', '=', 'open'),
                    ('company_id', '=', self.env.company.id),
                ], limit=1)
                if open_session:
                    res['caisse_session_id'] = open_session.id
                else:
                    raise UserError(_(
                        "Aucune session de caisse ouverte pour votre utilisateur dans votre club. "
                        "Ouvrez une session de caisse (menu Caisse → Sessions) avant d'enregistrer un paiement."
                    ))
        return res

    def _cheque_vals(self):
        if not self.is_cheque_journal:
            return {}
        return {
            'cheque_bearer_name': self.cheque_bearer_name,
            'cheque_number': self.cheque_number,
            'cheque_description': self.cheque_description,
            'cheque_date': self.cheque_date,
        }

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        if self.caisse_session_id:
            vals['caisse_session_id'] = self.caisse_session_id.id
        vals.update(self._cheque_vals())
        return vals

    def _create_payment_vals_from_batch(self, batch_result):
        vals = super()._create_payment_vals_from_batch(batch_result)
        if self.caisse_session_id:
            vals['caisse_session_id'] = self.caisse_session_id.id
        vals.update(self._cheque_vals())
        return vals

    def _create_payments(self):
        self.ensure_one()
        batches = []
        for batch in self.batches:
            batch_account = self._get_batch_account(batch)
            if self.require_partner_bank_account and (not batch_account or not batch_account.allow_out_payment):
                continue
            batches.append(batch)

        if not batches:
            raise UserError(_(
                "To record payments with %(payment_method)s, the recipient bank account must be manually validated. You should go on the partner bank account in order to validate it.",
                payment_method=self.payment_method_line_id.name,
            ))

        first_batch_result = batches[0]
        edit_mode = self.can_edit_wizard and (len(first_batch_result['lines']) == 1 or self.group_payment)
        to_process = []

        if edit_mode:
            payment_vals = self._create_payment_vals_from_wizard(first_batch_result)
            to_process_values = {
                'create_vals': payment_vals,
                'to_reconcile': first_batch_result['lines'],
                'batch': first_batch_result,
            }
            if self.writeoff_is_exchange_account and self.currency_id == self.company_currency_id:
                total_batch_residual = sum(first_batch_result['lines'].mapped('amount_residual_currency'))
                to_process_values['rate'] = abs(total_batch_residual / self.amount) if self.amount else 0.0
            to_process.append(to_process_values)
        else:
            if not self.group_payment:
                lines_to_pay = self._get_total_amounts_to_pay(batches)['lines'] if self.installments_mode in ('next', 'overdue', 'before_date') else self.line_ids
                new_batches = []
                for batch_result in batches:
                    for line in batch_result['lines']:
                        if line not in lines_to_pay:
                            continue
                        new_batches.append({
                            **batch_result,
                            'payment_values': {
                                **batch_result['payment_values'],
                                'payment_type': 'inbound' if line.balance > 0 else 'outbound'
                            },
                            'lines': line,
                        })
                batches = new_batches
            for batch_result in batches:
                to_process.append({
                    'create_vals': self._create_payment_vals_from_batch(batch_result),
                    'to_reconcile': batch_result['lines'],
                    'batch': batch_result,
                })

        lines = sum((batch_result['lines'] for batch_result in batches), self.env['account.move.line'])
        from_sibling_companies = self._from_sibling_companies(lines)
        if from_sibling_companies and lines.company_id.sudo().root_id not in self.env.companies:
            self.env(context={**self.env.context, "dont_redirect_to_payments": True})

        wizard = self.sudo() if from_sibling_companies else self
        payments = wizard.with_context(clean_context(self.env.context))._init_payments(to_process, edit_mode=edit_mode)
        wizard._post_payments(to_process, edit_mode=edit_mode)
        wizard._reconcile_payments(to_process, edit_mode=edit_mode)
        payments = payments.sudo(flag=False)

        self._create_caisse_movements_from_payments(payments)
        # Forcer le flush ORM pour que amount_residual soit à jour avant la vérification
        self.env.flush_all()
        self.env.invalidate_all()
        # Récupérer les commandes directement depuis les factures du wizard
        sale_orders = self._get_sale_orders_from_invoices()
        if sale_orders:
            sale_orders._refresh_x_subscription_active()

        # Envoi contrat + recu apres reconciliation (invoice_ids est peuple ici)
        for payment in payments:
            try:
                payment._send_contract_and_receipt()
            except Exception:
                _logger.exception(
                    "Erreur envoi contrat/recu apres paiement %s", payment.name
                )
        return payments

    def _check_subscription_requirements(self):
        """Bloque le paiement si le contrat n'est pas signé ou si la fiche client est incomplète."""
        invoices = self.sudo().line_ids.mapped('move_id').filtered(lambda m: m.is_invoice())
        orders = invoices.mapped('invoice_line_ids.sale_line_ids.order_id').filtered(
            lambda o: o.is_subscription
        )
        if not orders:
            return

        errors = []
        for order in orders:
            partner = order.partner_id

            # 1. Contrat signé obligatoire
            if not order.signature:
                errors.append(
                    _("Contrat non signé : veuillez signer le contrat %s avant d'enregistrer le paiement.")
                    % order.name
                )

            # 2. Téléphone obligatoire
            if not partner.phone :#and not partner.mobile:
                errors.append(
                    _("Téléphone manquant pour le client « %s ». Veuillez compléter la fiche contact.")
                    % partner.name
                )

            # 3. CIN obligatoire pour les particuliers
            if not partner.is_company and not partner.cin:
                errors.append(
                    _("CIN manquant pour le client « %s ». Veuillez compléter la fiche contact.")
                    % partner.name
                )

            # 4. Source d'acquisition obligatoire
            if not partner.acquisition_source_id:
                errors.append(
                    _("Source d'acquisition manquante pour « %s ». Veuillez compléter la fiche contact.")
                    % partner.name
                )

        if errors:
            raise UserError("\n\n".join(errors))

    def action_create_payments(self):
        """Surcharge : ne pas rediriger vers le formulaire paiement si l'utilisateur n'a pas
        accès à la société racine (évite « Access Denied » sur res.company lors du chargement
        breadcrumbs / formulaire).
        """
        if self.is_register_payment_on_draft:
            self.payment_difference_handling = 'open'
        self._check_subscription_requirements()
        payments = self._create_payments()

        if self.env.context.get('dont_redirect_to_payments'):
            return True
        if payments:
            for payment in payments:
                if payment.company_id:
                    root = payment.company_id.sudo().root_id
                    if root and root not in self.env.companies:
                        return True

        action = {
            'name': _('Payments'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'context': {'create': False},
        }
        if len(payments) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': payments.id,
            })
        else:
            action.update({
                'view_mode': 'list,form',
                'domain': [('id', 'in', payments.ids)],
            })
        return action

    def _create_caisse_movements_from_payments(self, payments):
        """Crée un mouvement de caisse pour chaque paiement entrant lié à une session."""
        Movement = self.env['caisse.movement']
        for payment in payments:
            if not payment.caisse_session_id or payment.payment_type != 'inbound':
                continue
            session = payment.caisse_session_id
            if session.state != 'open':
                continue
            amount = payment._get_amount_in_session_currency(session)
            if amount <= 0:
                continue
            sale_order = self.env['sale.order']
            if payment.reconciled_invoice_ids:
                inv = payment.reconciled_invoice_ids[0]
                for line in inv.line_ids:
                    if hasattr(line, 'sale_line_ids') and line.sale_line_ids:
                        sale_order = line.sale_line_ids[0].order_id
                        break
            reason = payment.name or (sale_order.name if sale_order else '')
            if not Movement.search_count([('payment_id', '=', payment.id)]):
                Movement.create({
                    'session_id': session.id,
                    'payment_id': payment.id,
                    'sale_order_id': sale_order.id if sale_order else False,
                    'journal_id': payment.journal_id.id if payment.journal_id else False,
                    'payment_method_line_id': payment.payment_method_line_id.id if payment.payment_method_line_id else False,
                    'movement_type': 'in',
                    'amount': amount,
                    'date': fields.Datetime.to_datetime(payment.date),
                    'reason': reason or 'Paiement reçu',
                })

    def _get_sale_orders_from_invoices(self):
        """Retourne les commandes liées aux factures du wizard.
        Toute la chaîne est en sudo() car avec invoice_via_parent la facture est
        sous la société mère (CHAZAL) et le caissier n'y a pas accès."""
        invoices = self.sudo().line_ids.mapped('move_id')
        sale_orders = invoices.mapped('invoice_line_ids.sale_line_ids.order_id')
        if not sale_orders:
            # Fallback : recherche directe par invoice_ids
            for inv in invoices:
                sale_orders |= self.env['sale.order'].sudo().search([('invoice_ids', 'in', inv.id)])
        return sale_orders.filtered('is_subscription')
