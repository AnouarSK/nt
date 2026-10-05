from odoo import models,api,fields
import datetime

class AcquisitionSource(models.Model):
    _name = 'acquisition.source'
    _description = 'Source d\'acquisition'
    _rec_name = 'name'
    name = fields.Char("Nom", required=True)
    description = fields.Text("Description") 

class SportInterest(models.Model):
    _name = 'sport.interest'
    _description = 'Centre d\'intérêt'
    _rec_name = 'name'
    name = fields.Char("Nom", required=True) 


# ─── Tables de mapping migration (legacy → cible) ────────────────────────────

class MigPartnerMap(models.Model):
    _name = 'mig.partner.map'
    _table = '_mig_partner_map'
    _description = 'Migration — Mapping partners'
    _log_access = False

    legacy_id = fields.Integer('ID source', required=True, index=True)
    new_id = fields.Integer('ID cible', required=True)

    _sql_constraints = [
        ('unique_legacy', 'UNIQUE(legacy_id)', ''),
    ]


class MigLeadMap(models.Model):
    _name = 'mig.lead.map'
    _table = '_mig_lead_map'
    _description = 'Migration — Mapping leads'
    _log_access = False

    legacy_id = fields.Integer('ID source', required=True, index=True)
    new_id = fields.Integer('ID cible', required=True)

    _sql_constraints = [
        ('unique_legacy', 'UNIQUE(legacy_id)', ''),
    ]


class MigSubMap(models.Model):
    _name = 'mig.sub.map'
    _table = '_mig_sub_map'
    _description = 'Migration — Mapping abonnements'
    _log_access = False

    legacy_id = fields.Integer('ID source', required=True, index=True)
    new_id = fields.Integer('ID cible', required=True)

    _sql_constraints = [
        ('unique_legacy', 'UNIQUE(legacy_id)', ''),
    ]


class MigCompanyMap(models.Model):
    _name = 'mig.company.map'
    _table = '_mig_company_map'
    _description = 'Migration — Mapping companies'
    _log_access = False

    legacy_id = fields.Integer('ID source', required=True, index=True)
    new_id = fields.Integer('ID cible', required=True)

    _sql_constraints = [
        ('unique_legacy', 'UNIQUE(legacy_id)', ''),
    ]


class MigHistoriqueMap(models.Model):
    _name = 'mig.historique.map'
    _table = '_mig_historique_map'
    _description = 'Migration — Mapping historique prospection'
    _log_access = False

    legacy_id = fields.Integer('ID source', required=True, index=True)
    new_id = fields.Integer('ID cible', required=True)

    _sql_constraints = [
        ('unique_legacy', 'UNIQUE(legacy_id)', ''),
    ]


class MigInvoiceMap(models.Model):
    _name = 'mig.invoice.map'
    _table = '_mig_invoice_map'
    _description = 'Migration — Mapping factures'
    _log_access = False

    legacy_id = fields.Integer('ID source (abonnement)', required=True, index=True)
    new_id = fields.Integer('ID facture cible', required=True)

    _sql_constraints = [
        ('unique_legacy', 'UNIQUE(legacy_id)', ''),
    ] 
