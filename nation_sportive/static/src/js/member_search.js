/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const LIMIT = 50;

const AVATAR_COLORS = [
    "#e74c3c", "#3498db", "#2ecc71", "#9b59b6",
    "#f39c12", "#1abc9c", "#e67e22", "#34495e",
    "#e91e63", "#00bcd4", "#8bc34a", "#ff5722",
];

export class MemberSearch extends Component {
    static template = "nation_sportive.MemberSearch";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");

        this.state = useState({
            name: "",
            cin: "",
            phone: "",
            subNumber: "",
            companyId: "",
            companies: [],
            results: [],
            searched: false,
            loading: false,
            error: "",
            total: 0,
        });

        this._loadCompanies();
    }

    async _loadCompanies() {
        const rows = await this.orm.searchRead(
            "res.company", [], ["id", "name"], { order: "name asc" }
        );
        this.state.companies = rows;
    }

    get hasCriteria() {
        const s = this.state;
        return s.name.trim() || s.cin.trim() || s.phone.trim() || s.companyId || s.subNumber.trim();
    }

    async onSearch() {
        if (!this.hasCriteria) {
            this.state.error = "Veuillez saisir au moins un critère de recherche.";
            return;
        }
        this.state.error = "";
        this.state.loading = true;
        this.state.searched = false;

        try {
            const domain = [["is_company", "=", false]];
            const name      = this.state.name.trim();
            const cin       = this.state.cin.trim();
            const phone     = this.state.phone.trim();
            const subNumber = this.state.subNumber.trim();
            const cid       = this.state.companyId ? Number(this.state.companyId) : null;

            if (name)  domain.push(["name", "ilike", name]);
            if (cin)   domain.push(["cin", "ilike", cin]);
            if (phone) {
                domain.push("|");
                domain.push(["phone", "ilike", phone]);
                domain.push(["telephone_secondaire", "ilike", phone]);
            }
            if (cid) domain.push(["ns_club_id", "=", cid]);

            // Recherche par numéro d'abonnement via méthode sudo() côté serveur
            // pour traverser les restrictions multi-société.
            if (subNumber) {
                const pids = await this.orm.call(
                    "res.partner",
                    "search_partner_ids_by_subscription",
                    [subNumber],
                    {}
                );
                if (!pids.length) {
                    this.state.results = [];
                    this.state.total   = 0;
                    return;
                }
                domain.push(["id", "in", pids]);
            }

            const [results, total] = await Promise.all([
                this.orm.searchRead(
                    "res.partner", domain,
                    ["id", "name", "cin", "phone", "telephone_secondaire", "ns_club_id", "email", "image_128"],
                    { limit: LIMIT, order: "name asc" }
                ),
                this.orm.searchCount("res.partner", domain),
            ]);

            this.state.results = results;
            this.state.total   = total;
        } catch (_e) {
            this.state.error = "Erreur lors de la recherche. Veuillez réessayer.";
        } finally {
            this.state.loading  = false;
            this.state.searched = true;
        }
    }

    onReset() {
        Object.assign(this.state, {
            name: "", cin: "", phone: "", subNumber: "", companyId: "",
            results: [], searched: false, loading: false, error: "", total: 0,
        });
    }

    onKeydown(ev) {
        if (ev.key === "Enter") this.onSearch();
    }

    onRowClick(ev) {
        const id = parseInt(ev.currentTarget.dataset.memberId, 10);
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    getInitials(name) {
        if (!name) return "?";
        const parts = name.trim().split(/\s+/);
        return parts.length >= 2
            ? (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
            : name[0].toUpperCase();
    }

    getAvatarStyle(id) {
        return `background-color:${AVATAR_COLORS[id % AVATAR_COLORS.length]}`;
    }
}

registry.category("actions").add("member_search", MemberSearch);