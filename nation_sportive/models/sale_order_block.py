# -*- coding: utf-8 -*-
from odoo import api, models, _
from odoo.exceptions import UserError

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

    def action_bloquer_abonnement(self):
        for order in self:
            order._check_is_subscription()
            order._check_group_reclamations()
            if order.subscription_state == '4_paused':
                raise UserError(_("L'abonnement « %s » est déjà suspendu.") % order.name)
            if order.state not in ('sale', 'done'):
                raise UserError(_("L'abonnement « %s » doit être confirmé pour être suspendu.") % order.name)
            order.write({
                'subscription_state': '4_paused',
                'x_subscription_active': False,
            })
            order.message_post(
                body=_("Abonnement <b>suspendu</b> manuellement par le Superviseur Réclamations (%s).")
                % self.env.user.name
            )

    def action_reactiver_abonnement(self):
        for order in self:
            order._check_is_subscription()
            order._check_group_reclamations()
            if order.subscription_state == '3_progress':
                raise UserError(_("L'abonnement « %s » est déjà actif.") % order.name)
            if order.state not in ('sale', 'done'):
                raise UserError(_("L'abonnement « %s » doit être confirmé pour être réactivé.") % order.name)
            order.write({
                'subscription_state': '3_progress',
                'x_subscription_active': True,
            })
            order.message_post(
                body=_("Abonnement <b>réactivé</b> manuellement par le Superviseur Réclamations (%s).")
                % self.env.user.name
            )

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
                'subscription_state', 'x_subscription_active', 'message_ids','offer_id','subscription_club_id','payment_term_id','plan_id','order_line','pricelist_id','last_reminder_date','pending_transaction',
                'partner_id', 'partner_invoice_id', 'partner_shipping_id','end_date','start_date','next_invoice_date','state','family_member_ids'
            }
            forbidden = set(vals.keys()) - allowed_fields
            if forbidden:
                raise UserError(
                    _("Le Superviseur Réclamations ne peut modifier que l'état de l'abonnement. "
                      "Champs non autorisés : %s") % ', '.join(forbidden)
                )

        return super().write(vals)