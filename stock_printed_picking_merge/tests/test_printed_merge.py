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

from unittest.mock import patch

from odoo.tests import Form, TransactionCase, tagged

from odoo.addons.stock_printed_picking_merge.models.stock_move import _without_printed_condition


@tagged('post_install', '-at_install')
class TestPrintedPickingMerge(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.warehouse.delivery_steps = 'ship_only'
        cls.stock = cls.warehouse.lot_stock_id
        cls.customer_loc = cls.env.ref('stock.stock_location_customers')
        cls.partner = cls.env['res.partner'].create({'name': 'SPPM Customer'})
        cls.other_partner = cls.env['res.partner'].create({'name': 'SPPM Other'})
        cls.product_a = cls.env['product.product'].create({
            'name': 'SPPM Product A', 'is_storable': True})
        cls.product_b = cls.env['product.product'].create({
            'name': 'SPPM Product B', 'is_storable': True})
        for product in (cls.product_a, cls.product_b):
            cls.env['stock.quant']._update_available_quantity(product, cls.stock, 100)

    # ------------------------------------------------------------------ helpers
    def _procure(self, reference, product, qty, partner=None, company=None, warehouse=None):
        company = company or self.company
        warehouse = warehouse or self.warehouse
        Rule = self.env['procurement.group'].with_company(company)
        Rule.run([Rule.Procurement(
            product, qty, product.uom_id, self.customer_loc,
            reference.name, reference.name, company,
            {
                'warehouse_id': warehouse,
                'group_id': reference,
                'partner_id': (partner or self.partner).id,
            },
        )])
        return self._pickings(reference)

    def _pickings(self, reference):
        return self.env['stock.picking'].search(
            [('group_id', 'in', reference.ids)], order='id')

    def _reference(self, name):
        return self.env['procurement.group'].create({'name': name})

    def _printed_delivery(self, name='SPPM-1'):
        reference = self._reference(name)
        picking = self._procure(reference, self.product_a, 2)
        self.assertEqual(len(picking), 1)
        picking.do_print_picking()
        self.assertTrue(picking.printed)
        return reference, picking

    # ------------------------------------------------------------- behaviour
    def test_setting_is_on_after_install(self):
        self.assertTrue(self.company.picking_merge_printed)
        self.assertTrue(self.env['res.company'].create({'name': 'SPPM New Co'}).picking_merge_printed)

    def test_standard_behaviour_when_switched_off(self):
        self.company.picking_merge_printed = False
        reference, picking = self._printed_delivery()
        pickings = self._procure(reference, self.product_b, 1)
        self.assertEqual(len(pickings), 2, "Odoo standard: a printed transfer gets no new moves")
        self.assertFalse(picking.lines_added_after_print)
        self.assertEqual(picking.move_ids.product_id, self.product_a)

    def test_new_line_joins_printed_delivery(self):
        reference, picking = self._printed_delivery()
        messages_before = len(picking.message_ids)
        pickings = self._procure(reference, self.product_b, 3)
        self.assertEqual(pickings, picking, "No second delivery is created")
        self.assertEqual(picking.move_ids.product_id, self.product_a | self.product_b)
        self.assertTrue(picking.printed, "The printed flag itself is untouched")
        self.assertTrue(picking.lines_added_after_print)
        self.assertEqual(len(picking.message_ids), messages_before + 1)
        note = picking.message_ids[0]
        self.assertIn('SPPM Product B', note.body)
        self.assertIn('3.0', note.body)
        self.assertEqual(note.subtype_id, self.env.ref('mail.mt_note'))

    def test_same_product_again_joins_printed_delivery(self):
        reference, picking = self._printed_delivery()
        pickings = self._procure(reference, self.product_a, 5)
        self.assertEqual(pickings, picking)
        self.assertEqual(sum(picking.move_ids.mapped('product_uom_qty')), 7)
        self.assertTrue(picking.lines_added_after_print)

    def test_unprinted_delivery_is_standard(self):
        reference = self._reference('SPPM-UNPRINTED')
        picking = self._procure(reference, self.product_a, 2)
        messages_before = len(picking.message_ids)
        self.assertEqual(self._procure(reference, self.product_b, 1), picking)
        self.assertFalse(picking.lines_added_after_print)
        self.assertEqual(len(picking.message_ids), messages_before)

    def test_reprint_clears_flag(self):
        reference, picking = self._printed_delivery()
        self._procure(reference, self.product_b, 1)
        self.assertTrue(picking.lines_added_after_print)
        picking.do_print_picking()
        self.assertFalse(picking.lines_added_after_print)
        self.assertTrue(picking.printed)

    def test_reprint_through_report_clears_flag(self):
        reference, picking = self._printed_delivery()
        self._procure(reference, self.product_b, 1)
        self.assertEqual(picking.state, 'assigned')
        # Mock only the PDF engine: stock's own override (which marks the
        # transfer as printed) still runs on top of it.
        with patch('odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf',
                   return_value=(b'%PDF-', 'pdf')):
            self.env['ir.actions.report']._render_qweb_pdf('stock.action_report_picking', picking.ids)
        self.assertFalse(picking.lines_added_after_print)

    def test_done_delivery_never_gets_new_lines(self):
        reference, picking = self._printed_delivery()
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        pickings = self._procure(reference, self.product_b, 1)
        self.assertEqual(len(pickings), 2)
        self.assertFalse(picking.lines_added_after_print)
        new = pickings - picking
        self.assertEqual(new.move_ids.product_id, self.product_b)
        self.assertFalse(new.lines_added_after_print)

    def test_cancelled_delivery_never_gets_new_lines(self):
        reference, picking = self._printed_delivery()
        picking.action_cancel()
        pickings = self._procure(reference, self.product_b, 1)
        self.assertEqual(len(pickings), 2)
        self.assertEqual(picking.state, 'cancel')
        self.assertFalse(picking.lines_added_after_print)

    def test_other_partner_same_group_like_unprinted(self):
        """Odoo 18 groups the moves of one procurement group in one transfer
        whatever the partner: a printed transfer behaves like an unprinted one."""
        reference, picking = self._printed_delivery()
        pickings = self._procure(reference, self.product_b, 1, partner=self.other_partner)
        self.assertEqual(pickings, picking)
        self.company.picking_merge_printed = False
        unprinted_ref = self._reference('SPPM-UNPRINTED')
        first = self._procure(unprinted_ref, self.product_a, 1)
        self.assertEqual(self._procure(unprinted_ref, self.product_b, 1, partner=self.other_partner), first)

    def test_other_order_gets_own_delivery(self):
        _reference, picking = self._printed_delivery()
        other = self._procure(self._reference('SPPM-OTHER'), self.product_b, 1)
        self.assertNotEqual(other, picking)
        self.assertFalse(picking.lines_added_after_print)

    def test_switch_is_per_company(self):
        company_b = self.env['res.company'].create({'name': 'SPPM Company B'})
        self.env.user.company_ids |= company_b
        company_b.picking_merge_printed = False
        warehouse_b = self.env['stock.warehouse'].search([('company_id', '=', company_b.id)], limit=1)
        warehouse_b.delivery_steps = 'ship_only'
        for product in (self.product_a, self.product_b):
            self.env['stock.quant'].with_company(company_b)._update_available_quantity(
                product, warehouse_b.lot_stock_id, 10)
        ref_b = self._reference('SPPM-B')
        picking_b = self._procure(ref_b, self.product_a, 1, company=company_b, warehouse=warehouse_b)
        picking_b.do_print_picking()
        self.assertEqual(
            len(self._procure(ref_b, self.product_b, 1, company=company_b, warehouse=warehouse_b)), 2)
        # Company A (switch on) still merges.
        reference, picking = self._printed_delivery()
        self.assertEqual(self._procure(reference, self.product_b, 1), picking)

    def test_flag_not_copied(self):
        reference, picking = self._printed_delivery()
        self._procure(reference, self.product_b, 1)
        self.assertFalse(picking.copy().lines_added_after_print)

    def test_multi_step_pick_joins_printed_pick(self):
        self.warehouse.delivery_steps = 'pick_ship'
        reference = self._reference('SPPM-2STEP')
        pickings = self._procure(reference, self.product_a, 2)
        pick = pickings.filtered(lambda p: p.picking_type_id == self.warehouse.pick_type_id)
        self.assertEqual(len(pick), 1)
        pick.do_print_picking()
        pickings = self._procure(reference, self.product_b, 1)
        picks = pickings.filtered(lambda p: p.picking_type_id == self.warehouse.pick_type_id)
        self.assertEqual(picks, pick, "No second pick transfer")
        self.assertEqual(pick.move_ids.product_id, self.product_a | self.product_b)
        self.assertTrue(pick.lines_added_after_print)

    def test_settings_form(self):
        with Form(self.env['res.config.settings']) as form:
            self.assertTrue(form.picking_merge_printed)
            form.picking_merge_printed = False
        form.save().execute()
        self.assertFalse(self.company.picking_merge_printed)

    def test_changed_after_printing_filter(self):
        reference, picking = self._printed_delivery()
        self._procure(reference, self.product_b, 1)
        found = self.env['stock.picking'].search([
            ('lines_added_after_print', '=', True), ('state', 'not in', ('done', 'cancel'))])
        self.assertIn(picking, found)

    # ------------------------------------------------------------ domain helper
    def test_helper_list_domain_keeps_arity(self):
        domain = ['|', ('printed', '=', False), ('name', '=', 'x'), ('state', '=', 'draft')]
        result = _without_printed_condition(domain)
        self.assertEqual(len(result), len(domain))
        self.assertEqual(result[1], ('printed', 'in', [True, False]))
        self.assertEqual(result[2:], domain[2:])
        # The result is still a valid domain.
        self.env['stock.picking'].search(result)

    def test_helper_leaves_unrelated_domain_alone(self):
        domain = [('state', '=', 'draft')]
        self.assertEqual(_without_printed_condition(domain), domain)


@tagged('post_install', '-at_install')
class TestPrintedPickingMergeSale(TransactionCase):
    """Real sales flow; runs only where sale_stock is installed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'sale.order' not in cls.env or 'sale_id' not in cls.env['stock.picking']._fields:
            cls.skipTest(cls, "sale_stock is not installed")
        cls.partner = cls.env['res.partner'].create({'name': 'SPPM Sale Customer'})
        cls.product_a = cls.env['product.product'].create({
            'name': 'SPPM Sale A', 'is_storable': True, 'list_price': 10})
        cls.product_b = cls.env['product.product'].create({
            'name': 'SPPM Sale B', 'is_storable': True, 'list_price': 20})
        warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        warehouse.delivery_steps = 'ship_only'
        for product in (cls.product_a, cls.product_b):
            cls.env['stock.quant']._update_available_quantity(product, warehouse.lot_stock_id, 50)

    def _order(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product_a.id, 'product_uom_qty': 2})],
        })
        order.action_confirm()
        self.assertEqual(len(order.picking_ids), 1)
        order.picking_ids.do_print_picking()
        return order

    def test_added_sale_line_joins_printed_delivery(self):
        order = self._order()
        delivery = order.picking_ids
        order.write({'order_line': [(0, 0, {'product_id': self.product_b.id, 'product_uom_qty': 1})]})
        self.assertEqual(order.picking_ids, delivery)
        self.assertEqual(delivery.move_ids.product_id, self.product_a | self.product_b)
        self.assertTrue(delivery.lines_added_after_print)

    def test_increased_quantity_joins_printed_delivery(self):
        order = self._order()
        delivery = order.picking_ids
        order.order_line.product_uom_qty = 5
        self.assertEqual(order.picking_ids, delivery)
        self.assertEqual(sum(delivery.move_ids.mapped('product_uom_qty')), 5)
        self.assertTrue(delivery.lines_added_after_print)

    def test_switched_off_gives_second_delivery(self):
        self.env.company.picking_merge_printed = False
        order = self._order()
        order.write({'order_line': [(0, 0, {'product_id': self.product_b.id, 'product_uom_qty': 1})]})
        self.assertEqual(len(order.picking_ids), 2)
