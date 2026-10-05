# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _ensure_caisses_for_companies(self, company_ids):
        """Crée une caisse par défaut pour chaque société qui n'en a pas."""
        Caisse = self.env['caisse.caisse'].sudo()
        for company in self.env['res.company'].sudo().browse(company_ids):
            if not company.exists():
                continue
            if Caisse.search_count([('company_id', '=', company.id)]):
                continue
            Caisse.create({
                'company_id': company.id,
            })

    @api.model_create_multi
    def create(self, vals_list):
        # Contexte technique : res.users délègue la création du res.partner sous-jacent
        # (_inherits) AVANT même que ce res.users n'existe — au moment où
        # res_partner._check_required_fields_individual valide ce partner, il n'est donc
        # pas encore possible de savoir qu'il s'agit d'un compte utilisateur (staff) via
        # partner.user_ids (vide à ce stade). Ce flag permet à la contrainte de
        # reconnaître ce cas et de ne pas exiger la date de naissance / CIN / téléphone /
        # email d'un membre du personnel, qui n'a rien à voir avec les champs d'un client.
        users = super(ResUsers, self.with_context(ns_creating_user=True)).create(vals_list)
        for user in users:
            if user.company_ids:
                user._ensure_caisses_for_companies(user.company_ids.ids)
        return users

    def write(self, vals):
        res = super().write(vals)
        if 'company_id' in vals or 'company_ids' in vals:
            for user in self:
                if user.company_ids:
                    user._ensure_caisses_for_companies(user.company_ids.ids)
        return res
