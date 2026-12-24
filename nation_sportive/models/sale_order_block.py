# -*- coding: utf-8 -*-
import logging

from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import format_amount, format_date

_logger = logging.getLogger(__name__)

_SALE_READONLY_GROUPS = [
    'nation_sportive.group_nation_sportive_superviseur_caisse_cloture',
    'nation_sportive.group_nation_sportive_admin_operationnel',
]

_GROUP_RECLAMATIONS = 'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
_GROUP_CONTROLE_CAISSE = 'nation_sportive.group_nation_sportive_controle_caisse'
# Société mère (SACHA EDY) : pas de caisse/club physique, aucune vente ne doit y être créée.
_HOLDING_COMPANY_ID = 1


class SaleOrderBlock(models.Model):
    _inherit = 'sale.order'

    def _check_is_subscription(self):
        self.ensure_one()
        if not self.is_subscription:
            raise UserError(_("Cette commande n'est pas un abonnement."))

    def _check_group_reclamations(self):
        if self.env.su:
            return
        if self.env.user.has_group(_GROUP_RECLAMATIONS) or self.env.user.has_group(_GROUP_CONTROLE_CAISSE):
            return
        raise UserError(_(
            "Seul le Superviseur Réclamations ou le Contrôle caisse (Siège) peut "
            "bloquer ou réactiver un abonnement."
        ))

    # --- Blocage manuel (Superviseur Réclamations / Contrôle caisse) ---
    # Tant que ns_blocage_manuel est coché, la règle d'activation renvoie False :
    # aucun paiement, recalcul ni traitement quotidien ne peut réactiver l'abonnement.
    # Seul le bouton « Réactiver abonnement » lève le blocage.
    ns_blocage_manuel = fields.Boolean(
        string='Bloqué manuellement', copy=False, readonly=True, tracking=True,
        help="Abonnement bloqué par le Superviseur Réclamations ou le Contrôle caisse. "
             "Il reste inactif, même payé, jusqu'à sa réactivation manuelle.",
    )
    ns_motif_blocage = fields.Text(string='Motif du blocage', copy=False, readonly=True, tracking=True)
    ns_date_blocage = fields.Datetime(string='Bloqué le', copy=False, readonly=True)
    ns_bloque_par_id = fields.Many2one('res.users', string='Bloqué par', copy=False, readonly=True)

    def init(self):
        """Exécuté à chaque installation / mise à jour du module (pas de script de migration).
        Reprend les anciens blocages manuels, faits avant l'existence de ns_blocage_manuel :
        abonnement encore en pause dont la DERNIÈRE action manuelle de l'historique est un
        « suspendu manuellement » (bouton Bloquer ou chèque impayé) et non une réactivation.
        Il est marqué bloqué pour que ni paiement ni traitement quotidien ne le réactive.

        Les autres pauses (date de début pas encore arrivée, impayé, échéance en retard)
        ne sont pas touchées : elles s'activent seules. Idempotent ; mise à jour SQL directe,
        sans recalcul : l'état et l'accès ne changent pas."""
        super().init()
        self.env.cr.execute("""
            UPDATE sale_order so
               SET ns_blocage_manuel = TRUE,
                   ns_motif_blocage = %s,
                   ns_date_blocage = x.date,
                   ns_bloque_par_id = (SELECT u.id FROM res_users u
                                        WHERE u.partner_id = x.author_id
                                     ORDER BY u.id LIMIT 1)
              FROM (
                    SELECT so2.id, d.*
                      FROM sale_order so2
                CROSS JOIN LATERAL (
                           SELECT (m.body ILIKE '%%suspendu%%manuellement par%%'
                                   AND m.body NOT ILIKE '%%réactivé%%') AS est_blocage,
                                  m.date, m.author_id
                             FROM mail_message m
                            WHERE m.model = 'sale.order'
                              AND m.res_id = so2.id
                              AND m.body ILIKE '%%manuellement par%%'
                              AND (m.body ILIKE '%%suspendu%%' OR m.body ILIKE '%%bloqué%%'
                                   OR m.body ILIKE '%%réactivé%%')
                         ORDER BY m.id DESC
                            LIMIT 1) d
                     WHERE so2.is_subscription
                       AND so2.state IN ('sale', 'done')
                       AND so2.subscription_state = '4_paused'
                       AND NOT COALESCE(so2.ns_blocage_manuel, FALSE)
                   ) x
             WHERE x.id = so.id
               AND x.est_blocage
         RETURNING so.name
        """, [_("Bloqué manuellement avant la mise en place du motif de blocage "
                "(repris automatiquement lors de la mise à jour).")])
        names = [r[0] for r in self.env.cr.fetchall()]
        if names:
            _logger.info("Anciens blocages manuels conservés (%s) : %s", len(names), ", ".join(names))

    def action_bloquer_abonnement(self, motif=None):
        """Bloque l'abonnement avec un motif obligatoire. Sans motif (clic sur le
        bouton), ouvre l'assistant qui demande le motif."""
        motif = (motif or '').strip()
        if not motif:
            for order in self:
                order._check_is_subscription()
            self._check_group_reclamations()
            return {
                'type': 'ir.actions.act_window',
                'name': _("Bloquer l'abonnement"),
                'res_model': 'nation.sportive.blocage.abonnement.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {'default_order_ids': [(6, 0, self.ids)]},
            }
        for order in self:
            order._check_is_subscription()
            order._check_group_reclamations()
            if order.ns_blocage_manuel:
                raise UserError(_("L'abonnement « %s » est déjà bloqué.") % order.name)
            if order.state not in ('sale', 'done'):
                raise UserError(_("L'abonnement « %s » doit être confirmé pour être suspendu.") % order.name)
            order.write({
                'ns_blocage_manuel': True,
                'ns_motif_blocage': motif,
                'ns_date_blocage': fields.Datetime.now(),
                'ns_bloque_par_id': self.env.user.id,
                'subscription_state': '4_paused',
                'x_subscription_active': False,
            })
            # Markup % échappe les valeurs : le motif saisi ne peut pas injecter de HTML.
            order.message_post(body=Markup(_(
                "Abonnement <b>bloqué</b> manuellement par %(user)s.<br/>Motif : %(motif)s"
            )) % {'user': self.env.user.name, 'motif': motif})
        return True

    def action_reactiver_abonnement(self):
        for order in self:
            order._check_is_subscription()
            order._check_group_reclamations()
            if order.subscription_state == '3_progress' and not order.ns_blocage_manuel:
                raise UserError(_("L'abonnement « %s » est déjà actif.") % order.name)
            if order.state not in ('sale', 'done'):
                raise UserError(_("L'abonnement « %s » doit être confirmé pour être réactivé.") % order.name)
            motif = order.ns_motif_blocage
            order.write({
                'ns_blocage_manuel': False,
                'ns_motif_blocage': False,
                'ns_date_blocage': False,
                'ns_bloque_par_id': False,
                'subscription_state': '3_progress',
                'x_subscription_active': True,
            })
            body = Markup(_("Abonnement <b>réactivé</b> manuellement par %s.")) % self.env.user.name
            if motif:
                body += Markup("<br/>") + Markup(_("Motif du blocage levé : %s")) % motif
            order.message_post(body=body)

    def _get_activation_blockers(self):
        """Raisons pour lesquelles l'abonnement ne peut pas être actif aujourd'hui
        (liste vide = payé, dans sa période et sans échéance en retard)."""
        self.ensure_one()
        order = self.sudo()  # factures sous la société mère (invoice_via_parent)
        reasons = []
        if order.ns_blocage_manuel:
            reasons.append(_(
                "l'abonnement est bloqué manuellement (motif : %s) — utilisez « Réactiver abonnement »",
                order.ns_motif_blocage or "—",
            ))
        if order.state not in ('sale', 'done'):
            reasons.append(_("la commande n'est pas confirmée"))
        today = fields.Date.context_today(self)
        if not order.start_date:
            reasons.append(_("la date de début n'est pas renseignée"))
        elif today < order.start_date:
            reasons.append(_("l'abonnement ne commence que le %s", format_date(self.env, order.start_date)))
        if order.end_date and today > order.end_date:
            reasons.append(_("l'abonnement est terminé depuis le %s", format_date(self.env, order.end_date)))
        if not order._is_subscription_prepayment_reached():
            paid = order._get_subscription_invoice_paid_amount()
            required = order._get_subscription_required_paid_amount()
            reasons.append(_(
                "le paiement requis n'est pas atteint (payé sur factures : %(paid)s, requis : %(required)s)",
                paid=format_amount(self.env, paid, order.currency_id),
                required=format_amount(self.env, required, order.currency_id),
            ))
        elif order._has_overdue_installment(today):
            reasons.append(_("une échéance de paiement est en retard"))
        return reasons

    def _check_group_verifier_abonnement(self):
        """Formulaire : Réclamations / Contrôle caisse.
        Liste Abonnements (en-tête, sélection) : Administration / Droits d'accès."""
        if self.env.su or self.env.user.has_group('base.group_erp_manager'):
            return
        self._check_group_reclamations()

    def _ns_verifier_et_activer(self):
        """Vérifie UN abonnement et l'active si possible.
        Retourne ('active' | 'deja_actif' | 'refuse', raisons)."""
        self.ensure_one()
        if self.x_subscription_active and self.subscription_state == '3_progress':
            return 'deja_actif', []
        reasons = self._get_activation_blockers()
        if reasons:
            return 'refuse', reasons
        self._refresh_x_subscription_active()
        order = self.sudo()
        if order.subscription_state != '3_progress':
            order.subscription_state = '3_progress'
        if not order.x_subscription_active:
            order.x_subscription_active = True
        self.message_post(body=Markup(_(
            "Abonnement <b>vérifié et activé</b> par %(user)s : payé et en cours "
            "(du %(start)s au %(end)s)."
        )) % {
            'user': self.env.user.name,
            'start': format_date(self.env, order.start_date),
            'end': format_date(self.env, order.end_date) if order.end_date else "—",
        })
        return 'active', []

    def action_verifier_abonnement_en_cours(self):
        """Bouton du formulaire : vérifie que l'abonnement est payé et dans sa période ;
        si oui, le passe actif (x_subscription_active) et « En cours »."""
        self.ensure_one()
        self._check_is_subscription()
        self._check_group_verifier_abonnement()

        status, reasons = self._ns_verifier_et_activer()
        if status == 'deja_actif':
            return self._ns_notify(_("Abonnement déjà actif"), _(
                "L'abonnement « %s » est déjà actif : le membre a accès au club.", self.name,
            ), 'info')
        if status == 'refuse':
            raise UserError(_(
                "L'abonnement « %(name)s » ne peut pas être activé :\n%(reasons)s",
                name=self.name,
                reasons="\n".join("• " + r for r in reasons),
            ))
        return self._ns_notify(_("Abonnement activé"), _(
            "L'abonnement « %s » est payé et en cours : il est maintenant actif. "
            "L'accès au club fonctionne immédiatement à la borne.", self.name,
        ), 'success')

    def action_verifier_abonnements_selection(self):
        """Bouton d'en-tête de la liste Abonnements : vérifie toutes les lignes
        sélectionnées, active celles qui sont payées et en cours, et résume le résultat.
        Un refus ne bloque pas les autres lignes (pas d'exception levée)."""
        self._check_group_verifier_abonnement()
        actives, deja, refus, ignores = [], [], [], []
        for order in self:
            if not order.is_subscription or order.state not in ('sale', 'done'):
                ignores.append(order.name)
                continue
            status, reasons = order._ns_verifier_et_activer()
            if status == 'active':
                actives.append(order.name)
            elif status == 'deja_actif':
                deja.append(order.name)
            else:
                refus.append("%s : %s" % (order.name, " ; ".join(reasons)))

        lines = [_("%s activé(s)", len(actives)), _("%s déjà actif(s)", len(deja)),
                 _("%s refusé(s)", len(refus))]
        if ignores:
            lines.append(_("%s ignoré(s) (non confirmé ou pas un abonnement)", len(ignores)))
        # La notification Odoo n'affiche pas les retours à la ligne : puces en ligne.
        message = " · ".join(lines) + "."
        if refus:
            shown = refus[:15]
            message += " " + _("Refusés :") + " " + " ".join("• " + r for r in shown)
            if len(refus) > len(shown):
                message += " " + _("… et %s autre(s).", len(refus) - len(shown))
        kind = 'success' if actives and not refus else ('warning' if refus else 'info')
        action = self._ns_notify(_("Vérification des abonnements"), message, kind)
        action['params']['sticky'] = bool(refus)
        return action

    def _ns_notify(self, title, message, kind):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': kind,
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.su:
            return super().create(vals_list)
        for vals in vals_list:
            company_id = vals.get('company_id') or self.env.company.id
            if company_id == _HOLDING_COMPANY_ID:
                raise UserError(_(
                    "Impossible de créer un devis sous la société « SACHA EDY » (société mère, "
                    "sans caisse). Veuillez d'abord basculer vers votre club dans le sélecteur "
                    "de société en haut à droite."
                ))
            if self.env.user.company_id.id == _HOLDING_COMPANY_ID:
                raise UserError(_(
                    "Impossible de créer un devis depuis la société « SACHA EDY » (société mère, "
                    "sans caisse). Veuillez d'abord basculer vers votre club dans le sélecteur "
                    "de société en haut à droite."
                ))
        for xmlid in _SALE_READONLY_GROUPS:
            if self.env.user.has_group(xmlid):
                raise UserError(_("Création de commandes de vente non autorisée pour votre profil."))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.su:
            return super().write(vals)

        for xmlid in _SALE_READONLY_GROUPS:
            if self.env.user.has_group(xmlid):
                raise UserError(_("Modification des commandes de vente non autorisée pour votre profil."))

        if self.env.user.has_group(_GROUP_RECLAMATIONS):
            allowed_fields = {
                'subscription_state', 'x_subscription_active', 'message_ids',
                'ns_blocage_manuel', 'ns_motif_blocage', 'ns_date_blocage', 'ns_bloque_par_id','offer_id','subscription_club_id','payment_term_id','plan_id','order_line','pricelist_id','last_reminder_date','pending_transaction',
                'partner_id', 'partner_invoice_id', 'partner_shipping_id','end_date','start_date','next_invoice_date','state','family_member_ids'
            }
            forbidden = set(vals.keys()) - allowed_fields
            if forbidden:
                raise UserError(
                    _("Le Superviseur Réclamations ne peut modifier que l'état de l'abonnement. "
                      "Champs non autorisés : %s") % ', '.join(forbidden)
                )

        return super().write(vals)