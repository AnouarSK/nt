from odoo import fields, models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    meta_campaign_id = fields.Many2one(
        'meta.campaign', string='Campagne Meta actuelle', copy=False, index=True, tracking=True,
        help="Dernière campagne Meta par laquelle le prospect est entré.",
    )
    meta_line_ids = fields.One2many(
        'meta.campaign.line', 'crm_lead_id', string='Soumissions Meta',
        help="Historique de toutes les soumissions Meta du prospect (anciennes campagnes comprises).",
    )


class HistoriqueProspection(models.Model):
    _inherit = 'historique.prospection'

    lead_meta_campaign_id = fields.Many2one(
        related='lead_id.meta_campaign_id', string='Campagne Meta', store=True)
