# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models
from odoo.exceptions import UserError


class ResCompany(models.Model):
    _inherit = 'res.company'

    caisse_count = fields.Integer(
        "Nombre de caisses",
        compute="_compute_caisse_count",
        help="Nombre de caisses créées pour ce club.",
    )

    id_ext = fields.Integer("ID externe")
    
    @api.depends()
    def _compute_caisse_count(self):
        Caisse = self.env['caisse.caisse'].sudo()
        for company in self:
            company.caisse_count = Caisse.search_count([('company_id', '=', company.id)])

    def action_create_caisse(self):
        """Crée une caisse pour ce club (Caisse 1, Caisse 2, …)."""
        self.ensure_one()
        Caisse = self.env['caisse.caisse'].sudo()
        caisse = Caisse.create({
            'company_id': self.id,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'caisse.caisse',
            'res_id': caisse.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_caisses(self):
        """Ouvre la liste des caisses de ce club."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': "Caisses",
            'res_model': 'caisse.caisse',
            'view_mode': 'list,form',
            'domain': [('company_id', '=', self.id)],
            'context': {'default_company_id': self.id},
        }

    abbreviation = fields.Char(
        "Abréviation",
        help="Abréviation courte du club (ex: NS-PAR, CLUB-A).",
    )
    club_type = fields.Selection(
        [
            ('premium', 'Premium'),
            ('indefini', 'Indéfini'),
        ],
        string="Type de club",
        help="Classification du club (Premium ou Indéfini).",
    )
    marque = fields.Selection(
        [
            ('city_club', 'City Club'),
            ('ufc_gym', 'UFC Gym'),
            ('unique', 'Unique'),
        ],
        string="Marque",
        help="Marque de la société mère (City Club, UFC Gym, Unique). Utilisé pour les sociétés parentes.",
    )

    subscription_zone_ids = fields.One2many(
        'subscription.zone',
        'company_id',
        string='Zones (abonnements)',
    )

    invoice_via_parent = fields.Boolean(
        "Facturer via la société mère",
        default=False,
        help="Si coché, les factures des ventes de cette société (filiale) sont créées au nom de la société mère. "
             "La commande reste enregistrée dans cette société, seules les factures sont émises par la société mère.",
    )

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        if self.env.context.get('all_companies'):
            return super(ResCompany, self.sudo()).name_search(
                name=name, domain=domain, operator=operator, limit=limit
            )
        return super().name_search(name=name, domain=domain, operator=operator, limit=limit)

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        Caisse = self.env['caisse.caisse'].sudo()
        for company in companies:
            if not Caisse.search_count([('company_id', '=', company.id)]):
                Caisse.create({'company_id': company.id})
        return companies
