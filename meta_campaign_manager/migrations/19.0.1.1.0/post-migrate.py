def migrate(cr, version):
    if not version:
        return
    # Campagne actuelle, nombre de soumissions et dernière entrée depuis les lignes Meta
    # déjà rattachées aux pistes.
    cr.execute("""
        UPDATE crm_lead l
           SET meta_campaign_id = sub.campaign_id,
               submission_count = GREATEST(sub.n, 1),
               last_entry_date = GREATEST(l.create_date, sub.last_entry),
               prospect_source = 'meta'
          FROM (SELECT crm_lead_id,
                       COUNT(*) AS n,
                       MAX(create_date) AS last_entry,
                       (ARRAY_AGG(campaign_id ORDER BY create_date DESC, id DESC))[1] AS campaign_id
                  FROM meta_campaign_line
                 WHERE crm_lead_id IS NOT NULL
              GROUP BY crm_lead_id) sub
         WHERE sub.crm_lead_id = l.id
    """)
    cr.execute("""
        UPDATE historique_prospection h
           SET lead_meta_campaign_id = l.meta_campaign_id
          FROM crm_lead l
         WHERE l.id = h.lead_id AND l.meta_campaign_id IS NOT NULL
    """)
