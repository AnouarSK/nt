# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

import csv
import io
import logging
from decimal import Decimal

from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.modules.registry import Registry

from ..models.res_partner import NS_CLIENT_EXPORT_UID

_logger = logging.getLogger(__name__)

# Une ligne par vente du client (une ligne vide côté vente s'il n'en a aucune).
# Clients = personnes actives, hors comptes du personnel (utilisateurs internes).
EXPORT_QUERY = """
WITH inv AS (
    SELECT x.order_id, SUM(x.amount_total) AS invoiced, SUM(x.amount_residual) AS residual
      FROM (SELECT DISTINCT sol.order_id, m.id, m.amount_total_signed AS amount_total,
                   m.amount_residual_signed AS amount_residual
              FROM sale_order_line sol
              JOIN sale_order_line_invoice_rel r ON r.order_line_id = sol.id
              JOIN account_move_line aml ON aml.id = r.invoice_line_id
              JOIN account_move m ON m.id = aml.move_id
             WHERE m.state = 'posted' AND m.move_type IN ('out_invoice', 'out_refund')) x
     GROUP BY x.order_id
), interests AS (
    SELECT rel.res_partner_id, string_agg(si.name, ', ' ORDER BY si.name) AS names
      FROM res_partner_sport_interest_rel rel
      JOIN sport_interest si ON si.id = rel.sport_interest_id
     GROUP BY rel.res_partner_id
)
SELECT p.id, p.name, p.first_name, p.last_name, p.civilite, p.birth_date, p.cin, p.phone,
       p.telephone_secondaire, p.email, p.street, p.city, club.name, p.rfid_code, p.card_printed,
       src.name, interests.names, parent.name, p.create_date,
       o.name, o.date_order, o.state, oc.name, offer.name,
       COALESCE(plan.name->>'fr_FR', plan.name->>'en_US'), o.start_date, o.end_date,
       o.subscription_state, o.amount_untaxed, o.amount_total, inv.invoiced, inv.residual,
       up.name, cp.name, (o.legacy_id IS NOT NULL)
  FROM res_partner p
  LEFT JOIN res_company club ON club.id = p.ns_club_id
  LEFT JOIN acquisition_source src ON src.id = p.acquisition_source_id
  LEFT JOIN interests ON interests.res_partner_id = p.id
  LEFT JOIN res_partner parent ON parent.id = p.parent_id
  LEFT JOIN sale_order o ON o.partner_id = p.id
  LEFT JOIN res_company oc ON oc.id = o.company_id
  LEFT JOIN subscription_offer offer ON offer.id = o.offer_id
  LEFT JOIN sale_subscription_plan plan ON plan.id = o.plan_id
  LEFT JOIN inv ON inv.order_id = o.id
  LEFT JOIN res_users u ON u.id = o.user_id
  LEFT JOIN res_partner up ON up.id = u.partner_id
  LEFT JOIN res_users cu ON cu.id = o.create_uid
  LEFT JOIN res_partner cp ON cp.id = cu.partner_id
 WHERE p.active AND NOT COALESCE(p.is_company, false)
   AND NOT EXISTS (SELECT 1 FROM res_users iu WHERE iu.partner_id = p.id AND iu.share IS NOT TRUE)
 ORDER BY p.id, o.date_order NULLS LAST, o.id
"""

HEADER = [
    'ID client', 'Nom complet', 'Prénom', 'Nom', 'Civilité', 'Date de naissance', 'CIN',
    'Téléphone', 'Téléphone secondaire', 'E-mail', 'Adresse', 'Ville', 'Club', 'Code RFID',
    'Carte imprimée', "Source d'acquisition", "Centres d'intérêt", 'Payeur / société parente',
    'Date de création du client',
    'Vente', 'Date de vente', 'État de la vente', 'Club de la vente', 'Offre', 'Plan',
    'Date de début', 'Date de fin', 'Statut abonnement', 'Montant HT', 'Montant TTC',
    'Montant facturé', 'Reste dû', 'Montant payé', 'Commercial', 'Saisie par', 'Vente migrée',
]

CIVILITE = {'mr': 'Monsieur', 'mme': 'Madame'}
SALE_STATE = {'draft': 'Devis', 'sent': 'Devis envoyé', 'sale': 'Confirmée', 'cancel': 'Annulée'}
SUBSCRIPTION_STATE = {
    '1_draft': 'Devis', '2_renewal': 'Renouvellement', '3_progress': 'En cours',
    '4_paused': 'En pause', '5_renewed': 'Renouvelé', '6_churn': 'Clôturé', '7_upsell': 'Upsell',
}


def _fmt(value):
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'Oui' if value else 'Non'
    if hasattr(value, 'strftime'):
        return value.strftime('%d/%m/%Y %H:%M' if hasattr(value, 'hour') else '%d/%m/%Y')
    if isinstance(value, (float, Decimal)):
        return ('%.2f' % value).replace('.', ',')
    return str(value).replace('\r', ' ').replace('\n', ' ')


def _stream_rows(dbname, uid):
    """Génère le CSV par paquets, avec son propre curseur (le curseur de la requête HTTP
    est déjà fermé quand le téléchargement commence) et un curseur serveur pour ne pas
    charger le million de lignes en mémoire."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=';')
    writer.writerow(HEADER)
    yield ('\ufeff' + buffer.getvalue()).encode('utf-8')
    buffer.seek(0)
    buffer.truncate()
    count = 0
    with Registry(dbname).cursor() as cr:
        # Un curseur serveur favorise par défaut un plan « premières lignes rapides »,
        # très lent pour lire tout le résultat : on demande le plan de lecture complète.
        cr.execute("SET LOCAL cursor_tuple_fraction = 1.0")
        server_cursor = cr._cnx.cursor(name='ns_client_export')
        server_cursor.itersize = 5000
        server_cursor.execute(EXPORT_QUERY)
        for row in server_cursor:
            row = list(row)
            row[4] = CIVILITE.get(row[4], row[4])
            row[21] = SALE_STATE.get(row[21], row[21])
            row[27] = SUBSCRIPTION_STATE.get(row[27], row[27])
            invoiced, residual = row[30], row[31]
            paid = (invoiced - residual) if invoiced is not None else None
            if row[19] is None:  # client sans vente
                row[34] = None
            row = row[:32] + [paid] + row[32:]
            writer.writerow([_fmt(v) for v in row])
            count += 1
            if buffer.tell() > 1024 * 1024:
                yield buffer.getvalue().encode('utf-8')
                buffer.seek(0)
                buffer.truncate()
        server_cursor.close()
    if buffer.tell():
        yield buffer.getvalue().encode('utf-8')
    _logger.info("Export clients CSV par l'utilisateur %s : %s lignes", uid, count)


class NsClientExport(http.Controller):

    @http.route('/nation_sportive/export_clients.csv', type='http', auth='user', methods=['GET'])
    def export_clients(self, **kwargs):
        if request.env.uid != NS_CLIENT_EXPORT_UID:
            raise AccessError("Export réservé.")
        filename = 'clients_historique_ventes_%s.csv' % fields.Date.context_today(request.env.user).strftime('%Y%m%d')
        return request.make_response(
            _stream_rows(request.db, request.env.uid),
            headers=[
                ('Content-Type', 'text/csv; charset=utf-8'),
                ('Content-Disposition', 'attachment; filename="%s"' % filename),
                ('X-Accel-Buffering', 'no'),
            ],
        )
