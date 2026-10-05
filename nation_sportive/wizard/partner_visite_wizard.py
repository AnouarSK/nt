# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import api, fields, models
from odoo.exceptions import UserError


class PartnerVisiteEntreeWizard(models.TransientModel):
    _name = 'partner.visite.entree.wizard'
    _description = "Marquer l'entrée"

    partner_id = fields.Many2one(
        'res.partner',
        string="Client",
        required=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string="Club",
        required=True,
        help="Club où le client entre.",
    )
    date_entree = fields.Datetime(
        string="Date et heure d'entrée",
        default=fields.Datetime.now,
    )
    note = fields.Char(string="Note")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get('default_partner_id'):
            partner = self.env['res.partner'].browse(
                self.env.context['default_partner_id']
            )
            if partner.exists() and partner.company_id and 'company_id' in fields_list:
                res.setdefault('company_id', partner.company_id.id)
        return res

    def action_confirm(self):
        self.ensure_one()
        # Éviter les doublons : une entrée ouverte existe déjà
        existing = self.env['partner.visite'].sudo().search([
            ('partner_id', '=', self.partner_id.id),
            ('company_id', '=', self.company_id.id),
            ('date_sortie', '=', False),
        ], limit=1)
        if existing:
            raise UserError(
                "Une entrée est déjà enregistrée pour ce client dans ce club. "
                "Marquez d'abord la sortie avant une nouvelle entrée."
            )
        self.env['partner.visite'].create({
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'date_entree': self.date_entree or fields.Datetime.now(),
            'user_entree_id': self.env.user.id,
            'note': self.note or False,
        })
        return {'type': 'ir.actions.act_window_close'}


class PartnerVisiteSortieWizard(models.TransientModel):
    _name = 'partner.visite.sortie.wizard'
    _description = "Marquer la sortie"

    partner_id = fields.Many2one(
        'res.partner',
        string="Client",
        required=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string="Club",
        required=True,
        help="Club que le client quitte.",
    )
    date_sortie = fields.Datetime(
        string="Date et heure de sortie",
        default=fields.Datetime.now,
    )
    visite_id = fields.Many2one(
        'partner.visite',
        string="Visite à clôturer",
        readonly=True,
        help="Dernière entrée sans sortie enregistrée.",
    )
    date_entree_visite = fields.Datetime(
        related='visite_id.date_entree',
        string="Entrée enregistrée",
        readonly=True,
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        partner_id = self.env.context.get('default_partner_id')
        if partner_id:
            partner = self.env['res.partner'].browse(partner_id)
            if partner.exists():
                # Préremplir avec le club et la visite ouverte (sudo pour éviter les règles multi-société)
                open_visits = self.env['partner.visite'].sudo().search([
                    ('partner_id', '=', partner.id),
                    ('date_sortie', '=', False),
                ], order='date_entree desc')
                if open_visits:
                    visite = open_visits[:1]
                    if len(open_visits) == 1:
                        res['company_id'] = visite.company_id.id
                        res['visite_id'] = visite.id
                    elif partner.company_id:
                        # Plusieurs visites ouvertes : préférer le club du client
                        match = open_visits.filtered(
                            lambda v: v.company_id == partner.company_id
                        )[:1]
                        if match:
                            visite = match
                        res['company_id'] = visite.company_id.id
                        res['visite_id'] = visite.id
        return res

    @api.onchange('partner_id', 'company_id')
    def _onchange_visite(self):
        if self.partner_id and self.company_id:
            visite = self.env['partner.visite'].sudo().search([
                ('partner_id', '=', self.partner_id.id),
                ('company_id', '=', self.company_id.id),
                ('date_sortie', '=', False),
            ], order='date_entree desc', limit=1)
            self.visite_id = visite if visite else False
        else:
            self.visite_id = False

    def action_confirm(self):
        self.ensure_one()
        visite = self.visite_id
        if not visite and self.partner_id and self.company_id:
            # Réessayer la recherche au cas où visite_id aurait été effacé (ex: domaine m2o)
            visite = self.env['partner.visite'].sudo().search([
                ('partner_id', '=', self.partner_id.id),
                ('company_id', '=', self.company_id.id),
                ('date_sortie', '=', False),
            ], order='date_entree desc', limit=1)
        if not visite:
            raise UserError(
                "Aucune entrée ouverte pour ce client dans ce club. "
                "Marquez d'abord l'entrée du client."
            )
        visite.write({
            'date_sortie': self.date_sortie or fields.Datetime.now(),
            'user_sortie_id': self.env.user.id,
        })
        return {'type': 'ir.actions.act_window_close'}
