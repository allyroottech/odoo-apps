# -*- coding: utf-8 -*-
################################################################################
#
#    AllyRoot Tech
#
#    Copyright (C) 2026-TODAY AllyRoot Tech (info@allyroottech.com).
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from odoo import api, models

# Context keys
HOLD = 'sale_delivery_extra_hold'    # set while a delivery is validated
FORCE = 'sale_delivery_extra_force'  # set by the manual "Add to Sales Order" button


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.model
    def _is_delivered_extra_vals(self, vals):
        """Values built by sale_stock for a product that was delivered (or
        returned) but is not on the sales order: linked to the move, with a
        delivered quantity and nothing ordered."""
        return (
            'move_ids' in vals
            and 'qty_delivered' in vals
            and not vals.get('product_uom_qty')
            and bool(vals.get('order_id'))
        )

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(HOLD) and not self.env.context.get(FORCE):
            orders = self.env['sale.order'].browse(
                {vals['order_id'] for vals in vals_list if self._is_delivered_extra_vals(vals)})
            held = {order.id for order in orders if not order.company_id.sale_auto_add_delivered_extras}
            # Odoo 18 adds a second line when more of an ordered product is
            # delivered (Odoo 19 adds it to the existing line): that product
            # is on the order, so the standard behaviour is kept.
            ordered = {
                (order.id, product_id)
                for order in orders for product_id in order.order_line.product_id.ids
            }
            vals_list = [
                vals for vals in vals_list
                if not (
                    self._is_delivered_extra_vals(vals)
                    and vals['order_id'] in held
                    and (vals['order_id'], vals.get('product_id')) not in ordered
                )
            ]
        return super().create(vals_list)
