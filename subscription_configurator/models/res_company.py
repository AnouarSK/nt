# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    subscription_zone_ids = fields.One2many(
        'subscription.zone',
        'company_id',
        string="Zones (salles / espaces)",
        help="Zones affectées à ce club. L'accès à ces zones sera défini dans les types d'offre (abonnements).",
    )
