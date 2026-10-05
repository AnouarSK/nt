# -*- coding: utf-8 -*-
import base64

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError


class ContractSignatureWizard(models.TransientModel):
    _name = 'contract.signature.wizard'
    _description = "Wizard de signature du contrat d'adhésion"

    sale_order_id = fields.Many2one(
        'sale.order',
        string='Commande',
        required=True,
        readonly=True,
    )
    signature = fields.Binary(
        string='Signature',
        help='Signez dans la zone ci-dessous',
    )
    signed_by = fields.Char(string='Signé par')

    # --- Résumé affiché dans le wizard (computed, lecture seule) ---
    partner_name      = fields.Char(compute='_compute_display_info')
    offer_name        = fields.Char(compute='_compute_display_info')
    amount_total      = fields.Float(compute='_compute_display_info')
    start_date        = fields.Date(compute='_compute_display_info')
    end_date          = fields.Date(compute='_compute_display_info')
    plan_name         = fields.Char(compute='_compute_display_info')
    payment_term_name = fields.Char(compute='_compute_display_info')

    # --- Contenu HTML du contrat (lecture avant signature) ---
    contract_html = fields.Html(
        string='Contrat',
        compute='_compute_contract_html',
        sanitize=False,
    )

    @api.depends('sale_order_id')
    def _compute_display_info(self):
        for wiz in self:
            order = wiz.sale_order_id
            if order:
                wiz.partner_name      = order.partner_id.display_name or ''
                wiz.offer_name        = (order.offer_id.name if order.offer_id else order.plan_id.name or '')
                wiz.amount_total      = order.amount_total
                wiz.start_date        = order.start_date
                wiz.end_date          = order.end_date
                wiz.plan_name         = order.plan_id.name or ''
                wiz.payment_term_name = order.payment_term_id.name or ''
            else:
                wiz.partner_name = wiz.offer_name = wiz.plan_name = wiz.payment_term_name = ''
                wiz.amount_total = 0.0
                wiz.start_date = wiz.end_date = False

    @api.depends('sale_order_id')
    def _compute_contract_html(self):
        for wiz in self:
            order = wiz.sale_order_id
            if not order:
                wiz.contract_html = Markup('<p class="text-muted">Aucune commande sélectionnée.</p>')
                continue
            wiz.contract_html = self._build_contract_html(order)

    def _build_contract_html(self, order):
        partner = order.partner_id
        company = order.company_id
        club    = order.subscription_club_id or company

        def fd(d):
            return d.strftime('%d/%m/%Y') if d else '.....'

        def fm(a):
            return '{:,.2f} MAD'.format(a or 0)

        partner_last  = getattr(partner, 'last_name',  None) or partner.name or '.....'
        partner_first = getattr(partner, 'first_name', None) or ''
        partner_cin   = getattr(partner, 'cin',        None) or '.....'
        partner_bd    = getattr(partner, 'birth_date', None)

        # Options (non-récurrentes, non-assurance)
        opt_lines = order.order_line.filtered(
            lambda l: l.product_template_id
            and not l.product_template_id.recurring_invoice
            and not getattr(l.product_template_id, 'is_assurance', False)
        )
        opts_html = Markup('').join(
            Markup('<li>{name} : {price} MAD</li>').format(
                name=escape(line.product_id.name),
                price=escape('{:,.2f}'.format(line.price_subtotal)),
            )
            for line in opt_lines
        ) or Markup('<li style="color:#888;">Aucune option</li>')

        has_assurance = any(
            getattr(l.product_template_id, 'is_assurance', False)
            for l in order.order_line if l.product_template_id
        )

        offer        = order.offer_id
        is_multiclub = bool(offer and offer.club_access_type == 'multiclub')
        is_time_lim  = bool(offer and getattr(offer, 'is_time_limited', False))

        if is_time_lim and offer:
            def _t(v):
                h, m = divmod(v * 60, 60)
                return f'{int(h):02d}:{int(m):02d}'
            horaires = escape(f'Matinal de {_t(offer.entry_time_start)} à {_t(offer.entry_time_end)}')
        else:
            horaires = Markup('Illimités')

        # Membres famille
        family_rows = Markup('')
        if order.family_member_ids:
            td = '<td style="border:1px solid #ddd;padding:4px 8px;">{}</td>'
            for mbr in order.family_member_ids:
                family_rows += Markup('<tr>' + td*4 + '</tr>').format(
                    escape(getattr(mbr, 'lastname', '') or ''),
                    escape(getattr(mbr, 'firstname', '') or ''),
                    escape(getattr(mbr, 'cin', '') or '.....'),
                    escape(mbr.phone or '.....'),
                )

        family_block = Markup('')
        if family_rows:
            family_block = Markup('''
            <div style="margin:12px 0;">
                <p style="font-weight:bold;color:#0f3460;margin-bottom:6px;">Membres affiliés (Duo / Famille)</p>
                <table style="width:100%;border-collapse:collapse;font-size:0.85rem;">
                    <tr>
                        <th style="background:#e9ecef;border:1px solid #ccc;padding:4px 8px;">Nom</th>
                        <th style="background:#e9ecef;border:1px solid #ccc;padding:4px 8px;">Prénom</th>
                        <th style="background:#e9ecef;border:1px solid #ccc;padding:4px 8px;">CIN</th>
                        <th style="background:#e9ecef;border:1px solid #ccc;padding:4px 8px;">Téléphone</th>
                    </tr>{rows}
                </table>
            </div>''').format(rows=family_rows)

        return Markup('''
<div style="font-family:Arial,sans-serif;font-size:0.88rem;color:#1a1a1a;line-height:1.6;">

  <div style="text-align:center;color:#0f3460;font-size:1.3rem;font-weight:bold;
              margin-bottom:6px;padding-bottom:10px;border-bottom:2px solid #0f3460;">
    Contrat d&rsquo;Adh&eacute;sion Club
  </div>
  <p style="text-align:center;color:#888;font-size:0.8rem;margin-bottom:16px;">
    N&deg;&nbsp;{ref} &middot; Date&nbsp;: {date_order}
  </p>

  <!-- CLUB -->
  <div style="background:#f8f9fa;border:1px solid #dee2e6;border-radius:6px;
              padding:12px 16px;margin-bottom:10px;">
    <div style="font-weight:bold;color:#0f3460;margin-bottom:6px;">Entre :</div>
    <div>Soci&eacute;t&eacute; : <strong>{company_name}</strong></div>
    <div>Adresse : {company_street}</div>
    <div>RC : {company_rc}</div>
    <div>Club d&rsquo;adh&eacute;sion : <strong>{club_name}</strong></div>
    <div style="text-align:right;font-style:italic;color:#666;margin-top:4px;">
      Ci-apr&egrave;s d&eacute;nomm&eacute;e &ldquo;le Club&rdquo;
    </div>
  </div>

  <!-- MEMBRE -->
  <div style="background:#f8f9fa;border:1px solid #dee2e6;border-radius:6px;
              padding:12px 16px;margin-bottom:14px;">
    <div style="font-weight:bold;color:#0f3460;margin-bottom:6px;">Et :</div>
    <div>Nom : <strong>{partner_last}</strong></div>
    <div>Pr&eacute;nom : <strong>{partner_first}</strong></div>
    <div>N&deg; CIN : {partner_cin}</div>
    <div>Date de naissance : {partner_bd}</div>
    <div>Adresse : {partner_street}</div>
    <div>Ville : {partner_city}</div>
    <div>T&eacute;l&eacute;phone : {partner_phone}</div>
    <div>Email : {partner_email}</div>
    <div style="text-align:right;font-style:italic;color:#666;margin-top:4px;">
      Ci-apr&egrave;s d&eacute;nomm&eacute;(e) &ldquo;le Membre&rdquo;
    </div>
  </div>

  <p style="margin:0 0 4px;">
    Pr&eacute;alablement &agrave; la signature de ce contrat, le membre a visit&eacute; les installations du club
    et a pris connaissance des prestations propos&eacute;es et du r&egrave;glement int&eacute;rieur.
  </p>
  <p style="font-weight:bold;margin-bottom:12px;">Il a &eacute;t&eacute; convenu ce qui suit :</p>

  <!-- MODALITÉS -->
  <div style="background:#0f3460;color:white;font-weight:bold;padding:7px 14px;
              border-radius:4px 4px 0 0;">MODALIT&Eacute;S D&rsquo;ABONNEMENT</div>
  <div style="border:1px solid #dee2e6;border-top:none;border-radius:0 0 6px 6px;
              padding:12px 16px;margin-bottom:10px;">
    <div style="display:flex;gap:24px;">
      <div style="flex:1;">
        <strong>Abonnement</strong>
        <ul style="margin:6px 0;padding-left:16px;">
          <li>Dur&eacute;e : {plan_name}</li>
          <li>Prix : <strong>{amount_total}</strong></li>
          <li>Date de d&eacute;but : {start_date}</li>
          <li>Date de fin : {end_date}</li>
          <li>Type : {club_type}</li>
          <li>Horaires : {horaires}</li>
          <li>Assurance : {assurance}</li>
        </ul>
      </div>
      <div style="flex:1;">
        <strong>Options</strong>
        <ul style="margin:6px 0;padding-left:16px;">{opts}</ul>
      </div>
    </div>
  </div>

  {family_block}

  <!-- TOTAL -->
  <div style="text-align:right;font-size:1.05rem;font-weight:bold;padding:10px 14px;
              background:#f8f9fa;border-radius:4px;margin-bottom:10px;">
    Total &agrave; payer : <span style="color:#0f3460;">{amount_total}</span>
  </div>

  <!-- MODES DE PAIEMENT -->
  <div style="background:#0f3460;color:white;font-weight:bold;padding:7px 14px;
              border-radius:4px 4px 0 0;">MODES DE PAIEMENT</div>
  <div style="border:1px solid #dee2e6;border-top:none;border-radius:0 0 6px 6px;
              padding:12px 16px;margin-bottom:20px;">
    <p>L&rsquo;abonnement est payable selon le mode : <strong>{payment_term}</strong></p>
    <ul style="margin:4px 0;padding-left:16px;font-size:0.85rem;">
      <li>Carte bancaire (1 fois)</li>
      <li>Carte bancaire N fois</li>
      <li>Virement</li>
      <li>Ch&egrave;que</li>
      <li>Esp&egrave;ce</li>
    </ul>
  </div>

  <!-- CONDITIONS GÉNÉRALES -->
  <div style="border-top:2px solid #0f3460;margin:16px 0;padding-top:14px;text-align:center;">
    <span style="font-size:1.15rem;font-weight:bold;color:#0f3460;letter-spacing:1px;">
      CONDITIONS G&Eacute;N&Eacute;RALES
    </span>
  </div>
  <div style="font-size:0.82rem;line-height:1.55;">

    <p style="font-weight:bold;margin:8px 0 2px;">OBJET DU CONTRAT :</p>
    <p>Le pr&eacute;sent contrat a pour objet la souscription &agrave; une offre donnant droit au membre d&rsquo;utiliser les installations du club.
    L&rsquo;acc&egrave;s est accord&eacute; durant les jours et heures d&rsquo;ouverture. Selon l&rsquo;offre souscrite, la carte peut permettre l&rsquo;acc&egrave;s &agrave; un r&eacute;seau national d&rsquo;installations sportives partenaires.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">CARTE D&rsquo;ABONNEMENT ET QR CODE :</p>
    <p>La carte est &agrave; dur&eacute;e d&eacute;termin&eacute;e. En cas de perte ou vol, le remplacement sera factur&eacute; 100 DHS TTC. Le renouvellement fait l&rsquo;objet d&rsquo;un nouveau contrat. L&rsquo;acc&egrave;s est conditionn&eacute; &agrave; la pr&eacute;sentation de la carte ou d&rsquo;un QR Code valide, personnel et non transf&eacute;rable.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">TARIFICATION :</p>
    <p>Le prix est indiqu&eacute; en Dirhams constants. Le club se r&eacute;serve la possibilit&eacute; d&rsquo;actualiser le prix lors du renouvellement. Toutes prestations compl&eacute;mentaires non pr&eacute;vues au contrat pourront &ecirc;tre factur&eacute;es en suppl&eacute;ment.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">CONDITIONS D&rsquo;ACC&Egrave;S :</p>
    <p>Le membre muni de sa carte ou QR Code valide est autoris&eacute; &agrave; acc&eacute;der au club et &agrave; assister aux cours selon les horaires affich&eacute;s. La direction se r&eacute;serve le droit d&rsquo;exclure toute personne dont l&rsquo;attitude serait contraire aux bonnes m&oelig;urs ou au pr&eacute;sent contrat.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">MODALIT&Eacute;S DE TRANSFERT / R&Eacute;SILIATION :</p>
    <p>Le contrat ne peut &ecirc;tre ni r&eacute;sili&eacute; ni transf&eacute;r&eacute;. Il est possible de souscrire &agrave; l&rsquo;option &ldquo;transfert&rdquo; qui donne droit &agrave; un transfert et un mois de report durant l&rsquo;abonnement en cours.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">R&Egrave;GLEMENT INT&Eacute;RIEUR / S&Eacute;CURIT&Eacute; ET HYGI&Egrave;NE :</p>
    <p>Le membre s&rsquo;engage &agrave; : pr&eacute;sence des enfants non-inscrits exclue, interdiction de fumer, port de v&ecirc;tements de sport obligatoire, disposition de serviette propre, respect des horaires des cours.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">CERTIFICAT M&Eacute;DICAL :</p>
    <p>Le membre garantit &ecirc;tre apte &agrave; pratiquer une activit&eacute; sportive et doit remettre un certificat m&eacute;dical dans les 2 jours suivant l&rsquo;adh&eacute;sion. &Agrave; d&eacute;faut, le membre d&eacute;charge le club de toutes r&eacute;clamations r&eacute;sultant de sa pratique.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">ASSURANCES :</p>
    <p>Le club est couvert par une assurance responsabilit&eacute; civile. L&rsquo;adh&eacute;rent b&eacute;n&eacute;ficie d&rsquo;une assurance individuelle incluse dans l&rsquo;abonnement, non r&eacute;siliable.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">CESSION DES DROITS D&rsquo;IMAGE :</p>
    <p>Le client c&egrave;de au club tous les droits d&rsquo;image pour les &eacute;v&eacute;nements organis&eacute;s &agrave; l&rsquo;int&eacute;rieur du club, sans r&eacute;mun&eacute;ration, valable ind&eacute;finiment.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">R&Eacute;SILIATION &Agrave; L&rsquo;INITIATIVE DU CLUB :</p>
    <p>L&rsquo;abonnement est r&eacute;sili&eacute; de plein droit en cas de fraude, fausse d&eacute;claration, falsification ou d&eacute;faut de paiement. Un incident de paiement entra&icirc;ne la suspension de la carte jusqu&rsquo;&agrave; r&eacute;gularisation.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">DONN&Eacute;ES PERSONNELLES :</p>
    <p>Le client consent &agrave; l&rsquo;utilisation de ses donn&eacute;es pour des communications internes au groupe. Les donn&eacute;es ne seront pas partag&eacute;es avec des tiers &agrave; des fins commerciales sans consentement pr&eacute;alable.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">VESTIAIRES / D&Eacute;P&Ocirc;T :</p>
    <p>Les casiers sont limit&eacute;s &agrave; la dur&eacute;e de la s&eacute;ance. Il est interdit de laisser ses affaires apr&egrave;s avoir quitt&eacute; le club ; les cadenas seront automatiquement coup&eacute;s sans indemnisation.</p>

    <p style="font-weight:bold;margin:8px 0 2px;">SIGNATURE &Eacute;LECTRONIQUE :</p>
    <p>Ce contrat peut &ecirc;tre sign&eacute; sur papier ou par signature &eacute;lectronique au sein du club. Dans les deux cas, le client recevra une copie. La signature &eacute;lectronique a la m&ecirc;me valeur l&eacute;gale que la signature sur papier.</p>

  </div>
</div>''').format(
            ref=escape(order.name),
            date_order=escape(fd(order.date_order.date() if order.date_order else None)),
            company_name=escape(company.name),
            company_street=escape(company.street or '.....'),
            company_rc=escape(company.company_registry or '.....'),
            club_name=escape(club.name),
            partner_last=escape(partner_last),
            partner_first=escape(partner_first),
            partner_cin=escape(partner_cin),
            partner_bd=escape(fd(partner_bd)),
            partner_street=escape(partner.street or '.....'),
            partner_city=escape(partner.city or '.....'),
            partner_phone=escape(partner.phone or '.....'),
            partner_email=escape(partner.email or '.....'),
            plan_name=escape(order.plan_id.name or '.....'),
            amount_total=escape(fm(order.amount_total)),
            start_date=escape(fd(order.start_date)),
            end_date=escape(fd(order.end_date)),
            club_type=Markup('Multiclubs') if is_multiclub else Markup('Local'),
            horaires=horaires,
            assurance=Markup('Incluse') if has_assurance else Markup('Non incluse'),
            opts=opts_html,
            family_block=family_block,
            payment_term=escape(order.payment_term_id.name if order.payment_term_id else '.....'),
        )

    @api.onchange('sale_order_id')
    def _onchange_sale_order_id(self):
        if self.sale_order_id and not self.signed_by:
            self.signed_by = self.sale_order_id.partner_id.display_name

    def action_confirm_signature(self):
        self.ensure_one()
        if not self.signature:
            raise UserError("Veuillez signer le contrat avant de confirmer.")

        order = self.sale_order_id
        order.write({
            'signature': self.signature,
            'signed_by': self.signed_by or order.partner_id.display_name,
            'signed_on': fields.Datetime.now(),
        })

        try:
            report = self.env.ref('nation_sportive.action_report_contract_adhesion')
            pdf_bytes, _ = report._render_qweb_pdf(order.ids)
            attachment = self.env['ir.attachment'].create({
                'name': 'Contrat_%s.pdf' % order.name,
                'type': 'binary',
                'datas': base64.b64encode(pdf_bytes),
                'res_model': 'sale.order',
                'res_id': order.id,
                'mimetype': 'application/pdf',
            })
            order.message_post(
                body="Contrat d'adhésion signé électroniquement par %s." % (
                    self.signed_by or order.partner_id.display_name
                ),
                attachment_ids=[attachment.id],
                partner_ids=order.partner_id.ids,
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
        except Exception:
            order.message_post(body="Contrat d'adhésion signé électroniquement.")

        return {'type': 'ir.actions.act_window_close'}

    def action_print_and_close(self):
        self.action_confirm_signature()
        return self.sale_order_id.action_print_contract()