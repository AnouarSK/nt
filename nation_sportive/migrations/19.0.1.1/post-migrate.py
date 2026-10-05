import logging
from datetime import timedelta

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    # --- Pistes : source du prospect, entrée, compteur (les nouvelles colonnes ont été
    # initialisées avec leur valeur par défaut — on les recale sur l'existant).
    cr.execute("""
        UPDATE crm_lead l
           SET prospect_source = CASE
                   WHEN s.name = 'Facebook' OR a.name = 'Facebook' THEN 'meta'
                   WHEN a.name IN ('Parrainage', 'Bouche à oreille') THEN 'recommandation'
                   WHEN a.name = 'REABONNEMENT' THEN 'reabonnement'
                   ELSE 'autre' END,
               last_entry_date = l.create_date,
               submission_count = 1,
               last_qualification = 'nouveau'
          FROM crm_lead l2
     LEFT JOIN utm_source s ON s.id = l2.source_id
     LEFT JOIN acquisition_source a ON a.id = l2.acquisition_source
         WHERE l.id = l2.id
    """)

    cr.execute("""
        UPDATE historique_prospection h
           SET lead_prospect_source = l.prospect_source
          FROM crm_lead l
         WHERE l.id = h.lead_id
    """)

    # --- Historique : auteur réel, qualifications, statuts RDV
    cr.execute("UPDATE historique_prospection SET pris_par_id = create_uid")
    cr.execute("""
        UPDATE historique_prospection
           SET qualification = CASE
                   WHEN etat = 'annule' AND statut_supp = 'non_abouti_faux_numero' THEN 'faux_numero'
                   WHEN etat = 'annule' THEN 'sans_reponse'
                   ELSE 'interesse_sans_rdv' END
         WHERE action IN ('appel', 'email', 'sms') AND etat <> 'brouillon'
    """)
    cr.execute("""
        UPDATE historique_prospection
           SET relance_ouverte = TRUE
         WHERE action IN ('appel', 'email', 'sms') AND etat = 'brouillon'
           AND date_prochain_action IS NOT NULL
    """)

    tele_group_ids = [
        g.id for g in (
            env.ref('nation_sportive.group_nation_sportive_teleconseiller', raise_if_not_found=False),
            env.ref('nation_sportive.group_nation_sportive_superviseur_call_center', raise_if_not_found=False),
        ) if g
    ] or [0]
    cr.execute("""
        UPDATE historique_prospection h
           SET rdv_status = CASE
                   WHEN h.etat = 'brouillon' THEN 'planifie'
                   WHEN h.etat = 'vni' THEN 'vni'
                   WHEN h.etat = 'annule' THEN 'annule'
                   WHEN EXISTS (SELECT 1 FROM sale_order so
                                 WHERE so.opportunity_id = h.lead_id AND so.state = 'sale') THEN 'inscrit'
                   ELSE 'vni' END,
               rdv_type = CASE WHEN h.lead_id IS NOT NULL THEN 'prospect' ELSE 'reabonnement' END,
               rdv_origine = CASE
                   WHEN EXISTS (SELECT 1 FROM res_groups_users_rel r
                                 WHERE r.uid = h.create_uid AND r.gid = ANY(%s)) THEN 'call_center'
                   ELSE 'club' END
         WHERE h.action = 'rendez_vous'
    """, (tele_group_ids,))
    cr.execute("""
        UPDATE historique_prospection
           SET rdv_status = CASE WHEN etat = 'vni' THEN 'vni' WHEN etat = 'realise' THEN 'inscrit' END
         WHERE action = 'visite' AND etat IN ('vni', 'realise')
    """)
    cr.execute("""
        UPDATE historique_prospection
           SET visite_honoree = COALESCE(rdv_status IN ('vni', 'inscrit'), FALSE)
    """)

    # --- Pistes : dernière qualification, prochaine relance
    cr.execute("""
        UPDATE crm_lead l
           SET last_qualification = sub.qualification
          FROM (SELECT DISTINCT ON (lead_id) lead_id, qualification
                  FROM historique_prospection
                 WHERE lead_id IS NOT NULL AND qualification IS NOT NULL
              ORDER BY lead_id, date_visite DESC, id DESC) sub
         WHERE sub.lead_id = l.id
    """)
    cr.execute("""
        UPDATE crm_lead l
           SET next_followup_date = sub.d
          FROM (SELECT lead_id, MIN(date_prochain_action) d
                  FROM historique_prospection
                 WHERE relance_ouverte AND lead_id IS NOT NULL
              GROUP BY lead_id) sub
         WHERE sub.lead_id = l.id
    """)

    # --- Priorité téléconseiller : premier RDV pris par un téléconseiller
    cr.execute("""
        SELECT DISTINCT ON (h.lead_id) h.lead_id, h.pris_par_id, h.date_prochain_action
          FROM historique_prospection h
          JOIN res_groups_users_rel r ON r.uid = h.pris_par_id AND r.gid = ANY(%s)
         WHERE h.action = 'rendez_vous' AND h.lead_id IS NOT NULL
           AND h.date_prochain_action IS NOT NULL
      ORDER BY h.lead_id, h.date_prochain_action, h.id
    """, (tele_group_ids,))
    for lead_id, user_id, rdv_date in cr.fetchall():
        cr.execute(
            "UPDATE crm_lead SET priority_user_id = %s, priority_end_date = %s WHERE id = %s",
            (user_id, rdv_date + timedelta(days=15), lead_id),
        )

    # --- Activités ouvertes : rattachement à leur ligne d'historique (même fiche, même
    # date) ; si la ligne est déjà traitée, l'activité est clôturée.
    env.invalidate_all()
    History = env['historique.prospection']
    linked = closed = 0
    activities = env['mail.activity'].search([('res_model', 'in', ('crm.lead', 'res.partner'))])
    for activity in activities:
        field = 'lead_id' if activity.res_model == 'crm.lead' else 'partner_id'
        candidates = History.search([
            (field, '=', activity.res_id),
            ('activity_id', '=', False),
            ('date_prochain_action', '!=', False),
        ], order='date_visite desc, id desc')
        line = candidates.filtered(
            lambda h: abs((h.date_prochain_action.date() - activity.date_deadline).days) <= 1)[:1]
        if not line:
            continue
        if line.relance_ouverte or line.rdv_status == 'planifie':
            line.activity_id = activity.id
            linked += 1
        else:
            activity.action_feedback(feedback="Clôturée automatiquement (action déjà traitée).")
            closed += 1
    _logger.info("Prospection : %s activités rattachées, %s clôturées", linked, closed)
