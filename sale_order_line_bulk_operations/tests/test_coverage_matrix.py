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

import time

from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import BulkOperationsCommon


class _ApplyMixin:

    def _run(self, lines, field_name, user=None, **values):
        wizard = self._wizard(lines, field_name, user=user, **values)
        wizard.action_preview()
        wizard.action_apply()
        lines.invalidate_recordset()
        return wizard


@tagged('post_install', '-at_install')
class TestBulkOperationMatrix(_ApplyMixin, BulkOperationsCommon):
    """Every field x every operation, plus negative/zero/rounding edge cases."""

    def setUp(self):
        super().setUp()
        self.order = self._create_order()
        self.line = self._create_line(self.order, self.product_a, qty=10.0, price=100.0, discount=10.0)
        self.line.name = 'Base'

    def _numeric(self, field_name, prefix, operation, value):
        self._run(self.line, field_name, **{
            f'{prefix}_operation_type': operation, f'{prefix}_value': value})
        return self.line[field_name]

    def test_every_numeric_field_and_operation(self):
        cases = [
            ('price_unit', 'price', 'set', 150.0, 150.0),
            ('price_unit', 'price', 'increase_percent', 10.0, 110.0),
            ('price_unit', 'price', 'decrease_percent', 25.0, 75.0),
            ('price_unit', 'price', 'increase_fixed', 7.5, 107.5),
            ('price_unit', 'price', 'decrease_fixed', 7.5, 92.5),
            ('discount', 'discount', 'set', 15.0, 15.0),
            ('discount', 'discount', 'increase_fixed', 5.0, 15.0),
            ('discount', 'discount', 'decrease_fixed', 5.0, 5.0),
            ('product_uom_qty', 'quantity', 'set', 3.0, 3.0),
            ('product_uom_qty', 'quantity', 'increase_fixed', 2.5, 12.5),
            ('product_uom_qty', 'quantity', 'decrease_fixed', 4.0, 6.0),
        ]
        for field_name, prefix, operation, value, expected in cases:
            with self.subTest(field=field_name, operation=operation):
                self.line.write({'price_unit': 100.0, 'discount': 10.0, 'product_uom_qty': 10.0})
                self.assertAlmostEqual(self._numeric(field_name, prefix, operation, value), expected)

    def test_every_description_operation(self):
        for operation, expected in (('replace', 'New'), ('append', 'Base New'), ('prepend', 'NewBase')):
            with self.subTest(operation=operation):
                self.line.name = 'Base'
                text = ' New' if operation == 'append' else 'New'
                self._run(self.line, 'name', description_operation_type=operation, description_value=text)
                self.assertEqual(self.line.name, expected)

    def test_append_to_default_description(self):
        # In v19 `name` is required and defaults to the product's sale description
        # (product name included), so append/prepend extend that text.
        line = self._create_line(self.order, self.product_b)
        default = line.name
        self.assertTrue(default.startswith(self.product_b.display_name))
        self._run(line, 'name', description_operation_type='append', description_value=' Extra')
        self.assertEqual(line.name, default + ' Extra')

    def test_empty_description_is_impossible(self):
        # v19 difference with v20: an empty description cannot be stored at all,
        # so the wizard never meets one (v20 can, `label` holds the product name).
        self.assertTrue(self.env['sale.order.line']._fields['name'].required)

    def test_negative_input_values(self):
        self.assertEqual(self._numeric('price_unit', 'price', 'set', -5.0), -5.0)
        self.line.price_unit = 100.0
        self.assertEqual(self._numeric('price_unit', 'price', 'increase_fixed', -20.0), 80.0)
        self.assertEqual(self._numeric('product_uom_qty', 'quantity', 'increase_fixed', -4.0), 6.0)

    def test_negative_resulting_price_is_warned_not_blocked(self):
        wizard = self._wizard(self.line, 'price_unit', price_operation_type='decrease_percent', price_value=150.0)
        wizard.action_preview()
        self.assertEqual(wizard.eligible_line_count, 1)
        self.assertIn('negative', wizard.warning_message)
        wizard.action_apply()
        self.assertEqual(self.line.price_unit, -50.0)

    def test_zero_result_is_allowed_but_zero_input_is_rejected(self):
        self.assertEqual(self._numeric('product_uom_qty', 'quantity', 'decrease_fixed', 10.0), 0.0)
        self.assertEqual(self._numeric('price_unit', 'price', 'decrease_percent', 100.0), 0.0)
        for field_name, prefix in (('price_unit', 'price'), ('discount', 'discount'),
                                   ('product_uom_qty', 'quantity')):
            with self.subTest(field=field_name), self.assertRaises(UserError):
                self._wizard(self.line, field_name, **{
                    f'{prefix}_operation_type': 'set', f'{prefix}_value': 0.0}).action_preview()

    def test_negative_resulting_quantity_is_blocked(self):
        wizard = self._wizard(self.line, 'product_uom_qty', quantity_operation_type='decrease_fixed',
                              quantity_value=11.0)
        wizard.action_preview()
        self.assertEqual(wizard.eligible_line_count, 0)
        self.assertIn('negative', wizard.preview_line_ids.skip_reason)
        with self.assertRaises(UserError):
            wizard.action_apply()
        self.assertEqual(self.line.product_uom_qty, 10.0)

    def test_discount_outside_0_100_is_warned(self):
        for operation, value, expected in (('increase_fixed', 95.0, 105.0), ('decrease_fixed', 15.0, -5.0)):
            with self.subTest(operation=operation):
                self.line.discount = 10.0
                wizard = self._wizard(self.line, 'discount', discount_operation_type=operation,
                                      discount_value=value)
                wizard.action_preview()
                self.assertIn('0-100%', wizard.warning_message)
                wizard.action_apply()
                self.line.invalidate_recordset()
                self.assertAlmostEqual(self.line.discount, expected)

    def test_rounding_uses_decimal_precisions(self):
        dp = self.env['decimal.precision']
        price_digits = dp.precision_get('Product Price')
        qty_digits = dp.precision_get('Product Unit')
        disc_digits = dp.precision_get('Discount')

        self.line.price_unit = 10.0
        price = self._numeric('price_unit', 'price', 'increase_percent', 33.33333)
        self.assertEqual(price, round(10.0 * 1.3333333, price_digits))

        qty = self._numeric('product_uom_qty', 'quantity', 'increase_fixed', 1 / 3)
        self.assertEqual(qty, round(10.0 + 1 / 3, qty_digits))

        discount = self._numeric('discount', 'discount', 'increase_fixed', 1 / 3)
        self.assertEqual(discount, round(10.0 + 1 / 3, disc_digits))

    def test_preview_matches_applied_values(self):
        line2 = self._create_line(self.order, self.product_b, price=33.33)
        wizard = self._wizard(self.line | line2, 'price_unit', price_operation_type='increase_percent',
                              price_value=12.5)
        wizard.action_preview()
        preview = {p.sale_order_line_id.id: p.new_value_numeric for p in wizard.preview_line_ids}
        wizard.action_apply()
        for line in self.line | line2:
            self.assertAlmostEqual(line.price_unit, preview[line.id])


@tagged('post_install', '-at_install')
class TestBulkSpecialLines(_ApplyMixin, BulkOperationsCommon):

    def test_section_subsection_and_note_lines_are_never_targeted(self):
        order = self._create_order()
        line = self._create_line(order, self.product_a, price=100.0)
        specials = self.env['sale.order.line'].create([
            {'order_id': order.id, 'display_type': kind, 'name': kind}
            for kind in ('line_section', 'line_subsection', 'line_note')
        ])
        wizard = self._run(line | specials, 'name', description_operation_type='append',
                           description_value='!')
        self.assertEqual(wizard.operation_id.applied_line_count, 1)
        self.assertEqual(line.name[-1], '!')
        for special in specials:
            self.assertEqual(special.name, special.display_type)
        # Filters never re-introduce them either.
        wizard = self._wizard(line | specials, 'price_unit', price_operation_type='set', price_value=1.0)
        wizard.action_apply_filters()
        self.assertEqual(wizard.line_ids, line)

    def test_productless_line_can_be_updated(self):
        # The v19 order form asks for a product, but product-less lines still
        # reach the database through the ORM (imports, RPC): the
        # accountable-fields CHECK does not catch them because is_downpayment
        # is left NULL. The wizard must handle them.
        order = self._create_order()
        line = self.env['sale.order.line'].create({
            'order_id': order.id, 'name': 'Free text', 'price_unit': 40.0, 'product_uom_qty': 2.0})
        self.env.flush_all()
        self.assertFalse(line.product_id)
        self._run(line, 'price_unit', price_operation_type='increase_percent', price_value=50.0)
        self.assertEqual(line.price_unit, 60.0)
        self.assertEqual(line.price_subtotal, 120.0)

    def test_downpayment_line_on_quotation_is_currently_targeted(self):
        """Documents current behaviour: the module does not special-case down-payment
        lines; they can only sit on an editable quotation after cancel + reset to draft."""
        order = self._create_order()
        line = self._create_line(order, self.product_a, price=100.0)
        dp_line = self.env['sale.order.line'].create({
            'order_id': order.id, 'name': 'Down payment', 'is_downpayment': True,
            'price_unit': 0.0, 'product_uom_qty': 0.0})
        wizard = self._wizard(line | dp_line, 'price_unit', price_operation_type='set', price_value=5.0)
        wizard.action_preview()
        self.assertEqual(wizard.line_count, 2)


@tagged('post_install', '-at_install')
class TestBulkPricingInteraction(_ApplyMixin, BulkOperationsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tax_group = cls.env['account.tax.group'].create({
            'name': 'Bulk Ops VAT', 'company_id': cls.company_a.id})
        cls.tax = cls.env['account.tax'].create({
            'name': 'Bulk Ops 15%', 'amount': 15.0, 'amount_type': 'percent', 'type_tax_use': 'sale',
            'company_id': cls.company_a.id, 'tax_group_id': tax_group.id,
            'country_id': cls.env.ref('base.us').id})
        cls.env.user.group_ids += cls.env.ref('product.group_product_pricelist')
        cls.pricelist = cls.env['product.pricelist'].create({
            'name': 'Bulk Ops tiered',
            'item_ids': [Command.create({
                'applied_on': '0_product_variant', 'product_id': cls.product_a.id,
                'compute_price': 'fixed', 'fixed_price': 800.0, 'min_quantity': 10.0})],
        })

    def test_taxes_and_totals_recomputed(self):
        order = self._create_order()
        line = self._create_line(order, self.product_a, qty=2.0, price=100.0)
        line.tax_ids = self.tax
        self.assertAlmostEqual(order.amount_total, 230.0)
        self._run(line, 'price_unit', price_operation_type='set', price_value=200.0)
        self.assertAlmostEqual(order.amount_untaxed, 400.0)
        self.assertAlmostEqual(order.amount_tax, 60.0)
        self.assertAlmostEqual(order.amount_total, 460.0)
        self._run(line, 'discount', discount_operation_type='set', discount_value=50.0)
        self.assertAlmostEqual(order.amount_total, 230.0)
        self._run(line, 'product_uom_qty', quantity_operation_type='increase_fixed', quantity_value=2.0)
        self.assertAlmostEqual(order.amount_total, 460.0)

    def _pricelist_order_line(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'pricelist_id': self.pricelist.id})
        line = self.env['sale.order.line'].create({
            'order_id': order.id, 'product_id': self.product_a.id, 'product_uom_qty': 1.0})
        self.assertEqual(line.price_unit, 1000.0)
        return order, line

    def test_pricelist_recompute_sanity(self):
        # Control: without a bulk price, raising the quantity triggers the tier price.
        _order, line = self._pricelist_order_line()
        self._run(line, 'product_uom_qty', quantity_operation_type='set', quantity_value=10.0)
        self.assertEqual(line.price_unit, 800.0)

    def test_bulk_price_survives_later_quantity_change(self):
        _order, line = self._pricelist_order_line()
        self._run(line, 'price_unit', price_operation_type='set', price_value=1234.0)
        # Bulk qty change crossing the pricelist tier...
        self._run(line, 'product_uom_qty', quantity_operation_type='set', quantity_value=20.0)
        self.assertEqual(line.price_unit, 1234.0, 'Bulk price must be kept as a manual price')
        # ...and a manual qty change too.
        line.product_uom_qty = 30.0
        self.assertEqual(line.price_unit, 1234.0)

    def test_pricelist_discount_warning(self):
        order, line = self._pricelist_order_line()
        self.assertTrue(order.pricelist_id)
        wizard = self._wizard(line, 'discount', discount_operation_type='set', discount_value=5.0)
        wizard.action_preview()
        self.assertIn('pricelist', wizard.warning_message)

    def test_foreign_currency_order(self):
        eur = self.env.ref('base.EUR')
        eur.active = True
        pricelist = self.env['product.pricelist'].create({'name': 'Bulk EUR', 'currency_id': eur.id})
        order = self.env['sale.order'].create({'partner_id': self.partner.id, 'pricelist_id': pricelist.id})
        line = self._create_line(order, self.product_a, qty=3.0, price=10.0)
        self.assertEqual(order.currency_id, eur)
        self._run(line, 'price_unit', price_operation_type='increase_fixed', price_value=2.5)
        self.assertEqual(line.price_unit, 12.5, 'Amounts are in the order currency, not converted')
        self.assertEqual(line.currency_id, eur)
        self.assertAlmostEqual(order.amount_untaxed, 37.5)


@tagged('post_install', '-at_install')
class TestBulkOrderStates(_ApplyMixin, BulkOperationsCommon):

    def test_mixed_states_in_one_run(self):
        orders = {state: self._create_order() for state in ('draft', 'sent', 'sale', 'cancel', 'locked')}
        lines = {state: self._create_line(order, self.product_a, price=100.0) for state, order in orders.items()}
        orders['sent'].state = 'sent'
        orders['sale'].action_confirm()
        orders['cancel'].action_cancel()
        orders['locked'].action_confirm()
        orders['locked'].action_lock()
        all_lines = self.env['sale.order.line'].union(*lines.values())
        wizard = self._run(all_lines, 'price_unit', price_operation_type='set', price_value=50.0)
        op = wizard.operation_id
        self.assertEqual((op.line_count, op.applied_line_count, op.skipped_line_count), (5, 2, 3))
        for state, line in lines.items():
            self.assertEqual(line.price_unit, 50.0 if state in ('draft', 'sent') else 100.0, state)

    def test_locked_quotation_is_skipped(self):
        order = self._create_order()
        line = self._create_line(order, self.product_a, price=100.0)
        order.locked = True
        wizard = self._wizard(line, 'price_unit', price_operation_type='set', price_value=5.0)
        wizard.action_preview()
        self.assertEqual(wizard.eligible_line_count, 0)

    def test_order_button_per_state(self):
        order = self._create_order()
        self._create_line(order, self.product_a)
        order.action_bulk_update_lines()
        order.state = 'sent'
        order.action_bulk_update_lines()
        order.action_confirm()
        with self.assertRaises(UserError):
            order.action_bulk_update_lines()
        order.action_lock()
        with self.assertRaises(UserError):
            order.action_bulk_update_lines()
        cancelled = self._create_order()
        self._create_line(cancelled, self.product_a)
        cancelled.action_cancel()
        with self.assertRaises(UserError):
            cancelled.action_bulk_update_lines()

    def _arch_button(self, model, view_xmlid, button_xpath, user):
        view = self.env.ref(view_xmlid)
        arch = self.env[model].with_user(user).get_views([(view.id, view.type)])['views'][view.type]['arch']
        return etree.fromstring(arch).xpath(button_xpath)

    def test_quotation_button_in_form_view(self):
        xpath = "//header/button[@name='action_bulk_update_lines']"
        buttons = self._arch_button('sale.order', 'sale.view_order_form', xpath, self.salesman)
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].get('invisible'),
                         "locked or state not in ('draft', 'sent') or not order_line")
        self.assertFalse(self._arch_button('sale.order', 'sale.view_order_form', xpath, self.outsider),
                         'Users without the bulk group must not see the button')
        stat = self._arch_button('sale.order', 'sale.view_order_form',
                                 "//button[@name='action_view_bulk_operations']", self.salesman)
        self.assertEqual(stat[0].get('icon'), 'fa-exchange')

    def test_list_view_header_button(self):
        action = self.env.ref('sale_order_line_bulk_operations.action_sale_order_line_bulk_update_wizard')
        xpath = f"//list/header/button[@name='{action.id}'][@type='action']"
        view = 'sale_order_line_bulk_operations.view_sale_order_line_bulk_ops_list'
        buttons = self._arch_button('sale.order.line', view, xpath, self.salesman)
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].get('display'), 'always')
        self.assertFalse(self._arch_button('sale.order.line', view, xpath, self.outsider))


@tagged('post_install', '-at_install')
class TestBulkUndoMatrix(_ApplyMixin, BulkOperationsCommon):

    def setUp(self):
        super().setUp()
        # Operations are stamped with the performer's current company; run as company A
        # so the (company A/B) manager is allowed to undo them.
        self.env = self.env(context=dict(self.env.context, allowed_company_ids=[self.company_a.id]))
        self.order = self._create_order()
        self.line = self._create_line(self.order, self.product_a, qty=4.0, price=100.0, discount=5.0)
        self.line.name = 'Original'

    def _undo(self, wizard):
        wizard.operation_id.with_user(self.manager).action_undo()
        self.line.invalidate_recordset()
        return wizard.operation_id

    def test_undo_every_field(self):
        cases = [
            ('price_unit', dict(price_operation_type='increase_percent', price_value=10.0), 100.0),
            ('discount', dict(discount_operation_type='set', discount_value=20.0), 5.0),
            ('product_uom_qty', dict(quantity_operation_type='increase_fixed', quantity_value=3.0), 4.0),
            ('name', dict(description_operation_type='prepend', description_value='X '), 'Original'),
        ]
        for field_name, values, original in cases:
            with self.subTest(field=field_name):
                wizard = self._run(self.line, field_name, **values)
                self.assertNotEqual(self.line[field_name], original)
                op = self._undo(wizard)
                self.assertEqual(self.line[field_name], original)
                self.assertEqual(op.state, 'reverted')

    def test_undo_twice_on_fully_reverted_operation_raises(self):
        wizard = self._run(self.line, 'price_unit', price_operation_type='set', price_value=1.0)
        self._undo(wizard)
        with self.assertRaises(UserError):
            self._undo(wizard)

    def test_undo_skips_deleted_line(self):
        line2 = self._create_line(self.order, self.product_b, price=10.0)
        wizard = self._run(self.line | line2, 'price_unit', price_operation_type='set', price_value=1.0)
        line2.unlink()
        op = self._undo(wizard)
        self.assertEqual(op.state, 'partially_reverted')
        skipped = op.operation_line_ids.filtered(lambda l: not l.reverted)
        self.assertIn('no longer exists', skipped.skip_reason)
        self.assertEqual(self.line.price_unit, 100.0)

    def test_undo_skips_order_confirmed_afterwards(self):
        wizard = self._run(self.line, 'price_unit', price_operation_type='set', price_value=1.0)
        self.order.action_confirm()
        op = self._undo(wizard)
        self.assertEqual(op.state, 'completed')
        self.assertEqual(self.line.price_unit, 1.0)

    def test_undo_of_partially_applied_operation(self):
        confirmed = self._create_order()
        other = self._create_line(confirmed, self.product_b, price=10.0)
        confirmed.action_confirm()
        wizard = self._run(self.line | other, 'price_unit', price_operation_type='set', price_value=1.0)
        self.assertEqual(wizard.operation_id.skipped_line_count, 1)
        self.assertEqual(len(wizard.operation_id.operation_line_ids), 1)
        op = self._undo(wizard)
        self.assertEqual(op.state, 'reverted')
        self.assertEqual(self.line.price_unit, 100.0)
        self.assertEqual(other.price_unit, 10.0)

    def test_undo_after_manual_edit_then_resume_after_restoring(self):
        wizard = self._run(self.line, 'price_unit', price_operation_type='set', price_value=1.0)
        self.line.price_unit = 2.0
        op = self._undo(wizard)
        self.assertEqual(op.state, 'completed')
        self.assertIn('changed after', op.operation_line_ids.skip_reason)
        # Edit is reverted manually back to the bulk value: undo becomes possible again.
        self.line.price_unit = 1.0
        op = self._undo(wizard)
        self.assertEqual(op.state, 'reverted')
        self.assertFalse(op.operation_line_ids.skip_reason)

    def test_stacked_operations_undo_in_reverse_order(self):
        w1 = self._run(self.line, 'price_unit', price_operation_type='set', price_value=200.0)
        w2 = self._run(self.line, 'price_unit', price_operation_type='set', price_value=300.0)
        # Undoing the older one first is refused for that line (value changed since).
        self._undo(w1)
        self.assertEqual(self.line.price_unit, 300.0)
        self._undo(w2)
        self.assertEqual(self.line.price_unit, 200.0)
        self._undo(w1)
        self.assertEqual(self.line.price_unit, 100.0)


@tagged('post_install', '-at_install')
class TestBulkAccess(_ApplyMixin, BulkOperationsCommon):

    def _salesman_operation(self):
        order = self._create_order(user=self.salesman)
        line = self.env['sale.order.line'].with_user(self.salesman).create({
            'order_id': order.id, 'product_id': self.product_a.id, 'price_unit': 10.0})
        return self._run(line, 'price_unit', user=self.salesman,
                         price_operation_type='set', price_value=11.0).operation_id

    def test_user_cannot_write_or_delete_history(self):
        op = self._salesman_operation().with_user(self.salesman)
        with self.assertRaises(AccessError):
            op.write({'state': 'reverted'})
        with self.assertRaises(AccessError):
            op.operation_line_ids.write({'reverted': True})
        with self.assertRaises(AccessError):
            op.unlink()

    def test_manager_cannot_delete_history(self):
        op = self._salesman_operation().with_user(self.manager)
        op.read(['name'])
        with self.assertRaises(AccessError):
            op.unlink()

    def test_user_sees_own_operation_lines_only(self):
        op = self._salesman_operation()
        other_user = self.salesman.copy({'login': 'bulk_ops_salesman_2'})
        lines = self.env['sale.order.line.bulk.operation.line'].with_user(other_user).search(
            [('operation_id', '=', op.id)])
        self.assertFalse(lines)
        lines = self.env['sale.order.line.bulk.operation.line'].with_user(self.manager).search(
            [('operation_id', '=', op.id)])
        self.assertEqual(len(lines), 1)

    def test_history_records_user_company_and_sequence(self):
        op = self._salesman_operation()
        self.assertEqual(op.user_id, self.salesman)
        self.assertEqual(op.company_id, self.company_a)
        self.assertTrue(op.name.startswith('BULK/'))
        op2 = self._salesman_operation()
        self.assertGreater(op2.name, op.name)

    def test_company_a_user_cannot_touch_company_b_lines(self):
        user_a = self.env['res.users'].create({
            'name': 'Bulk Ops Company A Only', 'login': 'bulk_ops_a_only',
            'group_ids': [Command.set([self.sale_manager_group.id, self.bulk_manager_group.id])],
            'company_id': self.company_a.id, 'company_ids': [Command.set([self.company_a.id])],
        })
        order_b = self._create_order(company=self.company_b)
        line_b = self._create_line(order_b, self.product_a, price=100.0)
        with self.assertRaises(AccessError):
            wizard = self._wizard(line_b, 'price_unit', user=user_a, price_operation_type='set',
                                  price_value=1.0)
            wizard.action_preview()
            wizard.action_apply()
        line_b.invalidate_recordset()
        self.assertEqual(line_b.price_unit, 100.0)

    def test_own_documents_salesman_cannot_touch_colleague_lines(self):
        colleague_order = self._create_order(user=self.manager)
        colleague_order.user_id = self.manager
        line = self._create_line(colleague_order, self.product_a, price=100.0)
        with self.assertRaises(AccessError):
            wizard = self._wizard(line, 'price_unit', user=self.salesman, price_operation_type='set',
                                  price_value=1.0)
            wizard.action_preview()
            wizard.action_apply()
        line.invalidate_recordset()
        self.assertEqual(line.price_unit, 100.0)

    def test_default_get_ignores_inaccessible_active_domain_lines(self):
        order_b = self._create_order(company=self.company_b)
        self._create_line(order_b, self.product_a)
        wizard_model = self.env['sale.order.line.bulk.update.wizard'].with_user(self.salesman).with_context(
            active_domain=[('order_id', '=', order_b.id)], allowed_company_ids=[self.company_a.id])
        self.assertFalse(wizard_model.default_get(['line_ids']).get('line_ids'))


@tagged('post_install', '-at_install')
class TestBulkScale(_ApplyMixin, BulkOperationsCommon):

    def test_thousand_lines_time_and_queries(self):
        orders = self.env['sale.order'].create([{'partner_id': self.partner.id} for _i in range(50)])
        lines = self.env['sale.order.line'].create([
            {'order_id': order.id, 'product_id': (self.product_a if i % 2 else self.product_b).id,
             'price_unit': 100.0 + i, 'product_uom_qty': 1.0}
            for order in orders for i in range(20)
        ])
        self.assertEqual(len(lines), 1000)
        self.env.flush_all()
        self.env.invalidate_all()

        self.env.user.group_ids += self.bulk_manager_group
        wizard = self._wizard(lines, 'price_unit', price_operation_type='increase_percent', price_value=10.0)
        cr = self.env.cr
        start_q, start_t = cr.sql_log_count, time.time()
        wizard.action_preview()
        self.env.flush_all()
        preview_q, preview_t = cr.sql_log_count - start_q, time.time() - start_t
        self.assertEqual(len(wizard.preview_line_ids), 200)
        self.assertEqual(wizard.preview_more_count, 800)

        start_q, start_t = cr.sql_log_count, time.time()
        wizard.action_apply()
        self.env.flush_all()
        apply_q, apply_t = cr.sql_log_count - start_q, time.time() - start_t
        self.assertEqual(wizard.operation_id.applied_line_count, 1000)

        start_q, start_t = cr.sql_log_count, time.time()
        wizard.operation_id.action_undo()
        self.env.flush_all()
        undo_q, undo_t = cr.sql_log_count - start_q, time.time() - start_t
        self.assertEqual(wizard.operation_id.state, 'reverted')

        import logging
        logging.getLogger(__name__).info(
            "1000 lines: preview %d queries / %.2fs, apply %d queries / %.2fs, undo %d queries / %.2fs",
            preview_q, preview_t, apply_q, apply_t, undo_q, undo_t)
        # Guard against per-line N+1 regressions (one query per line would be >= 1000).
        self.assertLess(preview_q, 400)
        self.assertLess(apply_q, 1000)
        self.assertLess(undo_q, 1000)
        self.assertLess(preview_t + apply_t + undo_t, 120)
