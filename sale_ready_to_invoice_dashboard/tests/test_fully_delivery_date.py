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

from datetime import date

from odoo.fields import Command
from odoo.tests import tagged

from .common import ReadyToInvoiceCommon


@tagged('post_install', '-at_install')
class TestFullyDeliveryDate(ReadyToInvoiceCommon):
    """fully_delivery_date across every delivery flow."""

    def test_single_delivery(self):
        order = self._create_order([(self.product, 3)])
        self.assertEqual(order.delivery_status, 'pending')
        self.assertFalse(order.fully_delivery_date)
        picking = self._validate(order.picking_ids)
        self._set_done_date(picking, '2026-03-10 09:00:00')
        self.assertEqual(order.delivery_status, 'full')
        self.assertEqual(order.fully_delivery_date, date(2026, 3, 10))
        self.assertIn(order, self._pending())

    def test_date_follows_date_done_changes(self):
        order = self._create_order([(self.product, 1)])
        picking = self._validate(order.picking_ids)
        self._set_done_date(picking, '2026-03-10 09:00:00')
        self.assertEqual(order.fully_delivery_date, date(2026, 3, 10))
        self._set_done_date(picking, '2026-03-12 09:00:00')
        self.assertEqual(order.fully_delivery_date, date(2026, 3, 12))
        # stored: searchable in SQL
        self.assertIn(order, self.env['sale.order'].search([('fully_delivery_date', '=', '2026-03-12')]))

    def test_partial_delivery_then_backorder_completed(self):
        order = self._create_order([(self.product, 5)])
        first = self._validate(order.picking_ids, quantity=2, backorder='create')
        self._set_done_date(first, '2026-02-01 08:00:00')
        self.assertEqual(order.delivery_status, 'partial')
        self.assertFalse(order.fully_delivery_date)
        backorder = order.picking_ids.filtered('backorder_id')
        self.assertEqual(len(backorder), 1)
        self._validate(backorder)
        self._set_done_date(backorder, '2026-02-09 08:00:00')
        self.assertEqual(order.delivery_status, 'full')
        self.assertEqual(order.fully_delivery_date, date(2026, 2, 9), "must be the LAST delivery")
        # even if the earlier picking got a later timestamp, max() wins
        self._set_done_date(first, '2026-02-15 08:00:00')
        self.assertEqual(order.fully_delivery_date, date(2026, 2, 15))

    def test_partial_delivery_backorder_cancelled(self):
        order = self._create_order([(self.product, 5)])
        picking = self._validate(order.picking_ids, quantity=2, backorder='cancel')
        self._set_done_date(picking, '2026-02-01 08:00:00')
        self.assertFalse(order.picking_ids.filtered('backorder_id'))
        self.assertEqual(order.delivery_status, 'full', "no-backorder closes the delivery")
        self.assertEqual(order.fully_delivery_date, date(2026, 2, 1))
        self.assertEqual(order.invoice_status, 'to invoice')
        self.assertIn(order, self._pending())

    def test_multi_step_pick_pack_ship(self):
        self.warehouse.delivery_steps = 'pick_pack_ship'
        order = self._create_order([(self.product, 2)])
        dates = iter(['2026-04-01 08:00:00', '2026-04-02 08:00:00', '2026-04-03 08:00:00'])
        steps = 0
        while todo := order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')):
            picking = todo.filtered(lambda p: p.state == 'assigned')[:1] or todo.sorted('id')[:1]
            self._validate(picking)
            self._set_done_date(picking, next(dates))
            steps += 1
            if todo - picking:
                self.assertNotEqual(order.delivery_status, 'full')
                self.assertFalse(order.fully_delivery_date, "internal steps never count as delivered")
            self.assertLess(steps, 4)
        self.assertEqual(steps, 3)
        self.assertEqual(order.delivery_status, 'full')
        # only the final (to customer) step defines the date
        ship = order.picking_ids.filtered(lambda p: p.location_dest_id.usage == 'customer')
        self.assertEqual(len(ship), 1)
        self.assertEqual(order.fully_delivery_date, date(2026, 4, 3))
        self._set_done_date(order.picking_ids - ship, '2026-04-20 08:00:00')
        self.assertEqual(order.fully_delivery_date, date(2026, 4, 3), "pick/pack dates are ignored")

    def test_two_step_pick_ship(self):
        self.warehouse.delivery_steps = 'pick_ship'
        order = self._create_order([(self.product, 1)])
        self._deliver_all(order)
        self.assertEqual(len(order.picking_ids), 2)
        ship = order.picking_ids.filtered(lambda p: p.location_dest_id.usage == 'customer')
        self._set_done_date(ship, '2026-04-05 08:00:00')
        self.assertEqual(order.fully_delivery_date, date(2026, 4, 5))

    def test_partial_return_after_full_delivery_keeps_date(self):
        order = self._create_order([(self.product, 2)])
        picking = self._validate(order.picking_ids)
        self._set_done_date(picking, '2026-05-01 08:00:00')
        ret = self._create_return(picking, quantity=1)
        self._validate(ret)
        self._set_done_date(ret, '2026-05-10 08:00:00')
        self.assertNotEqual(ret.location_dest_id.usage, 'customer')
        self.assertEqual(order.delivery_status, 'full')
        self.assertEqual(order.order_line.qty_delivered, 1)
        self.assertEqual(order.fully_delivery_date, date(2026, 5, 1), "a return is not a delivery")

    def test_full_return_clears_date(self):
        order = self._create_order([(self.product, 2)])
        picking = self._validate(order.picking_ids)
        self._set_done_date(picking, '2026-05-01 08:00:00')
        ret = self._create_return(picking)
        self._validate(ret, quantity=2)
        self.assertEqual(order.order_line.qty_delivered, 0)
        # Odoo 18 still says 'full' here (Odoo 19 says nothing delivered).
        self.assertEqual(order.delivery_status, 'full')
        self.assertFalse(order.fully_delivery_date, "everything came back: nothing delivered")
        self.assertNotIn(order, self._pending())

    def test_service_only_order(self):
        order = self._create_order([(self.service, 1)])
        self.assertFalse(order.picking_ids)
        self.assertFalse(order.delivery_status)
        self.assertFalse(order.fully_delivery_date)
        self.assertEqual(order.invoice_status, 'to invoice')
        self.assertNotIn(order, self._pending(), "service-only orders are not 'delivered'")

    def test_mixed_service_and_storable(self):
        order = self._create_order([(self.service, 1), (self.product, 2)])
        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(order.picking_ids.move_ids.product_id, self.product)
        self.assertEqual(order.delivery_status, 'pending')
        self.assertEqual(order.invoice_status, 'to invoice', "service invoiceable on order")
        self.assertNotIn(order, self._pending())
        self._deliver_all(order, '2026-06-01 10:00:00')
        self.assertEqual(order.delivery_status, 'full')
        self.assertEqual(order.fully_delivery_date, date(2026, 6, 1))
        self.assertIn(order, self._pending())

    def test_cancelled_order(self):
        order = self._create_order([(self.product, 1)])
        order._action_cancel()
        self.assertEqual(order.state, 'cancel')
        self.assertFalse(order.delivery_status)
        self.assertFalse(order.fully_delivery_date)
        self.assertNotIn(order, self._pending())

    def test_quotation_not_confirmed(self):
        order = self._create_order([(self.product, 1)], confirm=False)
        self.assertFalse(order.delivery_status)
        self.assertFalse(order.fully_delivery_date)

    def test_new_line_after_full_delivery_reopens(self):
        order = self._create_order([(self.product, 1)])
        self._deliver_all(order, '2026-06-01 10:00:00')
        self.assertEqual(order.fully_delivery_date, date(2026, 6, 1))
        order.order_line = [Command.create({'product_id': self.product.id, 'product_uom_qty': 1})]
        self.assertNotEqual(order.delivery_status, 'full')
        self.assertFalse(order.fully_delivery_date, "no longer fully delivered")
        self._validate(self._outgoing(order))
        self._set_done_date(order.picking_ids.filtered(lambda p: p.state == 'done').sorted('id')[-1], '2026-06-05 10:00:00')
        self.assertEqual(order.fully_delivery_date, date(2026, 6, 5))

    def test_dropship(self):
        if 'stock_dropshipping' not in self.env['ir.module.module']._installed():
            self.skipTest("stock_dropshipping not installed")
        vendor = self.env['res.partner'].create({'name': 'RTI Vendor'})
        product = self.env['product.product'].create({
            'name': 'RTI Dropship', 'type': 'consu', 'is_storable': True, 'invoice_policy': 'delivery',
            'route_ids': [Command.set(self.env.ref('stock_dropshipping.route_drop_shipping').ids)],
            'seller_ids': [Command.create({'partner_id': vendor.id, 'price': 10})],
        })
        order = self._create_order([(product, 4)])
        purchase = self.env['purchase.order'].search([('partner_id', '=', vendor.id)])
        self.assertEqual(len(purchase), 1)
        purchase.button_confirm()
        dropship = purchase.picking_ids
        self.assertEqual(len(dropship), 1)
        self.assertIn(dropship, order.picking_ids, "dropship picking linked to the SO")
        self.assertEqual(dropship.location_dest_id.usage, 'customer')
        self.assertFalse(order.fully_delivery_date)
        self._validate(dropship)
        self._set_done_date(dropship, '2026-07-01 10:00:00')
        self.assertEqual(order.delivery_status, 'full')
        self.assertEqual(order.fully_delivery_date, date(2026, 7, 1))
        self.assertIn(order, self._pending())
