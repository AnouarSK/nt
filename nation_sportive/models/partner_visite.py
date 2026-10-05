# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models


class PartnerVisite(models.Model):
    _name = 'partner.visite'
    _description = "Visite client (entrée / sortie)"
    _order = 'date_entree desc, id desc'

    legacy_id = fields.Integer(string="Legacy ID (migration)", index=True, copy=False)
    
    _sql_constraints = [
        ('unique_legacy_id', 'UNIQUE(legacy_id)', ''),
    ]

    partner_id = fields.Many2one(
        'res.partner',
        string="Client",
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string="Club",
        required=True,
        ondelete='restrict',
        index=True,
    )
    date_entree = fields.Datetime(
        string="Entrée",
        required=True,
        default=fields.Datetime.now,
    )
    date_sortie = fields.Datetime(
        string="Sortie",
        help="Vide si le client est encore dans le club.",
    )
    user_entree_id = fields.Many2one(
        'res.users',
        string="Entrée par",
        readonly=True,
        help="Utilisateur ayant enregistré l'entrée.",
    )
    user_sortie_id = fields.Many2one(
        'res.users',
        string="Sortie par",
        readonly=True,
        help="Utilisateur ayant enregistré la sortie.",
    )
    note = fields.Char(string="Note")

    @api.depends('date_sortie')
    def _compute_est_en_cours(self):
        for v in self:
            v.est_en_cours = not bool(v.date_sortie)

    est_en_cours = fields.Boolean(
        string="En cours",
        compute='_compute_est_en_cours',
        store=True,
    )
    display_periode = fields.Char(
        string="Période",
        compute='_compute_display_periode',
    )

    @api.depends('date_entree', 'date_sortie')
    def _compute_display_periode(self):
        for v in self:
            if not v.date_entree:
                v.display_periode = ""
                continue
            entree = v.date_entree.strftime('%d/%m/%Y %H:%M') if hasattr(v.date_entree, 'strftime') else str(v.date_entree)
            if v.date_sortie:
                sortie = v.date_sortie.strftime('%d/%m/%Y %H:%M') if hasattr(v.date_sortie, 'strftime') else str(v.date_sortie)
                v.display_periode = f"{entree} → {sortie}"
            else:
                v.display_periode = f"{entree} → (en cours)"
