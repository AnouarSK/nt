# -*- coding: utf-8 -*-
# Part of Nation Sportive. See LICENSE file.

from odoo import models


class SaleOrderWarehouse(models.Model):
    _inherit = 'sale.order'

    def _ensure_warehouse_for_confirm(self):
        """Renseigne ``warehouse_id`` pour la société de la commande ; crée un entrepôt si aucun."""
        if 'warehouse_id' not in self._fields:
            return
        Warehouse = self.env['stock.warehouse'].sudo()
        to_write = []
        for order in self:
            company = order.company_id
            if not company:
                continue
            wh = order.warehouse_id
            if wh and wh.company_id == company:
                continue
            wh = Warehouse.search(
                [('company_id', '=', company.id)],
                limit=1,
                order='sequence asc, id asc',
            )
            if not wh:
                wh = Warehouse.create({'company_id': company.id})
            to_write.append((order, wh))
        for order, wh in to_write:
            order.write({'warehouse_id': wh.id})

    def action_confirm(self):
        self._ensure_warehouse_for_confirm()
        return super().action_confirm()
