# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # --- Configurateur (sélection catalogue) ---
    subscription_brand_id = fields.Many2one(
        'subscription.brand',
        string='Marque',
        ondelete='set null',
        tracking=True,
    )
    subscription_offer_type_id = fields.Many2one(
        'subscription.offer.type',
        string="Type d'offre",
        ondelete='set null',
        tracking=True,
    )
    # plan_id existe déjà sur sale.order (sale_subscription standard) — utilisé directement
    subscription_variant_id = fields.Many2one(
        'subscription.variant',
        string='Variante',
        ondelete='set null',
        tracking=True,
    )
    subscription_configurator_price = fields.Monetary(
        string='Prix configurateur',
        currency_field='currency_id',
        readonly=True,
        help="Prix issu de la grille (marque × type × durée × variante).",
    )

    # --- Famille : Payeur / Rattachés ---
    subscription_payeur_id = fields.Many2one(
        'sale.order',
        string='Abonnement payeur (maître)',
        ondelete='set null',
        copy=False,
        index=True,
        help="Si renseigné, cet abonnement est rattaché au payeur : suspension si le payeur est en défaut.",
    )
    subscription_attached_ids = fields.One2many(
        'sale.order',
        'subscription_payeur_id',
        string='Abonnements rattachés',
        copy=False,
    )
    is_subscription_payeur = fields.Boolean(
        string='Est payeur (famille)',
        compute='_compute_is_subscription_payeur',
        store=True,
    )

    # --- Zones d'accès (selon le club / type d'offre) ---
    subscription_zone_ids = fields.Many2many(
        'subscription.zone',
        'sale_order_subscription_zone_rel',
        'order_id',
        'zone_id',
        string="Zones d'accès",
        help="Zones (salles / espaces) accessibles avec cet abonnement. Rempli depuis le type d'offre pour le club de la commande.",
    )

    @api.depends('subscription_attached_ids')
    def _compute_is_subscription_payeur(self):
        for order in self:
            order.is_subscription_payeur = bool(order.subscription_attached_ids)

    @api.onchange('subscription_brand_id', 'subscription_offer_type_id', 'plan_id', 'subscription_variant_id')
    def _onchange_configurator_compute_price(self):
        if not all([
            self.subscription_brand_id,
            self.subscription_offer_type_id,
            self.plan_id,
            self.subscription_variant_id,
        ]):
            self.subscription_configurator_price = 0.0
            return
        self.subscription_configurator_price = self.env['subscription.price.grid'].get_price(
            self.subscription_brand_id.id,
            self.subscription_offer_type_id.id,
            self.plan_id.id,
            self.subscription_variant_id.id,
            self.company_id.id,
        )

    def action_open_subscription_configurator(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Configurateur d\'abonnement',
            'res_model': 'subscription.configurator.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_order_id': self.id,
                'default_brand_id': self.subscription_brand_id.id,
                'default_offer_type_id': self.subscription_offer_type_id.id,
                'default_plan_id': self.plan_id.id,
                'default_variant_id': self.subscription_variant_id.id,
            },
        }

    def _suspend_attached_subscriptions(self):
        """Appelé quand le payeur est en défaut : suspendre les abonnements rattachés."""
        for order in self:
            for attached in order.subscription_attached_ids:
                # Marquer comme suspendu (à adapter selon votre workflow)
                attached.message_post(body="Suspension automatique : abonnement payeur en défaut de paiement.")
        return True
