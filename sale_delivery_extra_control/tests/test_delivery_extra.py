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

from odoo.tests import Form, tagged

from .common import DeliveryExtraCase


@tagged('post_install', '-at_install')
class TestDeliveryExtraControl(DeliveryExtraCase):

    def test_setting_off_after_install(self):
        self.assertFalse(self.company.sale_auto_add_delivered_extras)

    def test_extra_product_not_added_to_order(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        extra_move = self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)

        self.assertEqual(order.order_line.product_id, self.product_ordered, "Order is unchanged")
        self.assertFalse(extra_move.sale_line_id)
        self.assertTrue(picking.sale_extra_pending)
        self.assertTrue(order.sale_extra_pending)

        for record in (picking, order):
            note = record.message_ids.filtered(lambda m: 'not on the sales order' in (m.body or ''))
            self.assertEqual(len(note), 1, record)
            self.assertIn('SDEC Extra', note.body)
        activity = order.activity_ids.filtered(lambda a: a.summary == "Check delivered products not on the order")
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.salesperson)

    def test_add_to_sales_order_button(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        extra_move = self._add_delivery_line(picking, self.product_extra, 3)
        self._validate(picking)

        picking.with_user(self.salesperson).action_add_extras_to_sale_order()

        line = order.order_line.filtered(lambda line: line.product_id == self.product_extra)
        self.assertEqual(len(line), 1)
        self.assertEqual(extra_move.sale_line_id, line)
        self.assertEqual(line.product_uom_qty, 0)
        self.assertEqual(line.qty_delivered, 3)
        self.assertEqual(line.qty_to_invoice, 3)
        self.assertFalse(picking.sale_extra_pending)
        self.assertFalse(order.sale_extra_pending)
        self.assertTrue(order.message_ids.filtered(lambda m: 'Added to the sales order' in (m.body or '')))
        self.assertFalse(order.activity_ids.filtered(
            lambda a: a.summary == "Check delivered products not on the order"), "Reminder closed")

        invoice = order._create_invoices()
        self.assertEqual(
            invoice.invoice_line_ids.filtered(lambda line: line.product_id == self.product_extra).quantity, 3)

    def test_button_twice_adds_once(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)
        picking.action_add_extras_to_sale_order()
        picking.action_add_extras_to_sale_order()
        self.assertEqual(len(order.order_line.filtered(lambda line: line.product_id == self.product_extra)), 1)

    def test_button_without_extras_does_nothing(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        self._validate(picking)
        self.assertFalse(picking.sale_extra_pending)
        lines = order.order_line
        picking.action_add_extras_to_sale_order()
        self.assertEqual(order.order_line, lines)

    def test_standard_behaviour_when_setting_on(self):
        self.company.sale_auto_add_delivered_extras = True
        order = self._confirmed_order()
        picking = order.picking_ids
        extra_move = self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)
        line = order.order_line.filtered(lambda line: line.product_id == self.product_extra)
        self.assertEqual(len(line), 1, "Odoo standard: new order line on validation")
        self.assertEqual(extra_move.sale_line_id, line)
        self.assertFalse(picking.sale_extra_pending)
        self.assertFalse(order.activity_ids.filtered(
            lambda a: a.summary == "Check delivered products not on the order"))

    def test_more_of_an_ordered_product_is_standard(self):
        order = self._confirmed_order(qty=2)
        picking = order.picking_ids
        picking.move_ids.product_uom_qty = 5
        self._validate(picking)
        self.assertEqual(len(order.order_line), 1)
        self.assertEqual(order.order_line.qty_delivered, 5)
        self.assertFalse(picking.sale_extra_pending)

    def test_extra_line_of_ordered_product_links_to_its_line(self):
        order = self._confirmed_order(qty=2)
        picking = order.picking_ids
        self._add_delivery_line(picking, self.product_ordered, 1)
        self._validate(picking)
        # Odoo 18 standard: a second line of the same product for the extra unit.
        self.assertEqual(len(order.order_line), 2)
        self.assertEqual(order.order_line.product_id, self.product_ordered)
        self.assertEqual(sum(order.order_line.mapped('qty_delivered')), 3)
        self.assertFalse(picking.sale_extra_pending)
        self.assertFalse(order.activity_ids)

    def test_return_of_extra_product_is_held(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        self._add_delivery_line(picking, self.product_extra, 2)
        self._validate(picking)
        picking.action_add_extras_to_sale_order()
        line = order.order_line.filtered(lambda line: line.product_id == self.product_extra)
        self.assertEqual(line.qty_delivered, 2)

        # A product never ordered nor delivered comes back on a return.
        stray = self.env['product.product'].create({'name': 'SDEC Stray', 'is_storable': True})
        return_wizard = Form(self.env['stock.return.picking'].with_context(
            active_id=picking.id, active_model='stock.picking')).save()
        return_wizard.product_return_moves.quantity = 1
        return_picking = return_wizard._create_return()
        stray_move = self._add_delivery_line(return_picking, stray, 1)
        stray_move.to_refund = True
        self._validate(return_picking)
        self.assertEqual(return_picking.sale_id, order)
        self.assertFalse(order.order_line.filtered(lambda line: line.product_id == stray))
        self.assertTrue(return_picking.sale_extra_pending)

    def test_normal_order_lines_are_never_dropped(self):
        order = self._confirmed_order()
        Line = self.env['sale.order.line'].with_context(sale_delivery_extra_hold=True)
        line = Line.create({'order_id': order.id, 'product_id': self.product_extra.id, 'product_uom_qty': 4})
        self.assertTrue(line.exists())
        self.assertEqual(line.product_uom_qty, 4)

    def test_hold_drops_only_extra_vals(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        Line = self.env['sale.order.line']
        extra = {'order_id': order.id, 'product_id': self.product_extra.id, 'product_uom_qty': 0,
                 'qty_delivered': 1, 'move_ids': [(4, picking.move_ids.id)]}
        normal = {'order_id': order.id, 'product_id': self.product_extra.id, 'product_uom_qty': 1}
        self.assertTrue(Line._is_delivered_extra_vals(extra))
        self.assertFalse(Line._is_delivered_extra_vals(normal))
        created = Line.with_context(sale_delivery_extra_hold=True).create([extra, normal])
        self.assertEqual(len(created), 1)
        self.assertEqual(created.product_uom_qty, 1)

    def test_switch_is_per_company(self):
        company_b = self.env['res.company'].create({'name': 'SDEC Company B'})
        company_b.sale_auto_add_delivered_extras = True
        self.assertFalse(self.company.sale_auto_add_delivered_extras)
        self.env.user.company_ids |= company_b
        env_b = self.env(context=dict(self.env.context, allowed_company_ids=[company_b.id]))
        warehouse_b = env_b['stock.warehouse'].search([('company_id', '=', company_b.id)], limit=1)
        warehouse_b.delivery_steps = 'ship_only'
        for product in (self.product_ordered, self.product_extra):
            env_b['stock.quant']._update_available_quantity(product, warehouse_b.lot_stock_id, 10)
        order = env_b['sale.order'].create({
            'partner_id': self.partner.id,
            'company_id': company_b.id,
            'order_line': [(0, 0, {'product_id': self.product_ordered.id, 'product_uom_qty': 1})],
        })
        order.action_confirm()
        picking = order.picking_ids
        self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)
        self.assertIn(self.product_extra, order.order_line.product_id, "Company B keeps the standard")

    def test_stock_user_without_sales_rights_can_validate(self):
        stock_user = self.env['res.users'].create({
            'name': 'SDEC Warehouse', 'login': 'sdec_warehouse',
            'groups_id': [(6, 0, [self.env.ref('stock.group_stock_user').id])],
        })
        order = self._confirmed_order()
        picking = order.picking_ids.with_user(stock_user)
        self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)
        self.assertTrue(picking.sale_extra_pending)
        self.assertEqual(order.order_line.product_id, self.product_ordered)
        self.assertTrue(order.activity_ids)
        # Odoo 18: a user without an email cannot post, OdooBot writes instead.
        self.assertFalse(stock_user.email)
        note = order.message_ids.filtered(lambda m: 'not on the sales order' in (m.body or ''))
        self.assertEqual(note.author_id, self.env.ref('base.partner_root'))

    def test_order_without_salesperson(self):
        stock_user = self.env['res.users'].create({
            'name': 'SDEC Warehouse 2', 'login': 'sdec_warehouse2',
            'groups_id': [(6, 0, [self.env.ref('stock.group_stock_user').id])],
        })
        order = self._confirmed_order()
        order.user_id = False
        picking = order.picking_ids.with_user(stock_user)
        self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)
        self.assertTrue(order.sale_extra_pending)
        self.assertFalse(order.activity_ids, "Nobody to assign an activity to")
        self.assertTrue(order.message_ids.filtered(lambda m: 'not on the sales order' in (m.body or '')))

    def test_two_step_delivery_extra_on_ship(self):
        self.warehouse.delivery_steps = 'pick_ship'
        order = self._confirmed_order()
        pick = order.picking_ids.filtered(lambda p: p.picking_type_id == self.warehouse.pick_type_id)
        self._validate(pick)
        self.assertFalse(pick.sale_extra_pending)
        ship = order.picking_ids.filtered(lambda p: p.picking_type_id == self.warehouse.out_type_id)
        self.assertEqual(len(ship), 1)
        extra_move = self._add_delivery_line(ship, self.product_extra, 2)
        self._validate(ship)
        self.assertEqual(order.order_line.product_id, self.product_ordered, "Order is unchanged")
        self.assertFalse(extra_move.sale_line_id)
        self.assertTrue(ship.sale_extra_pending)
        self.assertTrue(order.sale_extra_pending)
        ship.action_add_extras_to_sale_order()
        line = order.order_line.filtered(lambda line: line.product_id == self.product_extra)
        self.assertEqual(line.qty_delivered, 2)
        self.assertFalse(order.sale_extra_pending)

    def test_reminder_stays_while_another_delivery_waits(self):
        self.warehouse.delivery_steps = 'ship_only'
        order = self._confirmed_order(qty=4)
        first = order.picking_ids
        self._add_delivery_line(first, self.product_extra, 1)
        first.action_assign()
        for move in first.move_ids:
            move.quantity = 2 if move.product_id == self.product_ordered else 1
            move.picked = True
        result = first.button_validate()
        if isinstance(result, dict) and result.get('res_model'):
            Form.from_action(self.env, result).save().process()
        second = order.picking_ids - first
        other_extra = self.env['product.product'].create({'name': 'SDEC Extra 2', 'is_storable': True})
        self.env['stock.quant']._update_available_quantity(other_extra, self.warehouse.lot_stock_id, 5)
        self._add_delivery_line(second, other_extra, 1)
        self._validate(second)

        def reminders():
            return order.activity_ids.filtered(
                lambda a: a.summary == "Check delivered products not on the order")
        first.action_add_extras_to_sale_order()
        self.assertTrue(order.sale_extra_pending, "The second delivery still has an extra")
        self.assertTrue(reminders(), "Reminder stays open")
        second.action_add_extras_to_sale_order()
        self.assertFalse(order.sale_extra_pending)
        self.assertFalse(reminders())

    def test_partial_delivery_with_backorder(self):
        order = self._confirmed_order(qty=4)
        picking = order.picking_ids
        self._add_delivery_line(picking, self.product_extra, 1)
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = 2 if move.product_id == self.product_ordered else 1
            move.picked = True
        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model'):
            Form.from_action(self.env, result).save().process()
        backorder = order.picking_ids - picking
        self.assertEqual(len(backorder), 1, "Backorder for the 2 remaining units")
        self.assertTrue(picking.sale_extra_pending)
        self.assertFalse(backorder.sale_extra_pending)
        self.assertEqual(order.order_line.product_id, self.product_ordered)
        self._validate(backorder)
        self.assertEqual(order.order_line.qty_delivered, 4)
        self.assertTrue(order.sale_extra_pending, "Still flagged until the extra is reviewed")
        picking.action_add_extras_to_sale_order()
        self.assertFalse(order.sale_extra_pending)
        self.assertEqual(
            order.order_line.filtered(lambda line: line.product_id == self.product_extra).qty_delivered, 1)

    def test_filters(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)
        self.assertIn(picking, self.env['stock.picking'].search([('sale_extra_pending', '=', True)]))
        self.assertIn(order, self.env['sale.order'].search([('sale_extra_pending', '=', True)]))

    def test_settings_form(self):
        with Form(self.env['res.config.settings']) as form:
            self.assertFalse(form.sale_auto_add_delivered_extras)
            form.sale_auto_add_delivered_extras = True
        form.save().execute()
        self.assertTrue(self.company.sale_auto_add_delivered_extras)

    def test_purchase_receipts_unaffected(self):
        if 'purchase.order' not in self.env:
            self.skipTest("purchase_stock is not installed")
        vendor = self.env['res.partner'].create({'name': 'SDEC Vendor'})
        po = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'order_line': [(0, 0, {'product_id': self.product_ordered.id, 'product_qty': 1})],
        })
        po.button_confirm()
        receipt = po.picking_ids
        self._add_delivery_line(receipt, self.product_extra, 1)
        self._validate(receipt)
        # Odoo 18 never adds received extras to the purchase order (19 does):
        # the module leaves receipts alone either way.
        self.assertNotIn(self.product_extra, po.order_line.product_id)
        self.assertFalse(receipt.sale_extra_pending)
        self.assertFalse(receipt.message_ids.filtered(lambda m: 'not on the sales order' in (m.body or '')))
