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

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestBulkUpdateTour(HttpCase):

    def test_bulk_update_main_flow(self):
        admin = self.env.ref('base.user_admin')
        admin.groups_id += self.env.ref('sale_order_line_bulk_operations.group_bulk_operations_manager')
        product = self.env['product.product'].create({'name': 'Bulk Tour Product', 'list_price': 100.0})
        partner = self.env['res.partner'].create({'name': 'Bulk Tour Customer'})
        orders = self.env['sale.order'].create([{
            'partner_id': partner.id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 1.0})],
        } for _i in range(2)])
        action = self.env.ref('sale_order_line_bulk_operations.action_sale_order_line_bulk_ops')
        # Keep the list limited to the tour's own data.
        action.domain = [('display_type', '=', False), ('product_id', '=', product.id)]

        self.start_tour(f'/odoo/action-{action.id}', 'sale_order_line_bulk_update_tour', login='admin')

        lines = orders.order_line
        self.assertEqual(lines.mapped('price_unit'), [150.0, 150.0])
        operation = self.env['sale.order.line.bulk.operation'].search([], limit=1)
        self.assertEqual(operation.state, 'completed')
        self.assertEqual(operation.applied_line_count, 2)
