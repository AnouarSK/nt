# -*- coding: utf-8 -*-
"""Fusion de clients (doublons) — basée sur l'assistant natif d'Odoo
(base.partner.merge.automatic.wizard, action « Fusionner » de la liste des contacts),
qui transfère déjà vers la fiche conservée tout ce qui pointe sur les fiches fusionnées
(abonnements, membres famille, factures, paiements, visites, cartes, CRM, historique...).

Adaptations Nation Sportive :
- réservé à la responsable des réclamations (contrôle serveur) ;
- pas de fusion automatique / en masse : une fusion à la fois, vérifiée à l'écran ;
- différences entre les fiches (CIN, date de naissance, email...) : simple
  avertissement, jamais bloquant (le natif bloque des emails différents) ;
- les fiches fusionnées sont archivées, pas supprimées (cf. res.partner.unlink) ;
- carte RFID : la fiche conservée garde la sienne ; si elle n'en a pas, elle reprend
  celle d'une fiche fusionnée ; les autres cartes sont archivées dans l'historique des
  cartes (elles n'ouvrent plus la porte) ;
- rapport détaillé écrit dans les notes de la fiche conservée et des fiches fusionnées.
"""
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

_GROUP_RECLAMATIONS = 'nation_sportive.group_nation_sportive_superviseur_caisse_reclamations'


class BasePartnerMergeAutomaticWizard(models.TransientModel):
    _inherit = 'base.partner.merge.automatic.wizard'

    ns_merge_warning = fields.Html(
        string="Avertissements",
        compute='_compute_ns_merge_warning',
        sanitize=False,
    )

    # ------------------------------------------------------------------
    # Droits / modes interdits
    # ------------------------------------------------------------------

    def _ns_check_access(self):
        if not (self.env.su or self.env.user.has_group(_GROUP_RECLAMATIONS)):
            raise AccessError(_("Seule la responsable des réclamations peut fusionner des clients."))

    def action_start_automatic_process(self):
        raise UserError(_("La fusion automatique de clients est désactivée : fusionnez-les "
                          "un groupe à la fois, après vérification."))

    def action_update_all_process(self):
        raise UserError(_("La fusion automatique de clients est désactivée : fusionnez-les "
                          "un groupe à la fois, après vérification."))

    # ------------------------------------------------------------------
    # Avertissements (non bloquants)
    # ------------------------------------------------------------------

    @api.model
    def _ns_pick_rfid_source(self, src_partners, dst_partner):
        """Fiche fusionnée dont la fiche conservée reprend la carte RFID (seulement si
        la fiche conservée n'en a pas) : la carte saisie le plus récemment."""
        if dst_partner.rfid_code:
            return self.env['res.partner']
        with_card = src_partners.filtered('rfid_code')
        return with_card.sorted(
            lambda p: p.rfid_code_date or fields.Datetime.to_datetime('1970-01-01'),
            reverse=True,
        )[:1]

    @api.model
    def _ns_get_merge_warnings(self, partners, dst_partner):
        partners = partners.sudo()
        if len(partners) < 2:
            return []
        warnings = []
        checks = [
            ('name', _("Noms différents"), lambda v: ' '.join(v.split()).upper()),
            ('cin', _("CIN différents"), lambda v: v),
            ('birth_date', _("Dates de naissance différentes"), fields.Date.to_string),
            ('phone', _("Téléphones différents"), lambda v: v),
            ('email', _("Emails différents"), lambda v: v.strip().lower()),
        ]
        for fname, label, norm in checks:
            values = {norm(p[fname]) for p in partners if p[fname]}
            if len(values) > 1:
                warnings.append("%s : %s" % (label, ', '.join(sorted(values))))

        Order = self.env['sale.order'].sudo()
        with_sub = partners.filtered(lambda p: Order.search_count([
            ('partner_id', '=', p.id),
            ('is_subscription', '=', True),
            ('subscription_state', '=', '3_progress'),
        ]))
        if len(with_sub) > 1:
            warnings.append(_("Plusieurs fiches ont un abonnement en cours : %s",
                              ', '.join(with_sub.mapped('display_name'))))

        if dst_partner:
            dst_partner = dst_partner.sudo()
            src = partners - dst_partner
            taken = self._ns_pick_rfid_source(src, dst_partner)
            if taken:
                warnings.append(_(
                    "La fiche conservée n'a pas de carte RFID : elle reprend la carte %(code)s "
                    "de « %(name)s ».", code=taken.rfid_code, name=taken.display_name))
            archived = (src - taken).filtered('rfid_code')
            if archived:
                warnings.append(_(
                    "Carte(s) RFID désactivée(s) et archivée(s) dans l'historique des cartes : %s",
                    ', '.join('%s (%s)' % (p.rfid_code, p.display_name) for p in archived)))
        return warnings

    @api.depends('partner_ids', 'dst_partner_id')
    def _compute_ns_merge_warning(self):
        for wizard in self:
            warnings = self._ns_get_merge_warnings(
                wizard.partner_ids._origin, wizard.dst_partner_id._origin)
            wizard.ns_merge_warning = (
                Markup('<ul class="mb-0">%s</ul>') % Markup().join(
                    Markup('<li>%s</li>') % w for w in warnings)
                if warnings else False
            )

    # ------------------------------------------------------------------
    # Fusion
    # ------------------------------------------------------------------

    def action_merge(self):
        """Fusion lancée depuis la liste des contacts : une fois terminée, on ouvre
        directement la fiche conservée (au lieu de l'écran de fin de l'assistant).
        Recherche de doublons groupe par groupe (current_line_id) : comportement natif,
        on passe au groupe suivant."""
        if not self.partner_ids or self.current_line_id:
            return super().action_merge()
        dst_partner = self.dst_partner_id
        if dst_partner not in self.partner_ids:
            # Même choix que le natif (_merge) quand la destination n'est pas précisée.
            dst_partner = self._get_ordered_partner(self.partner_ids.ids)[-1]
        super().action_merge()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': dst_partner.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    def _merge(self, partner_ids, dst_partner=None, extra_checks=True):
        self._ns_check_access()
        Partner = self.env['res.partner'].with_context(active_test=False)
        partners = Partner.browse(partner_ids).exists()
        if len(partners) < 2:
            return super()._merge(partner_ids, dst_partner, extra_checks)
        if dst_partner and dst_partner in partners:
            dst_partner = Partner.browse(dst_partner.id)
        else:
            dst_partner = self._get_ordered_partner(partners.ids)[-1].with_context(active_test=False)
        src_partners = partners - dst_partner

        # Photo de chaque fiche AVANT toute modification, pour le rapport.
        warnings = self._ns_get_merge_warnings(partners, dst_partner)
        snapshots = {p.id: self._ns_partner_snapshot(p) for p in partners}
        dst_fields_before = self._ns_copied_values(dst_partner)
        original_comments = {p.id: p.comment for p in partners}

        merge_self = self.with_context(ns_partner_merge=True)
        dst_ctx = dst_partner.with_context(ns_partner_merge=True)
        rfid_lines = merge_self._ns_merge_rfid(src_partners.with_context(ns_partner_merge=True), dst_ctx)

        res = super(BasePartnerMergeAutomaticWizard, merge_self)._merge(
            partners.ids, dst_ctx, extra_checks=False)

        dst_partner.invalidate_recordset()
        filled = self._ns_filled_fields(dst_partner, dst_fields_before)
        report = self._ns_merge_report(
            src_partners, dst_partner, snapshots, filled, rfid_lines, warnings)
        for partner in partners.with_context(ns_partner_merge=True):
            partner.sudo().comment = (original_comments[partner.id] or Markup()) + report
        return res

    def _ns_merge_rfid(self, src_partners, dst_partner):
        """Applique la règle RFID (cf. docstring du module) avant le transfert des
        documents : les cartes archivées sur les fiches fusionnées (partner.card) suivent
        ensuite vers la fiche conservée avec le reste de leur historique."""
        lines = []
        taken = self._ns_pick_rfid_source(src_partners, dst_partner)
        if taken:
            code = taken.rfid_code
            card_vals = {
                'rfid_code_date': taken.rfid_code_date,
                'rfid_code_user_id': taken.rfid_code_user_id.id,
                'card_printed': taken.card_printed,
                'card_printed_date': taken.card_printed_date,
                'card_printed_user_id': taken.card_printed_user_id.id,
            }
            taken.with_context(ns_rfid_no_archive=True).write({'rfid_code': False})
            dst_partner.write({'rfid_code': code})
            # Même carte physique : on garde sa date de saisie et son statut d'impression.
            dst_partner.write(card_vals)
            lines.append(_("Carte RFID %(code)s reprise de la fiche #%(id)s (la fiche "
                           "conservée n'en avait pas).", code=code, id=taken.id))
        for partner in (src_partners - taken).filtered('rfid_code'):
            code = partner.rfid_code
            partner.write({'rfid_code': False})  # → archivée dans l'historique des cartes
            lines.append(_("Carte RFID %(code)s de la fiche #%(id)s désactivée et archivée "
                           "dans l'historique des cartes.", code=code, id=partner.id))
        return lines

    # ------------------------------------------------------------------
    # Rapport écrit dans les notes
    # ------------------------------------------------------------------

    @api.model
    def _ns_copied_fields(self, partner):
        """Champs que la fusion native recopie sur la fiche conservée (cf. _update_values)."""
        return [
            name for name, field in partner._fields.items()
            if field.copy and field.store and field.compute is None
            and field.type not in ('one2many', 'many2many', 'html')
            and name not in ('active',) and not name.endswith('_locked')
        ]

    @api.model
    def _ns_copied_values(self, partner):
        partner = partner.sudo()
        return {name: partner[name] for name in self._ns_copied_fields(partner)}

    @api.model
    def _ns_display(self, partner, name, value):
        field = partner._fields[name]
        if not value:
            return '-'
        if field.type == 'many2one':
            return value.display_name
        if field.type == 'binary':
            return _("(modifiée)")
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, value)
        if field.type == 'boolean':
            return _("Oui")
        return str(value)

    @api.model
    def _ns_filled_fields(self, dst_partner, before):
        dst_partner = dst_partner.sudo()
        lines = []
        for name, old in before.items():
            new = dst_partner[name]
            if new != old:
                lines.append("%s : %s → %s" % (
                    dst_partner._fields[name].string,
                    self._ns_display(dst_partner, name, old),
                    self._ns_display(dst_partner, name, new),
                ))
        return lines

    @api.model
    def _ns_partner_snapshot(self, partner):
        p = partner.sudo().with_context(active_test=False)
        env = self.env

        def count(model, domain):
            if model not in env:
                return 0
            return env[model].sudo().with_context(active_test=False).search_count(domain)

        def d(value):
            return fields.Date.to_string(value) if value else '-'

        Order = env['sale.order'].sudo()
        state_labels = dict(Order._fields['subscription_state']._description_selection(env))
        subs = Order.search([
            ('partner_id', '=', p.id), ('is_subscription', '=', True),
        ], order='start_date desc, id desc')
        address = ', '.join(x for x in (p.street, p.street2, p.zip, p.city,
                                        p.country_id.name) if x)
        info = [
            (_("Nom"), p.name),
            (_("CIN"), p.cin),
            (_("Téléphone"), p.phone),
            (_("Email"), p.email),
            (_("Date de naissance"), d(p.birth_date)),
            (_("Code RFID"), p.rfid_code),
            (_("Legacy ID (migration)"), p.legacy_id),
            (_("Club"), p.ns_club_id.display_name),
            (_("Adresse"), address),
            (_("Contact parent"), p.parent_id.display_name),
            (_("Créée le"), fields.Datetime.to_string(p.create_date)),
            (_("Créée par"), p.create_uid.name),
            (_("Devis / commandes"), count('sale.order', [('partner_id', '=', p.id)])),
            (_("Factures / avoirs"), count('account.move', [
                ('partner_id', '=', p.id), ('move_type', 'in', ('out_invoice', 'out_refund'))])),
            (_("Paiements"), count('account.payment', [('partner_id', '=', p.id)])),
            (_("Visites"), count('partner.visite', [('partner_id', '=', p.id)])),
            (_("Membre famille sur un abonnement"), count('sale.order.family.member',
                                                          [('partner_id', '=', p.id)])),
            (_("Anciennes cartes RFID (historique)"), count('partner.card',
                                                            [('partner_id', '=', p.id)])),
            (_("Opportunités CRM"), count('crm.lead', [('partner_id', '=', p.id)])),
        ]
        return {
            'id': p.id,
            'name': p.display_name,
            'info': [(label, value) for label, value in info if value not in (False, None, '', 0)],
            'subscriptions': [
                "%s – %s – %s → %s" % (o.name, state_labels.get(o.subscription_state, '-'),
                                       d(o.start_date), d(o.end_date))
                for o in subs
            ],
            'comment': p.comment,
        }

    @api.model
    def _ns_merge_report(self, src_partners, dst_partner, snapshots, filled, rfid_lines, warnings):
        def ul(items):
            return Markup('<ul>%s</ul>') % Markup().join(Markup('<li>%s</li>') % i for i in items)

        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        parts = [
            Markup('<hr/><p><b>%s</b></p>') % _(
                "Fusion de clients du %(date)s par %(user)s",
                date=now.strftime('%d/%m/%Y %H:%M'), user=self.env.user.name),
            Markup('<p>%s</p>') % _(
                "Fiche conservée : #%(id)s %(name)s. Fiche(s) fusionnée(s), archivée(s) : %(src)s. "
                "Tous les documents des fiches fusionnées (abonnements, membres famille, "
                "factures, paiements, visites, cartes, CRM, historique...) ont été transférés "
                "vers la fiche conservée.",
                id=dst_partner.id, name=snapshots[dst_partner.id]['name'],
                src=', '.join('#%s %s' % (p.id, snapshots[p.id]['name']) for p in src_partners)),
        ]
        if warnings:
            parts += [Markup('<p><b>%s</b></p>') % _("Avertissements affichés au moment de la fusion :"),
                      ul(warnings)]
        if rfid_lines:
            parts += [Markup('<p><b>%s</b></p>') % _("Cartes RFID :"), ul(rfid_lines)]
        if filled:
            parts += [Markup('<p><b>%s</b></p>') % _("Champs de la fiche conservée complétés à partir des fiches fusionnées :"),
                      ul(filled)]
        for partner in dst_partner | src_partners:
            snap = snapshots[partner.id]
            title = _("Fiche #%(id)s %(name)s (%(role)s) — état avant fusion",
                      id=snap['id'], name=snap['name'],
                      role=_("conservée") if partner == dst_partner else _("fusionnée"))
            items = ["%s : %s" % (label, value) for label, value in snap['info']]
            if snap['subscriptions']:
                items.append(Markup('%s :%s') % (
                    _("Abonnements (%s)", len(snap['subscriptions'])), ul(snap['subscriptions'])))
            if snap['comment'] and partner != dst_partner:
                items.append(Markup('%s :<div>%s</div>') % (_("Notes"), snap['comment']))
            parts += [Markup('<p><b>%s</b></p>') % title, ul(items)]
        return Markup().join(parts)
