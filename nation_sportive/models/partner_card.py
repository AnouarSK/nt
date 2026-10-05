# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import fields, models


class PartnerCard(models.Model):
    _name = 'partner.card'
    _description = "Ancienne carte (RFID) d'un client"
    _order = 'date_edition desc, id desc'

    partner_id = fields.Many2one(
        'res.partner',
        string="Client",
        required=True,
        ondelete='cascade',
        index=True,
    )
    rfid_code = fields.Char(string="Code RFID", required=True)
    date_edition = fields.Datetime(
        string="Date d'édition",
        required=True,
        default=fields.Datetime.now,
        help="Date et heure auxquelles ce code RFID a été saisi (reprises depuis la fiche "
             "client au moment où il a été remplacé par une nouvelle carte).",
    )
    edited_by_user_id = fields.Many2one(
        'res.users',
        string="Édité par",
        help="Utilisateur ayant saisi ce code RFID à l'époque.",
    )
