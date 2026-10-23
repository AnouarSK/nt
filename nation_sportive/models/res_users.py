# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import _, api, models
from odoo.exceptions import AccessError

# Groupes que seul un administrateur « Paramètres » peut attribuer : un compte
# « Droits d'accès » (qui gère les utilisateurs) ne doit pas pouvoir se donner, ni donner
# à un autre, l'administration complète ou le droit d'exporter.
NS_PROTECTED_GROUPS = ('base.group_system', 'base.group_allow_export')
NS_USER_GROUP_FIELDS = ('group_ids', 'all_group_ids', 'role', 'active')
NS_GROUP_MEMBER_FIELDS = ('user_ids', 'all_user_ids', 'implied_ids', 'implied_by_ids')


def _ns_must_check(env):
    return not env.su and not env.user._is_system()


def _ns_protected_holders(env):
    """{groupe protégé: utilisateurs actifs qui l'ont (directement ou par un groupe inclus)}"""
    holders = {}
    Users = env['res.users'].sudo()
    for xmlid in NS_PROTECTED_GROUPS:
        group = env.ref(xmlid, raise_if_not_found=False)
        if group:
            holders[group] = set(Users.search([('group_ids.all_implied_ids', 'in', group.ids)]).ids)
    return holders


def _ns_check_no_escalation(env, before):
    for group, after in _ns_protected_holders(env).items():
        if after - before.get(group, set()):
            raise AccessError(_(
                "Seul un administrateur « Paramètres » peut attribuer le groupe « %s ».",
                group.sudo().full_name,
            ))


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
        check = _ns_must_check(self.env) and any(
            k in vals for vals in vals_list for k in NS_USER_GROUP_FIELDS)
        before = _ns_protected_holders(self.env) if check else None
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
        if check:
            _ns_check_no_escalation(self.env, before)
        return users

    def write(self, vals):
        check = _ns_must_check(self.env) and any(k in vals for k in NS_USER_GROUP_FIELDS)
        before = _ns_protected_holders(self.env) if check else None
        res = super().write(vals)
        if check:
            _ns_check_no_escalation(self.env, before)
        if 'company_id' in vals or 'company_ids' in vals:
            for user in self:
                if user.company_ids:
                    user._ensure_caisses_for_companies(user.company_ids.ids)
        return res


class ResGroups(models.Model):
    _inherit = 'res.groups'

    # Même règle quand on passe par la fiche du groupe (membres ou groupes inclus)
    @api.model_create_multi
    def create(self, vals_list):
        check = _ns_must_check(self.env) and any(
            k in vals for vals in vals_list for k in NS_GROUP_MEMBER_FIELDS)
        before = _ns_protected_holders(self.env) if check else None
        groups = super().create(vals_list)
        if check:
            _ns_check_no_escalation(self.env, before)
        return groups

    def write(self, vals):
        check = _ns_must_check(self.env) and any(k in vals for k in NS_GROUP_MEMBER_FIELDS)
        before = _ns_protected_holders(self.env) if check else None
        res = super().write(vals)
        if check:
            _ns_check_no_escalation(self.env, before)
        return res
