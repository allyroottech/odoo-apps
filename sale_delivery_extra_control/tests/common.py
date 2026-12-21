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

from odoo.tests import Form, TransactionCase


class DeliveryExtraCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.warehouse.delivery_steps = 'ship_only'
        cls.salesperson = cls.env['res.users'].create({
            'name': 'SDEC Salesperson',
            'login': 'sdec_salesperson',
            'email': 'sdec.salesperson@example.com',
            'groups_id': [(6, 0, [
                cls.env.ref('sales_team.group_sale_salesman').id,
                cls.env.ref('stock.group_stock_user').id,
            ])],
        })
        cls.partner = cls.env['res.partner'].create({'name': 'SDEC Customer'})
        cls.product_ordered = cls.env['product.product'].create({
            'name': 'SDEC Ordered', 'is_storable': True, 'list_price': 10.0,
            'invoice_policy': 'delivery'})
        cls.product_extra = cls.env['product.product'].create({
            'name': 'SDEC Extra', 'is_storable': True, 'list_price': 25.0,
            'invoice_policy': 'delivery'})
        for product in (cls.product_ordered, cls.product_extra):
            cls.env['stock.quant']._update_available_quantity(product, cls.warehouse.lot_stock_id, 100)

    def _confirmed_order(self, qty=2):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': self.salesperson.id,
            'order_line': [(0, 0, {'product_id': self.product_ordered.id, 'product_uom_qty': qty})],
        })
        order.action_confirm()
        return order

    def _add_delivery_line(self, picking, product, qty):
        """Add a line to the delivery's operations, as a warehouse user does."""
        with Form(picking) as form:
            with form.move_ids_without_package.new() as line:
                line.product_id = product
                line.product_uom_qty = qty
        move = picking.move_ids.filtered(lambda m: m.product_id == product and not m.sale_line_id)[-1:]
        return move

    def _validate(self, picking):
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model'):
            wizard = Form.from_action(self.env, result).save()
            wizard.process()
        self.assertEqual(picking.state, 'done')
        return picking
