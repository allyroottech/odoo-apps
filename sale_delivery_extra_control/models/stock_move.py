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

from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _is_sale_delivered_extra(self):
        """Done move of a sales delivery (or customer return) that is not
        linked to any line of the sales order."""
        self.ensure_one()
        if self.state != 'done' or not self.picked or self.sale_line_id:
            return False
        order = self.picking_id.sale_id
        if not order:
            return False
        if self.product_id in order.order_line.product_id:
            return False  # more of an ordered product (see sale.order.line.create)
        outgoing = self.location_dest_id.usage in ('customer', 'transit') and not self.move_dest_ids
        returned = self.location_id.usage == 'customer' and self.to_refund
        return outgoing or returned

    def _sale_extra_line_vals(self, sequence=None):
        """Sales order line values for this delivered extra, built like
        sale_stock does when a delivery is validated (Odoo 18:
        ``stock.picking._action_done``)."""
        self.ensure_one()
        order = self.picking_id.sale_id
        product = self.product_id
        quantity = -self.quantity if self.to_refund else self.quantity
        vals = {
            'move_ids': [(4, self.id, 0)],
            'name': product.with_context(lang=order.partner_id.lang).get_product_multiline_description_sale(),
            'order_id': order.id,
            'product_id': product.id,
            'product_uom_qty': 0,
            'qty_delivered': quantity,
            'product_uom': self.product_uom.id,
        }
        same_product = order.order_line.filtered(lambda line: line.product_id == product)
        if product.invoice_policy == 'delivery':
            if same_product:
                vals['price_unit'] = same_product[0].price_unit
        elif product.invoice_policy == 'order':
            vals['price_unit'] = 0
        if not same_product and sequence is not None:
            vals['sequence'] = sequence
        return vals
