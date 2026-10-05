# -*- coding: utf-8 -*-
import json
import os
from odoo import http
from odoo.http import request

STATUS_FILE = '/var/lib/odoo/mig_status.json'

STEPS = ['partners', 'subscriptions', 'visits', 'historique']
STEP_LABELS = {
    'init':          'Initialisation',
    'partners':      '1/4 — Clients (res.partner)',
    'subscriptions': '2/4 — Abonnements (sale.order)',
    'visits':        '3/4 — Visites (14.7 M)',
    'historique':    '4/4 — Historique prospection (3.5 M)',
    'done':          '✓ Migration terminée',
}

HTML = """\
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="15">
<title>Migration Arya → Nations</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#0f172a;color:#e2e8f0;font-family:system-ui,sans-serif;padding:20px;max-width:600px;margin:0 auto}}
h1{{font-size:18px;color:#38bdf8;margin-bottom:4px}}
.sub{{color:#64748b;font-size:12px;margin-bottom:20px}}
.card{{background:#1e293b;border-radius:10px;padding:16px;margin-bottom:14px}}
.label{{font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:.5px}}
.value{{font-size:28px;font-weight:700;color:#f1f5f9;margin:2px 0}}
.step{{font-size:15px;color:#7dd3fc;margin-bottom:6px;font-weight:600}}
.bar-bg{{background:#334155;border-radius:99px;height:10px;margin-top:8px}}
.bar-fill{{background:#0ea5e9;border-radius:99px;height:10px;transition:width .5s}}
.row{{display:flex;gap:10px}}
.row .card{{flex:1}}
.ok{{color:#4ade80}}.err{{color:#f87171}}.warn{{color:#fb923c}}
.ts{{color:#475569;font-size:11px;margin-top:16px;text-align:right}}
.nofile{{color:#94a3b8;text-align:center;padding:40px 0}}
</style>
</head>
<body>
<h1>Migration Arya-ERP → Nations Sportive</h1>
<div class="sub">Rafraîchi toutes les 15 s</div>
{body}
</body>
</html>
"""

def _read_status():
    try:
        with open(STATUS_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return None


class MigrationMonitorController(http.Controller):

    @http.route('/migration/status', type='http', auth='public', csrf=False, methods=['GET'])
    def migration_status(self, **kwargs):
        data = _read_status()

        if not data:
            body = '<div class="nofile">En attente du démarrage de la migration…</div>'
        else:
            step       = data.get('step', 'init')
            processed  = data.get('processed', 0) or 0
            errors     = data.get('errors', 0) or 0
            total      = data.get('total')
            updated_at = data.get('updated_at', '—')
            detail     = data.get('detail', '')

            step_label = STEP_LABELS.get(step, step)
            err_cls    = 'err' if errors > 0 else 'ok'

            # Barre de progression
            if total and processed:
                pct = min(int(processed / total * 100), 100)
                bar = (
                    f'<div class="bar-bg"><div class="bar-fill" style="width:{pct}%"></div></div>'
                    f'<div style="text-align:right;font-size:11px;color:#94a3b8;margin-top:4px">'
                    f'{pct}% — {processed:,} / {total:,}</div>'
                )
            elif processed:
                bar = f'<div style="color:#94a3b8;font-size:13px;margin-top:6px">{processed:,} traités</div>'
            else:
                bar = ''

            detail_html = f'<div style="color:#94a3b8;font-size:12px;margin-top:8px">{detail}</div>' if detail else ''

            body = f"""
<div class="card">
  <div class="label">Étape en cours</div>
  <div class="step">{step_label}</div>
  {bar}
  {detail_html}
</div>
<div class="row">
  <div class="card">
    <div class="label">Traités</div>
    <div class="value ok">{processed:,}</div>
  </div>
  <div class="card">
    <div class="label">Erreurs</div>
    <div class="value {err_cls}">{errors:,}</div>
  </div>
</div>
<div class="ts">Dernière mise à jour : {updated_at}</div>
"""

        html = HTML.format(body=body)
        return request.make_response(
            html,
            headers=[('Content-Type', 'text/html; charset=utf-8')],
        )
