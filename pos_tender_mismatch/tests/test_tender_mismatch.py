# -*- coding: utf-8 -*-

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged('post_install', '-at_install')
class TestTenderMismatch(TestPoSCommon):

    def setUp(self):
        """Open a session with three products and get its cash and bank methods."""
        super().setUp()
        self.config = self.basic_config
        self.product100 = self.create_product('TM Product 100', self.categ_basic, 100, 50)
        self.product30 = self.create_product('TM Product 30', self.categ_basic, 30, 10)
        self.product70 = self.create_product('TM Product 70', self.categ_basic, 70, 20)
        self.session = self.open_new_session(0)
        data = self.session.get_closing_control_data()
        self.cash_pm = self.env['pos.payment.method'].browse(data['default_cash_details']['id'])
        self.bank_pm = self.bank_pm1

    # ------------------------------------------------------------------ helpers
    def _order(self, product, payment_method, customer=False, is_invoiced=False):
        """Create a POS order of one product, fully paid with one payment method.

        :param product.product product: product sold, paid at its sales price
        :param pos.payment.method payment_method: method used to pay the order
        :param customer: customer of the order, or False
        :type customer: res.partner or bool
        :param bool is_invoiced: whether the order is invoiced
        :return: the created order
        :rtype: pos.order
        """
        orders = self._create_orders([{
            'pos_order_lines_ui_args': [(product, 1)],
            'payments': [(payment_method, product.lst_price)],
            'customer': customer,
            'is_invoiced': is_invoiced,
        }])
        return next(iter(orders.values()))

    def _counted(self, cash, bank):
        """Build the counted amounts the way the closing popup sends them.

        :param float cash: counted amount of the cash method
        :param float bank: counted amount of the bank method
        :return: counted amount by payment method id (as a string)
        :rtype: dict
        """
        return {str(self.cash_pm.id): cash, str(self.bank_pm.id): bank}

    # -------------------------------------------------------------------- tests
    def test_closing_data_flags_manual_bank_methods(self):
        """Only bank methods with the option enabled are flagged in the closing data."""
        # Opt-in: installing the module must not change standard closing behaviour.
        data = self.session.get_closing_control_data()
        bank = next(pm for pm in data['non_cash_payment_methods'] if pm['id'] == self.bank_pm.id)
        self.assertFalse(bank['tm_require_count'])

        self.bank_pm.tm_require_count = True
        data = self.session.get_closing_control_data()
        bank = next(pm for pm in data['non_cash_payment_methods'] if pm['id'] == self.bank_pm.id)
        self.assertTrue(bank['tm_require_count'])

        # Cash methods are never flagged, even if the field is set.
        self.cash_pm.tm_require_count = True
        data = self.session.get_closing_control_data()
        self.assertNotIn('tm_require_count', data['default_cash_details'])

        self.bank_pm.tm_require_count = False
        data = self.session.get_closing_control_data()
        bank = next(pm for pm in data['non_cash_payment_methods'] if pm['id'] == self.bank_pm.id)
        self.assertFalse(bank['tm_require_count'])

    def test_no_difference_no_suggestion(self):
        """Counted amounts equal to the expected ones give no suggestion."""
        self._order(self.product100, self.cash_pm)
        self._order(self.product100, self.bank_pm)
        result = self.session.tm_find_mismatches(self._counted(100, 100))
        self.assertFalse(result['mismatches'])
        self.assertFalse(result['suggestions'])

    def test_detect_card_recorded_as_cash(self):
        """A card payment recorded as cash is detected and suggested."""
        miskeyed = self._order(self.product100, self.cash_pm)   # actually paid by card
        self._order(self.product70, self.cash_pm)              # real cash sale
        self._order(self.product30, self.bank_pm)              # real card sale

        # Drawer only holds the real cash (70); card machine shows 30 + 100.
        result = self.session.tm_find_mismatches(self._counted(70, 130))

        self.assertEqual(len(result['mismatches']), 1)
        mismatch = result['mismatches'][0]
        self.assertEqual(mismatch['from_method_id'], self.cash_pm.id)
        self.assertEqual(mismatch['to_method_id'], self.bank_pm.id)
        self.assertAlmostEqual(mismatch['amount'], 100)

        suggestion = result['suggestions'][0]
        self.assertEqual(suggestion['payment_ids'], miskeyed.payment_ids.ids)
        self.assertTrue(suggestion['fixable'])
        self.assertTrue(result['can_fix'])

    def test_detect_cash_recorded_as_card(self):
        """A cash payment recorded as card is detected and suggested."""
        self._order(self.product100, self.cash_pm)
        miskeyed = self._order(self.product70, self.bank_pm)   # actually paid in cash

        result = self.session.tm_find_mismatches(self._counted(170, 0))

        suggestion = result['suggestions'][0]
        self.assertEqual(suggestion['from_method_id'], self.bank_pm.id)
        self.assertEqual(suggestion['to_method_id'], self.cash_pm.id)
        self.assertEqual(suggestion['payment_ids'], miskeyed.payment_ids.ids)

    def test_detect_combination_of_two_payments(self):
        """A single payment is ranked first; a pair is found when no single payment matches."""
        order30 = self._order(self.product30, self.cash_pm)
        order70 = self._order(self.product70, self.cash_pm)
        self._order(self.product100, self.cash_pm)  # real cash, 100

        # 30 + 70 were card payments: cash short by 100... but a single 100 payment
        # also exists, so it must be ranked first; the pair must still be found when
        # the single payment is not a candidate.
        result = self.session.tm_find_mismatches(self._counted(100, 100))
        self.assertTrue(result['suggestions'])
        self.assertEqual(len(result['suggestions'][0]['payment_ids']), 1)

        # Remove the single 100 candidate by making it a card payment for real.
        single = self.session.order_ids.filtered(lambda o: o.amount_total == 100)
        single.payment_ids.payment_method_id = self.bank_pm
        # Now: cash expected 100 (30+70), counted 0 ; bank expected 100, counted 200.
        result = self.session.tm_find_mismatches(self._counted(0, 200))
        self.assertEqual(
            set(result['suggestions'][0]['payment_ids']),
            set((order30 | order70).payment_ids.ids),
        )

    def test_apply_fix_then_close_without_cash_difference(self):
        """The fix is logged and the session then closes without any difference."""
        miskeyed = self._order(self.product100, self.cash_pm)
        self._order(self.product30, self.bank_pm)

        result = self.session.tm_find_mismatches(self._counted(0, 130))
        suggestion = result['suggestions'][0]
        data = self.session.tm_apply_fix(suggestion['payment_ids'], suggestion['to_method_id'], 'Customer paid by card')

        self.assertEqual(miskeyed.payment_ids.payment_method_id, self.bank_pm)
        self.assertAlmostEqual(data['default_cash_details']['amount'], 0)
        log = self.env['pos.tender.correction'].search([('order_id', '=', miskeyed.id)])
        self.assertEqual(len(log), 1)
        self.assertEqual(log.old_payment_method_id, self.cash_pm)
        self.assertEqual(log.new_payment_method_id, self.bank_pm)
        self.assertEqual(log.reason, 'Customer paid by card')
        self.assertAlmostEqual(log.amount, 100)

        # Nothing left to detect, and the session closes without any difference.
        self.assertFalse(self.session.tm_find_mismatches(self._counted(0, 130))['suggestions'])
        self.session.post_closing_cash_details(0)
        self.session.update_closing_control_state_session('')
        res = self.session.close_session_from_ui([(self.bank_pm.id, 0)])
        self.assertTrue(res['successful'])
        self.assertEqual(self.session.state, 'closed')
        self.assertAlmostEqual(self.session.cash_register_difference, 0)
        self.assertFalse(self.session.statement_line_ids.filtered(
            lambda l: 'difference' in (l.payment_ref or '').lower()
        ))

    def test_invoiced_order_is_not_fixable(self):
        """A payment of an invoiced order is suggested but cannot be fixed."""
        miskeyed = self._order(self.product100, self.cash_pm, customer=self.customer, is_invoiced=True)
        result = self.session.tm_find_mismatches(self._counted(0, 100))
        suggestion = result['suggestions'][0]
        self.assertFalse(suggestion['fixable'])
        with self.assertRaises(UserError):
            self.session.tm_apply_fix(miskeyed.payment_ids.ids, self.bank_pm.id)

    def test_fix_requires_rights(self):
        """A POS user without the correction group sees suggestions but cannot fix them."""
        miskeyed = self._order(self.product100, self.cash_pm)
        cashier = self.env['res.users'].create({
            'name': 'TM Cashier',
            'login': 'tm_cashier',
            'company_id': self.env.company.id,
            'company_ids': [Command.set(self.env.company.ids)],
            'groups_id': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('point_of_sale.group_pos_user').id,
            ])],
        })
        session = self.session.with_user(cashier)
        result = session.tm_find_mismatches(self._counted(0, 100))
        self.assertFalse(result['can_fix'])
        with self.assertRaises(AccessError):
            session.tm_apply_fix(miskeyed.payment_ids.ids, self.bank_pm.id)

    def test_refund_recorded_under_wrong_method(self):
        """A refund recorded under the wrong method is suggested and fixable."""
        self._order(self.product100, self.cash_pm)
        # Refund of 100 recorded as Bank, but the cash was actually handed back from the drawer.
        refund = self._create_orders([{
            'pos_order_lines_ui_args': [(self.product100, -1)],
            'payments': [(self.bank_pm, -100)],
        }])
        refund = next(iter(refund.values()))
        # Drawer: 100 in, 100 out = 0 ; card machine: nothing refunded = 0.
        result = self.session.tm_find_mismatches(self._counted(0, 0))
        # The counts are genuinely ambiguous: "sale was card, recorded as cash" gives the
        # same totals as "refund was cash, recorded as bank". Both must be offered.
        by_direction = {(s['from_method_id'], s['to_method_id']): s for s in result['suggestions']}
        self.assertIn((self.cash_pm.id, self.bank_pm.id), by_direction)
        suggestion = by_direction[(self.bank_pm.id, self.cash_pm.id)]
        self.assertEqual(suggestion['payment_ids'], refund.payment_ids.ids)
        self.assertTrue(suggestion['fixable'])
        self.session.tm_apply_fix(suggestion['payment_ids'], suggestion['to_method_id'])
        self.assertEqual(refund.payment_ids.payment_method_id, self.cash_pm)

    def test_split_target_requires_customer(self):
        """Moving a payment to a method that needs a customer is refused when the order has none."""
        no_customer = self._order(self.product100, self.cash_pm)
        counted = {str(self.cash_pm.id): 0, str(self.bank_split_pm1.id): 100}
        result = self.session.tm_find_mismatches(counted)
        suggestion = result['suggestions'][0]
        self.assertEqual(suggestion['to_method_id'], self.bank_split_pm1.id)
        self.assertFalse(suggestion['fixable'])
        with self.assertRaises(UserError):
            self.session.tm_apply_fix(no_customer.payment_ids.ids, self.bank_split_pm1.id)
        self.assertEqual(no_customer.payment_ids.payment_method_id, self.cash_pm)

    def test_split_target_with_customer_closes_cleanly(self):
        """Moving a payment to a method that needs a customer works when the order has one."""
        order = self._order(self.product100, self.cash_pm, customer=self.customer)
        self.session.tm_apply_fix(order.payment_ids.ids, self.bank_split_pm1.id)
        self.session.post_closing_cash_details(0)
        self.session.update_closing_control_state_session('')
        res = self.session.close_session_from_ui([(self.bank_split_pm1.id, 0)])
        self.assertTrue(res['successful'])
        self.assertEqual(self.session.state, 'closed')

    def test_pay_later_and_foreign_targets_refused(self):
        """Customer Account, a method of another POS and the same method are refused as targets."""
        order = self._order(self.product100, self.cash_pm)
        with self.assertRaises(UserError):
            self.session.tm_apply_fix(order.payment_ids.ids, self.pay_later_pm.id)
        foreign = self.bank_pm1.copy({'name': 'Not in this POS', 'config_ids': [Command.clear()]})
        with self.assertRaises(UserError):
            self.session.tm_apply_fix(order.payment_ids.ids, foreign.id)
        with self.assertRaises(UserError):
            self.session.tm_apply_fix(order.payment_ids.ids, self.cash_pm.id)  # same method

    def test_cash_change_order_not_fixable(self):
        """An order that gave cash change cannot be fixed, nor can its change line."""
        # Odoo 18: the change is sent as a positive amount_return.
        order_data = self.create_ui_order_data([(self.product100, 1)], payments=[(self.cash_pm, 150)])
        order_data['amount_return'] = 50
        order_ids = [o['id'] for o in self.env['pos.order'].sync_from_ui([order_data])['pos.order']]
        order = self.env['pos.order'].browse(order_ids)
        change = order.payment_ids.filtered('is_change')
        main = order.payment_ids - change
        self.assertEqual(len(change), 1, "Odoo records the change as a separate cash line")
        self.assertAlmostEqual(change.amount, -50)
        ok, reason = self.session._tm_check_fixable(main, self.bank_pm)
        self.assertFalse(ok)
        self.assertTrue(reason)
        self.assertFalse(self.session._tm_check_fixable(change, self.bank_pm)[0])
        with self.assertRaises(UserError):
            self.session.tm_apply_fix(main.ids, self.bank_pm.id)

    def test_garbage_counted_input_is_ignored(self):
        """Invalid or unknown counted entries are ignored."""
        self._order(self.product100, self.cash_pm)
        result = self.session.tm_find_mismatches({'abc': 1, str(self.cash_pm.id): 'x', '999999': 5})
        self.assertFalse(result['suggestions'])
        self.assertFalse(self.session.tm_find_mismatches({})['suggestions'])

    def test_fix_refused_after_closing(self):
        """Payments cannot be corrected once the session is closed."""
        miskeyed = self._order(self.product100, self.cash_pm)
        self.session.post_closing_cash_details(100)
        self.session.update_closing_control_state_session('')
        self.session.close_session_from_ui()
        with self.assertRaises(UserError):
            self.session.tm_apply_fix(miskeyed.payment_ids.ids, self.bank_pm.id)
