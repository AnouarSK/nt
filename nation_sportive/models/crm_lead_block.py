# -*- coding: utf-8 -*-
from odoo import models, _
from odoo.exceptions import UserError

_WRITE_BLOCKED = [
    'nation_sportive.group_nation_sportive_superviseur_caisse_cloture',
    'nation_sportive.group_nation_sportive_admin_operationnel',
]

_CREATE_UNLINK_BLOCKED = [
    'nation_sportive.group_nation_sportive_superviseur_caisse_cloture',
    'nation_sportive.group_nation_sportive_manager',
    'nation_sportive.group_nation_sportive_admin_operationnel',
    'nation_sportive.group_nation_sportive_resp_regional',
    'nation_sportive.group_nation_sportive_directeur_ventes',
    'nation_sportive.group_nation_sportive_top_management',
    # 'nation_sportive.group_meta_campaign_manager',
]


class CrmLeadBlock(models.Model):
    _inherit = 'crm.lead'

    def write(self, vals):
        if self.env.su:
            return super().write(vals)
        for xmlid in _WRITE_BLOCKED:
            if self.env.user.has_group(xmlid):
                raise UserError(_("Modification des pistes/opportunités non autorisée pour votre profil."))
        return super().write(vals)

    def create(self, vals_list):
        if self.env.su:
            return super().create(vals_list)
        for xmlid in _CREATE_UNLINK_BLOCKED:
            if self.env.user.has_group(xmlid):
                raise UserError(_("Création de pistes/opportunités non autorisée pour votre profil."))
        return super().create(vals_list)

    def unlink(self):
        if self.env.su:
            return super().unlink()
        # for xmlid in _CREATE_UNLINK_BLOCKED:
        #     if self.env.user.has_group(xmlid):
        #         raise UserError(_("Suppression de pistes/opportunités non autorisée pour votre profil."))
        # return super().unlink()
        raise UserError(_("Suppression de pistes/opportunités non autorisée."))