# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class SaleOrderCaisse(models.Model):
    _inherit = 'sale.order'

    caisse_session_id = fields.Many2one(
        'caisse.session',
        string="Session de caisse",
        domain="[('state', '=', 'open')]",
        help="Session de caisse à laquelle rattacher les paiements de cette commande (abonnement). Rempli automatiquement à la création ; obligatoire s'il existe une caisse pour la société.",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'caisse_session_id' not in fields_list:
            return res
        company_id = res.get('company_id') or self.env.context.get('default_company_id') or self.env.company.id
        if not company_id:
            return res
        open_session = self.env['caisse.session'].search([
            ('state', '=', 'open'),
            ('company_id', '=', company_id),
        ], limit=1, order='id desc')
        if open_session:
            res['caisse_session_id'] = open_session.id
        return res

    def _check_require_caisse_session(self):
        """Vérifie qu'une session de caisse ouverte est renseignée lorsque la société a au moins une caisse."""
        Caisse = self.env['caisse.caisse'].sudo()
        for order in self:
            # if order.state not in ('draft', 'sent'):
            #     continue
            # if Caisse.search_count([('company_id', '=', order.company_id.id)]) == 0:
            #     continue
            if not order.caisse_session_id and self.env.user.has_group('nation_sportive.group_caisse_user'):
                raise UserError(_(
                    "Aucune session de caisse ouverte pour la société %(company)s. "
                    "Veuillez ouvrir une session de caisse avant de créer ou enregistrer ce devis.",
                    company=order.company_id.name,
                ))
            if order.caisse_session_id.state != 'open' and self.env.user.has_group('nation_sportive.group_caisse_user'):
                raise UserError(_(
                    "La session de caisse « %(session)s » n'est plus ouverte. "
                    "Veuillez sélectionner une session ouverte.",
                    session=order.caisse_session_id.name,
                ))

    def _confirmation_error_message(self):
        """Ajoute un message bloquant à la confirmation si session caisse absente/fermée."""
        error_msg = super()._confirmation_error_message()
        if error_msg:
            return error_msg
        self.ensure_one()
        has_caisse = self.env['caisse.caisse'].sudo().search_count([('company_id', '=', self.company_id.id)]) > 0
        if not has_caisse:
            return False
        if not self.caisse_session_id and self.env.user.has_group('nation_sportive.group_caisse_user'):
            return _(
                "Aucune session de caisse ouverte pour la société %(company)s. "
                "Veuillez ouvrir une session de caisse avant de confirmer ce devis.",
                company=self.company_id.name,
            )
        if self.caisse_session_id.state != 'open' and self.env.user.has_group('nation_sportive.group_caisse_user'):
            return _(
                "La session de caisse « %(session)s » n'est plus ouverte. "
                "Veuillez sélectionner une session ouverte avant confirmation.",
                session=self.caisse_session_id.name,
            )
        return False

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._check_require_caisse_session()
        return orders

    def write(self, vals):
        res = super().write(vals)
        if res:
            self.filtered(lambda o: o.state in ('draft', 'sent'))._check_require_caisse_session()
        return res

    def action_confirm(self):
        """Empêche la confirmation sans session de caisse ouverte."""
        self._check_require_caisse_session()
        return super().action_confirm()


class AccountMoveCaisse(models.Model):
    _inherit = 'account.move'

    next_installment_date = fields.Date(
        string="Prochaine échéance",
        compute='_compute_installment_info',
        store=True,
        help="Date de la prochaine échéance non payée.",
    )
    next_installment_amount = fields.Monetary(
        string="Montant prochaine échéance",
        compute='_compute_installment_info',
        store=True,
        help="Montant restant dû pour la prochaine échéance.",
    )
    installment_overdue = fields.Boolean(
        string="Échéance en retard",
        compute='_compute_installment_info',
        store=True,
        help="Vrai si une échéance est dépassée et non payée.",
    )
    installment_count = fields.Integer(
        string="Nombre d'échéances",
        compute='_compute_installment_info',
        store=True,
    )
    installment_paid_count = fields.Integer(
        string="Échéances payées",
        compute='_compute_installment_info',
        store=True,
    )
    installment_line_ids = fields.One2many(
        'account.move.line',
        compute='_compute_installment_line_ids',
        string="Détail des échéances",
    )

    @api.depends(
        'line_ids.date_maturity',
        'line_ids.amount_residual',
        'line_ids.reconciled',
        'line_ids.display_type',
        'state',
        'payment_state',
    )
    def _compute_installment_info(self):
        today = fields.Date.context_today(self)
        for move in self:
            move.next_installment_date = False
            move.next_installment_amount = 0.0
            move.installment_overdue = False
            move.installment_count = 0
            move.installment_paid_count = 0

            if move.state != 'posted' or not move.is_invoice():
                continue

            term_lines = move.line_ids.filtered(
                lambda l: l.display_type == 'payment_term' and l.date_maturity
            )
            if not term_lines:
                continue

            move.installment_count = len(term_lines)
            move.installment_paid_count = len(term_lines.filtered('reconciled'))

            # Échéances non payées triées par date
            unpaid = term_lines.filtered(lambda l: not l.reconciled).sorted('date_maturity')
            if not unpaid:
                continue

            first_unpaid = unpaid[0]
            move.next_installment_date = first_unpaid.date_maturity
            move.next_installment_amount = abs(first_unpaid.amount_residual)
            move.installment_overdue = first_unpaid.date_maturity < today

    @api.depends('line_ids.display_type', 'line_ids.date_maturity')
    def _compute_installment_line_ids(self):
        for move in self:
            move.installment_line_ids = move.line_ids.filtered(
                lambda l: l.display_type == 'payment_term' and l.date_maturity
            ).sorted('date_maturity')

    def _get_invoice_in_payment_state(self):
        """Surcharge du module Enterprise 'accountant' : les factures passent directement
        à 'paid' (Payé) au lieu de rester bloquées en 'in_payment' (En cours de paiement).
        Cela évite d'avoir à faire un rapprochement bancaire pour chaque paiement."""
        return 'paid'

    def action_button_draft_restricted(self):
        """Bouton « Reset to Draft » du formulaire facture : réservé à la responsable des
        réclamations. Ne remplace PAS button_draft() lui-même : cette méthode est aussi
        utilisée en interne par Odoo pour du nettoyage légitime (ex: account.payment.unlink()
        remet l'écriture liée en brouillon avant de la supprimer, lors d'une resynchronisation
        de rapprochement bancaire) et ne doit pas être bloquée dans ce cas-là."""
        if not self.env.su and not self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ):
            raise AccessError(_(
                "Seule la responsable des réclamations peut remettre une facture en brouillon."
            ))
        return self.button_draft()

    def action_reverse(self):
        """Seule la responsable des réclamations peut créer un avoir."""
        if not self.env.su and not self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ):
            raise AccessError(_(
                "Seule la responsable des réclamations peut créer un avoir."
            ))
        return super().action_reverse()


class AccountPaymentCaisse(models.Model):
    _inherit = 'account.payment'

    caisse_session_id = fields.Many2one(
        'caisse.session',
        string="Session de caisse",
        domain="[('state', '=', 'open')]",
        help="Enregistrer ce paiement comme entrée dans cette session (abonnement vendu).",
    )

    # Détails du chèque (renseignés depuis le wizard de paiement quand le journal
    # sélectionné est un journal « Chèque »). Conservés sur le paiement pour traçabilité.
    cheque_bearer_name = fields.Char(string="Nom du porteur du chèque")
    cheque_number = fields.Char(string="Numéro de chèque")
    cheque_description = fields.Char(string="Description du chèque")
    cheque_date = fields.Date(string="Date du chèque")
    is_cheque_journal = fields.Boolean(
        compute='_compute_is_cheque_journal',
        store=True,
        help="Technique : vrai si le journal du paiement est un journal « Chèque » (détection par nom).",
    )

    # Contrôle du chèque : effectué par la responsable des réclamations à l'échéance
    # (cheque_date). Champs en lecture seule, modifiables uniquement via le bouton
    # action_controler_cheque (traçabilité qui/quand).
    cheque_controle = fields.Boolean(string="Chèque contrôlé", copy=False, readonly=True)
    cheque_controle_date = fields.Datetime(string="Date de contrôle", copy=False, readonly=True)
    cheque_controle_user_id = fields.Many2one(
        'res.users', string="Contrôlé par", copy=False, readonly=True,
    )

    # Suivi du chèque : cycle de vie après encaissement en banque. Modifiable uniquement
    # via les boutons action_cheque_* (traçabilité + blocage automatique de l'abonnement
    # en cas d'impayé). Réservé aux groupes Contrôle caisse (Siège) et Réclamations.
    cheque_status = fields.Selection(
        [
            ('enclub', "En club"),
            ('portefeuille', "En portefeuille"),
            ('encaisse', "Encaissé"),
            ('impaye', "Impayé"),
            ('regularise', "Régularisé"),
        ],
        string="Suivi du chèque",
        copy=False,
        default='enclub',
        readonly=True,
        tracking=True,
    )

    @api.depends('journal_id')
    def _compute_is_cheque_journal(self):
        for payment in self:
            name = (payment.journal_id.name or '').lower()
            payment.is_cheque_journal = (
                ('chèque' in name or 'cheque' in name) and 'migration' not in name
            )

    def action_controler_cheque(self):
        if not self.env.su and not self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ):
            raise AccessError(_(
                "Seule la responsable des réclamations peut contrôler un chèque."
            ))
        for payment in self:
            if not payment.is_cheque_journal:
                raise UserError(_(
                    "Le contrôle de chèque n'est disponible que pour les paiements "
                    "réglés par un journal « Chèque »."
                ))
        self.write({
            'cheque_controle': True,
            'cheque_controle_date': fields.Datetime.now(),
            'cheque_controle_user_id': self.env.user.id,
        })

    def _check_group_controle_caisse(self):
        if self.env.su:
            return
        if not (
            self.env.user.has_group('nation_sportive.group_nation_sportive_controle_caisse')
            or self.env.user.has_group('nation_sportive.group_nation_sportive_superviseur_caisse_reclamations')
            or self.env.user.has_group('nation_sportive.group_nation_sportive_superviseur_caisse_cloture')
        ):
            raise AccessError(_(
                "Seuls le Contrôle caisse (Siège), la responsable des réclamations et le "
                "Superviseur caisse (Siège) – Clôture / Rapprochement peuvent modifier le "
                "suivi de ce chèque."
            ))

    def _check_is_cheque(self):
        for payment in self:
            if not payment.is_cheque_journal:
                raise UserError(_(
                    "Cette action n'est disponible que pour les paiements réglés par "
                    "un journal « Chèque »."
                ))

    def _get_related_subscription_orders(self):
        """Abonnements (sale.order) liés à ce(s) paiement(s) via la facture rapprochée."""
        invoices = self.env['account.move']
        for payment in self.sudo():
            invoices |= payment.invoice_ids | payment.reconciled_invoice_ids
        if not invoices:
            return self.env['sale.order']
        return invoices.mapped('invoice_line_ids.sale_line_ids.order_id').filtered('is_subscription')

    def action_cheque_portfeuil(self):
        """Chèque remonté du club au siège : il passe en portefeuille."""
        self._check_is_cheque()
        self.write({'cheque_status': 'portefeuille'})


    def action_cheque_encaisser(self):
        """Chèque déposé et effectivement encaissé en banque."""
        self._check_group_controle_caisse()
        self._check_is_cheque()
        self.write({'cheque_status': 'encaisse'})

    def action_cheque_impaye(self):
        """Chèque rejeté par la banque : on bloque l'abonnement lié le temps que le
        client régularise sa situation."""
        self._check_group_controle_caisse()
        self._check_is_cheque()
        self.write({'cheque_status': 'impaye'})
        orders = self._get_related_subscription_orders().filtered(
            lambda o: o.subscription_state == '3_progress' and o.state in ('sale', 'done')
        )
        for order in orders.filtered(lambda o: not o.ns_blocage_manuel):
            order.sudo().action_bloquer_abonnement(
                motif=_("Chèque impayé (paiement %s)") % ', '.join(self.mapped('name'))
            )

    def action_cheque_regulariser(self):
        """Le client a régularisé sa situation (nouveau chèque, espèces...) : on
        réactive l'abonnement bloqué suite à l'impayé."""
        self._check_group_controle_caisse()
        self._check_is_cheque()
        self.write({'cheque_status': 'regularise'})
        orders = self._get_related_subscription_orders().filtered(
            lambda o: o.subscription_state == '4_paused' and o.state in ('sale', 'done')
        )
        for order in orders:
            order.sudo().action_reactiver_abonnement()

    @api.depends('reconciled_invoice_ids.payment_state', 'move_id.line_ids.amount_residual')
    def _compute_state(self):
        """Les paiements liés à une session de caisse passent directement à 'paid'.
        Pas besoin de rapprochement bancaire pour les encaissements en caisse."""
        super()._compute_state()
        for payment in self:
            if payment.caisse_session_id and payment.state == 'in_process':
                payment.state = 'paid'

    def _get_outstanding_account(self, payment_type):
        """Surcharge pour éviter 'Access to unauthorized or invalid companies' lorsque
        company_id.root_id est une société à laquelle l'utilisateur n'a pas accès
        (ex. caissier limité à un club, root = siège). On restreint allowed_company_ids
        aux sociétés autorisées pour l'utilisateur.
        """
        account_ref = (
            'account_journal_payment_debit_account_id'
            if payment_type == 'inbound'
            else 'account_journal_payment_credit_account_id'
        )
        user_company_ids = set(self.env.user._get_company_ids())
        root_ids = self.company_id.root_id.ids
        allowed_ids = [c for c in root_ids if c in user_company_ids]
        if not allowed_ids:
            allowed_ids = [self.company_id.id]
        chart_template = self.with_context(allowed_company_ids=allowed_ids).env['account.chart.template']
        outstanding_account = (
            chart_template.ref(account_ref, raise_if_not_found=False)
            or self.company_id.transfer_account_id
        )
        if not outstanding_account:
            raise UserError(_("No outstanding account could be found to make the payment"))
        return outstanding_account

    def _check_can_cancel_payment(self):
        """Seul le superviseur caisse (Réclamations) peut annuler un paiement."""
        if self.env.su:
            return
        if not self.env.user.has_group('nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'):
            group = self.env.ref('nation_sportive.group_nation_sportive_superviseur_caisse_reclamations')
            contacts = ', '.join(group.sudo().all_user_ids.mapped('name')) or _("aucun utilisateur configuré")
            raise AccessError(_(
                "Seul le superviseur caisse (Réclamations) peut annuler un paiement. "
                "Merci de prendre contact avec : %(contacts)s",
                contacts=contacts,
            ))

    def action_cancel(self):
        # self._check_can_cancel_payment()
        return super().action_cancel()

    def action_reject(self):
        # self._check_can_cancel_payment()
        return super().action_reject()

    def action_draft(self):
        """Seules la responsable des réclamations et la superviseure clôture/rapprochement
        peuvent remettre un paiement en brouillon."""
        if (
            not self.env.su
            and not self.env.user.has_group(
                'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
            )
            and not self.env.user.has_group(
                'nation_sportive.group_nation_sportive_superviseur_caisse_cloture'
            )
        ):
            raise AccessError(_(
                "Seules la responsable des réclamations et la superviseure clôture/"
                "rapprochement peuvent remettre un paiement en brouillon."
            ))
        return super().action_draft()

    def action_mark_as_paid(self):
        """Force le passage d'un paiement de « En cours » à « Payé » (ex: paiement dont le
        rapprochement ne se fait pas automatiquement). Réservé à la responsable des
        réclamations."""
        if not self.env.su and not self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ) and not self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_cloture'
        ): 
            raise AccessError(_(
                "Seule la responsable des réclamations peut marquer un paiement comme payé."
            ))
        if any(payment.state != 'in_process' for payment in self):
            raise UserError(_(
                "Seuls les paiements « En cours » peuvent être marqués comme payés."
            ))
        self.state = 'paid'

    _CAISSE_MOVEMENT_SYNC_FIELDS = {
        'amount', 'currency_id', 'journal_id', 'payment_method_line_id', 'caisse_session_id',
    }

    def write(self, vals):
        """Rafraîchit le résumé de caisse dès que l'état du paiement change,
        quel que soit le chemin emprunté (bouton Annuler/Rejeter, wizard,
        remise en brouillon, action de liste…) : `action_cancel`/`action_reject`
        ne sont pas les seules façons de faire passer un paiement à
        canceled/rejected, donc le rafraîchissement ne peut pas dépendre
        uniquement de ces deux méthodes."""
        sync_movement = bool(self._CAISSE_MOVEMENT_SYNC_FIELDS & set(vals))
        res = super().write(vals)
        if 'state' in vals:
            self._refresh_caisse_session_summary()
            self._refresh_related_subscriptions()
        if sync_movement:
            self._sync_caisse_movement()
        return res

    def _sync_caisse_movement(self):
        """Répercute sur le mouvement de caisse lié les changements faits après coup sur
        le paiement (montant, journal, moyen de paiement, session de caisse). Sans cette
        synchro, le mouvement (et donc les totaux « Montants par journal » de la session)
        restait figé sur les valeurs saisies à la création du paiement.
        journal_id est un cas particulier : il doit toujours refléter le journal du
        paiement, quel que soit l'état de la session (le mouvement ne doit jamais afficher
        un journal différent de celui réellement utilisé pour le paiement). Les autres
        champs (session_id, montant, moyen de paiement) restent protégés sur une session
        déjà clôturée/validée pour un utilisateur standard (mêmes droits que
        caisse.movement.write()) ; seule la responsable clôture caisse peut les corriger
        après coup."""
        Movement = self.env['caisse.movement'].sudo()
        can_force_closed = self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_cloture'
        )
        sessions_to_recompute = self.env['caisse.session']
        for payment in self:
            movement = Movement.search([('payment_id', '=', payment.id)], limit=1)
            if not movement:
                continue
            old_session = movement.session_id

            # journal_id : toujours synchronisé, même sur une session fermée/validée.
            payment_journal_id = payment.journal_id.id if payment.journal_id else False
            if movement.journal_id.id != payment_journal_id:
                movement.write({'journal_id': payment_journal_id})
                sessions_to_recompute |= old_session

            if old_session.state != 'open' and not can_force_closed:
                continue
            new_session = payment.caisse_session_id or old_session
            if new_session.state != 'open' and not can_force_closed:
                continue
            amount = payment._get_amount_in_session_currency(new_session)
            if amount <= 0:
                continue
            movement.write({
                'session_id': new_session.id,
                'payment_method_line_id': payment.payment_method_line_id.id if payment.payment_method_line_id else False,
                'amount': amount,
            })
            sessions_to_recompute |= old_session | new_session
        sessions_to_recompute._update_journal_summary()

    def _refresh_caisse_session_summary(self):
        """Recalcule le résumé de caisse des sessions impactées par un mouvement
        lié à ce(s) paiement(s) (ex: paiement annulé/rejeté après coup)."""
        sessions = self.env['caisse.movement'].sudo().search([
            ('payment_id', 'in', self.ids),
        ]).session_id
        if sessions:
            sessions._update_journal_summary()

    def _refresh_related_subscriptions(self):
        """Si ce paiement (maintenant annulé/rejeté) était rattaché à un abonnement,
        la facture n'est plus payée : on remet immédiatement l'abonnement en pause
        plutôt que d'attendre le cron quotidien."""
        invoices = self.env['account.move']
        for payment in self.sudo():
            invoices |= payment.invoice_ids | payment.reconciled_invoice_ids
        if not invoices:
            return
        orders = invoices.mapped('invoice_line_ids.sale_line_ids.order_id').filtered('is_subscription')
        if orders:
            orders._refresh_x_subscription_active()

    def _get_amount_in_session_currency(self, session):
        """Montant du paiement dans la devise de la session (devise société)."""
        if self.currency_id == session.currency_id:
            return self.amount
        return self.currency_id._convert(
            self.amount,
            session.currency_id,
            self.company_id,
            self.date,
        )
