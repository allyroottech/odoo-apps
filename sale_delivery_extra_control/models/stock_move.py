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

from .sale_order_line import FORCE, HOLD


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _action_synch_order(self):
        if self.env.context.get(FORCE):
            return super()._action_synch_order()
        return super(StockMove, self.with_context(**{HOLD: True}))._action_synch_order()

    def _is_sale_delivered_extra(self):
        """Done move of a sales delivery (or customer return) that is not
        linked to any line of the sales order."""
        self.ensure_one()
        if self.state != 'done' or not self.picked or self.sale_line_id:
            return False
        if not self.picking_id.sale_id:
            return False
        outgoing = self.location_dest_id.usage in ('customer', 'transit') and not self.move_dest_ids
        returned = self.location_id.usage == 'customer' and self.to_refund
        return outgoing or returned
