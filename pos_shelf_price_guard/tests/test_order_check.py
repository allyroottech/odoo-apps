# -*- coding: utf-8 -*-

from datetime import timedelta

from freezegun import freeze_time

from odoo import Command
from odoo.tests import new_test_user, tagged

from .common import NOW, ShelfPriceCommon


@tagged('post_install', '-at_install', 'pos_shelf_price_guard')
@freeze_time(NOW)
class TestOrderCheck(ShelfPriceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with freeze_time(NOW - timedelta(days=1)):
            cls.shop.action_mark_all_on_shelf()  # apple 2.00, rice 4.40 on the shelves since yesterday

    def test_sold_above_shelf(self):
        self.apple.lst_price = 2.5  # label not reprinted yet
        order = self.sync_order([{'product': self.apple, 'qty': 3, 'price': 2.5}, {'product': self.rice}])
        self.assertRecordValues(self.events(order), [{
            'event_type': 'overcharge', 'product_id': self.apple.id, 'shelf_price': 2.0, 'till_price': 2.5,
            'charged_price': 2.5, 'amount': 1.5, 'qty': 3.0, 'shop_id': self.shop.id, 'verified': False}])

    def test_no_event_when_matching(self):
        order = self.sync_order([{'product': self.apple}, {'product': self.rice, 'discount': 10.0}])
        self.assertFalse(self.events(order))

    def test_shelf_price_charged(self):
        self.apple.lst_price = 2.5
        order = self.sync_order([{
            'product': self.apple, 'qty': 2, 'price': 2.0,
            'shelf_action': 'honored', 'shelf_price': 2.0, 'shelf_till_price': 2.5}])
        self.assertRecordValues(self.events(order), [{
            'event_type': 'honored', 'shelf_price': 2.0, 'till_price': 2.5, 'charged_price': 2.0,
            'amount': 1.0, 'verified': True}])

    def test_shelf_price_not_matching_odoo(self):
        """The cashier charged a shelf price that is not what Odoo printed: logged, not verified."""
        order = self.sync_order([{
            'product': self.apple, 'price': 1.0,
            'shelf_action': 'honored', 'shelf_price': 1.0, 'shelf_till_price': 2.0}])
        self.assertRecordValues(self.events(order), [{'event_type': 'honored', 'verified': False, 'amount': 1.0}])
        self.assertTrue(self.events(order).note)

    def test_complaint_with_bonus(self):
        self.company.write({'shelf_complaint_bonus_factor': 1.0, 'shelf_complaint_bonus_max': 5.0})
        self.apple.lst_price = 2.5
        label = self.label(self.apple)
        order = self.sync_order([{
            'product': self.apple, 'price': 1.5,
            'shelf_action': 'complaint', 'shelf_price': 2.0, 'shelf_till_price': 2.5, 'shelf_bonus': 0.5}])
        self.assertRecordValues(self.events(order), [{
            'event_type': 'complaint', 'shelf_price': 2.0, 'till_price': 2.5, 'charged_price': 1.5,
            'bonus': 0.5, 'amount': 1.0, 'verified': True}])
        self.assertRecordValues(label, [{'state': 'to_print', 'reason': 'complaint', 'force_print': True}])
        self.assertEqual(self.company._get_shelf_complaint_bonus(0.5), 0.5)
        self.assertEqual(self.company._get_shelf_complaint_bonus(20.0), 5.0, 'Capped at the maximum.')

    def test_quantity_price(self):
        self.pricelist.item_ids = [Command.create({
            'applied_on': '0_product_variant', 'product_id': self.apple.id,
            'compute_price': 'fixed', 'fixed_price': 1.5, 'min_quantity': 3})]
        with freeze_time(NOW - timedelta(hours=1)):
            self.print_labels(self.apple)
        self.assertEqual(self.label(self.apple).printed_tiers, '3:1.5')
        ok = self.sync_order([{'product': self.apple, 'qty': 3, 'price': 1.5}, {'product': self.apple, 'qty': 1}])
        self.assertFalse(self.events(ok))
        over = self.sync_order([{'product': self.apple, 'qty': 4, 'price': 2.0}])
        self.assertRecordValues(self.events(over), [{'event_type': 'overcharge', 'shelf_price': 1.5, 'amount': 2.0}])

    def test_skipped_lines(self):
        """Other pricelist, label printed after the sale, refunds and unlabelled products: no check."""
        self.apple.lst_price = 2.5
        other = self.sync_order([{'product': self.apple, 'price': 2.5}], pricelist=self.other_pricelist)
        self.assertFalse(self.events(other))
        before = self.sync_order([{'product': self.apple, 'price': 2.5}], date_order=NOW - timedelta(days=2))
        self.assertFalse(self.events(before))
        soap = self.sync_order([{'product': self.soap, 'price': 9.0}])
        self.assertFalse(self.events(soap))
        sale = self.sync_order([{'product': self.apple, 'price': 2.0}])
        refund = self.sync_order([{'product': self.apple, 'qty': -1, 'price': 2.5, 'refund_of': sale.lines}])
        self.assertFalse(self.events(refund))

    def test_mrp(self):
        self.rice.shelf_mrp = 4.2
        order = self.sync_order([{'product': self.rice}])
        self.assertRecordValues(self.events(order).filtered(lambda e: e.event_type == 'above_mrp'), [{
            'shelf_price': 4.2, 'charged_price': 4.4, 'amount': 0.2}])
        capped = self.sync_order([{
            'product': self.rice, 'price': 3.82,  # 3.82 + 10 % = 4.20
            'shelf_action': 'mrp_capped', 'shelf_price': 4.2, 'shelf_till_price': 4.4}])
        self.assertRecordValues(self.events(capped), [{
            'event_type': 'mrp_capped', 'shelf_price': 4.2, 'till_price': 4.4, 'charged_price': 4.2,
            'amount': 0.2, 'verified': True}])
        self.company.shelf_mrp_mode = 'off'
        self.assertFalse(self.events(self.sync_order([{'product': self.rice}])).filtered(
            lambda e: e.event_type == 'above_mrp'))

    def test_resync_does_not_duplicate(self):
        self.apple.lst_price = 2.5
        order = self.sync_order([{'product': self.apple, 'price': 2.5}])
        order.lines._check_shelf_price()
        self.assertEqual(len(self.events(order)), 1)

    def test_tax_excluded_shelves(self):
        self.company.shelf_price_tax_included = False
        with freeze_time(NOW - timedelta(hours=1)):
            self.print_labels(self.rice)
        self.assertEqual(self.label(self.rice).printed_price, 4.0)
        self.assertFalse(self.events(self.sync_order([{'product': self.rice}])))
        over = self.sync_order([{'product': self.rice, 'price': 4.5}])
        self.assertRecordValues(self.events(over), [{'event_type': 'overcharge', 'shelf_price': 4.0, 'charged_price': 4.5}])

    def test_order_analysis_access(self):
        self.apple.lst_price = 2.5
        order = self.sync_order([{'product': self.apple, 'price': 2.5}])
        self.assertEqual(self.shop.overcharge_count, 1)
        self.assertEqual(self.events(order).cashier, order.user_id.name)

    def test_cashier_writes_back_order(self):
        """The POS writes back every field of an order it loaded: a cashier must be allowed to."""
        self.apple.lst_price = 2.5
        order = self.sync_order([{'product': self.apple, 'price': 2.5}])
        cashier = new_test_user(self.env, 'spg_writer', groups='base.group_user,point_of_sale.group_pos_user')
        # every field the cashier can see, as the POS sends them back (no field of this module is restricted)
        visible = order.with_user(cashier).fields_get(attributes=['readonly'])
        vals = order.with_user(cashier).read([name for name, attrs in visible.items() if not attrs['readonly']
                                              and order._fields[name].store
                                              and order._fields[name].type not in ('one2many', 'many2many')],
                                             load=False)[0]
        vals.pop('id')
        order.with_user(cashier).write(vals)
        for model in ('pos.order', 'pos.order.line'):
            restricted = [name for name, field in self.env[model]._fields.items()
                          if field._module == 'pos_shelf_price_guard' and field.groups]
            self.assertFalse(restricted, 'The POS sends these fields back: no group may restrict them.')
        # the POS reads every field as the cashier; the event count is computed, so never sent back
        self.assertEqual(order.with_user(cashier).read([], load=False)[0]['shelf_event_count'], 1)
        count = order._fields['shelf_event_count']
        self.assertTrue(count.compute and not count.store)
        action = order.action_open_shelf_events()
        self.assertEqual(self.env['shelf.price.event'].search(action['domain']), self.events(order))
        self.assertEqual(len(self.events(order)), 1)
        self.events(order).unlink()
        order.invalidate_recordset(['shelf_event_count'])
        self.assertEqual(order.shelf_event_count, 0)


@tagged('post_install', '-at_install', 'pos_shelf_price_guard')
@freeze_time(NOW)
class TestPromotions(ShelfPriceCommon):
    """POS promotions (Point of Sale loyalty) on labels and at the till."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.has_loyalty = 'pos_ok' in cls.env['loyalty.program']._fields if 'loyalty.program' in cls.env else False

    def program(self, name, discount=10.0, program_type='promotion', **reward):
        return self.env['loyalty.program'].create({
            'name': name,
            'program_type': program_type,
            'trigger': 'auto',
            'applies_on': 'current',
            'pos_ok': True,
            'rule_ids': [Command.create({
                'product_ids': [Command.set(self.apple.ids)], 'reward_point_mode': 'order',
                'reward_point_amount': 1, 'minimum_qty': 1})],
            'reward_ids': [Command.create(dict({
                'reward_type': 'discount', 'discount': discount, 'discount_mode': 'percent',
                'discount_applicability': 'specific',
                'discount_product_ids': [Command.set(self.apple.ids)], 'required_points': 1}, **reward))],
        })

    def setUp(self):
        super().setUp()
        if not self.has_loyalty:
            self.skipTest('Point of Sale loyalty is not installed.')

    def test_promotion_on_label(self):
        self.print_labels()
        program = self.program('Apple Week')
        self.check()
        apple = self.label(self.apple)
        self.assertRecordValues(apple, [{
            'state': 'to_print', 'reason': 'promo_start', 'current_price': 1.8, 'current_regular_price': 2.0,
            'current_promo_pct': 10.0}])
        self.print_labels(self.apple)
        # The till charges 2.00 then the promotion takes 10 % off: the shelf promises 2.00 before promotion.
        self.assertEqual(apple._get_shelf_promise(NOW), (2.0, []))
        program.active = False
        self.check()
        self.assertRecordValues(apple, [{'state': 'to_print', 'reason': 'promo_end', 'current_price': 2.0}])
        self.assertEqual(apple._get_shelf_promise(NOW), (1.8, []), 'Ended: the shelf still shows 1.80.')
        order = self.sync_order([{'product': self.apple}])
        self.assertRecordValues(self.events(order), [{'event_type': 'overcharge', 'shelf_price': 1.8, 'amount': 0.2}])

    def test_smaller_promotion_running(self):
        program = self.program('Apple Week', discount=20.0)
        self.print_labels()  # 1.60 on the shelf
        program.reward_ids.discount = 10.0
        self.check()
        # The till takes 10 % off: 1.60 on the shelf means at most 1.78 before the promotion.
        self.assertEqual(self.label(self.apple)._get_shelf_promise(NOW), (1.78, []))

    def test_basket_promotion_is_a_tag(self):
        program = self.program('Buy 3 apples')
        program.rule_ids.minimum_qty = 3
        self.check()
        self.assertRecordValues(self.label(self.apple), [{
            'current_price': 2.0, 'current_promo_pct': 0.0, 'current_promo_tag': 'Buy 3 apples'}])

    def test_dated_and_other_pricelist_promotions(self):
        program = self.program('Next Week')
        program.date_from = NOW.date() + timedelta(days=7)
        self.check()
        self.assertEqual(self.label(self.apple).current_promo_pct, 0.0)
        program.write({'date_from': False, 'pricelist_ids': [Command.set(self.other_pricelist.ids)]})
        self.check()
        self.assertEqual(self.label(self.apple).current_promo_pct, 0.0, 'Restricted to another pricelist.')
