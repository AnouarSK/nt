/** @odoo-module **/

import { Component, useState, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const PERIODS = [
    { key: 'today',   label: "Auj." },
    { key: 'week',    label: 'Semaine' },
    { key: 'month',   label: 'Mois' },
    { key: 'quarter', label: 'Trimestre' },
    { key: 'year',    label: 'Année' },
];

export class NSDashboard extends Component {
    static template = "nation_sportive.Dashboard";
    static props    = ["*"];

    setup() {
        this.orm     = useService("orm");
        this.periods = PERIODS;
        this.state   = useState({
            loading:    true,
            data:       null,
            error:      null,
            period:     'month',
            company_id: null,
            companies:  [],
        });
        onMounted(() => this._load());
    }

    async _load() {
        this.state.loading = true;
        this.state.error   = null;
        try {
            const data = await this.orm.call(
                'nation.sportive.dashboard', 'get_data', [],
                { period: this.state.period, company_id: this.state.company_id }
            );
            this.state.data      = data;
            this.state.companies = data.companies || [];
        } catch (e) {
            this.state.error = e.message || 'Erreur';
        } finally {
            this.state.loading = false;
        }
    }

    setPeriod(key)  { this.state.period = key;  this._load(); }

    onCompanyChange(ev) {
        const v = ev.target.value;
        this.state.company_id = v ? parseInt(v) : null;
        this._load();
    }

    // ── Formatage ──────────────────────────────────────────
    fmtK(v) {
        if (!v) return '0';
        if (v >= 1_000_000) return (v/1_000_000).toFixed(1)+'M';
        if (v >= 1_000)     return (v/1_000).toFixed(1)+'K';
        return String(v);
    }
    fmtPct(v) { return (v||0).toFixed(1) + '%'; }

    // ── Retention ring (SVG circle) ────────────────────────
    // r=40, circumference = 2π*40 ≈ 251.3
    retentionDash(pct) {
        const c = 251.3;
        const filled = (Math.min(pct, 100) / 100) * c;
        return `${filled.toFixed(1)} ${c.toFixed(1)}`;
    }

    retentionColor(pct) {
        if (pct < 5)  return '#ef4444';
        if (pct < 20) return '#f97316';
        return '#10b981';
    }

    // ── Bar chart ──────────────────────────────────────────
    get maxHist() {
        if (!this.state.data) return 1;
        return Math.max(...this.state.data.historique.map(h => h.val)) || 1;
    }
    barPct(v) { return Math.max(4, Math.round((v / this.maxHist) * 100)); }

    // ── Club health ────────────────────────────────────────
    get maxClubActifs() {
        if (!this.state.data || !this.state.data.clubs.length) return 1;
        return this.state.data.clubs[0].actifs || 1;
    }
    clubBarPct(v) { return Math.max(2, Math.round((v / this.maxClubActifs) * 100)); }

    santeColor(pct) {
        if (pct < 5)  return '#ef4444';
        if (pct < 15) return '#f97316';
        return '#10b981';
    }
}

registry.category("actions").add("nation_sportive_dashboard", NSDashboard);
