# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

import json
from datetime import datetime
from odoo import http
from odoo.http import request


def _format_float_time(value):
    """Convertit un float (ex: 9.5) en chaîne HH:MM (ex: '09:30')."""
    hours = int(value)
    minutes = round((value - hours) * 60)
    return f"{hours:02d}:{minutes:02d}"


class AccessApiController(http.Controller):
    """API pour vérifier si un membre (RFID) peut accéder à un club."""

    _API_KEY_PARAM = 'nation_sportive.api_key'

    def _authenticate(self):
        """Vérifie la clé API fournie dans le header X-API-Key.

        La clé de référence est stockée dans ir.config_parameter sous
        la clé « nation_sportive.api_key ».

        Retourne None si l'authentification réussit,
        sinon retourne une réponse HTTP 401/403 prête à être renvoyée.
        """
        expected = request.env['ir.config_parameter'].sudo().get_param(self._API_KEY_PARAM)
        if not expected:
            return request.make_json_response(
                {'error': "API non configurée : clé manquante dans les paramètres système"},
                status=503,
            )
        provided = request.httprequest.headers.get('X-API-Key', '').strip()
        if not provided:
            return request.make_json_response(
                {'error': 'Authentification requise (header X-API-Key manquant)'},
                status=401,
            )
        if provided != expected:
            return request.make_json_response(
                {'error': 'Clé API invalide'},
                status=403,
            )
        return None

    def _check_access_logic(self, club_id, rfid):
        """Logique commune : retourne un dict {access, message, ...}."""
        rfid = (rfid or '').strip()
        if not rfid:
            return {'access': False, 'message': 'RFID manquant'}

        try:
            club_id = int(club_id)
        except (TypeError, ValueError):
            return {'access': False, 'message': 'club_id invalide'}

        Partner = request.env['res.partner'].sudo()
        SaleOrder = request.env['sale.order'].sudo()
        FamilyMember = request.env['sale.order.family.member'].sudo()
        Company = request.env['res.company'].sudo()

        club = Company.search([('id_ext', '=', club_id)], limit=1)
        if not club:
            return {'access': False, 'message': 'Club inconnu'}

        partner = Partner.search([('rfid_code', '=', rfid)], limit=1)
        if not partner:
            return {'access': False, 'message': 'Membre non trouvé'}

        # Cas 1 : le partenaire scanné est le client payeur de son propre abonnement
        # (accès désactivable via payeur_has_access, ex : abonnement acheté pour un proche).
        payeur_orders = SaleOrder.search(
            [
                ('partner_id', '=', partner.id),
                ('is_subscription', '=', True),
                ('state', 'in', ['sale', 'done']),
                ('x_subscription_active', '=', True),
                ('payeur_has_access', '=', True),
            ],
            order='end_date desc',
        )
        order = next((so for so in payeur_orders if so._is_subscription_allowed_for_club(club)), SaleOrder)

        # Cas 2 : le partenaire scanné est un membre famille avec accès activé
        # (rattaché à l'abonnement d'un proche, ex : abonnement famille ou acheté pour lui).
        if not order:
            family_orders = FamilyMember.search([
                ('partner_id', '=', partner.id),
                ('club_access', '=', True),
            ]).mapped('order_id').filtered(
                lambda so: so.is_subscription and so.state in ('sale', 'done') and so.x_subscription_active
            ).sorted('end_date', reverse=True)
            order = next((so for so in family_orders if so._is_subscription_allowed_for_club(club)), SaleOrder)
        if order:
            # Vérifier la limite horaire si l'offre est "avec limite de temps"
            offer_type = order.offer_id
            if offer_type and offer_type.is_time_limited:
                now = datetime.now()
                current_time = now.hour + now.minute / 60.0
                if not (offer_type.entry_time_start <= current_time <= offer_type.entry_time_end):
                    debut = _format_float_time(offer_type.entry_time_start)
                    fin = _format_float_time(offer_type.entry_time_end)
                    return {
                        'access': False,
                        'message': f"Offre matinale : accès uniquement de {debut} à {fin}",
                    }

            image_b64 = None
            if partner.image_128:
                image_b64 = partner.image_128.decode('utf-8') if isinstance(partner.image_128, bytes) else partner.image_128

            plan_name = order.plan_id.name if order.plan_id else None
            if not plan_name:
                recurring_line = order.order_line.filtered(
                    lambda l: l.product_id.recurring_invoice
                )[:1]
                if recurring_line:
                    plan_name = recurring_line.product_id.display_name

            return {
                'access': True,
                'message': 'Accès autorisé',
                'partner_id': partner.id,
                'partner_name': partner.name,
                'plan': plan_name,
                'end_date': order.end_date.isoformat() if order.end_date and hasattr(order.end_date, 'isoformat') else order.end_date,
                'image_base64': image_b64,
            }
        return {
            'access': False,
            'message': "Pas d'abonnement actif pour ce club",
        }

    @http.route(
        '/api/nation_sportive/club/<int:club_id>/members.csv',
        type='http',
        auth='public',
        methods=['GET'],
        csrf=False,
    )
    def get_club_members_csv(self, club_id, **kwargs):
        """
        GET /api/nation_sportive/club/<club_id>/members.csv

        Retourne le CSV pré-calculé des membres autorisés pour ce club.
        Si aucun snapshot n'existe encore, le génère à la volée.

        Header requis : X-API-Key

        Colonnes : partner_id,rfid_code, name, plan, end_date,
                   is_time_limited, time_start, time_end
        """
        auth_error = self._authenticate()
        if auth_error:
            return auth_error

        env = request.env
        club = env['res.company'].sudo().search([('id_ext', '=', club_id)], limit=1)
        if not club:
            return request.make_json_response({'error': 'Club inconnu'}, status=404)

        Snapshot = env['club.members.snapshot'].sudo()
        snapshot = Snapshot.search([('company_id', '=', club.id)], limit=1)
        if not (snapshot and snapshot.csv_content):
            Snapshot._refresh_for_club(club)
            snapshot = Snapshot.search([('company_id', '=', club.id)], limit=1)

        csv_data = snapshot.csv_content if snapshot else ''
        return request.make_response(
            csv_data,
            headers=[
                ('Content-Type', 'text/csv; charset=utf-8'),
                ('Content-Disposition', f'attachment; filename="members_club_{club_id}.csv"'),
            ],
        )

    @http.route(
        '/api/nation_sportive/club/<int:club_id>/members',
        type='http',
        auth='public',
        methods=['GET'],
        csrf=False,
    )
    def get_club_members(self, club_id, **kwargs):
        """
        GET /api/nation_sportive/club/<club_id>/members

        Retourne tous les membres autorisés à accéder au club donné.

        Query params :
          include_image=1 → inclut la photo en base64 (réponse plus lourde)

        Note : la limite horaire est toujours appliquée automatiquement
        pour les offres ayant is_time_limited = True.

        Réponse 200 :
          {
            "club_id": 1,
            "club_name": "City Club Casablanca",
            "count": 42,
            "members": [
              {
                "partner_id": 5,
                "name": "John Doe",
                "rfid_code": "RFID-XXXX",
                "plan": "12 mois",
                "end_date": "2025-12-31",
                "is_time_limited": false,
                "time_start": null,
                "time_end": null
              }
            ]
          }

        Optimisé pour éviter les requêtes N+1 :
          ~7 requêtes SQL au total, quelle que soit la taille de la liste.
        """
        auth_error = self._authenticate()
        if auth_error:
            return auth_error

        include_image = kwargs.get('include_image', '0') in ('1', 'true', 'True')
        env = request.env

        # ── 1. Validation du club ─────────────────────────────────────────────
        club = env['res.company'].sudo().search([('id_ext', '=', club_id)], limit=1)
        if not club:
            return request.make_json_response({'error': 'Club inconnu'}, status=404)

        # ── 2. Marque du club cible (pour périmètre 'brand') ─────────────────
        # La marque est portée par la société mère ; on remonte si nécessaire.
        club_marque = club.marque or (club.parent_id and club.parent_id.marque)
        # IDs de référence pour le périmètre 'multi_brand' (société mère ou elle-même)
        club_brand_ids = list({club.id} | ({club.parent_id.id} if club.parent_id else set()))

        # ── 3. Sociétés partageant la même marque (périmètre 'brand') ─────────
        same_marque_company_ids = []
        if club_marque:
            same_marque_company_ids = [
                r['id'] for r in env['res.company'].sudo().search_read(
                    ['|',
                     ('marque', '=', club_marque),
                     ('parent_id.marque', '=', club_marque),
                     ],
                    fields=['id'],
                )
            ]

        # ── 4. Produits récurrents non-locaux en une seule requête ────────────
        # Récupère tous les produits qui peuvent donner un accès "élargi" :
        #   - access_scope = 'all'        → tous les clubs
        #   - access_scope = 'brand'      → même marque (filtrage sur company ensuite)
        #   - access_scope = 'multi_brand'→ marques listées dans access_brand_ids
        #   - access_scope = False + club_access_type = 'multiclub'
        #                               → rétrocompatibilité, traité comme 'all'
        candidate_products = env['product.template'].sudo().search_read(
            [
                ('recurring_invoice', '=', True),
                '|',
                ('access_scope', 'in', ['all', 'brand', 'multi_brand']),
                '&', ('access_scope', '=', False), ('club_access_type', '=', 'multiclub'),
            ],
            fields=['id', 'access_scope', 'access_brand_ids', 'club_access_type'],
        )

        # Répartir les produits dans trois catégories
        always_valid_tmpl_ids = []   # accès à tous les clubs
        brand_tmpl_ids = []          # accès même marque (filtre company requis)
        multi_brand_tmpl_ids = []    # accès marques spécifiques (filtre brand_ids)

        for p in candidate_products:
            scope = p.get('access_scope') or False
            if scope == 'all' or (not scope and p.get('club_access_type') == 'multiclub'):
                always_valid_tmpl_ids.append(p['id'])
            elif scope == 'brand':
                brand_tmpl_ids.append(p['id'])
            elif scope == 'multi_brand':
                # Accès uniquement si la marque du club cible est dans access_brand_ids
                if any(b in club_brand_ids for b in (p.get('access_brand_ids') or [])):
                    multi_brand_tmpl_ids.append(p['id'])

        # ── 5. IDs des abonnements actifs par périmètre ───────────────────────
        def _order_ids_for_products(tmpl_ids, extra_domain=None):
            """Retourne les IDs des abonnements actifs contenant ces produits."""
            if not tmpl_ids:
                return []
            domain = [
                ('product_template_id', 'in', tmpl_ids),
                ('order_id.is_subscription', '=', True),
                ('order_id.state', 'in', ['sale', 'done']),
                ('order_id.x_subscription_active', '=', True),
            ]
            if extra_domain:
                domain += extra_domain
            return list({
                l['order_id'][0]
                for l in env['sale.order.line'].sudo().search_read(domain, fields=['order_id'])
                if l.get('order_id')
            })

        # 'all' et 'multi_brand' n'ont pas de filtre company → une seule requête
        non_brand_order_ids = _order_ids_for_products(always_valid_tmpl_ids + multi_brand_tmpl_ids)

        # 'brand' : restreint aux abonnements vendus par un club de même marque
        brand_order_ids = []
        if brand_tmpl_ids and same_marque_company_ids:
            brand_order_ids = _order_ids_for_products(
                brand_tmpl_ids,
                extra_domain=[('order_id.company_id', 'in', same_marque_company_ids)],
            )

        extended_order_ids = list(set(non_brand_order_ids) | set(brand_order_ids))

        # ── 6. Domaine final : abonnements actifs autorisés pour ce club ──────
        base_domain = [
            ('is_subscription', '=', True),
            ('state', 'in', ['sale', 'done']),
            ('x_subscription_active', '=', True),
        ]
        if extended_order_ids:
            club_domain = base_domain + ['|',
                ('company_id', '=', club.id),
                ('id', 'in', extended_order_ids),
            ]
        else:
            club_domain = base_domain + [('company_id', '=', club.id)]

        orders = env['sale.order'].sudo().search_read(
            club_domain,
            fields=['partner_id', 'plan_id', 'offer_id', 'end_date', 'family_member_ids',
                     'payeur_has_access'],
        )

        # ── 6b. Fallback plan_name via ligne récurrente (si plan_id absent) ────
        orders_without_plan = [o['id'] for o in orders if not o.get('plan_id')]
        fallback_plan_by_order_id = {}
        if orders_without_plan:
            for line in env['sale.order.line'].sudo().search_read(
                [
                    ('order_id', 'in', orders_without_plan),
                    ('product_id.recurring_invoice', '=', True),
                ],
                fields=['order_id', 'product_id'],
            ):
                oid = line['order_id'][0]
                if oid not in fallback_plan_by_order_id and line.get('product_id'):
                    fallback_plan_by_order_id[oid] = line['product_id'][1]

        # ── 7. Pré-chargement groupé des offres (limite horaire) ──────────────
        offer_ids = list({o['offer_id'][0] for o in orders if o.get('offer_id')})
        offers_by_id = {}
        if offer_ids:
            offers_by_id = {
                r['id']: r
                for r in env['subscription.offer'].sudo().search_read(
                    [('id', 'in', offer_ids)],
                    fields=['id', 'is_time_limited', 'entry_time_start', 'entry_time_end'],
                )
            }

        # ── 8. Filtre horaire : toujours appliqué si l'offre est time-limited ──
        now = datetime.now()
        current_time = now.hour + now.minute / 60.0

        valid_orders = []
        for order in orders:
            offer = offers_by_id.get(order['offer_id'][0] if order.get('offer_id') else None)
            if offer and offer['is_time_limited']:
                if not (offer['entry_time_start'] <= current_time <= offer['entry_time_end']):
                    continue
            valid_orders.append((order, offer))

        # ── 9. Membres famille : chargement groupé ────────────────────────────
        all_fm_ids = [
            fm_id
            for order, _ in valid_orders
            for fm_id in (order.get('family_member_ids') or [])
        ]
        fm_by_id = {}
        if all_fm_ids:
            fm_by_id = {
                r['id']: r
                for r in env['sale.order.family.member'].sudo().search_read(
                    [('id', 'in', all_fm_ids), ('partner_id', '!=', False), ('club_access', '=', True)],
                    fields=['id', 'partner_id', 'order_id'],
                )
            }

        # ── 10. Partenaires : chargement groupé en une seule requête ─────────
        all_partner_ids = list({
            pid
            for pid in (
                [o['partner_id'][0] for o, _ in valid_orders if o.get('partner_id')]
                + [fm['partner_id'][0] for fm in fm_by_id.values()]
            )
        })
        partner_fields = ['id', 'name', 'rfid_code']
        if include_image:
            partner_fields.append('image_128')

        partners_by_id = {
            p['id']: p
            for p in env['res.partner'].sudo().search_read(
                [('id', 'in', all_partner_ids)],
                fields=partner_fields,
            )
        }

        # ── 11. Construction de la réponse ────────────────────────────────────
        members = []
        seen = set()

        def _append_member(partner, order, offer, extra=None):
            pid = partner['id']
            if pid in seen:
                return
            seen.add(pid)
            entry = {
                'partner_id': pid,
                'name': partner['name'],
                'rfid_code': partner.get('rfid_code'),
                'plan': order['plan_id'][1] if order.get('plan_id') else fallback_plan_by_order_id.get(order['id']),
                'end_date': (
                    order['end_date'].isoformat()
                    if order.get('end_date') and hasattr(order['end_date'], 'isoformat')
                    else order.get('end_date')
                ),
                'is_time_limited': bool(offer and offer.get('is_time_limited')),
                'time_start': (
                    _format_float_time(offer['entry_time_start'])
                    if offer and offer.get('is_time_limited') else None
                ),
                'time_end': (
                    _format_float_time(offer['entry_time_end'])
                    if offer and offer.get('is_time_limited') else None
                ),
            }
            if include_image:
                raw = partner.get('image_128')
                entry['image_base64'] = (
                    raw.decode('utf-8') if isinstance(raw, bytes) else raw
                ) if raw else None
            if extra:
                entry.update(extra)
            members.append(entry)

        for order, offer in valid_orders:
            # Titulaire principal (sauf si le payeur a cédé son accès à un proche)
            if order.get('partner_id') and order.get('payeur_has_access', True):
                partner = partners_by_id.get(order['partner_id'][0])
                if partner:
                    _append_member(partner, order, offer)

            # Membres famille rattachés à cette commande
            for fm_id in (order.get('family_member_ids') or []):
                fm = fm_by_id.get(fm_id)
                if not fm:
                    continue
                fm_partner = partners_by_id.get(fm['partner_id'][0])
                if fm_partner:
                    _append_member(fm_partner, order, offer,
                                   extra={'family_subscription_id': order['id']})

        return request.make_json_response({
            'club_id': club_id,
            'club_name': club.name,
            'count': len(members),
            'members': members,
        })

    @http.route(
        '/api/nation_sportive/access',
        type='http',
        auth='public',
        methods=['GET', 'POST'],
        csrf=False,
    )
    def check_access(self, **kwargs):
        """
        GET : ?club_id=1&rfid=RFID-XXXX
        POST : body JSON {"club_id": 1, "rfid": "RFID-XXXX"}
        Retourne JSON : {"access": true/false, "message": "..."}
        """
        auth_error = self._authenticate()
        if auth_error:
            return auth_error

        if request.httprequest.method == 'POST':
            body = {}
            if getattr(request.httprequest, 'is_json', False):
                try:
                    body = request.get_json_data()
                except AttributeError:
                    body = json.loads(request.httprequest.get_data(as_text=True) or '{}')
                except Exception:
                    pass
            club_id = body.get('club_id')
            rfid = body.get('rfid')
        else:
            club_id = kwargs.get('club_id')
            rfid = kwargs.get('rfid')

        result = self._check_access_logic(club_id, rfid)
        status = 200 if result.get('access') else 403
        return request.make_json_response(result, status=status)

    @http.route(
        '/api/nation_sportive/clubs',
        type='http',
        auth='public',
        methods=['GET'],
        csrf=False,
    )
    def get_clubs(self, **kwargs):
        """
        GET /api/nation_sportive/clubs

        Retourne la liste de tous les clubs (res.company) avec leur
        identifiant, nom, abréviation, marque et type de club.

        Réponse 200 :
          {
            "count": 3,
            "clubs": [
              {
                "id": 1,
                "name": "City Club Casablanca",
                "abbreviation": "CC-CASA",
                "marque": "city_club",
                "club_type": "premium"
              }
            ]
          }
        """
        auth_error = self._authenticate()
        if auth_error:
            return auth_error

        companies = request.env['res.company'].sudo().search_read(
            [],
            fields=['id', 'name', 'abbreviation', 'marque', 'club_type','id_ext'],
        )

        clubs = [
            {
                'id': c['id'],
                'name': c['name'],
                'abbreviation': c.get('abbreviation') or None,
                'marque': c.get('marque') or None,
                'club_type': c.get('club_type') or None,
                'id_ext': c.get('id_ext') or None,
            }
            for c in companies
        ]

        return request.make_json_response({
            'count': len(clubs),
            'clubs': clubs,
        })
