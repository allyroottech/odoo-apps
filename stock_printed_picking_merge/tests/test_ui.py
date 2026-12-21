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
class TestPrintedPickingMergeUi(HttpCase):

    def test_reprint_banner_and_filter(self):
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        warehouse.delivery_steps = 'ship_only'
        product_a = self.env['product.product'].create({'name': 'SPPM Tour A', 'is_storable': True})
        product_b = self.env['product.product'].create({'name': 'SPPM Tour B', 'is_storable': True})
        for product in (product_a, product_b):
            self.env['stock.quant']._update_available_quantity(product, warehouse.lot_stock_id, 10)
        customers = self.env.ref('stock.stock_location_customers')
        partner = self.env['res.partner'].create({'name': 'SPPM Tour Customer'})
        # Odoo 18 takes the transfer's contact from the procurement group.
        reference = self.env['procurement.group'].create({'name': 'SPPM-TOUR', 'partner_id': partner.id})
        Rule = self.env['procurement.group']

        def procure(product):
            Rule.run([Rule.Procurement(
                product, 1, product.uom_id, customers, 'SPPM-TOUR', 'SPPM-TOUR', self.env.company,
                {'warehouse_id': warehouse, 'group_id': reference, 'partner_id': partner.id})])

        procure(product_a)
        picking = self.env['stock.picking'].search([('group_id', 'in', reference.ids)])
        picking.do_print_picking()
        procure(product_b)
        self.assertTrue(picking.lines_added_after_print)
        self.start_tour(f'/odoo/action-stock.action_picking_tree_all/{picking.id}',
                        'stock_printed_picking_merge_tour', login='admin')
