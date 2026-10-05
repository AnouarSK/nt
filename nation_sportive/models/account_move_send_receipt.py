# -*- coding: utf-8 -*-
"""Renvoi manuel de la facture + recu de paiement depuis la facture.

Sert de filet de securite quand l'envoi automatique apres paiement
(account_payment_send_contract.py) n'a pas eu lieu.
"""
import base64
import logging

from odoo import _, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AccountMoveSendReceipt(models.Model):
    _inherit = 'account.move'

    def action_send_invoice_receipt(self):
        self.ensure_one()
        if self.move_type != 'out_invoice':
            raise UserError(_("Cette action n'est disponible que pour les factures clients."))
        if self.state != 'posted':
            raise UserError(_("La facture doit être validée avant l'envoi."))

        partner = self.partner_id
        if not partner.email:
            raise UserError(_("Le client « %s » n'a pas d'adresse email.") % partner.name)

        attachment_ids = []

        invoice_doc = self._get_invoice_legal_documents('pdf', allow_fallback=True)
        if invoice_doc:
            attachment_ids.append(self.env['ir.attachment'].sudo().create({
                'name': invoice_doc['filename'],
                'type': 'binary',
                'datas': base64.b64encode(invoice_doc['content']),
                'res_model': 'account.move',
                'res_id': self.id,
                'mimetype': invoice_doc['filetype'],
            }).id)
        else:
            _logger.warning("Impossible de générer le PDF de la facture %s", self.name)

        payments = self._get_reconciled_payments()
        for payment in payments:
            receipt_att = payment._generate_receipt_attachment()
            if receipt_att:
                attachment_ids.append(receipt_att.id)

        orders = self.env['sale.order'].search([('invoice_ids', 'in', self.ids)])
        has_contract = False
        for order in orders:
            if not order.signature:
                continue
            contract_att = self.env['account.payment']._generate_contract_attachment(order)
            if contract_att:
                attachment_ids.append(contract_att.id)
                has_contract = True

        if not attachment_ids:
            raise UserError(_(
                "Aucun document (facture, reçu de paiement ou contrat) n'a pu être généré."
            ))

        company = self.company_id or self.env.company
        if has_contract:
            subject = _("Votre facture, contrat et reçu de paiement — %s") % (self.name or '')
        else:
            subject = _("Votre facture et reçu de paiement — %s") % (self.name or '')
        body = self._send_invoice_receipt_mail_body(partner, company, has_contract)

        mail = self.env['mail.mail'].sudo().create({
            'subject': subject,
            'body_html': body,
            'email_to': partner.email,
            'email_from': self.env['account.payment']._get_email_from(company),
            'attachment_ids': [(6, 0, attachment_ids)],
            'auto_delete': True,
        })
        mail.send()

        if has_contract:
            log_msg = _("Facture, contrat et reçu de paiement renvoyés par email à %s.")
        else:
            log_msg = _("Facture et reçu de paiement renvoyés par email à %s.")
        self.message_post(body=log_msg % partner.email)

        _logger.info("Facture+reçu renvoyés manuellement pour %s à %s", self.name, partner.email)

    def _send_invoice_receipt_mail_body(self, partner, company, has_contract=False):
        prenom = getattr(partner, 'firstname', None) or partner.name or 'Madame, Monsieur'
        if has_contract:
            title = "Facture, Contrat &amp; Re&#231;u de paiement"
            intro = "Veuillez trouver ci-joint votre facture, votre contrat d&#39;adh&#233;sion ainsi que votre re&#231;u de paiement."
        else:
            title = "Facture &amp; Re&#231;u de paiement"
            intro = "Veuillez trouver ci-joint votre facture ainsi que votre re&#231;u de paiement."
        return """
        <div style="font-family:Arial,sans-serif;font-size:14px;color:#1a1a1a;max-width:600px;margin:0 auto;">
            <div style="background:linear-gradient(135deg,#0f3460,#16213e);padding:28px 32px;border-radius:10px 10px 0 0;">
                <h1 style="color:#fff;font-size:1.4em;margin:0;letter-spacing:1px;">
                    %(title)s
                </h1>
                <p style="color:rgba(255,255,255,0.65);margin:6px 0 0;font-size:0.85em;">
                    R&#233;f&#233;rence : %(invoice_name)s
                </p>
            </div>
            <div style="background:#f8f9fb;padding:28px 32px;border:1px solid #e2e8f0;border-top:none;border-radius:0 0 10px 10px;">
                <p>Bonjour <strong>%(prenom)s</strong>,</p>
                <p>%(intro)s</p>
                <hr style="border:none;border-top:1px solid #e2e8f0;margin:20px 0;"/>
                <p style="color:#94a3b8;font-size:0.8em;margin:0;">
                    %(company_name)s &mdash; Ce message est g&#233;n&#233;r&#233; automatiquement, merci de ne pas y r&#233;pondre.
                </p>
            </div>
        </div>
        """ % {
            'title': title,
            'intro': intro,
            'prenom': prenom,
            'invoice_name': self.name or '',
            'company_name': company.name or '',
        }
