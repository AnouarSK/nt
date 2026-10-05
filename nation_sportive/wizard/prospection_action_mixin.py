from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..models.historique_prospection import CALL_ACTIONS, QUALIFICATIONS, TELECONSEILLER_GROUPS

# « Nouveau / À contacter » est attribué automatiquement (création / réactivation),
# jamais saisi par un téléconseiller.
WIZARD_QUALIFICATIONS = [q for q in QUALIFICATIONS if q[0] != 'nouveau']


class ProspectionActionMixin(models.AbstractModel):
    _name = 'ns.prospection.action.mixin'
    _description = "Saisie d'une action de prospection (commun aux assistants)"

    company_id = fields.Many2one('res.company', string='Club', required=True)
    action = fields.Selection([
        ('visite', 'Visite'),
        ('appel', 'Appel'),
        ('email', 'Email'),
        ('sms', 'SMS'),
        ('rendez_vous', 'Rendez-vous'),
    ], string='Action', required=True, default='appel')
    notes = fields.Text(string='Notes')
    source_line_id = fields.Many2one('historique.prospection', string='Ligne qualifiée')

    qualification = fields.Selection(WIZARD_QUALIFICATIONS, string='Qualification')
    date_prochain_action = fields.Datetime(string='Prochaine relance')
    visite_result = fields.Selection([
        ('vni', 'VNI (venu, pas inscrit)'),
        ('inscrit', 'Inscrit'),
    ], string='Résultat visite', default='vni')

    rdv_date = fields.Datetime(string='Date / heure RDV')
    rdv_type = fields.Selection([
        ('prospect', 'Prospect'),
        ('reabonnement', 'Réabonnement'),
        ('autre', 'Autre'),
    ], string='Type / motif RDV', default='prospect')
    rdv_origine = fields.Selection([
        ('call_center', 'Call Center'),
        ('club', 'Club'),
        ('reabonnement', 'Réabonnement'),
        ('autre', 'Autre'),
    ], string='Origine RDV', compute='_compute_rdv_origine', store=True, readonly=False)
    commercial_club_id = fields.Many2one('res.users', string='Commercial club')
    show_rdv = fields.Boolean(compute='_compute_show_rdv')

    @api.depends('rdv_type')
    def _compute_rdv_origine(self):
        is_call_center = any(self.env.user.has_group(g) for g in TELECONSEILLER_GROUPS)
        for wiz in self:
            if is_call_center:
                wiz.rdv_origine = 'call_center'
            elif wiz.rdv_type == 'reabonnement':
                wiz.rdv_origine = 'reabonnement'
            else:
                wiz.rdv_origine = 'club'

    @api.depends('action', 'qualification')
    def _compute_show_rdv(self):
        for wiz in self:
            wiz.show_rdv = wiz.action == 'rendez_vous' or (
                wiz.action in CALL_ACTIONS and wiz.qualification == 'rdv_pris')

    def _ns_check(self):
        self.ensure_one()
        if self.action == 'appel' and not self.qualification:
            raise ValidationError(_("La qualification de l'appel est obligatoire."))
        if self.action in CALL_ACTIONS and self.qualification == 'a_rappeler' and not self.date_prochain_action:
            raise ValidationError(_("« À rappeler » : la date et l'heure de la prochaine relance sont obligatoires."))
        if self.show_rdv and not self.rdv_date:
            raise ValidationError(_("La date et l'heure du rendez-vous sont obligatoires."))

    def _ns_line_vals(self):
        """Retourne (valeurs de la ligne, valeurs du RDV à créer en plus ou None)."""
        self._ns_check()
        vals = {
            'company_id': self.company_id.id,
            'notes': self.notes,
            'action': self.action,
        }
        rdv_vals = {
            'company_id': self.company_id.id,
            'notes': self.notes,
            'date_prochain_action': self.rdv_date,
            'rdv_type': self.rdv_type,
            'rdv_origine': self.rdv_origine,
            'commercial_club_id': self.commercial_club_id.id,
            'rdv_status': 'planifie',
        }
        if self.action == 'rendez_vous':
            vals.update(rdv_vals)
            return vals, None
        if self.action == 'visite':
            vals.update(rdv_status=self.visite_result, date_prochain_action=self.date_prochain_action)
            return vals, None
        vals.update(qualification=self.qualification, date_prochain_action=self.date_prochain_action)
        return vals, (rdv_vals if self.qualification == 'rdv_pris' else None)
