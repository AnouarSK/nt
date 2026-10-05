# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import fields, models


class AccountMoveMigration(models.Model):
    _inherit = 'account.move'

    legacy_sub_id = fields.Integer('ID abonnement source (migration)', copy=False, index=True)

    _sql_constraints = [
        ('unique_legacy_sub_id', 'UNIQUE(legacy_sub_id)', ''),
    ]
