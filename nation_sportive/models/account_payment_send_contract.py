# -*- coding: utf-8 -*-
"""
Envoi automatique du contrat + recu de paiement apres chaque paiement.
"""
import base64
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class AccountPaymentSendContract(models.Model):
    _inherit = 'account.payment'

    def _send_contract_and_receipt(self):
        print("Envoi contrat/recu pour paiement %s" % self.name)
        """Genere et envoie le recu de paiement + contrat signe au client."""
        # Seulement pour les paiements entrants sur factures clients
        if self.payment_type != 'inbound':
            return

        invoices = (self.invoice_ids | self.reconciled_invoice_ids).filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted'
        )
        print(invoices)
        print("Factures liees : %s" % invoices.mapped('name'))
        if not invoices:
            return

        # Commandes liees aux factures
        orders = self.env['sale.order'].search([
            ('invoice_ids', 'in', invoices.ids),
        ])
        if not orders:
            return

        # --- Recu de paiement (rapport natif Odoo) ---
        receipt_att = self._generate_receipt_attachment()

        for order in orders:
            if not order.partner_id.email:
                _logger.info(
                    "Pas d'email pour %s — envoi ignore.", order.partner_id.name
                )
                continue

            attachment_ids = []
            if receipt_att:
                attachment_ids.append(receipt_att.id)

            # --- Contrat signe : uniquement si la commande contient un produit abonnement ---
            has_subscription_line = any(
                l.product_template_id and l.product_template_id.recurring_invoice
                for l in order.order_line
            )
            if has_subscription_line:
                contract_att = self._generate_contract_attachment(order)
                if contract_att:
                    attachment_ids.append(contract_att.id)
                else:
                    _logger.warning(
                        "Contrat non genere pour commande %s (signature absente ?)", order.name
                    )

            if not attachment_ids:
                continue

            self._send_mail(order, attachment_ids)

    def _generate_receipt_attachment(self):
        """Genere le PDF du recu de paiement (template NS) et retourne un ir.attachment."""
        try:
            report = self.env.ref('nation_sportive.action_report_payment_receipt_ns')
            pdf_bytes, _ = report._render_qweb_pdf(
                'nation_sportive.action_report_payment_receipt_ns', self.ids
            )
            return self.env['ir.attachment'].sudo().create({
                'name': 'Recu_%s.pdf' % (self.name or 'paiement'),
                'type': 'binary',
                'datas': base64.b64encode(pdf_bytes),
                'res_model': 'account.payment',
                'res_id': self.id,
                'mimetype': 'application/pdf',
            })
        except Exception:
            _logger.exception("Impossible de generer le recu de paiement %s", self.name)
            return None

    def _generate_contract_attachment(self, order):
        """Genere le PDF du contrat et retourne un ir.attachment."""
        try:
            report = self.env.ref('nation_sportive.action_report_contract_adhesion')
            pdf_bytes, _ = report._render_qweb_pdf('nation_sportive.action_report_contract_adhesion', order.ids)
            return self.env['ir.attachment'].sudo().create({
                'name': 'Contrat_%s.pdf' % order.name,
                'type': 'binary',
                'datas': base64.b64encode(pdf_bytes),
                'res_model': 'sale.order',
                'res_id': order.id,
                'mimetype': 'application/pdf',
            })
        except Exception:
            _logger.exception("Impossible de generer le contrat %s", order.name)
            return None

    def _get_email_from(self, company):
        """Retourne l'adresse expediteur en cascadant sur la config systeme."""
        if company.email:
            return company.email
        if self.env.user.email:
            return self.env.user.email
        # Utiliser le smtp_user du serveur sortant configure
        mail_server = self.env['ir.mail_server'].sudo().search(
            [], order='sequence asc', limit=1
        )
        if mail_server and mail_server.smtp_user:
            return mail_server.smtp_user
        ICP = self.env['ir.config_parameter'].sudo()
        default_from = ICP.get_param('mail.default.from', '')
        catchall_domain = ICP.get_param('mail.catchall.domain', '')
        if default_from and '@' not in default_from and catchall_domain:
            return '%s@%s' % (default_from, catchall_domain)
        return default_from or ''

    def _send_mail(self, order, attachment_ids):
        """Envoie l'email au client avec les pieces jointes."""
        partner = order.partner_id
        company = order.company_id or self.env.company

        has_contract = order.signature and len(attachment_ids) > 1

        if has_contract:
            subject = 'Votre contrat et recu de paiement — %s' % order.name
            body = self._mail_body_with_contract(order, partner, company)
        else:
            subject = 'Votre recu de paiement — %s' % order.name
            body = self._mail_body_receipt_only(order, partner, company)

        self.env['mail.mail'].sudo().create({
            'subject': subject,
            'body_html': body,
            'email_to': partner.email,
            'email_from': self._get_email_from(company),
            'attachment_ids': [(6, 0, attachment_ids)],
            'auto_delete': True,
        }).send()

        _logger.info(
            "Email contrat+recu envoye a %s pour commande %s",
            partner.email, order.name
        )

    # ------------------------------------------------------------------
    # Corps des emails
    # ------------------------------------------------------------------

    def _mail_body_with_contract(self, order, partner, company):
        prenom = getattr(partner, 'firstname', None) or partner.name or 'Membre'
        montant = '{:,.2f}'.format(self.amount)
        devise = self.currency_id.name or 'MAD'
        return """
        <div style="font-family:Arial,sans-serif;font-size:14px;color:#1a1a1a;max-width:600px;margin:0 auto;">
            <div style="background:linear-gradient(135deg,#0f3460,#16213e);padding:28px 32px;border-radius:10px 10px 0 0;">
                <h1 style="color:#fff;font-size:1.4em;margin:0;letter-spacing:1px;">
                    Contrat d&#39;adh&#233;sion &amp; Re&#231;u de paiement
                </h1>
                <p style="color:rgba(255,255,255,0.65);margin:6px 0 0;font-size:0.85em;">
                    R&#233;f&#233;rence : %(order_name)s
                </p>
            </div>
            <div style="background:#f8f9fb;padding:28px 32px;border:1px solid #e2e8f0;border-top:none;border-radius:0 0 10px 10px;">
                <p>Bonjour <strong>%(prenom)s</strong>,</p>
                <p>Nous vous confirmons la bonne r&#233;ception de votre paiement et vous adressons en pi&#232;ces jointes :</p>
                <ul style="line-height:2;">
                    <li>&#128221; <strong>Votre contrat d&#39;adh&#233;sion sign&#233;</strong></li>
                    <li>&#129533; <strong>Votre re&#231;u de paiement</strong> (%(montant)s %(devise)s)</li>
                </ul>
                <div style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:16px 20px;margin:20px 0;">
                    <table style="width:100%%;font-size:0.9em;">
                        <tr>
                            <td style="color:#64748b;padding:4px 0;">Commande</td>
                            <td style="font-weight:bold;text-align:right;">%(order_name)s</td>
                        </tr>
                        <tr>
                            <td style="color:#64748b;padding:4px 0;">Montant pay&#233;</td>
                            <td style="font-weight:bold;color:#0f3460;text-align:right;">%(montant)s %(devise)s</td>
                        </tr>
                        <tr>
                            <td style="color:#64748b;padding:4px 0;">Date</td>
                            <td style="font-weight:bold;text-align:right;">%(date)s</td>
                        </tr>
                    </table>
                </div>
                <p style="color:#475569;font-size:0.9em;">
                    Nous vous remercions de votre confiance et sommes ravis de vous compter parmi nos membres.
                </p>
                <hr style="border:none;border-top:1px solid #e2e8f0;margin:20px 0;"/>
                <p style="color:#94a3b8;font-size:0.8em;margin:0;">
                    %(company_name)s &mdash; Ce message est g&#233;n&#233;r&#233; automatiquement, merci de ne pas y r&#233;pondre.
                </p>
            </div>
        </div>
        """ % {
            'prenom': prenom,
            'order_name': order.name,
            'montant': montant,
            'devise': devise,
            'date': self.date.strftime('%d/%m/%Y') if self.date else '',
            'company_name': company.name or '',
        }

    def _mail_body_receipt_only(self, order, partner, company):
        prenom = getattr(partner, 'firstname', None) or partner.name or 'Membre'
        montant = '{:,.2f}'.format(self.amount)
        devise = self.currency_id.name or 'MAD'
        return """
        <div style="font-family:Arial,sans-serif;font-size:14px;color:#1a1a1a;max-width:600px;margin:0 auto;">
            <div style="background:linear-gradient(135deg,#0f3460,#16213e);padding:28px 32px;border-radius:10px 10px 0 0;">
                <h1 style="color:#fff;font-size:1.4em;margin:0;letter-spacing:1px;">
                    Re&#231;u de paiement
                </h1>
                <p style="color:rgba(255,255,255,0.65);margin:6px 0 0;font-size:0.85em;">
                    R&#233;f&#233;rence : %(order_name)s
                </p>
            </div>
            <div style="background:#f8f9fb;padding:28px 32px;border:1px solid #e2e8f0;border-top:none;border-radius:0 0 10px 10px;">
                <p>Bonjour <strong>%(prenom)s</strong>,</p>
                <p>Nous vous confirmons la bonne r&#233;ception de votre paiement de
                   <strong>%(montant)s %(devise)s</strong> le %(date)s.</p>
                <p>Votre re&#231;u est disponible en pi&#232;ce jointe.</p>
                <hr style="border:none;border-top:1px solid #e2e8f0;margin:20px 0;"/>
                <p style="color:#94a3b8;font-size:0.8em;margin:0;">
                    %(company_name)s &mdash; Ce message est g&#233;n&#233;r&#233; automatiquement.
                </p>
            </div>
        </div>
        """ % {
            'prenom': prenom,
            'order_name': order.name,
            'montant': montant,
            'devise': devise,
            'date': self.date.strftime('%d/%m/%Y') if self.date else '',
            'company_name': company.name or '',
        }
