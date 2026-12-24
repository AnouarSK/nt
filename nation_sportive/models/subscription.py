# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

import logging
from datetime import date as _date

from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL, format_date

_logger = logging.getLogger(__name__)


class Subscription(models.Model):
    _inherit = 'sale.order'

    def init(self):
        # Index partiel : seuls les abonnements actifs sont interrogés par get_club_members.
        # Couvre le filtre (company_id, state) avec WHERE is_subscription AND x_subscription_active.
        self.env.cr.execute("""
            CREATE INDEX IF NOT EXISTS sale_order_active_subscription_company_idx
            ON sale_order (company_id, state)
            WHERE is_subscription = true AND x_subscription_active = true
        """)

    legacy_id = fields.Integer(string="Legacy ID (migration)", index=True, copy=False)
    _sql_constraints = [
        ('unique_legacy_id', 'UNIQUE(legacy_id)', ''),
    ]

    is_reclamations_manager = fields.Boolean(
        compute='_compute_is_reclamations_manager',
        help="Technique : vrai si l'utilisateur courant est responsable des réclamations "
             "(seule autorisée à modifier la date de début après confirmation du devis).",
    )

    @api.depends_context('uid')
    def _compute_is_reclamations_manager(self):
        is_mgr = self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        )
        for order in self:
            order.is_reclamations_manager = is_mgr

    def _get_pricelist_from_company_marque(self, company):
        """Retourne la liste de prix correspondant à la marque du club (ou de sa société
        mère à défaut) : ex. marque='city_club' → liste de prix « City Club »."""
        marque = company.marque or (company.parent_id and company.parent_id.marque)
        if not marque:
            return self.env['product.pricelist']
        return self.env['product.pricelist'].sudo().search([
            ('name', 'ilike', marque.replace('_', ' ')),
        ], limit=1)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'pricelist_id' in fields_list and not res.get('pricelist_id'):
            company_id = res.get('company_id') or self.env.company.id
            company = self.env['res.company'].browse(company_id)
            pricelist = self._get_pricelist_from_company_marque(company)
            if pricelist:
                res['pricelist_id'] = pricelist.id
        return res
    
    days_until_expiry = fields.Integer(
        string='Jours restants',
        compute='_compute_days_until_expiry',
        store=False,
    )

    @api.depends('end_date')
    def _compute_days_until_expiry(self):
        today = _date.today()
        for o in self:
            o.days_until_expiry = (o.end_date - today).days if o.end_date else 0

    # Durée en mois, déduite des dates (date de fin = début + durée du plan - 1 jour).
    # Non stockée (calcul à la volée sur l'historique) ; la recherche est faite en SQL pour
    # pouvoir filtrer par durée.
    ns_duration_months = fields.Integer(
        string="Durée (mois)",
        compute='_compute_ns_duration_months',
        search='_search_ns_duration_months',
    )

    @api.depends('start_date', 'end_date')
    def _compute_ns_duration_months(self):
        for o in self:
            if not o.start_date or not o.end_date:
                o.ns_duration_months = 0
                continue
            delta = relativedelta(o.end_date + relativedelta(days=1), o.start_date)
            # Arrondi au mois le plus proche (fins de mois, ex. 31/01 + 1 mois)
            o.ns_duration_months = delta.years * 12 + delta.months + (1 if delta.days >= 15 else 0)

    def _search_ns_duration_months(self, operator, value):
        # Même calcul que _compute_ns_duration_months, en SQL
        months = SQL("""(
            EXTRACT(YEAR FROM AGE(so.end_date + 1, so.start_date)) * 12
            + EXTRACT(MONTH FROM AGE(so.end_date + 1, so.start_date))
            + CASE WHEN EXTRACT(DAY FROM AGE(so.end_date + 1, so.start_date)) >= 15 THEN 1 ELSE 0 END
        )::int""")
        if operator in ('in', 'not in'):
            values = [int(v) for v in value if v is not False and v is not None]
            condition = SQL("%s = ANY(%s)", months, values)
            positive = 'in' if operator == 'in' else 'not in'
        elif operator in ('<', '>', '<=', '>='):
            condition = SQL("%s " + operator + " %s", months, int(value))
            positive = 'in'
        else:
            return NotImplemented
        query = SQL(
            "SELECT so.id FROM sale_order so WHERE so.start_date IS NOT NULL "
            "AND so.end_date IS NOT NULL AND %s", condition)
        return [('id', positive, query)]

    offer_id = fields.Many2one(
        'subscription.offer',
        string="Offre",
        help="Sélectionnez une offre pour remplir automatiquement le produit, le plan, la liste de prix, la date de début et le club.",
    )

    x_subscription_active = fields.Boolean(
        string='Abonnement actif (métier)',
        compute='_compute_x_subscription_active',
        store=True,
        help="Vrai si l'abonnement est actif selon les règles métier: paiement requis atteint et période valide.",
    )

    # --- Famille : Payeur / Rattachés ---
    subscription_payeur_id = fields.Many2one(
        'sale.order',
        string='Abonnement payeur (maître)',
        ondelete='set null',
        copy=False,
        index=True,
        help="Si renseigné, cet abonnement est rattaché au payeur : suspension si le payeur est en défaut.",
    )
    subscription_attached_ids = fields.One2many(
        'sale.order',
        'subscription_payeur_id',
        string='Abonnements rattachés',
        copy=False,
    )
    is_subscription_payeur = fields.Boolean(
        string='Est payeur (famille)',
        compute='_compute_is_subscription_payeur',
        store=True,
    )

    # --- Membres famille (jusqu'à 4 cartes) ---
    family_member_ids = fields.One2many(
        'sale.order.family.member',
        'order_id',
        string='Membres famille',
        copy=False,
    )
    family_member_count = fields.Integer(
        string='Nb membres',
        compute='_compute_family_member_count',
    )
    is_family_subscription = fields.Boolean(
        string="Abonnement famille",
        compute='_compute_family_member_max',
        help="Technique : vrai si le produit d'abonnement choisi a le segment « Famille ».",
    )
    family_member_max = fields.Integer(
        string="Membres famille max.",
        compute='_compute_family_member_max',
        help="Technique : plafond du produit d'abonnement famille choisi.",
    )
    payeur_has_access = fields.Boolean(
        string="Le client (payeur) a accès au club",
        default=True,
        help="Décochez si le client payeur de cet abonnement n'y accède pas lui-même "
             "(ex : il achète l'abonnement pour un proche, ou pour un abonnement famille "
             "il cède sa place à un membre supplémentaire).",
    )
    # --- Club d'accès (pour abonnement local) ---
    subscription_club_id = fields.Many2one(
        'res.company',
        string="Club d'accès",
        help="Club où l'abonnement est valable (abonnement local).",
    )

    # --- Zones d'accès ---
    subscription_zone_ids = fields.Many2many(
        'subscription.zone',
        'sale_order_subscription_zone_rel',
        'order_id',
        'zone_id',
        string="Zones d'accès",
    )

    @api.onchange('offer_id')
    def _onchange_offer_id(self):
        """Remplit automatiquement tous les champs à partir de l'offre sélectionnée."""
        if not self.offer_id:
            return
        offer = self.offer_id
        company = self.company_id or self.env.company

        # 1) Plan récurrent
        self.plan_id = offer.plan_id

        # 2) Liste de prix selon la marque du club
        pricelist = self._get_pricelist_from_company_marque(company)
        if pricelist:
            self.pricelist_id = pricelist

        # 3) Club d'accès (local → club actuel)
        if offer.club_access_type == 'local':
            self.subscription_club_id = company
        else:
            self.subscription_club_id = False

        # 4) Date de début automatique (cf. _compute_auto_start_date) — jamais
        # modifiable par le caissier, cf. _check_can_edit_subscription_dates.
        start_date = self._compute_auto_start_date(self.partner_id, self.payeur_has_access)
        self.start_date = start_date

        # 5) Date de fin (calculée depuis plan + start_date)
        if offer.plan_id and start_date:
            period = self._plan_billing_period_delta(offer.plan_id)
            if period:
                self.end_date = start_date + period - relativedelta(days=1)

        # 6) Condition de paiement
        if offer.payment_term_id:
            self.payment_term_id = offer.payment_term_id

        # 7) Ligne de commande : remplacer par le produit de l'offre
        product = offer.product_tmpl_id.product_variant_id
        if product:
            # Supprimer les anciennes lignes récurrentes
            new_lines = self.order_line.filtered(
                lambda l: not l.product_template_id.recurring_invoice
            )
            new_lines += self.env['sale.order.line'].new({
                'product_id': product.id,
                'product_uom_qty': 1,
            })
            self.order_line = new_lines

    def _compute_auto_start_date(self, partner, payeur_has_access):
        """Calcule automatiquement la date de début de l'abonnement — jamais saisie
        manuellement par le caissier (cf. _check_can_edit_subscription_dates) :
        - si le client payeur a lui-même accès au club via cet abonnement
          (payeur_has_access) ET qu'il a déjà un abonnement EN COURS (« 3_progress » —
          pas un abonnement en attente/bloqué, « 4_paused ») : le lendemain de la fin de
          cet abonnement (comportement standard de continuité). Compte aussi bien un
          abonnement dont il est le payeur qu'un abonnement (famille) d'un autre client
          dont il est l'un des membres famille avec « Accès club » coché ;
        - sinon (payeur_has_access décoché, ou aucun abonnement en cours) : aujourd'hui.
        """
        today = fields.Date.context_today(self)
        if payeur_has_access and partner:
            last_sub = self.env['sale.order'].sudo().search([
                '|',
                ('partner_id', '=', partner.id),
                ('family_member_ids', 'any', [
                    ('partner_id', '=', partner.id),
                    ('club_access', '=', True),
                ]),
                ('is_subscription', '=', True),
                ('subscription_state', '=', '3_progress'),
                ('end_date', '>=', today),
            ], limit=1, order='end_date desc')
            if last_sub and last_sub.end_date:
                return last_sub.end_date + relativedelta(days=1)
        return today

    @api.onchange('payeur_has_access', 'partner_id')
    def _onchange_payeur_has_access_start_date(self):
        """Recalcule la date de début quand on coche/décoche l'accès du client payeur, ou
        quand on change de client : sinon, si l'offre est choisie avant le client, l'écran
        garde « aujourd'hui » au lieu du lendemain de son abonnement en cours (cf.
        _compute_auto_start_date pour le détail de la logique)."""
        self.start_date = self._compute_auto_start_date(self.partner_id, self.payeur_has_access)
        if self.plan_id and self.start_date:
            period = self._plan_billing_period_delta(self.plan_id)
            self.end_date = (
                self.start_date + period - relativedelta(days=1) if period else False
            )

    @api.onchange('pricelist_id')
    def _onchange_pricelist_id_ns(self):
        """Recalcule les prix des lignes quand la liste de prix change.

        Sinon, si l'offre est sélectionnée en premier puis la liste de prix ensuite,
        les lignes peuvent garder un ancien prix.
        """
        for order in self:
            # En onchange, on force le recalcul des prix via l'onchange produit de chaque ligne.
            for line in order.order_line.filtered('product_id'):
                line._onchange_product_id()

    @api.depends('family_member_ids')
    def _compute_family_member_count(self):
        for order in self:
            order.family_member_count = len(order.family_member_ids)

    @api.depends('offer_id', 'offer_id.product_tmpl_id', 'order_line.product_template_id')
    def _compute_family_member_max(self):
        for order in self:
            product = order._get_subscription_product_tmpl()
            is_family = bool(product and product.subscription_segment == 'family')
            order.is_family_subscription = is_family
            order.family_member_max = product.family_member_max if is_family else 0

    @api.constrains('payeur_has_access')
    def _check_access_count(self):
        """Le nombre de personnes ayant réellement accès au club (client payeur inclus)
        ne peut pas dépasser le plafond de l'abonnement : le plafond du produit pour un
        abonnement famille, ou la même limite par défaut (4) que pour les autres
        abonnements — cohérent avec _check_max_members, pour ne pas bloquer les
        abonnements existants dont le segment produit n'est pas renseigné correctement."""
        for order in self:
            if not order.is_subscription:
                continue
            access_count = len(order.family_member_ids.filtered('club_access'))
            if order.payeur_has_access:
                access_count += 1
            max_access = order.family_member_max if order.is_family_subscription else 4
            if access_count > max_access:
                raise ValidationError(_(
                    "Cet abonnement autorise au maximum %(max)s accès simultané(s) "
                    "(client payeur + membres famille avec accès activé). Décochez "
                    "l'accès de quelqu'un avant d'en activer un autre.",
                    max=max_access,
                ))

    @api.depends('subscription_attached_ids')
    def _compute_is_subscription_payeur(self):
        for order in self:
            order.is_subscription_payeur = bool(order.subscription_attached_ids)

    @api.depends('sale_order_template_id', 'sale_order_template_id.plan_id')
    def _compute_plan_id(self):
        """Préserve le plan_id choisi manuellement quand il n'y a pas de modèle de commande."""
        for order in self:
            if order.sale_order_template_id and order.sale_order_template_id.plan_id:
                order.plan_id = order.sale_order_template_id.plan_id
            else:
                order.plan_id = order._origin.plan_id

    def _plan_billing_period_delta(self, plan):
        """Retourne un relativedelta pour la période du plan."""
        if not plan or not plan.billing_period_value:
            return None
        unit = plan.billing_period_unit or 'month'
        value = plan.billing_period_value
        if unit == 'week':
            return relativedelta(weeks=value)
        if unit == 'month':
            return relativedelta(months=value)
        if unit == 'year':
            return relativedelta(years=value)
        return None

    def _get_end_date_from_plan(self, plan_id, start_date):
        """Calcule la date de fin à partir du plan et de la date de début."""
        if not plan_id or not start_date:
            return None
        if not hasattr(start_date, 'year'):
            start_date = fields.Date.from_string(start_date) if isinstance(start_date, str) else start_date
        if not start_date:
            return None
        plan = self.env['sale.subscription.plan'].browse(plan_id)
        if not plan.exists():
            return None
        period = self._plan_billing_period_delta(plan)
        if not period:
            return None
        return start_date + period - relativedelta(days=1)

    @api.onchange('plan_id', 'start_date')
    def _onchange_plan_or_start_date(self):
        """Recalcule la date de fin quand on change le plan ou la date de début."""
        if self.plan_id and self.start_date:
            period = self._plan_billing_period_delta(self.plan_id)
            if period:
                self.end_date = self.start_date + period - relativedelta(days=1)
            else:
                self.end_date = False
        else:
            self.end_date = False

    @api.model_create_multi
    def create(self, vals_list):
        is_privileged = self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        )
        for vals in vals_list:
            # Même verrou qu'en write() (cf. _check_can_edit_subscription_dates), pour la
            # création : le caissier ne peut jamais fixer la date de début manuellement.
            # On ne se fie pas à la valeur envoyée par le client (même si le champ est
            # readonly en vue, ça ne protège pas un appel API) : on la recalcule toujours
            # côté serveur, comme le ferait l'écran (cf. _compute_auto_start_date).
            if not is_privileged:
                partner = self.env['res.partner'].browse(vals.get('partner_id'))
                payeur_has_access = vals.get('payeur_has_access', True)
                vals['start_date'] = self._compute_auto_start_date(partner, payeur_has_access)
                self._check_can_set_subscription_club(
                    vals.get('subscription_club_id'), vals.get('company_id') or self.env.company.id)
            plan_id = vals.get('plan_id')
            start_date = vals.get('start_date')
            if not is_privileged and 'end_date' in vals:
                # Idem pour la date de fin : toujours celle calculée (plan + début),
                # jamais une valeur saisie par le caissier.
                vals['end_date'] = self._get_end_date_from_plan(plan_id, start_date) or False
            if plan_id and start_date and 'end_date' not in vals:
                end_date = self._get_end_date_from_plan(plan_id, start_date)
                if end_date is not None:
                    vals['end_date'] = end_date
        orders = super().create(vals_list)
        orders.filtered('partner_id')._auto_link_opportunity()
        return orders

    def _find_matching_open_lead(self):
        """Cherche l'opportunité CRM du client de cette commande, pas encore convertie
        (aucune commande déjà rattachée). D'abord par fiche client (partner_id), sinon par
        téléphone (le lead n'a pas encore de fiche client — cas fréquent pour les leads Meta
        pris en charge par le Call Center puis inscrits en caisse sans repasser par le CRM)."""
        self.ensure_one()
        partner = self.partner_id
        if not partner:
            return self.env['crm.lead']
        Lead = self.env['crm.lead'].sudo()
        base_domain = [
            ('type', '=', 'opportunity'),
            ('order_ids', '=', False),
            ('won_status', '!=', 'lost'),
        ]
        lead = Lead.search(base_domain + [('partner_id', '=', partner.id)], order='create_date desc', limit=1)
        if lead:
            return lead
        if partner.phone:
            lead = Lead.search(
                base_domain + [('phone', '=', partner.phone), ('partner_id', '=', False)],
                order='create_date desc', limit=1,
            )
        return lead

    def _auto_link_opportunity(self):
        """Relie automatiquement la commande à l'opportunité CRM du client, si elle existe
        et n'est pas déjà convertie. Nécessaire car l'inscription est très souvent confirmée
        directement en caisse pour un abonnement, sans repasser par le formulaire de
        l'opportunité (bouton natif « Nouveau devis ») qui aurait fait ce lien lui-même —
        sans ce rattachement, les conversions ne remontaient jamais dans le consolidé des
        campagnes Meta ni dans le CRM en général."""
        for order in self:
            if order.opportunity_id or not order.is_subscription:
                continue
            lead = order._find_matching_open_lead()
            if not lead:
                continue
            try:
                with self.env.cr.savepoint():
                    # opportunity_id a check_company=True : aligner la société du lead
                    # (souvent créé sous la société mère par le wizard d'affectation) sur
                    # celle du club qui a effectivement conclu la vente, plutôt que
                    # d'ignorer un lead sinon valide.
                    if lead.company_id and lead.company_id != order.company_id:
                        lead.company_id = order.company_id.id
                    order.opportunity_id = lead.id
                    if not lead.partner_id:
                        lead.partner_id = order.partner_id.id
            except (UserError, ValidationError):
                # Incohérence métier propre à ce lead (ex: vendeur affecté à une autre
                # société que le club, cf. _check_company) : on l'ignore plutôt que de
                # faire échouer tout le lot — savepoint = seul ce lead est annulé, pas les
                # rattachements déjà faits pour les autres commandes du même passage.
                continue

    @api.model
    def _cron_auto_link_opportunities(self):
        """Rattrapage périodique : relie les commandes d'abonnement existantes qui n'ont
        toujours pas d'opportunité CRM (créées avant ce mécanisme, ou dont le lead
        correspondant n'existait/ne matchait pas encore au moment de la commande)."""
        orders = self.search([
            ('is_subscription', '=', True),
            ('opportunity_id', '=', False),
            ('partner_id', '!=', False),
        ])
        orders._auto_link_opportunity()

    def _check_can_edit_subscription_dates(self, vals=None):
        """Les dates de début et de fin sont toujours calculées automatiquement (début :
        cf. _compute_auto_start_date ; fin : plan + début) : seule la responsable des
        réclamations peut les modifier manuellement, à tout moment (avant ou après
        confirmation du devis).
        Avant confirmation (brouillon / devis envoyé), les autres utilisateurs ne peuvent
        écrire que les valeurs recalculées automatiquement (changement d'offre, de client,
        de « payeur a accès »...) ; après confirmation, plus aucune modification.
        Contrôle côté serveur (pas seulement readonly en vue) : le readonly sur le champ
        du formulaire de commande ne protège que cet écran précis — il ne bloque pas la
        liste de l'app Abonnements (multi_edit), ni un import, ni un appel API. Seul un
        contrôle dans write() bloque toutes ces voies de façon uniforme."""
        if self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ):
            return
        vals = vals or {}
        for order in self:
            if order.state not in ('draft', 'sent'):
                raise AccessError(_(
                    "Seule la responsable des réclamations peut modifier les dates de "
                    "l'abonnement (début / fin) après confirmation du devis."
                ))
            new_start = (
                fields.Date.to_date(vals['start_date']) if 'start_date' in vals
                else order.start_date
            ) or False
            if 'start_date' in vals and new_start != order.start_date:
                partner = (
                    self.env['res.partner'].browse(vals['partner_id'])
                    if 'partner_id' in vals else order.partner_id
                )
                payeur_has_access = vals.get('payeur_has_access', order.payeur_has_access)
                if new_start != self._compute_auto_start_date(partner, payeur_has_access):
                    raise AccessError(_(
                        "La date de début est fixée automatiquement (aujourd'hui, ou "
                        "lendemain de la fin de l'abonnement en cours du client payeur). "
                        "Seule la Superviseure Réclamations peut la modifier."
                    ))
            if 'end_date' in vals:
                new_end = fields.Date.to_date(vals['end_date']) or False
                if new_end != order.end_date:
                    plan_id = vals.get('plan_id', order.plan_id.id)
                    expected_end = self._get_end_date_from_plan(plan_id, new_start) or False
                    if new_end != expected_end:
                        raise AccessError(_(
                            "La date de fin est calculée automatiquement (offre / plan + "
                            "date de début). Seule la Superviseure Réclamations peut la "
                            "modifier."
                        ))

    def _check_can_set_subscription_club(self, club_id, company_id):
        """Le club d'accès n'est modifiable que par la Superviseure Réclamations. Les autres
        utilisateurs gardent la valeur automatique : le club de la vente (devis, offre
        locale) ou aucun (offre multiclub). Contrôle côté serveur : le readonly de la vue
        ne protège ni l'édition en liste, ni l'import, ni l'API."""
        if self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        ):
            return
        if club_id and club_id != company_id:
            raise AccessError(_(
                "Seule la Superviseure Réclamations peut modifier le club d'accès de "
                "l'abonnement."
            ))

    def write(self, vals):
        if 'subscription_club_id' in vals:
            for order in self:
                order._check_can_set_subscription_club(
                    vals['subscription_club_id'], vals.get('company_id', order.company_id.id))
        if 'start_date' in vals or 'end_date' in vals or 'plan_id' in vals:
            # plan_id inclus : sur une commande déjà confirmée, changer le plan
            # recalcule end_date plus bas dans cette même méthode.
            self._check_can_edit_subscription_dates(vals)
        if ('plan_id' in vals or 'start_date' in vals) and 'end_date' not in vals and len(self) == 1:
            plan_id = vals.get('plan_id', self.plan_id.id)
            start_date = vals.get('start_date', self.start_date)
            if plan_id and start_date:
                end_date = self._get_end_date_from_plan(plan_id, start_date)
                if end_date is not None:
                    vals = dict(vals, end_date=end_date)

        if vals.get('start_date') and 'next_invoice_date' not in vals:
            # Contrainte native (sale_subscription) : next_invoice_date doit toujours
            # être >= start_date. Ce champ est "figé" dès qu'il a une valeur (le compute
            # natif ne le retouche plus après la 1ère facture, cas notamment des
            # abonnements migrés où next_invoice_date est une valeur historique figée) :
            # si on avance start_date au-delà, il faut l'aligner nous-même dans la même
            # écriture, sinon la contrainte SQL plante avec « La prochaine date de
            # facturation ... devrait être postérieure à sa date de début. ».
            new_start = vals['start_date']
            if isinstance(new_start, str):
                new_start = fields.Date.from_string(new_start)
            to_bump = self.filtered(lambda o: o.next_invoice_date and o.next_invoice_date < new_start)
            if to_bump:
                res = super(Subscription, to_bump).write(dict(vals, next_invoice_date=new_start))
                rest = self - to_bump
                if rest:
                    res = super(Subscription, rest).write(vals) and res
                if 'partner_id' in vals:
                    self._auto_link_opportunity()
                return res

        res = super().write(vals)
        if 'partner_id' in vals:
            self._auto_link_opportunity()
        return res

    def action_export_end_date_changes(self):
        """Recherche dans le chatter (mail.tracking.value) tous les devis dont la date de
        fin a été modifiée après création, et ouvre la liste correspondante. Réservé à
        l'administrateur (utilisateur id=2) et à la responsable des réclamations."""
        if (
            not self.env.su
            and self.env.user.id != 2
            and not self.env.user.has_group(
                'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
            )
        ):
            raise AccessError(_(
                "Cette action est réservée à l'administrateur et à la responsable des "
                "réclamations."
            ))
        tracking_values = self.env['mail.tracking.value'].sudo().search([
            ('field_id.model', '=', 'sale.order'),
            ('field_id.name', '=', 'end_date'),
        ])
        order_ids = list(set(tracking_values.mapped('mail_message_id.res_id')))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Devis avec date de fin modifiée"),
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', order_ids)],
            'context': {'create': False},
        }

    def action_generate_family_cards(self):
        """Génère les contacts et codes RFID pour tous les membres famille sans contact."""
        self.ensure_one()
        for member in self.family_member_ids:
            if not member.partner_id:
                member.action_create_partner()
        return True

    def action_recompute_qty_invoiced(self):
        """Recalcule qty_invoiced / qty_to_invoice depuis les lignes de facture liées.
        Les abonnements migrés ont été insérés en SQL : ces champs calculés n'ont jamais
        été remplis, et le recalcul natif (sale_subscription) ne compte que la période
        en cours, ce qui donne 0 sans plan récurrent."""
        if not (self.env.su or self.env.user.has_group(
            'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'
        )):
            raise AccessError(_("Seule la Superviseure Réclamations peut recalculer les quantités facturées."))
        self.env.flush_all()
        self.env.cr.execute("""
            WITH q AS (
                SELECT sol.id,
                       COALESCE(SUM(CASE WHEN m.id IS NULL OR m.state = 'cancel' THEN 0
                                         WHEN m.move_type = 'out_refund' THEN -aml.quantity
                                         ELSE aml.quantity END), 0) AS qty
                  FROM sale_order_line sol
             LEFT JOIN sale_order_line_invoice_rel r ON r.order_line_id = sol.id
             LEFT JOIN account_move_line aml ON aml.id = r.invoice_line_id
             LEFT JOIN account_move m ON m.id = aml.move_id
                 WHERE sol.order_id IN %s
              GROUP BY sol.id
            )
            UPDATE sale_order_line sol
               SET qty_invoiced = q.qty,
                   qty_to_invoice = sol.product_uom_qty - q.qty
              FROM q
             WHERE sol.id = q.id
        """, (tuple(self.ids),))
        self.order_line.invalidate_recordset(['qty_invoiced', 'qty_to_invoice'])

        # Période entièrement facturée : aligner next_invoice_date sur le lendemain de
        # la fin, comme le flux natif après facturation. Sinon une date passée affiche
        # « À renouveler » et le cron natif clôture l'abonnement (auto_close_limit).
        for order in self.sudo():
            lines = order.order_line.filtered(lambda l: not l.display_type)
            if not (order.end_date and lines and order.invoice_ids) or any(l.qty_to_invoice > 0 for l in lines):
                continue
            next_date = order.end_date + relativedelta(days=1)
            if not order.next_invoice_date or order.next_invoice_date < next_date:
                order.next_invoice_date = next_date

        for order in self.sudo().filtered(lambda o: o.subscription_state == '6_churn'):
            if not order._get_x_subscription_active_value():
                continue
            order.write({
                'subscription_state': '3_progress',
                'x_subscription_active': True,
                'close_reason_id': False,
            })
            order.message_post(body=_(
                "Abonnement repassé de <b>Perte</b> à <b>En cours</b> (payé et période en cours) "
                "par %s.", self.env.user.name,
            ))
        return True

    def _get_subscription_product_tmpl(self):
        """Produit d'abonnement (recurring_invoice) de la commande : d'abord via l'offre
        sélectionnée, sinon la première ligne d'abonnement de la commande."""
        self.ensure_one()
        if self.offer_id.product_tmpl_id:
            return self.offer_id.product_tmpl_id
        line = self.order_line.filtered(
            lambda l: l.product_template_id and l.product_template_id.recurring_invoice
        )[:1]
        return line.product_template_id

    def _is_family_subscription(self):
        self.ensure_one()
        return self.is_family_subscription

    def _get_family_member_max(self):
        """Nombre maximum de membres famille autorisés (plafond du produit choisi)."""
        self.ensure_one()
        return self.family_member_max

    def _confirmation_error_message(self):
        """Bloque la confirmation d'un abonnement famille tant qu'aucun membre famille
        n'a été saisi : le caissier doit renseigner au moins un membre (jusqu'au maximum
        indiqué sur le produit, mais on peut en saisir moins)."""
        error_msg = super()._confirmation_error_message()
        if error_msg:
            return error_msg
        self.ensure_one()
        if self._is_family_subscription() and not self.family_member_ids:
            max_members = self._get_family_member_max()
            return _(
                "Cet abonnement est un abonnement Famille (jusqu'à %(max)s personnes). "
                "Veuillez saisir les membres famille (onglet « Membres famille ») avant de "
                "confirmer ce devis.",
                max=max_members,
            )
        return False

    def _suspend_attached_subscriptions(self):
        """Suspend les abonnements rattachés si le payeur est en défaut."""
        for order in self:
            for attached in order.subscription_attached_ids:
                attached.message_post(body="Suspension automatique : abonnement payeur en défaut de paiement.")
        return True

    def _is_subscription_prepayment_reached(self):
        """Retourne True si le seuil de paiement requis est atteint."""
        self.ensure_one()
        if not self.is_subscription:
            return False
        if (self.amount_total or 0.0) <= 0:
            return True

        paid_amount = self._get_subscription_invoice_paid_amount()
        required_amount = self._get_subscription_required_paid_amount()
        return self.currency_id.compare_amounts(paid_amount, required_amount) >= 0

    def _get_subscription_required_paid_amount(self):
        """Montant minimum à payer pour activer l'abonnement.

        Paiement en plusieurs fois : on exige la PREMIÈRE ÉCHÉANCE, avec son montant réel :
        - d'abord la 1re ligne d'échéance des factures postées (montant exact, arrondis
          compris : « Paiement en 3 fois » = 33,3 % / 33,3 % / 33,4 %, pas total / 3) ;
        - sinon (pas encore de facture) la 1re ligne de la condition de paiement
          (pourcentage ou montant fixe).
        Sans condition de paiement ou avec 1 seule échéance, on exige le total.
        """
        self.ensure_one()
        order_total = self.amount_total or 0.0
        if order_total <= 0:
            return 0.0

        first_installment = self._get_subscription_first_installment_amount()
        if first_installment is not None:
            return min(first_installment, order_total)

        payment_term = self.payment_term_id
        if payment_term and len(payment_term.line_ids) > 1:
            first_line = payment_term.line_ids.sorted(lambda l: (l.nb_days, l.id))[:1]
            if first_line.value == 'fixed':
                return self.currency_id.round(min(first_line.value_amount, order_total))
            return self.currency_id.round(order_total * (first_line.value_amount or 0.0) / 100.0)

        return order_total

    def _get_subscription_first_installment_amount(self):
        """Montant de la 1re échéance lu sur les factures postées (lignes « payment_term »),
        ou None si les factures n'ont qu'une seule échéance (ou s'il n'y a pas de facture)."""
        self.ensure_one()
        invoices = self.sudo().invoice_ids.filtered(
            lambda m: m.state == 'posted' and m.move_type == 'out_invoice'
        )
        term_lines = invoices.line_ids.filtered(
            lambda l: l.display_type == 'payment_term' and l.date_maturity
        )
        if len(term_lines) <= 1:
            return None
        first_date = min(term_lines.mapped('date_maturity'))
        first_lines = term_lines.filtered(lambda l: l.date_maturity == first_date)
        return self.currency_id.round(sum(abs(l.amount_currency) for l in first_lines))

    def _get_subscription_invoice_paid_amount(self):
        """Montant payé réel sur factures client liées à la commande."""
        self.ensure_one()
        paid_amount = 0.0
        invoices = self.invoice_ids.filtered(lambda m: m.state == 'posted' and m.move_type == 'out_invoice')
        for invoice in invoices:
            paid_amount += max((invoice.amount_total or 0.0) - (invoice.amount_residual or 0.0), 0.0)
        return paid_amount

    def _is_subscription_date_window_valid(self):
        """Retourne True si la date du jour est dans la fenêtre start/end."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        if not self.start_date or today < self.start_date:
            return False
        if self.end_date and today > self.end_date:
            return False
        return True

    def _get_subscription_main_product_template(self):
        """Retourne le produit template principal de l'abonnement."""
        self.ensure_one()
        recurring_templates = self.order_line.filtered(
            lambda l: l.product_template_id and l.product_template_id.recurring_invoice
        ).mapped('product_template_id')
        if recurring_templates:
            return recurring_templates[0]
        fallback_templates = self.order_line.mapped('product_template_id')
        return fallback_templates[:1]

    def _get_subscription_club_access_type(self):
        """Retourne local/multiclub selon le paramétrage produit (complément au périmètre)."""
        self.ensure_one()
        product_tmpl = self._get_subscription_main_product_template()
        if not product_tmpl:
            return 'local'
        return product_tmpl.club_access_type or 'local'

    def _subscription_company_in_club_marque_network(self, club):
        """True si la société vendeuse (commande) est dans le réseau de marque du club cible."""
        self.ensure_one()
        sale_company = self.company_id
        if not sale_company or not club:
            return False
        club_marque = club.marque or (club.parent_id and club.parent_id.marque)
        if not club_marque:
            return False
        return bool(self.env['res.company'].sudo().search_count([
            ('id', '=', sale_company.id),
            '|',
            ('marque', '=', club_marque),
            ('parent_id.marque', '=', club_marque),
        ], limit=1))

    def _subscription_multi_brand_allows_club(self, product_tmpl, club):
        """Périmètre multi-marque : club (ou sa mère) doit être parmi les marques autorisées."""
        if not product_tmpl or not club:
            return False
        allowed_ids = set(product_tmpl.access_brand_ids.ids)
        if not allowed_ids:
            return False
        club_refs = {club.id}
        if club.parent_id:
            club_refs.add(club.parent_id.id)
        return bool(club_refs & allowed_ids)

    def _is_subscription_allowed_for_club(self, club):
        """Indique si l'abonnement donne accès au club demandé.

        S'aligne sur la logique de l'API membres (périmètre d'accès produit) :
        - ``access_scope`` local → uniquement le club vendeur (``company_id``).
        - ``all`` → tous les clubs.
        - ``brand`` → réseau de même marque (société vendeuse) ; sinon club vendeur uniquement.
        - ``multi_brand`` → club cible (ou société mère) dans ``access_brand_ids``, ou club vendeur.
        - Sans périmètre mais ``club_access_type`` multiclub → rétrocompat (équivalent ``all``).
        - Sinon → accès local (club vendeur uniquement).
        """
        self.ensure_one()
        if not club:
            return False
        product_tmpl = self._get_subscription_main_product_template()
        if not product_tmpl:
            return self.company_id.id == club.id

        scope = product_tmpl.access_scope
        club_access = product_tmpl.club_access_type or 'local'

        if scope == 'local':
            return self.company_id.id == club.id
        if scope == 'all':
            return True
        if scope == 'brand':
            if self._subscription_company_in_club_marque_network(club):
                return True
            return self.company_id.id == club.id
        if scope == 'multi_brand':
            if self._subscription_multi_brand_allows_club(product_tmpl, club):
                return True
            # Comme l'API membres : hors liste étendue, accès réservé au club vendeur
            return self.company_id.id == club.id

        # Pas de périmètre explicite : compat anciens produits « multiclub » sans access_scope
        if club_access == 'multiclub':
            return True
        return self.company_id.id == club.id

    def _get_x_subscription_active_value(self):
        self.ensure_one()
        return bool(
            self.is_subscription
            and self.state in ('sale', 'done')
            and self._is_subscription_prepayment_reached()
            and self._is_subscription_date_window_valid()
            and not self._has_overdue_installment()
            and not self.ns_blocage_manuel
        )

    @api.depends(
        'is_subscription',
        'state',
        'start_date',
        'end_date',
        'amount_total',
        'payment_term_id',
        'payment_term_id.line_ids',
        'invoice_ids',
        'invoice_ids.state',
        'invoice_ids.move_type',
        'invoice_ids.amount_total',
        'invoice_ids.amount_residual',
        'ns_blocage_manuel',
    )
    def _compute_x_subscription_active(self):
        for order in self:
            order.x_subscription_active = order._get_x_subscription_active_value()

    def _refresh_x_subscription_active(self):
        """Réévalue immédiatement le champ métier d'activation.
        Utilise sudo() car avec invoice_via_parent les factures sont sous la société mère."""
        for order in self.sudo():
            order.x_subscription_active = order._get_x_subscription_active_value()
        self._sync_subscription_progress_state()

    def _sync_subscription_progress_state(self):
        """Synchronise le statut abonnement standard avec la règle métier (paiement + dates).
        Gère aussi la transition initiale vers '3_progress' après paiement."""
        for order in self.sudo().filtered(lambda so: so.is_subscription and so.state in ('sale', 'done')):
            if order.subscription_state not in ('3_progress', '4_paused'):
                continue
            should_be_in_progress = order._get_x_subscription_active_value()
            if should_be_in_progress and order.subscription_state != '3_progress':
                order.subscription_state = '3_progress'
            elif not should_be_in_progress and order.subscription_state == '3_progress':
                order.subscription_state = '4_paused'

    def action_confirm(self):
        """Autorise la confirmation mais met en pause tant que paiement/date non valides."""
        for order in self:
            has_subscription = any(
                l.product_template_id and l.product_template_id.recurring_invoice
                for l in order.order_line
            )
            has_assurance = any(
                l.product_template_id and l.product_template_id.is_assurance
                for l in order.order_line
            )
            if has_subscription:
                if not has_assurance:
                    raise UserError(_(
                        "La commande « %s » contient un abonnement mais aucun produit assurance. "
                        "Veuillez ajouter un produit assurance avant de confirmer."
                    ) % order.name)
            if has_assurance and not has_subscription:
                raise UserError(_(
                    "La commande « %s » contient un produit assurance mais aucun abonnement. "
                    "Veuillez ajouter un abonnement avant de confirmer."
                ) % order.name)
        res = super().action_confirm()
        # Mettre à jour le club du partenaire lors de la confirmation d'un abonnement
        for order in self.filtered(lambda o: o.is_subscription and o.partner_id and o.company_id):
            order.partner_id.sudo().write({'ns_club_id': order.company_id.id})
        self._sync_subscription_progress_state()
        self._refresh_x_subscription_active()
        return res

    @api.model
    def _cron_check_overdue_installments(self):
        """Cron quotidien : pause les abonnements dont une échéance est en retard,
        réactive ceux qui sont redevenus à jour."""
        today = fields.Date.context_today(self)
        # Abonnements actifs en cours
        active_subs = self.sudo().search([
            ('is_subscription', '=', True),
            ('subscription_state', '=', '3_progress'),
            ('state', '=', 'sale'),
        ])
        for order in active_subs:
            if order._has_overdue_installment(today):
                order.subscription_state = '4_paused'
                order.x_subscription_active = False
                order.message_post(
                    body="Abonnement mis en pause automatiquement : échéance de paiement en retard.",
                )

        # La réactivation (retard régularisé, date de début atteinte) est faite par
        # _cron_activer_abonnements_du_jour, qui respecte le blocage manuel.

    @api.model
    def _cron_activer_abonnements_du_jour(self):
        """Cron quotidien : active les abonnements dont la période est en cours
        (date de début atteinte) et qui remplissent la règle métier : paiement requis
        atteint, aucune échéance en retard, pas de blocage manuel.
        N'active que : ne désactive jamais (les retards sont gérés par
        _cron_check_overdue_installments, les fins par _cron_close_expired_subscriptions)."""
        today = fields.Date.context_today(self)
        candidates = self.sudo().search([
            ('is_subscription', '=', True),
            ('state', 'in', ['sale', 'done']),
            ('subscription_state', 'in', ['3_progress', '4_paused']),
            ('x_subscription_active', '=', False),
            ('ns_blocage_manuel', '=', False),
            ('start_date', '<=', today),
            '|', ('end_date', '=', False), ('end_date', '>=', today),
        ])
        activated = self.browse()
        for order in candidates:
            try:
                with self.env.cr.savepoint():
                    if not order._get_x_subscription_active_value():
                        continue
                    order._refresh_x_subscription_active()
                    if order.x_subscription_active:
                        activated |= order
                        order.message_post(body=Markup(_(
                            "Abonnement <b>activé automatiquement</b> : payé et en cours "
                            "(du %(start)s au %(end)s)."
                        )) % {
                            'start': format_date(self.env, order.start_date),
                            'end': format_date(self.env, order.end_date) if order.end_date else '—',
                        })
            except Exception:
                _logger.exception("Activation quotidienne : échec sur l'abonnement %s", order.name)
        _logger.info("Activation quotidienne : %s abonnement(s) activé(s) sur %s candidat(s).",
                     len(activated), len(candidates))
        return activated

    def _has_overdue_installment(self, today=None):
        """Vérifie si une facture liée a une échéance non payée et dépassée."""
        self.ensure_one()
        if not today:
            today = fields.Date.context_today(self)
        invoices = self.sudo().invoice_ids.filtered(
            lambda m: m.state == 'posted'
            and m.move_type == 'out_invoice'
            and m.payment_state not in ('paid', 'reversed')
        )
        for invoice in invoices:
            overdue_lines = invoice.line_ids.filtered(
                lambda l: l.display_type == 'payment_term'
                and l.date_maturity
                and l.date_maturity < today
                and not l.reconciled
            )
            if overdue_lines:
                return True
        return False

    @api.model
    def _cron_close_expired_subscriptions(self):
        """Cron quotidien : clôture les abonnements dont la date de fin est dépassée."""
        today = fields.Date.context_today(self)
        expired = self.sudo().search([
            ('is_subscription', '=', True),
            ('state', 'in', ['sale', 'done']),
            ('subscription_state', 'in', ['3_progress', '4_paused']),
            ('end_date', '<', today),
        ])
        for order in expired:
            order.subscription_state = '6_churn'
            order.x_subscription_active = False
            order.message_post(
                body=f"Abonnement clôturé automatiquement : date de fin ({order.end_date}) dépassée.",
            )
