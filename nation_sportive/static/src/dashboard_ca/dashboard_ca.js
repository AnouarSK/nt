/** @odoo-module **/
/* Tableau de bord « Pilotage du chiffre d'affaires » — profil Top Management.
 * Les données viennent de nation.sportive.ca.dashboard.get_data (models/dashboard_ca.py). */

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const LOCALE = "fr-FR";
const fmtLong = new Intl.DateTimeFormat(LOCALE, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const fmtMonth = new Intl.DateTimeFormat(LOCALE, { month: "long", year: "numeric" });
const fmtShort = new Intl.DateTimeFormat(LOCALE, { day: "2-digit", month: "2-digit", year: "numeric" });
const fmtDayTick = new Intl.DateTimeFormat(LOCALE, { day: "numeric", month: "short" });
const fmtMonthTick = new Intl.DateTimeFormat(LOCALE, { month: "short", year: "2-digit" });
const fmtNum = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });

// ── Dates (chaînes AAAA-MM-JJ, sans fuseau) ─────────────────────────────
function parseD(s) {
    const [y, m, d] = s.split("-").map(Number);
    return new Date(y, m - 1, d);
}
function toS(d) {
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
function addDays(d, n) {
    const r = new Date(d);
    r.setDate(r.getDate() + n);
    return r;
}
function minD(a, b) {
    return a < b ? a : b;
}
function cap(s) {
    return s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

export class NSCaDashboard extends Component {
    static template = "nation_sportive.CaDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            error: null,
            data: null,
            mode: "month", // day | month | year | custom
            dateFrom: null,
            dateTo: null,
            companyId: null,
            history: true,
            showAllProducts: false,
            view: "clubs", // clubs | sellers
            sortKey: "vendu",
            sortDir: -1,
            expanded: {},
            search: "",
            hover: null,
            customFrom: "",
            customTo: "",
        });
        onWillStart(() => this.load());
    }

    // ── Chargement ─────────────────────────────────────────────────────
    async load() {
        this.state.loading = true;
        this.state.error = null;
        try {
            const data = await this.orm.call("nation.sportive.ca.dashboard", "get_data", [], {
                date_from: this.state.dateFrom,
                date_to: this.state.dateTo,
                company_id: this.state.companyId,
                history: this.state.history,
            });
            this.state.data = data;
            this.state.dateFrom = data.date_from;
            this.state.dateTo = data.date_to;
            this.state.customFrom = data.date_from;
            this.state.customTo = data.date_to;
        } catch (e) {
            this.state.error = (e.data && e.data.message) || e.message || "Erreur de chargement";
        } finally {
            this.state.loading = false;
        }
    }

    get today() {
        return parseD(this.state.data ? this.state.data.today : toS(new Date()));
    }

    // ── Choix de période ───────────────────────────────────────────────
    selectPulse(p) {
        this.state.mode = p.key;
        this.state.dateFrom = p.date_from;
        this.state.dateTo = p.date_to;
        this.load();
    }

    openCustom() {
        this.state.mode = "custom";
    }

    applyCustom() {
        const { customFrom, customTo } = this.state;
        if (!customFrom || !customTo) {
            return;
        }
        this.state.mode = "custom";
        this.state.dateFrom = customFrom <= customTo ? customFrom : customTo;
        this.state.dateTo = customFrom <= customTo ? customTo : customFrom;
        this.load();
    }

    preset(kind) {
        const t = this.today;
        let from = t;
        let to = t;
        if (kind === "yesterday") {
            from = to = addDays(t, -1);
        } else if (kind === "7d") {
            from = addDays(t, -6);
        } else if (kind === "30d") {
            from = addDays(t, -29);
        } else if (kind === "quarter") {
            from = new Date(t.getFullYear(), Math.floor(t.getMonth() / 3) * 3, 1);
        } else if (kind === "prev_month") {
            from = new Date(t.getFullYear(), t.getMonth() - 1, 1);
            to = new Date(t.getFullYear(), t.getMonth(), 0);
        }
        this.state.customFrom = toS(from);
        this.state.customTo = toS(to);
        this.applyCustom();
    }

    /** Décale la période affichée d'un cran (jour / mois / année / même durée). */
    shift(dir) {
        const t = this.today;
        const from = parseD(this.state.dateFrom);
        const to = parseD(this.state.dateTo);
        let nf, nt;
        if (this.state.mode === "day") {
            nf = nt = addDays(from, dir);
        } else if (this.state.mode === "month") {
            nf = new Date(from.getFullYear(), from.getMonth() + dir, 1);
            nt = new Date(nf.getFullYear(), nf.getMonth() + 1, 0);
        } else if (this.state.mode === "year") {
            nf = new Date(from.getFullYear() + dir, 0, 1);
            nt = new Date(nf.getFullYear(), 11, 31);
        } else {
            const len = Math.round((to - from) / 86400000) + 1;
            nf = addDays(from, dir * len);
            nt = addDays(to, dir * len);
        }
        if (nf > t) {
            return;
        }
        this.state.dateFrom = toS(nf);
        this.state.dateTo = toS(minD(nt, t));
        this.load();
    }

    get canGoNext() {
        if (!this.state.dateTo) {
            return false;
        }
        return parseD(this.state.dateTo) < this.today;
    }

    get periodLabel() {
        const { mode, dateFrom, dateTo } = this.state;
        if (!dateFrom) {
            return "";
        }
        const f = parseD(dateFrom);
        const t = parseD(dateTo);
        if (dateFrom === dateTo) {
            return cap(fmtLong.format(f));
        }
        if (mode === "month") {
            const label = cap(fmtMonth.format(f));
            return toS(t) === toS(this.today) ? `${label} (à date)` : label;
        }
        if (mode === "year") {
            return toS(t) === toS(this.today) ? `${f.getFullYear()} (à date)` : String(f.getFullYear());
        }
        return `${fmtShort.format(f)} → ${fmtShort.format(t)}`;
    }

    get previousLabel() {
        const p = this.state.data && this.state.data.previous;
        if (!p) {
            return "";
        }
        if (p.date_from === p.date_to) {
            return fmtShort.format(parseD(p.date_from));
        }
        return `${fmtShort.format(parseD(p.date_from))} → ${fmtShort.format(parseD(p.date_to))}`;
    }

    // ── Historique de l'ancien système ─────────────────────────────────
    toggleHistory() {
        this.state.history = !this.state.history;
        this.load();
    }
    get historyUntilLabel() {
        const d = this.state.data;
        return d && d.history_until ? fmtShort.format(parseD(d.history_until)) : "";
    }
    /** La période affichée (ou sa comparaison) recoupe-t-elle l'historique migré ? */
    get historyInPeriod() {
        const d = this.state.data;
        if (!d || !d.history_until) {
            return false;
        }
        return (d.previous.date_from || d.date_from) <= d.history_until;
    }

    // ── Club ───────────────────────────────────────────────────────────
    onCompanyChange(ev) {
        const v = ev.target.value;
        this.state.companyId = v ? parseInt(v) : null;
        this.state.expanded = {};
        this.load();
    }

    focusClub(club) {
        if (!club.id) {
            return;
        }
        this.state.companyId = club.id;
        this.state.expanded = {};
        this.load();
    }

    clearClub() {
        this.state.companyId = null;
        this.load();
    }

    get companyName() {
        const d = this.state.data;
        if (!d || !this.state.companyId) {
            return "";
        }
        const c = d.companies.find((x) => x.id === this.state.companyId);
        return c ? c.name : "";
    }

    // ── Format ─────────────────────────────────────────────────────────
    money(v) {
        return `${fmtNum.format(Math.round(v || 0))} ${this.state.data ? this.state.data.currency : ""}`;
    }
    /** Montant sans unité (l'unité est rendue à part, plus discrète). */
    amt(v) {
        return fmtNum.format(Math.round(v || 0));
    }
    get unit() {
        return this.state.data ? this.state.data.currency : "";
    }
    compact(v) {
        v = v || 0;
        const a = Math.abs(v);
        if (a >= 1e6) {
            return `${(v / 1e6).toFixed(a >= 1e7 ? 1 : 2).replace(".", ",")} M`;
        }
        if (a >= 1e4) {
            return `${fmtNum.format(Math.round(v / 1e3))} k`;
        }
        return fmtNum.format(Math.round(v));
    }
    num(v) {
        return fmtNum.format(v || 0);
    }
    rate(enc, vendu) {
        if (!vendu) {
            return enc ? null : 0;
        }
        return (enc / vendu) * 100;
    }
    rateLabel(enc, vendu) {
        const r = this.rate(enc, vendu);
        return r === null ? "—" : `${Math.round(r)} %`;
    }
    meterWidth(enc, vendu) {
        const r = this.rate(enc, vendu);
        return `${Math.min(100, r === null ? 100 : r)}%`;
    }
    basket(vendu, nb) {
        return nb ? vendu / nb : 0;
    }

    /** Variation vs période précédente → {cls, icon, text} ou null. */
    delta(cur, prev) {
        if (!prev && !cur) {
            return null;
        }
        if (!prev) {
            return { cls: "is-new", icon: "fa-star", text: "Nouveau" };
        }
        const pct = ((cur - prev) / prev) * 100;
        if (Math.abs(pct) < 0.5) {
            return { cls: "is-flat", icon: "fa-minus", text: "Stable" };
        }
        return {
            cls: pct > 0 ? "is-up" : "is-down",
            icon: pct > 0 ? "fa-caret-up" : "fa-caret-down",
            text: `${pct > 0 ? "+" : ""}${Math.round(pct)} %`,
        };
    }

    // ── Indicateurs de la période ──────────────────────────────────────
    get kpis() {
        const d = this.state.data;
        const t = d.totals;
        const p = d.previous;
        const rate = this.rate(t.encaisse, t.vendu);
        return [
            {
                key: "vendu", label: "CA vendu", hero: true, swatch: "vendu",
                val: this.amt(t.vendu), unit: this.unit,
                hint: `${this.num(t.nb_ventes)} vente(s) confirmée(s)`,
                delta: this.delta(t.vendu, p.vendu),
            },
            {
                key: "encaisse", label: "CA encaissé", hero: true, swatch: "encaisse",
                val: this.amt(t.encaisse), unit: this.unit,
                hint: `${this.num(t.nb_encaissements)} encaissement(s)`,
                delta: this.delta(t.encaisse, p.encaisse),
            },
            {
                key: "rate", label: "Taux d'encaissement",
                val: rate === null ? "—" : String(Math.round(rate)), unit: rate === null ? "" : "%",
                hint: "Encaissé ÷ vendu", meter: true,
            },
            {
                key: "basket", label: "Panier moyen",
                val: this.amt(this.basket(t.vendu, t.nb_ventes)), unit: this.unit,
                hint: "CA vendu ÷ nb ventes",
                delta: this.delta(this.basket(t.vendu, t.nb_ventes), this.basket(p.vendu, p.nb_ventes)),
            },
            {
                key: "gap", label: "Écart vendu − encaissé",
                val: this.amt(t.vendu - t.encaisse), unit: this.unit,
                hint: d.unpaid.count
                    ? `${this.num(d.unpaid.count)} vente(s) non soldée(s) · reste ${this.money(d.unpaid.amount)}`
                    : "Toutes les ventes de la période sont soldées",
                drill: d.unpaid.count ? `Voir les ${this.num(d.unpaid.count)} vente(s)` : null,
            },
        ];
    }

    /** Ouvre la liste des ventes de la période pas encore entièrement encaissées. */
    async openUnpaid() {
        const action = await this.orm.call("nation.sportive.ca.dashboard", "action_open_unpaid", [], {
            date_from: this.state.dateFrom,
            date_to: this.state.dateTo,
            company_id: this.state.companyId,
        });
        this.action.doAction(action);
    }

    // ── Graphique d'évolution ──────────────────────────────────────────
    get chart() {
        const s = this.state.data.series;
        const pts = s.points;
        const rawMax = Math.max(0, ...pts.map((p) => Math.max(p.vendu, p.encaisse)));
        const max = niceCeil(rawMax);
        const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => ({ pct: f * 100, label: this.compact(max * f) }));
        const step = Math.max(1, Math.ceil(pts.length / 12));
        const todayS = toS(this.today);
        const bars = pts.map((p, i) => {
            const d = parseD(p.key);
            return {
                ...p,
                hV: max ? (p.vendu / max) * 100 : 0,
                hE: max ? (p.encaisse / max) * 100 : 0,
                tick: i % step === 0 ? (s.granularity === "month" ? fmtMonthTick.format(d) : fmtDayTick.format(d)) : "",
                title: s.granularity === "month" ? cap(fmtMonth.format(d)) : cap(fmtLong.format(d)),
                inRange: p.date_to >= this.state.dateFrom && p.date_from <= this.state.dateTo,
                isToday: s.granularity === "day" && p.key === todayS,
            };
        });
        const empty = rawMax === 0;
        const inRange = bars.filter((b) => b.inRange);
        const avgV = inRange.length ? inRange.reduce((a, b) => a + b.vendu, 0) / inRange.length : 0;
        const avg = avgV > 0 && pts.length > 1
            ? { pct: (avgV / max) * 100, label: `Moy. vendu ${this.compact(avgV)}` }
            : null;
        const contextNote = this.state.dateFrom === this.state.dateTo ? "14 derniers jours (jour sélectionné en surbrillance)" : "";
        return {
            bars, ticks, empty, contextNote, avg,
            granularity: s.granularity === "month" ? "par mois" : "par jour",
            dense: pts.length > 20,
        };
    }

    onBarEnter(bar) {
        this.state.hover = bar.key;
    }
    onBarLeave() {
        this.state.hover = null;
    }
    /** Clic sur une colonne : zoom sur ce jour ou ce mois. */
    drill(bar) {
        if (this.state.data.series.granularity === "month") {
            this.state.mode = "month";
            const d = parseD(bar.key);
            this.state.dateFrom = toS(d);
            this.state.dateTo = toS(minD(new Date(d.getFullYear(), d.getMonth() + 1, 0), this.today));
        } else {
            this.state.mode = "day";
            this.state.dateFrom = bar.key;
            this.state.dateTo = bar.key;
        }
        this.load();
    }

    // ── Modes de paiement ──────────────────────────────────────────────
    get modes() {
        const list = this.state.data.modes;
        const total = list.reduce((a, m) => a + m.amount, 0);
        const max = Math.max(0, ...list.map((m) => m.amount));
        return list.map((m) => ({
            ...m,
            share: total ? Math.round((m.amount / total) * 100) : 0,
            width: max ? `${(m.amount / max) * 100}%` : "0%",
        }));
    }

    // ── Sources du CA vendu ─────────────────────────────────────────────
    pctLabel(share) {
        if (!share) {
            return "0 %";
        }
        return share < 1 ? "< 1 %" : `${Math.round(share)} %`;
    }
    get sources() {
        const list = this.state.data.sources;
        return {
            rows: list,
            segments: list.filter((s) => s.amount > 0).map((s) => ({
                ...s,
                width: `${s.share}%`,
                inside: s.share >= 9,
                title: `${s.label} · ${this.money(s.amount)} · ${this.pctLabel(s.share)} · ${this.num(s.nb)} vente(s)`,
            })),
            empty: !list.some((s) => s.amount > 0),
        };
    }

    // ── Produits vendus ─────────────────────────────────────────────────
    toggleProducts() {
        this.state.showAllProducts = !this.state.showAllProducts;
    }
    get products() {
        const all = this.state.data.products;
        const TOP = 10;
        const shown = this.state.showAllProducts ? all : all.slice(0, TOP);
        const rest = all.slice(TOP);
        const max = all.length ? all[0].amount || 1 : 1;
        return {
            rows: shown.map((p) => ({ ...p, width: `${Math.max(0, (p.amount / max) * 100)}%` })),
            total: all.length,
            hasMore: rest.length > 0,
            restCount: rest.length,
            restAmount: rest.reduce((a, p) => a + p.amount, 0),
            qty: all.reduce((a, p) => a + p.qty, 0),
        };
    }

    // ── Ventilation club / vendeur ─────────────────────────────────────
    setView(v) {
        this.state.view = v;
    }
    sortBy(key) {
        if (this.state.sortKey === key) {
            this.state.sortDir = -this.state.sortDir;
        } else {
            this.state.sortKey = key;
            this.state.sortDir = key === "name" ? 1 : -1;
        }
    }
    sortIcon(key) {
        if (this.state.sortKey !== key) {
            return "fa-sort o_ns_ca_muted";
        }
        return this.state.sortDir > 0 ? "fa-sort-asc" : "fa-sort-desc";
    }
    _sortValue(r, key) {
        if (key === "rate") {
            const v = this.rate(r.encaisse, r.vendu);
            return v === null ? Infinity : v;
        }
        if (key === "basket") {
            return this.basket(r.vendu, r.nb_ventes);
        }
        return r[key];
    }
    _sorted(rows) {
        const { sortKey, sortDir } = this.state;
        return [...rows].sort((a, b) => {
            const va = this._sortValue(a, sortKey);
            const vb = this._sortValue(b, sortKey);
            if (typeof va === "string") {
                return sortDir * va.localeCompare(vb, LOCALE);
            }
            return sortDir * (va - vb);
        });
    }
    toggleClub(club) {
        this.state.expanded[club.id] = !this.state.expanded[club.id];
    }
    expandAll(open) {
        const exp = {};
        if (open) {
            for (const c of this.state.data.clubs) {
                exp[c.id] = true;
            }
        }
        this.state.expanded = exp;
    }
    onSearch(ev) {
        this.state.search = ev.target.value;
    }

    get showClubs() {
        return !this.state.companyId && this.state.view === "clubs";
    }

    get rows() {
        const d = this.state.data;
        const q = this.state.search.trim().toLowerCase();
        const match = (s) => !q || (s.name || "").toLowerCase().includes(q) || (s.club_name || "").toLowerCase().includes(q);
        if (this.showClubs) {
            return this._sorted(d.clubs)
                .map((c) => ({ ...c, sellers: this._sorted(c.sellers.filter(match)) }))
                .filter((c) => !q || c.name.toLowerCase().includes(q) || c.sellers.length);
        }
        return this._sorted(d.sellers.filter(match));
    }

    get scale() {
        const d = this.state.data;
        const list = this.showClubs ? d.clubs : d.sellers;
        return {
            vendu: Math.max(0, ...list.map((r) => r.vendu)) || 1,
            encaisse: Math.max(0, ...list.map((r) => r.encaisse)) || 1,
        };
    }
    rankClass(i) {
        return ["is-gold", "is-silver", "is-bronze"][i] || "";
    }
    barW(v, max) {
        return `${Math.max(0, Math.min(100, (v / max) * 100))}%`;
    }

    // ── Export CSV (Excel FR : séparateur « ; ») ──────────────────────
    exportCsv() {
        const d = this.state.data;
        const head = ["Club", "Vendeur", "CA vendu", "CA encaissé", "Taux encaissement %", "Nb ventes", "Nb encaissements", "Panier moyen"];
        const line = (club, seller, r) => [
            club, seller, Math.round(r.vendu), Math.round(r.encaisse),
            r.vendu ? Math.round((r.encaisse / r.vendu) * 100) : "",
            r.nb_ventes, r.nb_encaissements, Math.round(this.basket(r.vendu, r.nb_ventes)),
        ];
        const rows = [head];
        for (const c of d.clubs) {
            rows.push(line(c.name, "TOTAL CLUB", c));
            for (const s of c.sellers) {
                rows.push(line(c.name, s.name, s));
            }
        }
        rows.push(line("TOTAL", "", d.totals));
        const csv = rows.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(";")).join("\r\n");
        const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `ca_${d.date_from}_${d.date_to}.csv`;
        a.click();
        URL.revokeObjectURL(a.href);
    }
}

/** Arrondi « propre » du maximum de l'axe (1, 2, 2.5, 5 × 10^n). */
function niceCeil(v) {
    if (v <= 0) {
        return 1;
    }
    const exp = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 2, 2.5, 5, 10]) {
        if (m * exp >= v) {
            return m * exp;
        }
    }
    return 10 * exp;
}

registry.category("actions").add("nation_sportive_ca_dashboard", NSCaDashboard);
