from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .historique_prospection import ns_is_supervisor

# Fenêtre (avant / après la date du RDV) pour rattacher automatiquement une vente faite
# directement en caisse au RDV de la même personne.
RDV_LINK_WINDOW_DAYS = 30


class SaleOrderRdv(models.Model):
    _inherit = 'sale.order'

    rdv_id = fields.Many2one(
        'historique.prospection', string="RDV d'origine", copy=False, index=True, tracking=True,
        domain=[('action', '=', 'rendez_vous')],
    )
    rdv_apporteur_id = fields.Many2one(
        'res.users', string="Pris par / apporteur RDV", copy=False, index=True, tracking=True,
        help="Téléconseiller ou commercial ayant pris le RDV d'origine (ou téléconseiller "
             "prioritaire pendant 15 jours). Distinct du vendeur de la commande.",
    )
    can_edit_rdv_apporteur = fields.Boolean(compute='_compute_can_edit_rdv_apporteur')

    def _compute_can_edit_rdv_apporteur(self):
        value = ns_is_supervisor(self.env)
        for order in self:
            order.can_edit_rdv_apporteur = value

    @api.model_create_multi
    def create(self, vals_list):
        if not ns_is_supervisor(self.env):
            for vals in vals_list:
                vals.pop('rdv_apporteur_id', None)
        orders = super().create(vals_list)
        orders.filtered('rdv_id')._ns_apply_rdv()
        return orders

    def write(self, vals):
        if 'rdv_apporteur_id' in vals and not ns_is_supervisor(self.env):
            raise AccessError(_("Seule une superviseure peut modifier l'apporteur du RDV."))
        res = super().write(vals)
        if vals.get('rdv_id'):
            self._ns_apply_rdv()
        return res

    def action_confirm(self):
        res = super().action_confirm()
        for order in self:
            if order.rdv_id:
                order._ns_apply_rdv()
            else:
                rdv = order._ns_find_rdv()
                if rdv:
                    order.sudo().rdv_id = rdv.id
        return res

    def _ns_find_rdv(self):
        """Vente faite en caisse sans passer par le RDV : on retrouve le RDV de la même
        personne (contact, ou piste liée), non encore lié à une vente."""
        self.ensure_one()
        partner = self.partner_id
        if not partner:
            return self.env['historique.prospection']
        lead_ids = self.opportunity_id.ids + self.env['crm.lead'].sudo().with_context(active_test=False).search(
            [('partner_id', '=', partner.id)]).ids
        now = fields.Datetime.now()
        window = timedelta(days=RDV_LINK_WINDOW_DAYS)
        return self.env['historique.prospection'].sudo().search([
            ('action', '=', 'rendez_vous'),
            ('sale_order_id', '=', False),
            ('rdv_status', 'in', ('planifie', 'vni')),
            ('date_prochain_action', '>=', now - window),
            ('date_prochain_action', '<=', now + window),
            '|', ('partner_id', '=', partner.id), ('lead_id', 'in', lead_ids),
        ], order='date_prochain_action desc', limit=1)

    def _ns_apply_rdv(self):
        """R8 / R10 : lie le RDV à la commande et fixe l'apporteur ; le RDV passe
        « Inscrit » dès que la commande est confirmée."""
        for order in self:
            rdv = order.rdv_id.sudo()
            order_sudo = order.sudo()
            order_sudo.rdv_apporteur_id = rdv._ns_apporteur(order.date_order).id
            if rdv.lead_id and not order.opportunity_id:
                try:
                    with self.env.cr.savepoint():
                        order_sudo.opportunity_id = rdv.lead_id.id
                except (UserError, ValidationError):
                    pass
            rdv_vals = {'sale_order_id': order.id}
            if not rdv.commercial_club_id and order.user_id:
                rdv_vals['commercial_club_id'] = order.user_id.id
            confirmed = order.state == 'sale' and rdv.rdv_status != 'inscrit'
            if confirmed:
                rdv_vals['rdv_status'] = 'inscrit'
            rdv.write(rdv_vals)
            if confirmed:
                rdv._ns_close_activity(_("Inscrit"))
                rdv._ns_post_summary(_("Rendez-vous : inscription (%s)") % order.name)
