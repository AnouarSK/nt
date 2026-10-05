# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class SubscriptionConfiguratorWizard(models.TransientModel):
    _name = 'subscription.configurator.wizard'
    _description = 'Configurateur d\'abonnement'

    order_id = fields.Many2one('sale.order', string='Commande', required=True, ondelete='cascade')
    brand_id = fields.Many2one('subscription.brand', string='Marque', required=True, ondelete='cascade')
    offer_type_id = fields.Many2one('subscription.offer.type', string="Type d'offre", required=True, ondelete='cascade')
    plan_id = fields.Many2one('sale.subscription.plan', string='Plan (durée)', required=True, ondelete='cascade')
    variant_id = fields.Many2one('subscription.variant', string='Variante', required=True, ondelete='cascade')
    pack_id = fields.Many2one('subscription.pack', string='Pack (optionnel)', ondelete='set null')
    list_price = fields.Monetary(string='Prix (DH)', currency_field='currency_id', readonly=True)
    currency_id = fields.Many2one('res.currency', related='order_id.currency_id')
    add_as_line = fields.Boolean(
        string='Ajouter en ligne de commande',
        default=True,
        help="Cocher pour créer une ligne avec ce prix ; sinon seulement mettre à jour les champs de la commande.",
    )
    product_id = fields.Many2one(
        'product.product',
        string='Produit pour la ligne',
        help="Laissez vide pour utiliser le produit par défaut des abonnements.",
    )

    @api.onchange('brand_id', 'offer_type_id', 'plan_id', 'variant_id', 'pack_id')
    def _onchange_compute_price(self):
        if self.pack_id:
            self.list_price = self.pack_id.list_price
            return
        if not all([self.brand_id, self.offer_type_id, self.plan_id, self.variant_id]):
            self.list_price = 0.0
            return
        self.list_price = self.env['subscription.price.grid'].get_price(
            self.brand_id.id,
            self.offer_type_id.id,
            self.plan_id.id,
            self.variant_id.id,
            self.order_id.company_id.id,
        )

    @api.onchange('brand_id')
    def _onchange_brand_offer_types(self):
        if not self.brand_id:
            return
        return {'domain': {'offer_type_id': self._domain_offer_type()}}

    def _domain_offer_type(self):
        if not self.brand_id:
            return []
        types = self.env['subscription.offer.type'].search([('active', '=', True)])
        if not types:
            return []
        # Types sans marques restreintes OU avec cette marque
        valid = types.filtered(
            lambda t: not t.brand_ids or self.brand_id in t.brand_ids
        )
        return [('id', 'in', valid.ids)]

    def action_apply(self):
        self.ensure_one()
        order = self.order_id.with_company(self.order_id.company_id)
        if order.state not in ('draft', 'sent'):
            raise UserError('La commande doit être en brouillon pour configurer l\'abonnement.')

        # Recalculer le prix (le champ readonly n'est pas toujours enregistré depuis le formulaire)
        if self.pack_id:
            price = self.pack_id.list_price
        elif all([self.brand_id, self.offer_type_id, self.plan_id, self.variant_id]):
            price = self.env['subscription.price.grid'].get_price(
                self.brand_id.id,
                self.offer_type_id.id,
                self.plan_id.id,
                self.variant_id.id,
                order.company_id.id,
            )
        else:
            price = 0.0

        # Zones d'accès : celles du type d'offre pour le club de la commande
        zone_ids = []
        if self.offer_type_id.zone_ids and order.company_id:
            zone_ids = self.offer_type_id.zone_ids.filtered(
                lambda z: z.company_id == order.company_id
            ).ids

        # Mise à jour des champs configurateur sur la commande
        order.write({
            'subscription_brand_id': self.brand_id.id,
            'subscription_offer_type_id': self.offer_type_id.id,
            'plan_id': self.plan_id.id,
            'subscription_variant_id': self.variant_id.id,
            'subscription_configurator_price': price,
            'subscription_zone_ids': [(6, 0, zone_ids)],
        })

        if self.add_as_line and price:
            product = self.product_id or self._get_default_subscription_product()
            if not product:
                raise UserError(
                    'Aucun produit "Abonnement" trouvé. Créez un produit de type service nommé "Abonnement" ou sélectionnez-en un dans le configurateur.'
                )
            line_name = self.pack_id.name if self.pack_id else self._get_line_name()
            if self.pack_id and self.pack_id.product_id:
                product = self.pack_id.product_id
            self.env['sale.order.line'].with_company(order.company_id).create({
                'order_id': order.id,
                'product_id': product.id,
                'name': line_name,
                'product_uom_qty': 1,
                'product_uom_id': product.uom_id.id,
                'price_unit': price,
            })
        # Rouvrir la commande pour afficher la ligne ajoutée
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': order.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _get_line_name(self):
        parts = [self.brand_id.name, self.offer_type_id.name, self.plan_id.name, self.variant_id.name]
        return ' - '.join(parts)

    def _get_default_subscription_product(self):
        return self.env['product.product'].search([
            ('sale_ok', '=', True),
            ('name', 'ilike', 'abonnement'),
        ], limit=1)
