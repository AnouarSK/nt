# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SaleOrderFamilyMember(models.Model):
    _name = 'sale.order.family.member'
    _description = 'Membre famille (carte abonnement)'
    _order = 'sequence, id'

    order_id = fields.Many2one(
        'sale.order',
        string='Abonnement',
        required=True,
        ondelete='cascade',
        index=True,
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(
        string='Nom complet',
        compute='_compute_name',
        store=True,
    )
    lastname = fields.Char(string='Nom', required=True)
    firstname = fields.Char(string='Prénom', required=True)
    phone = fields.Char(string='Téléphone')
    email = fields.Char(string='Email')
    birth_date = fields.Date(string='Date de naissance')
    cin = fields.Char(string='CIN')
    image = fields.Binary(string='Photo', attachment=True)
    partner_id = fields.Many2one(
        'res.partner',
        string='Contact lié',
        domain=[('is_company', '=', False)],
        help="Contact Odoo lié à ce membre : soit créé automatiquement (bouton « Créer "
             "contact »), soit un client déjà existant sélectionné directement ici (ex : "
             "un ancien membre qui a déjà une fiche et un RFID).",
    )
    rfid_code = fields.Char(
        string='RFID',
        related='partner_id.rfid_code',
        readonly=False,
        help="Saisi manuellement (carte physique déjà attribuée). Nécessite d'avoir "
             "d'abord créé le contact (bouton « Créer contact »).",
    )
    club_access = fields.Boolean(
        string="Accès club",
        default=True,
        help="Coché : ce membre a accès au club via cet abonnement (carte RFID active). "
             "Permet par ex. de donner l'accès à un membre de la famille plutôt qu'au "
             "client payeur (abonnement acheté pour un proche), ou de limiter le nombre "
             "de personnes ayant réellement accès sur un abonnement famille.",
    )

    @api.depends('firstname', 'lastname')
    def _compute_name(self):
        for member in self:
            parts = [member.lastname or '', member.firstname or '']
            member.name = ' '.join(p for p in parts if p)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        """En sélectionnant directement un client déjà existant (plutôt que de saisir
        les infos puis cliquer « Créer contact »), on reprend ses infos sur la ligne
        pour qu'elle reste cohérente avec sa fiche (le RFID suit déjà automatiquement
        via le champ related)."""
        if not self.partner_id:
            return
        partner = self.partner_id
        self.lastname = partner.last_name or partner.name or self.lastname
        self.firstname = partner.first_name or self.firstname
        self.phone = partner.phone
        self.email = partner.email
        self.birth_date = partner.birth_date
        self.cin = partner.cin
        if partner.image_1920:
            self.image = partner.image_1920

    @api.constrains('order_id')
    def _check_max_members(self):
        for member in self:
            order = member.order_id
            count = self.search_count([('order_id', '=', order.id)])
            # Plafond du produit choisi (champ family_member_max) s'il s'agit d'un
            # abonnement famille ; sinon on garde l'ancienne limite par défaut (4).
            max_members = order._get_family_member_max() or 4
            if count > max_members:
                raise ValidationError(
                    "Cet abonnement autorise au maximum %d membre(s) famille." % max_members
                )

    @api.constrains('club_access', 'order_id')
    def _check_access_count(self):
        """@api.constrains ne suit pas les champs à travers une relation (contrairement à
        @api.depends) : ce déclencheur est nécessaire en plus de celui posé sur
        sale.order._check_access_count pour que le plafond d'accès soit bien revérifié
        quand on coche/décoche l'accès d'un membre famille, pas seulement quand on
        modifie payeur_has_access sur la commande."""
        self.mapped('order_id')._check_access_count()

    def action_create_partner(self):
        """Crée un res.partner à partir des infos du membre.
        Le code RFID n'est pas généré automatiquement : il est saisi manuellement
        sur la fiche du contact (carte physique déjà attribuée)."""
        self.ensure_one()
        if self.partner_id:
            return
        partner = self.env['res.partner'].create({
            'name': self.name,
            'first_name': self.firstname,
            'last_name': self.lastname,
            'phone': self.phone,
            'email': self.email,
            'birth_date': self.birth_date,
            'cin': self.cin,
            'image_1920': self.image,
            # Garde la liaison entre le client acheteur (payeur) et ce membre famille,
            # visible sur les deux fiches contact (onglet Contacts & Adresses / Société).
            'parent_id': self.order_id.partner_id.id,
            'company_id': self.order_id.company_id.id,
            # Explicite plutôt que de laisser res.partner.create() déduire le club de la
            # société active de la personne qui clique sur ce bouton : le club du membre
            # doit être celui de l'abonnement, pas celui de l'utilisateur courant (impacte
            # notamment le logo/la marque affichés sur sa carte).
            'ns_club_id': self.order_id.company_id.id,
        })
        self.partner_id = partner.id
