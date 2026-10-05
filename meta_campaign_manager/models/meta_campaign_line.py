from odoo import models, fields, _
from odoo.exceptions import UserError


class MetaCampaignLine(models.Model):
    _name = 'meta.campaign.line'
    _description = 'Ligne de campagne Meta (lead intermédiaire)'
    _rec_name = 'full_name'
    _order = 'created_time desc, id desc'

    campaign_id = fields.Many2one(
        'meta.campaign', string='Campagne', required=True, ondelete='cascade', index=True)

    # Colonnes du CSV Meta
    meta_lead_id = fields.Char(string='ID Lead Meta')
    created_time = fields.Datetime(string='Date de création Meta')
    ad_id = fields.Char(string='ID Annonce')
    ad_name = fields.Char(string='Nom Annonce')
    adset_id = fields.Char(string='ID Ensemble')
    adset_name = fields.Char(string="Nom Ensemble d'annonces")
    meta_campaign_id = fields.Char(string='ID Campagne Meta')
    campaign_name = fields.Char(string='Nom Campagne Meta')
    form_id = fields.Char(string='ID Formulaire')
    form_name = fields.Char(string='Nom Formulaire')
    is_organic = fields.Boolean(string='Organique')
    platform = fields.Char(string='Plateforme')
    votre_ville = fields.Char(string='Ville')
    full_name = fields.Char(string='Nom complet')
    phone_number = fields.Char(string='Téléphone')
    email = fields.Char(string='Email')
    lead_status = fields.Char(string='Statut Lead Meta')

    # Champs internes
    affectation_status = fields.Selection([
        ('non_affecte', 'Non affecté'),
        ('affecte', 'Affecté'),
    ], string='Statut affectation', default='non_affecte', required=True, index=True)

    crm_lead_id = fields.Many2one(
        'crm.lead', string='Piste CRM', readonly=True, ondelete='set null')
    user_id = fields.Many2one(
        'res.users', string='Agent affecté', readonly=True)

    # Synchronisé avec la dernière qualification Call Center de la piste CRM
    qualification = fields.Selection(
        related='crm_lead_id.last_qualification', string='Statut traitement',
        store=True, index=True)

    _sql_constraints = [
        ('unique_meta_lead_per_campaign',
         'UNIQUE(campaign_id, meta_lead_id)',
         'Ce lead Meta existe déjà pour cette campagne (doublon détecté).'),
    ]

    def action_unassign(self):
        """Annuler l'affectation — réservé aux admins (group_meta_campaign_manager).
        Bloque si l'agent a déjà commencé le traitement du lead.
        Archive la piste CRM liée."""
        blocked = []
        for line in self:
            if line.affectation_status != 'affecte':
                continue
            if line.crm_lead_id and line.crm_lead_id.historique_prospection_ids:
                blocked.append(line.full_name or str(line.id))
                continue
            if line.crm_lead_id:
                line.crm_lead_id.action_archive()
            line.write({
                'affectation_status': 'non_affecte',
                'crm_lead_id': False,
                'user_id': False,
            })
        if blocked:
            raise UserError(
                _("Impossible d'annuler l'affectation des leads suivants car l'agent a déjà "
                  "commencé le traitement :\n- %s") % '\n- '.join(blocked)
            )
