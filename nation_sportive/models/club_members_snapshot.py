# -*- coding: utf-8 -*-
import csv
import io
from odoo import api, fields, models


def _fmt_time(value):
    h = int(value)
    m = round((value - h) * 60)
    return f"{h:02d}:{m:02d}"


class ClubMembersSnapshot(models.Model):
    _name = 'club.members.snapshot'
    _description = 'Snapshot CSV pré-calculé des membres autorisés par club'

    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    csv_content = fields.Text()
    generated_at = fields.Datetime()

    _sql_constraints = [
        ('unique_company', 'UNIQUE(company_id)', ''),
    ]

    @api.model
    def _cron_refresh_all(self):
        """Cron : régénère le snapshot CSV pour chaque club."""
        clubs = self.env['res.company'].sudo().search([])
        for club in clubs:
            self._refresh_for_club(club)

    def _refresh_for_club(self, club):
        members = self._compute_members(club)
        csv_content = self._to_csv(members)
        existing = self.search([('company_id', '=', club.id)], limit=1)
        vals = {'csv_content': csv_content, 'generated_at': fields.Datetime.now()}
        if existing:
            existing.write(vals)
        else:
            self.create({'company_id': club.id, **vals})

    def _to_csv(self, members):
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=[
            'partner_id','rfid_code', 'name', 'plan', 'end_date',
            'is_time_limited', 'time_start', 'time_end',
        ])
        writer.writeheader()
        writer.writerows(members)
        return out.getvalue()

    def _compute_members(self, club):
        """
        Calcule la liste complète des membres autorisés pour le club.
        Le filtre horaire n'est PAS appliqué : les champs time_start/time_end
        permettent au terminal de décider localement.
        """
        env = self.env
        club_id = club.id

        club_marque = club.marque or (club.parent_id and club.parent_id.marque)
        club_brand_ids = list({club.id} | ({club.parent_id.id} if club.parent_id else set()))

        same_marque_company_ids = []
        if club_marque:
            same_marque_company_ids = [
                r['id'] for r in env['res.company'].sudo().search_read(
                    ['|', ('marque', '=', club_marque), ('parent_id.marque', '=', club_marque)],
                    fields=['id'],
                )
            ]

        candidate_products = env['product.template'].sudo().with_context(active_test=False).search_read(
            [
                ('recurring_invoice', '=', True),
                '|',
                ('access_scope', 'in', ['all', 'brand', 'multi_brand']),
                '&', ('access_scope', '=', False), ('club_access_type', '=', 'multiclub'),
            ],
            fields=['id', 'access_scope', 'access_brand_ids', 'club_access_type'],
        )

        always_valid_tmpl_ids = []
        brand_tmpl_ids = []
        multi_brand_tmpl_ids = []

        for p in candidate_products:
            scope = p.get('access_scope') or False
            if scope == 'all' or (not scope and p.get('club_access_type') == 'multiclub'):
                always_valid_tmpl_ids.append(p['id'])
            elif scope == 'brand':
                brand_tmpl_ids.append(p['id'])
            elif scope == 'multi_brand':
                if any(b in club_brand_ids for b in (p.get('access_brand_ids') or [])):
                    multi_brand_tmpl_ids.append(p['id'])

        def _order_ids_for_products(tmpl_ids, extra_domain=None):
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

        non_brand_order_ids = _order_ids_for_products(always_valid_tmpl_ids + multi_brand_tmpl_ids)
        brand_order_ids = []
        if brand_tmpl_ids and same_marque_company_ids:
            brand_order_ids = _order_ids_for_products(
                brand_tmpl_ids,
                extra_domain=[('order_id.company_id', 'in', same_marque_company_ids)],
            )
        extended_order_ids = list(set(non_brand_order_ids) | set(brand_order_ids))

        base_domain = [
            ('is_subscription', '=', True),
            ('state', 'in', ['sale', 'done']),
            ('x_subscription_active', '=', True),
        ]
        if extended_order_ids:
            club_domain = base_domain + ['|', ('company_id', '=', club_id), ('id', 'in', extended_order_ids)]
        else:
            club_domain = base_domain + [('company_id', '=', club_id)]

        orders = env['sale.order'].sudo().search_read(
            club_domain,
            fields=['id', 'partner_id', 'plan_id', 'offer_id', 'end_date', 'family_member_ids',
                     'payeur_has_access'],
        )

        order_ids_no_plan = [o['id'] for o in orders if not o.get('plan_id')]
        plan_from_lines = {}
        if order_ids_no_plan:
            line_domain = [
                ('order_id', 'in', order_ids_no_plan),
                ('display_type', '=', False),
                ('product_template_id', '!=', False),
            ]
            lines = env['sale.order.line'].sudo().with_context(active_test=False).search_read(
                line_domain,
                fields=['order_id', 'product_template_id'],
                order='order_id, sequence, id',
            )
            tmpl_ids = list({
                l['product_template_id'][0]
                for l in lines
                if l.get('product_template_id')
            })
            tmpl_name_by_id = {}
            if tmpl_ids:
                tmpl_name_by_id = {
                    r['id']: (r.get('name') or '')
                    for r in env['product.template'].sudo().with_context(active_test=False).search_read(
                        [('id', 'in', tmpl_ids)],
                        fields=['name', 'recurring_invoice'],
                    )
                    if r.get('recurring_invoice')
                }
            for line in lines:
                oid_tuple = line.get('order_id')
                if not oid_tuple or oid_tuple[0] in plan_from_lines:
                    continue
                tmpl = line.get('product_template_id')
                if not tmpl:
                    continue
                label = tmpl_name_by_id.get(tmpl[0], '').strip()
                if label:
                    plan_from_lines[oid_tuple[0]] = label

        offer_ids = list({o['offer_id'][0] for o in orders if o.get('offer_id')})
        offers_by_id = {}
        if offer_ids:
            offers_by_id = {
                r['id']: r
                for r in env['subscription.offer'].sudo().search_read(
                    [('id', 'in', offer_ids)],
                    fields=['id', 'plan_id', 'is_time_limited', 'entry_time_start', 'entry_time_end'],
                )
            }

        all_fm_ids = [fm_id for o in orders for fm_id in (o.get('family_member_ids') or [])]
        fm_by_id = {}
        if all_fm_ids:
            fm_by_id = {
                r['id']: r
                for r in env['sale.order.family.member'].sudo().search_read(
                    [('id', 'in', all_fm_ids), ('partner_id', '!=', False), ('club_access', '=', True)],
                    fields=['id', 'partner_id'],
                )
            }

        all_partner_ids = list({
            pid for pid in (
                [o['partner_id'][0] for o in orders if o.get('partner_id')]
                + [fm['partner_id'][0] for fm in fm_by_id.values()]
            )
        })
        partners_by_id = {
            p['id']: p
            for p in env['res.partner'].sudo().search_read(
                [('id', 'in', all_partner_ids)],
                fields=['id', 'name', 'rfid_code'],
            )
        }

        members = []
        seen = set()

        def _append(partner, order, offer):
            pid = partner['id']
            if pid in seen:
                return
            seen.add(pid)
            is_tl = bool(offer and offer.get('is_time_limited'))
            members.append({
                'partner_id': pid,
                'rfid_code': partner.get('rfid_code') or '',
                'name': partner['name'],
                'plan': (
                    order['plan_id'][1]
                    if order.get('plan_id')
                    else (offer and offer.get('plan_id') and offer['plan_id'][1])
                    or plan_from_lines.get(order['id'], '')
                ),
                'end_date': (
                    order['end_date'].isoformat()
                    if order.get('end_date') and hasattr(order['end_date'], 'isoformat')
                    else (order.get('end_date') or '')
                ),
                'is_time_limited': is_tl,
                'time_start': _fmt_time(offer['entry_time_start']) if is_tl else '',
                'time_end': _fmt_time(offer['entry_time_end']) if is_tl else '',
            })

        for order in orders:
            offer = offers_by_id.get(order['offer_id'][0] if order.get('offer_id') else None)
            if order.get('partner_id') and order.get('payeur_has_access', True):
                partner = partners_by_id.get(order['partner_id'][0])
                if partner:
                    _append(partner, order, offer)
            for fm_id in (order.get('family_member_ids') or []):
                fm = fm_by_id.get(fm_id)
                if not fm:
                    continue
                fm_partner = partners_by_id.get(fm['partner_id'][0])
                if fm_partner:
                    _append(fm_partner, order, offer)

        return members
