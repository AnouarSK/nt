# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

import re
import uuid
from datetime import date as _date, datetime

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

_MA_PHONE_RE = re.compile(r'^0[567]\d{8}$')


# Seul utilisateur autorisé à exporter la liste complète des clients (bouton de la fiche)
NS_CLIENT_EXPORT_UID = 2


class ResPartnerRFID(models.Model):
    _inherit = 'res.partner'

    ns_can_export_clients = fields.Boolean(compute='_compute_ns_can_export_clients')

    def _compute_ns_can_export_clients(self):
        allowed = self.env.uid == NS_CLIENT_EXPORT_UID
        for partner in self:
            partner.ns_can_export_clients = allowed

    def action_ns_export_clients(self):
        """Télécharge la liste complète des clients avec leur historique de ventes (CSV)."""
        if self.env.uid != NS_CLIENT_EXPORT_UID:
            raise AccessError(_("Cet export est réservé."))
        return {
            'type': 'ir.actions.act_url',
            'url': '/nation_sportive/export_clients.csv',
            'target': 'self',
        }

    legacy_id = fields.Integer(string="Legacy ID (migration)", index=True, copy=False)
    
    _sql_constraints = [
        ('unique_legacy_id', 'UNIQUE(legacy_id)', ''),
    ]

    visite_ids = fields.One2many(
        'partner.visite',
        'partner_id',
        string="Visites",
        readonly=True,
    )
    historique_prospection_ids = fields.One2many(
        'historique.prospection',
        'partner_id',
        string="Historique Prospection",
    )
    visite_count = fields.Integer(
        string="Nombre de visites",
        compute='_compute_visite_count',
    )
    card_ids = fields.One2many(
        'partner.card',
        'partner_id',
        string="Anciennes cartes",
        readonly=True,
        help="Historique des codes RFID remplacés (perte, vol, casse...).",
    )
    card_count = fields.Integer(
        string="Nombre d'anciennes cartes",
        compute='_compute_card_count',
    )

    @api.depends('visite_ids')
    def _compute_visite_count(self):
        for p in self:
            p.visite_count = len(p.visite_ids)

    @api.depends('card_ids')
    def _compute_card_count(self):
        for p in self:
            p.card_count = len(p.card_ids)

    def action_view_visites(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': "Historique des visites",
            'res_model': 'partner.visite',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def _get_related_subscription_ids(self):
        """Abonnements où le contact est payeur (ou un de ses sous-contacts, comme le
        natif) ou membre famille — actuel ou passé, avec ou sans accès club."""
        self.ensure_one()
        partners = self.with_context(active_test=False).search([('id', 'child_of', self.ids)])
        member_order_ids = self.env['sale.order.family.member'].sudo().search([
            ('partner_id', 'in', partners.ids),
        ]).order_id.ids
        return self.env['sale.order'].search([
            ('is_subscription', '=', True),
            ('subscription_state', 'in', ['3_progress', '6_churn', '4_paused']),
            '|', ('partner_id', 'in', partners.ids), ('id', 'in', member_order_ids),
        ]).ids

    def _subscription_count(self):
        for partner in self:
            partner.subscription_count = len(partner._get_related_subscription_ids()) if partner.id else 0

    def open_related_subscription(self):
        action = super().open_related_subscription()
        order_ids = self._get_related_subscription_ids()
        action['domain'] = [('id', 'in', order_ids)]
        action['context'] = {'default_partner_id': self.id}
        if len(order_ids) == 1:
            action['res_id'] = order_ids[0]
            action['views'] = [(self.env.ref('sale_subscription.sale_subscription_primary_form_view').id, 'form')]
        else:
            action.pop('res_id', None)
            action['views'] = [
                (self.env.ref('sale_subscription.sale_subscription_view_tree').id, 'list'),
                (self.env.ref('sale_subscription.sale_subscription_primary_form_view').id, 'form'),
            ]
            action['search_view_id'] = [self.env.ref('sale_subscription.sale_subscription_view_search').id]
        return action

    def action_view_cards(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': "Anciennes cartes",
            'res_model': 'partner.card',
            'view_mode': 'list',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def action_visite_commerciale_membre(self):
        self.ensure_one()
        all_company_ids = self.env['res.company'].sudo().search([]).ids
        return {
            'type': 'ir.actions.act_window',
            'name': "Visite Commerciale",
            'res_model': 'wizard.visite.membre',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_partner_id': self.id,
                'allowed_company_ids': all_company_ids,
            },
        }

    def action_marquer_entree(self):
        self.ensure_one()
        all_company_ids = self.env['res.company'].sudo().search([]).ids
        return {
            'type': 'ir.actions.act_window',
            'name': "Marquer l'entrée",
            'res_model': 'partner.visite.entree.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_partner_id': self.id,
                'allowed_company_ids': all_company_ids,
            },
        }

    def action_marquer_sortie(self):
        self.ensure_one()
        # Permettre la sélection de tous les clubs (sociétés)
        all_company_ids = self.env['res.company'].sudo().search([]).ids
        return {
            'type': 'ir.actions.act_window',
            'name': "Marquer la sortie",
            'res_model': 'partner.visite.sortie.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_partner_id': self.id,
                'allowed_company_ids': all_company_ids,
            },
        }

    ns_club_id = fields.Many2one(
        'res.company',
        string='Club',
        index=True,
        ondelete='set null',
        help="Club d'appartenance du membre (champ custom sans contrainte multi-sociétés).",
    )
    telephone_secondaire = fields.Char(string="Téléphone secondaire")

    birth_date = fields.Date(string="Date de naissance")
    age = fields.Integer(
        string="Âge",
        compute='_compute_age',
        help="Calculé automatiquement à partir de la date de naissance.",
    )

    @api.depends('birth_date')
    def _compute_age(self):
        today = fields.Date.context_today(self)
        for partner in self:
            if not partner.birth_date:
                partner.age = 0
                continue
            bd = partner.birth_date
            partner.age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))

    civilite = fields.Selection(
        [('mr', 'Monsieur'), ('mme', 'Madame')],
        string="Civilité",
    )
    acquisition_source_id = fields.Many2one(
        "acquisition.source",
        string="Source d'acquisition",
    )
    interest_ids = fields.Many2many(
        "sport.interest",
        string="Centres d'intérêt",
        help="Centres d'intérêt sportifs.",
    )
    cin = fields.Char(
        string="CIN",
        help="Carte d'Identité Nationale.",
        index=True,
    )
    rfid_code = fields.Char(
        string="RFID",
        copy=False,
        index=True,
        help="Code RFID unique du client.",
    )
    rfid_code_date = fields.Datetime(
        string="Date d'édition RFID",
        copy=False,
        readonly=True,
        help="Date et heure auxquelles ce code RFID a été saisi.",
    )
    rfid_code_user_id = fields.Many2one(
        'res.users',
        string="RFID édité par",
        copy=False,
        readonly=True,
        help="Utilisateur ayant saisi ce code RFID.",
    )
    card_printed = fields.Boolean(
        string="Carte déjà imprimée",
        copy=False,
        help="Vrai si la carte membre a déjà été imprimée pour le code RFID actuel. "
             "Remis à faux automatiquement dès que le code RFID est modifié (nouvelle "
             "carte physique à imprimer).",
    )
    card_printed_date = fields.Datetime(
        string="Date d'impression de la carte",
        copy=False,
        readonly=True,
    )
    card_printed_user_id = fields.Many2one(
        'res.users',
        string="Carte imprimée par",
        copy=False,
        readonly=True,
    )

    # ── Verrouillage des champs sensibles après création ──
    # Chaque champ sensible possède un booléen « _locked » mis à jour UNIQUEMENT
    # à l'enregistrement (donc pas de bascule readonly pendant la saisie).
    # Tant qu'il est à True, le champ est en lecture seule pour les utilisateurs
    # standards ; seule la responsable des réclamations peut le vider pour débloquer.
    rfid_code_locked = fields.Boolean(default=False, copy=False)
    cin_locked = fields.Boolean(default=False, copy=False)
    birth_date_locked = fields.Boolean(default=False, copy=False)
    phone_locked = fields.Boolean(default=False, copy=False)
    email_locked = fields.Boolean(default=False, copy=False)
    image_1920_locked = fields.Boolean(default=False, copy=False)
    is_reclamations_manager = fields.Boolean(
        compute='_compute_is_reclamations_manager',
        help="Technique : vrai si l'utilisateur courant est responsable des réclamations (peut débloquer les champs verrouillés).",
    )

    @api.depends_context('uid')
    def _compute_is_reclamations_manager(self):
        is_mgr = self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        )
        for rec in self:
            rec.is_reclamations_manager = is_mgr

    can_leave_fields_empty = fields.Boolean(
        compute='_compute_can_leave_fields_empty',
        help="Technique : vrai si l'utilisateur courant peut laisser vides les champs "
             "normalement obligatoires (date de naissance, CIN, téléphone, email) — "
             "la responsable des réclamations, mais aussi le Téléconseiller, qui crée "
             "des fiches prospect par téléphone sans forcément disposer de toutes les "
             "informations. Ne donne PAS le droit de déverrouiller un champ sensible "
             "déjà rempli (cf. is_reclamations_manager, réservé à la responsable "
             "réclamations pour ça).",
    )

    @api.depends_context('uid')
    def _compute_can_leave_fields_empty(self):
        can = self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ) or self.env.user.has_group('nation_sportive.group_nation_sportive_teleconseiller')
        for rec in self:
            rec.can_leave_fields_empty = can

    _sql_constraints = [
        ('rfid_code_unique', 'unique(rfid_code)', "Le code RFID doit être unique."),
        ('cin_unique', 'unique(cin)', "Ce CIN est déjà utilisé par un autre client."),
    ]

    @staticmethod
    def _normalize_cin(value):
        """Majuscules + suppression espaces et caractères spéciaux (garde alphanumériques)."""
        if not value:
            return False
        return re.sub(r'[^A-Z0-9]', '', value.upper()) or False

    @staticmethod
    def _normalize_phone(value):
        """Normalise un numéro marocain.
        Exemples : 'p:+212675441705' → '0675441705'
                   '+212675441705'   → '0675441705'
                   '00212675441705'  → '0675441705'
        """
        if not value:
            return value
        # Garde uniquement les chiffres
        digits = re.sub(r'\D', '', value)
        # Remplace l'indicatif marocain par 0
        if digits.startswith('00212'):
            digits = '0' + digits[5:]
        elif digits.startswith('212') and len(digits) == 12:
            digits = '0' + digits[3:]
        return digits or value

    @staticmethod
    def _normalize_city(value):
        """Nettoie les villes importées au format 'unique_-_californie' → 'Californie'.
        Exemples : 'unique_-_triangle_d'or_' → "Triangle D'Or"
                   'unique_-_californie'     → 'Californie'
        """
        if not value:
            return value
        # Extrait la partie après 'unique_-_' (insensible à la casse)
        match = re.match(r'^unique_-_(.+)$', value.strip(), re.IGNORECASE)
        if match:
            value = match.group(1)
        # Remplace les underscores par des espaces et nettoie
        value = value.replace('_', ' ').strip()
        # Capitalise chaque mot
        return value.title()

    @api.constrains('phone')
    def _check_phone_format_ma(self):
        if self.env.context.get('ns_partner_merge'):
            # Fusion de clients : valeurs reprises des fiches fusionnées, pas une saisie
            # (cf. base.partner.merge.automatic.wizard dans wizard/partner_merge_wizard.py).
            return
        for record in self:
            if not record.phone:
                continue
            digits = re.sub(r'\D', '', record.phone)
            if not _MA_PHONE_RE.match(digits):
                raise ValidationError(
                    f"Téléphone invalide : 10 chiffres commençant par 05, 06 ou 07 attendus. "
                    f"Valeur saisie : {record.phone}"
                )
            # Unicité : comparaison sur les chiffres uniquement via phone (indexé)
            duplicate = self.env['res.partner'].sudo().search([
                ('id', '!=', record.id),
                ('active', '=', True),
                ('phone', '=', digits),
            ], limit=1)
            if duplicate:
                raise ValidationError(
                    f'Ce numéro ({digits}) est déjà utilisé par le client "{duplicate.name}".'
                )

    @api.constrains('cin')
    def _check_cin_unique(self):
        if self.env.context.get('ns_partner_merge'):
            # Fusion de clients : valeurs reprises des fiches fusionnées, pas une saisie
            # (cf. base.partner.merge.automatic.wizard dans wizard/partner_merge_wizard.py).
            return
        for record in self:
            if not record.cin:
                continue
            duplicate = self.env['res.partner'].sudo().search([
                ('cin', '=', record.cin),
                ('id', '!=', record.id),
                ('active', '=', True),
            ], limit=1)
            if duplicate:
                raise ValidationError(
                    f'Ce CIN ({record.cin}) est déjà utilisé par le client "{duplicate.name}".'
                )

    @api.constrains('email')
    def _check_email_unique(self):
        """Même règle d'unicité que le CIN/téléphone, pour l'email. Comparaison
        insensible à la casse (John@x.com et john@x.com sont la même adresse)."""
        if self.env.context.get('ns_partner_merge'):
            # Fusion de clients : valeurs reprises des fiches fusionnées, pas une saisie
            # (cf. base.partner.merge.automatic.wizard dans wizard/partner_merge_wizard.py).
            return
        for record in self:
            if not record.email or record.type != 'contact':
                continue
            duplicate = self.env['res.partner'].sudo().search([
                ('email', '=ilike', record.email.strip()),
                ('id', '!=', record.id),
                ('active', '=', True),
            ], limit=1)
            if duplicate:
                raise ValidationError(
                    f'Cet email ({record.email}) est déjà utilisé par le client '
                    f'"{duplicate.name}".'
                )

    @api.constrains('birth_date', 'cin', 'phone', 'email', 'is_company')
    def _check_required_fields_individual(self):
        """Pour un particulier (pas une société) : date de naissance toujours
        obligatoire ; CIN, téléphone et email obligatoires uniquement à partir de 18 ans
        (un mineur peut ne pas avoir de CIN, de numéro ni d'email à son nom). Contrôle
        serveur —
        contrairement au `required` posé en vue, il s'applique quel que soit le chemin de
        création (formulaire, API, import, action_create_partner des membres famille...).
        La responsable des réclamations (ou le vrai superuser) peut laisser n'importe quel
        champ vide — de même que le Téléconseiller, qui crée des fiches prospect par
        téléphone sans forcément disposer de toutes les informations (cf.
        can_leave_fields_empty).
        Un compte utilisateur interne (staff : caissier, superviseur...) n'est pas un
        client du club : son res.partner (créé automatiquement par res.users via
        _inherits) est exempté, que ce soit à la création (ns_creating_user, cf.
        res.users.create — à ce stade partner.user_ids est encore vide, le res.users
        n'existe pas encore) ou plus tard en modification (partner.user_ids déjà
        renseigné). Les comptes portail (share=True, vrais clients avec accès portail)
        restent eux soumis à la règle normale.
        Une adresse (type != 'contact' : facturation/livraison/autre) d'une société
        n'est pas non plus une personne : `is_company` vaut toujours False sur ces
        sous-fiches (ex : adresse de facturation ajoutée sous « SARL test »), donc sans
        cette exemption elles se retrouvaient à tort soumises à la règle. Les membres
        famille restent eux bien soumis (leur type reste 'contact', valeur par défaut,
        même s'ils ont un parent_id vers le client payeur).
        Attention : `self.env.su` vaut toujours True pendant la validation d'un
        @api.constrains, quel que soit l'utilisateur réel (particularité Odoo — vérifié
        empiriquement) ; on compare donc `self.env.uid` à SUPERUSER_ID directement plutôt
        que d'utiliser `self.env.su`, qui serait un contournement systématique du contrôle
        pour tout le monde."""
        if self.env.uid == SUPERUSER_ID or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ) or self.env.user.has_group('nation_sportive.group_nation_sportive_teleconseiller'):
            return
        creating_user = self.env.context.get('ns_creating_user')
        for partner in self:
            # `partner.is_company` reflète maintenant fidèlement le choix Individuel/
            # Société même quand l'écran d'origine envoie `company_type` plutôt que
            # `is_company` (ex: popup de création rapide) : cf. _apply_normalizations,
            # qui traduit company_type → is_company dès le create()/write(), avant que
            # cette contrainte ne s'exécute (l'inverse natif de company_type, lui, ne
            # s'appliquerait qu'après — trop tard).
            if partner.is_company or partner.type != 'contact':
                continue
            if creating_user or any(not u.share for u in partner.user_ids):
                continue
            missing = []
            if not partner.birth_date:
                missing.append(_("Date de naissance"))
            if partner.birth_date and partner.age >= 18:
                if not partner.cin:
                    missing.append(_("CIN"))
                if not partner.phone:
                    missing.append(_("Téléphone"))
                if not partner.email:
                    missing.append(_("Email"))
            if missing:
                raise ValidationError(_(
                    "Champ(s) obligatoire(s) manquant(s) pour « %(name)s » : %(fields)s.",
                    name=partner.display_name,
                    fields=', '.join(missing),
                ))

    def _apply_normalizations(self, vals):
        # `company_type` (radio Individuel/Société de certains formulaires, ex. popup de
        # création rapide) est un champ "inversé" (compute + inverse) : son inverse, qui
        # met à jour `is_company`, ne s'applique qu'APRÈS la création initiale de
        # l'enregistrement — trop tard pour _check_required_fields_individual, qui
        # dépend de `is_company` et voit encore sa valeur par défaut (False) à ce
        # moment-là. On traduit donc nous-mêmes company_type en is_company ici, pour que
        # ce soit une vraie valeur stockée dès le premier INSERT, quel que soit le champ
        # utilisé par l'écran d'origine pour cocher "Société".
        if 'company_type' in vals and 'is_company' not in vals:
            vals['is_company'] = vals['company_type'] == 'company'
        if vals.get('cin'):
            vals['cin'] = self._normalize_cin(vals['cin'])
        if vals.get('phone'):
            vals['phone'] = self._normalize_phone(vals['phone'])
        if vals.get('mobile'):
            vals['mobile'] = self._normalize_phone(vals['mobile'])
        if vals.get('city'):
            vals['city'] = self._normalize_city(vals['city'])

    # Champs sensibles → booléen de verrouillage associé.
    # Pour verrouiller un nouveau champ : l'ajouter ici, créer son booléen « _locked »
    # ci-dessus, et poser readonly="<champ>_locked and not is_reclamations_manager" dans la vue.
    _LOCKED_FIELDS = {
        'rfid_code': 'rfid_code_locked',
        'cin': 'cin_locked',
        'birth_date': 'birth_date_locked',
        'phone': 'phone_locked',
        'email': 'email_locked',
        'image_1920': 'image_1920_locked',
    }

    def _can_edit_locked_fields(self):
        """La responsable des réclamations (ou le superuser) peut toujours modifier/vider un champ verrouillé."""
        return self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        )

    @api.model_create_multi
    def create(self, vals_list):
        current_company_id = self.env.company.id
        for vals in vals_list:
            self._apply_normalizations(vals)
            # Auto-affecter le club pour les particuliers (non-société)
            if not vals.get('is_company') and not vals.get('ns_club_id'):
                vals['ns_club_id'] = current_company_id
            # À la création tout est libre ; on verrouille les champs déjà renseignés.
            for field, lock_flag in self._LOCKED_FIELDS.items():
                if vals.get(field):
                    vals[lock_flag] = True
        # Pendant la création, bi_partner_firstname_lastname redécoupe le nom complet et
        # réécrit prénom / nom sur la fiche neuve : ce n'est pas une modification de
        # l'utilisateur (cf. contrôle du nom dans write), d'où le contexte.
        partners = super(ResPartnerRFID, self.with_context(ns_partner_creating=True)).create(vals_list)
        # Ce redécoupage coupe au premier espace et mélange prénom et nom dès que l'un
        # des deux contient plusieurs mots : on remet ceux qui ont été saisis.
        for partner, vals in zip(partners, vals_list):
            fix = {f: vals[f] for f in ('first_name', 'last_name')
                   if vals.get(f) and partner[f] != vals[f]}
            if fix:
                partner.write(fix)
        return self.browse(partners.ids)

    def write(self, vals):
        self._apply_normalizations(vals)
        # Blocage : un utilisateur standard ne peut pas modifier un champ sensible
        # qui contient déjà une valeur (il faut d'abord que la responsable le vide).
        if not self._can_edit_locked_fields():
            for field in self._LOCKED_FIELDS:
                if field not in vals:
                    continue
                for rec in self:
                    if rec[field] and vals.get(field) != rec[field]:
                        raise AccessError(_(
                            "Le champ « %(field)s » de la fiche « %(name)s » est verrouillé : "
                            "il contient déjà une valeur et ne peut pas être modifié. Pour le "
                            "changer, contactez la responsable des réclamations, qui doit d'abord "
                            "vider ce champ pour autoriser une nouvelle saisie.",
                            field=rec._fields[field].string,
                            name=rec.display_name,
                        ))
            # Nom / prénom : modifiables uniquement par la responsable des réclamations
            # dès qu'ils sont renseignés (pas de verrou vidable, contrairement aux
            # champs ci-dessus). Un prénom ou un nom encore vide peut être rempli ; le nom
            # complet peut alors suivre, à condition qu'il reste « prénom + nom ».
            for field in ('name', 'first_name', 'last_name'):
                if field not in vals or self.env.context.get('ns_partner_creating'):
                    continue
                new_value = ' '.join((vals[field] or '').split())
                for rec in self:
                    if field == 'name':
                        new_first = vals.get('first_name', rec.first_name) or ''
                        new_last = vals.get('last_name', rec.last_name) or ''
                        if new_value == ' '.join(f'{new_first} {new_last}'.split()):
                            continue
                    if rec[field] and new_value != ' '.join(rec[field].split()):
                        raise AccessError(_(
                            "Le nom et le prénom de « %(name)s » ne peuvent être modifiés "
                            "que par la responsable des réclamations.",
                            name=rec.display_name,
                        ))
        # Le verrou suit la nouvelle valeur : rempli → verrouillé, vidé → déverrouillé.
        for field, lock_flag in self._LOCKED_FIELDS.items():
            if field in vals:
                vals[lock_flag] = bool(vals[field])
        if 'rfid_code' in vals:
            self._archive_old_rfid_card(vals)
            # Trace qui a saisi ce code RFID (actuel) et quand ; vidé avec le code.
            if vals.get('rfid_code'):
                vals['rfid_code_date'] = fields.Datetime.now()
                vals['rfid_code_user_id'] = self.env.user.id
            else:
                vals['rfid_code_date'] = False
                vals['rfid_code_user_id'] = False
            # Nouveau code RFID = nouvelle carte physique à imprimer : on réautorise
            # l'impression (cf. _check_can_print_card).
            vals['card_printed'] = False
            vals['card_printed_date'] = False
            vals['card_printed_user_id'] = False
        return super().write(vals)

    def unlink(self):
        if self.env.context.get('ns_partner_merge'):
            # Fusion de clients : les fiches fusionnées sont archivées, jamais supprimées
            # (cf. wizard/partner_merge_wizard.py).
            self.write({'active': False})
            return True
        return super().unlink()

    def _archive_old_rfid_card(self, vals):
        """Avant d'écraser le code RFID, on conserve une trace de l'ancienne carte
        (perte, vol, casse...) dans l'historique du client — avec la date et la personne
        qui avaient saisi ce code à l'époque (pas la date d'archivage)."""
        if self.env.context.get('ns_rfid_no_archive'):
            # Fusion de clients : la carte est transférée telle quelle vers la fiche
            # conservée (toujours active), ce n'est pas une ancienne carte.
            return
        new_code = vals.get('rfid_code')
        to_create = [
            {
                'partner_id': rec.id,
                'rfid_code': rec.rfid_code,
                'date_edition': rec.rfid_code_date or fields.Datetime.now(),
                'edited_by_user_id': rec.rfid_code_user_id.id,
            }
            for rec in self
            if rec.rfid_code and rec.rfid_code != new_code
        ]
        if to_create:
            self.env['partner.card'].sudo().create(to_create)

    def _generate_rfid_code(self):
        return "RFID-%s" % uuid.uuid4().hex[:10].upper()

    def _ensure_rfid_code(self):
        """Génère un code RFID unique pour le partenaire si vide."""
        for partner in self:
            if partner.rfid_code:
                continue
            code = partner._generate_rfid_code()
            while self.search_count([('rfid_code', '=', code)]):
                code = partner._generate_rfid_code()
            partner.rfid_code = code

    def _get_relevant_subscription_orders(self):
        """Abonnements confirmés de ce contact : directement (partner_id), ou via un
        abonnement famille où il a l'accès club (ex : le fils sur un abonnement famille
        acheté par le père — la commande appartient alors au client payeur, pas à lui).
        Utilisé pour la carte (infos affichées + abonnement en cours avant impression)."""
        self.ensure_one()
        SaleOrder = self.env['sale.order'].sudo()
        orders = SaleOrder.search([
            ('partner_id', '=', self.id),
            ('is_subscription', '=', True),
            ('state', 'in', ('sale', 'done')),
        ])
        member_order_ids = self.env['sale.order.family.member'].sudo().search([
            ('partner_id', '=', self.id),
            ('club_access', '=', True),
        ]).order_id.ids
        if member_order_ids:
            orders |= SaleOrder.search([
                ('id', 'in', member_order_ids),
                ('is_subscription', '=', True),
                ('state', 'in', ('sale', 'done')),
            ])
        return orders

    def _has_running_subscription(self):
        """Vrai si ce contact a un abonnement en cours (subscription_state « En cours »),
        sans regarder les factures ni les paiements. Condition requise pour pouvoir
        imprimer sa carte."""
        self.ensure_one()
        return any(
            o.subscription_state == '3_progress'
            for o in self._get_relevant_subscription_orders()
        )

    @staticmethod
    def _is_subscription_order_paid(order):
        invoices = order.invoice_ids.filtered(
            lambda m: m.state == 'posted' and m.move_type == 'out_invoice'
        )
        return any(m.payment_state in ('paid', 'partial', 'in_payment', 'reversed') for m in invoices)

    def _check_can_print_card(self):
        """Bloque l'impression de la carte membre tant que :
        - le contact n'a pas de code RFID renseigné ;
        - le contact n'a pas d'abonnement en cours (cf. _has_running_subscription) ;
        - la carte a déjà été imprimée pour ce code RFID (il faut modifier le RFID —
          donc réimprimer une nouvelle carte physique — pour pouvoir réimprimer).
        La Superviseure Réclamations peut toujours forcer l'impression."""
        if self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ):
            return
        for partner in self:
            if partner.is_company:
                continue
            if not partner.rfid_code:
                raise UserError(_(
                    "Impossible d'imprimer la carte de « %(name)s » : aucun code RFID "
                    "n'est renseigné sur sa fiche.",
                    name=partner.display_name,
                ))
            if partner.card_printed:
                raise UserError(_(
                    "La carte de « %(name)s » a déjà été imprimée pour ce code RFID. "
                    "Pour la réimprimer, modifiez d'abord son code RFID (nouvelle carte "
                    "physique), ou contactez la Superviseure Réclamations.",
                    name=partner.display_name,
                ))
            if not partner._has_running_subscription():
                raise UserError(_(
                    "Impossible d'imprimer la carte de « %(name)s » : aucun abonnement "
                    "en cours n'a été trouvé sur sa fiche.",
                    name=partner.display_name,
                ))

    def _mark_card_printed(self):
        partners = self.filtered(lambda p: not p.is_company)
        if partners:
            partners.write({
                'card_printed': True,
                'card_printed_date': fields.Datetime.now(),
                'card_printed_user_id': self.env.user.id,
            })

    def _get_card_subscription_data(self):
        """Retourne les informations d'abonnement utiles pour la carte client."""
        self.ensure_one()
        # Un contact peut cumuler un ancien abonnement individuel et un abonnement
        # famille plus récent (acheté par un autre payeur) : on considère les deux
        # sources, on privilégie les abonnements payés, puis le plus récent.
        orders = self._get_relevant_subscription_orders()
        paid_orders = orders.filtered(self._is_subscription_order_paid)
        candidates = paid_orders or orders
        order = candidates.sorted(
            key=lambda o: (o.start_date or _date.min, o.date_order or datetime.min, o.id),
            reverse=True,
        )[:1]
        if not order:
            return {
                'has_subscription': False,
                'plan_name': '-',
                'start_date': '-',
                'end_date': '-',
                'status_label': 'Aucun abonnement',
                'order_name': '-',
                'club_name': self.company_id.name or '-',
                'days_left': '-',
            }

        today = fields.Date.context_today(self)
        start = order.start_date
        end = order.end_date
        if start and today < start:
            status_label = 'A venir'
        elif end and today > end:
            status_label = 'Expire'
        elif order.ns_blocage_manuel:
            status_label = 'Bloqué'
        elif not order.x_subscription_active:
            status_label = 'En attente paiement'
        else:
            status_label = 'Actif'

        days_left = '-'
        if end and today <= end:
            days_left = str((end - today).days)

        def fmt_date(value):
            if not value:
                return '-'
            return value.strftime('%d/%m/%Y') if hasattr(value, 'strftime') else fields.Date.to_string(value)

        # Type d'abonnement = périmètre d'accès (access_scope) du produit abonnement
        sub_line = order.order_line.filtered(
            lambda l: l.product_template_id and l.product_template_id.recurring_invoice
        )[:1]
        plan_name = '-'
        if sub_line and sub_line.product_template_id.access_scope:
            product = sub_line.product_template_id
            scope_labels = dict(product._fields['access_scope']._description_selection(self.env))
            plan_name = scope_labels.get(product.access_scope, '-')

        return {
            'has_subscription': True,
            'plan_name': plan_name,
            'start_date': fmt_date(start),
            'end_date': fmt_date(end),
            'status_label': status_label,
            'order_name': order.name or '-',
            'club_name': order.company_id.name or (self.company_id.name or '-'),
            'days_left': days_left,
        }

    @api.model
    def search_partner_ids_by_subscription(self, sub_number):
        """Retourne les IDs partenaires dont un abonnement correspond au numéro.

        Utilise sudo() pour traverser les restrictions multi-société :
        un commercial doit pouvoir retrouver un membre même si son
        abonnement est rattaché à un autre club.
        """
        if not sub_number or not sub_number.strip():
            return []
        orders = self.env['sale.order'].sudo().search(
            [('name', '=ilike', sub_number.strip() + '%'),
             ('is_subscription', '=', True)],
            limit=200,
        )
        return list({o.partner_id.id for o in orders if o.partner_id})
