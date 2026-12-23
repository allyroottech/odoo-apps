# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import TipPoolCommon


@tagged('post_install', '-at_install')
class TestTipPool(TipPoolCommon):

    def test_hours_split_and_card_cash(self):
        """Card and cash tips of closed sessions are shared by hours, exactly."""
        self.work(self.alice, 4)
        self.work(self.bob, 6)
        self.sell(self.alice, tip=10.0)
        self.sell(self.bob, tip=5.0, payments=[(self.cash_payment_method, 105.0)])
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.assertEqual(pool.state, 'computed')
        self.assertEqual(pool.order_count, 2)
        self.assertAlmostEqual(pool.pos_card_tips, 10.0)
        self.assertAlmostEqual(pool.pos_cash_tips, 5.0)
        self.assertAlmostEqual(pool.net_tips, 15.0)
        self.assertAlmostEqual(pool.sales_total, 200.0)
        self.assertEqual(self.shares(pool), {'Alice': 6.0, 'Bob': 9.0})
        self.assertAlmostEqual(pool.amount_total, 15.0)
        self.assertEqual(self.member(pool, self.alice).brought_amount, 10.0)
        # Carl, Dina and Max did not work and served nobody.
        self.assertEqual(len(pool.member_ids), 2)

    def test_mixed_payment_splits_tip(self):
        """An order paid part cash, part card: the tip is split in the same proportion."""
        self.work(self.alice, 4)
        self.sell(self.alice, tip=20.0, payments=[(self.cash_payment_method, 30.0), (self.bank_payment_method, 90.0)])
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.assertAlmostEqual(pool.pos_cash_tips, 5.0)
        self.assertAlmostEqual(pool.pos_card_tips, 15.0)

    def test_points_hours_and_excluded_role(self):
        """Points x hours; the manager gets nothing but the tips of his orders stay in the pool."""
        self.pool_policy(split_method='points_hours')
        self.work(self.alice, 5)   # 10 x 5 = 50
        self.work(self.carl, 5)    # 8 x 5 = 40
        self.work(self.dina, 2)    # 5 x 2 = 10
        self.work(self.max, 8)
        self.sell(self.max, tip=50.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.assertFalse(self.member(pool, self.max))
        self.assertEqual(self.shares(pool), {'Alice': 25.0, 'Carl': 20.0, 'Dina': 5.0})
        self.assertAlmostEqual(self.member(pool, self.alice).share_percent, 50.0)

    def test_points_and_equal(self):
        self.work(self.alice, 1)
        self.work(self.carl, 9)
        self.sell(self.alice, tip=36.0)
        self.close()
        pool = self.make_pool()
        pool.split_method = 'points'
        pool.action_compute()
        self.assertEqual(self.shares(pool), {'Alice': 20.0, 'Carl': 16.0})
        pool.split_method = 'equal'
        pool.action_compute()
        self.assertEqual(self.shares(pool), {'Alice': 18.0, 'Carl': 18.0})

    def test_card_fee_on_card_tips_only(self):
        self.pool_policy(card_fee_percent=3.0)
        self.work(self.alice, 4)
        self.sell(self.alice, tip=100.0)
        self.sell(self.alice, tip=50.0, payments=[(self.cash_payment_method, 150.0)])
        self.close()
        pool = self.make_pool()
        pool.source_ids = [Command.create({'kind': 'card', 'name': 'Terminal', 'amount': 20.0})]
        pool.action_compute()
        self.assertAlmostEqual(pool.manual_tips, 20.0)
        self.assertAlmostEqual(pool.card_fee, 3.6)
        self.assertAlmostEqual(pool.net_tips, 166.4)
        self.assertAlmostEqual(self.member(pool, self.alice).brought_amount, 147.0)
        self.assertAlmostEqual(pool.amount_total, 166.4)

    def test_keep_own_and_tipouts(self):
        """Servers keep 30 % of their own tips; runners get 10 % of the tips, bartenders 1 % of sales."""
        self.pool_policy(use_keep_own=True, tipout_ids=[
            Command.create({'role_id': self.role_runner.id, 'percent': 10.0, 'base': 'tips'}),
            Command.create({'role_id': self.role_bar.id, 'percent': 1.0, 'base': 'sales'}),
        ])
        self.work(self.alice, 4)
        self.work(self.bob, 4)
        self.work(self.carl, 4)
        self.work(self.dina, 3)
        self.sell(self.alice, tip=60.0, food=2)
        self.sell(self.bob, tip=40.0, food=3)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        alice, bob = self.member(pool, self.alice), self.member(pool, self.bob)
        carl, dina = self.member(pool, self.carl), self.member(pool, self.dina)
        self.assertAlmostEqual(alice.kept_amount, 18.0)
        self.assertAlmostEqual(bob.kept_amount, 12.0)
        self.assertAlmostEqual(dina.tipout_amount, 10.0)
        self.assertAlmostEqual(carl.tipout_amount, 5.0)
        # Tip-out receivers do not share the rest: 100 - 30 - 15 = 55 between Alice and Bob.
        self.assertFalse(carl.in_pool or dina.in_pool)
        self.assertAlmostEqual(alice.pool_share, 27.5)
        self.assertAlmostEqual(bob.pool_share, 27.5)
        self.assertAlmostEqual(pool.amount_total, 100.0)
        # Also sharing the pool: Carl gets a share of the rest too.
        self.policy.tipout_ids.filtered(lambda t: t.role_id == self.role_bar).also_in_pool = True
        pool.action_compute()
        self.assertTrue(carl.in_pool)
        self.assertAlmostEqual(carl.pool_share, 55.0 / 3, places=1)
        self.assertAlmostEqual(pool.amount_total, 100.0)

    def test_tipouts_more_than_tips(self):
        self.pool_policy(tipout_ids=[Command.create({'role_id': self.role_runner.id, 'percent': 50.0, 'base': 'sales'})])
        self.work(self.alice, 4)
        self.work(self.dina, 4)
        self.sell(self.alice, tip=10.0)
        self.close()
        pool = self.make_pool()
        with self.assertRaisesRegex(UserError, "more than"):
            pool.action_compute()

    def test_tipout_role_not_working(self):
        """A tip-out to a role nobody of the period has is not taken from the pool."""
        self.pool_policy(tipout_ids=[Command.create({'role_id': self.role_runner.id, 'percent': 10.0})])
        self.work(self.alice, 4)
        self.sell(self.alice, tip=10.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.assertEqual(self.shares(pool), {'Alice': 10.0})

    def test_service_charge_modes(self):
        self.pool_policy(service_product_ids=[Command.set(self.service.ids)], split_method='points')
        self.work(self.alice, 2)
        self.work(self.carl, 8)
        self.sell(self.alice, tip=18.0, service=1)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.assertAlmostEqual(pool.service_charge, 10.0)
        self.assertAlmostEqual(pool.sales_total, 100.0)
        # Added to the tips: 28 by points 10:8.
        self.assertEqual(self.shares(pool), {'Alice': 15.56, 'Carl': 12.44})
        # Shared on its own by hours 2:8.
        self.policy.write({'service_mode': 'separate', 'service_split_method': 'hours'})
        pool.action_compute()
        self.assertAlmostEqual(self.member(pool, self.alice).service_share, 2.0)
        self.assertAlmostEqual(self.member(pool, self.carl).service_share, 8.0)
        self.assertAlmostEqual(pool.amount_total, 28.0)
        # Kept out.
        self.policy.service_mode = 'exclude'
        pool.action_compute()
        self.assertAlmostEqual(pool.amount_total, 18.0)

    def test_open_session_left_out(self):
        self.work(self.alice, 4)
        self.sell(self.alice, tip=10.0)
        pool = self.make_pool()
        pool.action_compute()
        self.assertEqual(pool.open_order_count, 1)
        self.assertEqual(pool.order_count, 0)
        self.assertFalse(pool.gross_tips)
        self.close()
        pool.action_compute()
        self.assertEqual(pool.open_order_count, 0)
        self.assertAlmostEqual(pool.gross_tips, 10.0)

    def test_order_in_two_pools(self):
        """An order counted in a pool is left out of any other pool, until that pool is cancelled."""
        self.work(self.alice, 4)
        self.sell(self.alice, tip=10.0)
        self.close()
        first = self.make_pool()
        first.action_compute()
        second = self.make_pool()
        second.action_compute()
        self.assertEqual(second.skipped_order_count, 1)
        self.assertFalse(second.gross_tips)
        first.action_cancel()
        second.action_compute()
        self.assertAlmostEqual(second.gross_tips, 10.0)

    def test_refund_reduces_tips(self):
        self.work(self.alice, 4)
        order = self.sell(self.alice, tip=10.0)
        refund_action = order.refund()
        refund = self.env['pos.order'].browse(refund_action['res_id'])
        payment = self.env['pos.make.payment'].with_context(active_ids=refund.ids, active_id=refund.id).create({
            'payment_method_id': self.bank_payment_method.id})
        payment.with_context(active_ids=refund.ids, active_id=refund.id).check()
        self.sell(self.alice, tip=4.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.assertAlmostEqual(pool.gross_tips, 4.0)
        self.assertEqual(self.shares(pool), {'Alice': 4.0})

    def test_tip_added_after_payment(self):
        """A tip added after payment without a payment terminal is out of the order total: it counts."""
        self.work(self.alice, 4)
        orders = self.sell(self.alice) | self.sell(self.alice)
        self.close()
        # What the restaurant's tip screen saves, by version: a tip line with no amount or with the
        # amount of the tip; the order total stays the same, the tip is set on the order.
        for order, amount in zip(orders, (0.0, 7.0)):
            self.env['pos.order.line'].create({
                'order_id': order.id, 'product_id': self.tip_product.id, 'full_product_name': 'Tips',
                'qty': 1, 'price_unit': 7.0, 'price_subtotal': amount, 'price_subtotal_incl': amount,
            })
            order.write({'is_tipped': True, 'tip_amount': 7.0})
        pool = self.make_pool()
        pool.action_compute()
        self.assertAlmostEqual(pool.pos_card_tips, 14.0)
        self.assertAlmostEqual(pool.sales_total, 200.0)
        self.assertEqual(self.shares(pool), {'Alice': 14.0})

    def test_refund_credited_to_original_server(self):
        """A refund rung up by another cashier comes off the tips of the server of the order."""
        self.policy.split_method = 'equal'
        self.work(self.alice, 4)
        self.work(self.bob, 4)
        order = self.sell(self.alice, tip=10.0)
        refund_action = order.refund()
        refund = self.env['pos.order'].browse(refund_action['res_id'])
        refund.employee_id = self.bob
        payment = self.env['pos.make.payment'].with_context(active_ids=refund.ids, active_id=refund.id).create({
            'payment_method_id': self.bank_payment_method.id})
        payment.with_context(active_ids=refund.ids, active_id=refund.id).check()
        self.sell(self.alice, tip=6.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        refund_source = pool.source_ids.filtered(lambda source: source.pos_order_id == refund)
        self.assertEqual(refund_source.employee_id, self.alice)
        self.assertAlmostEqual(self.member(pool, self.alice).brought_amount, 6.0)
        self.assertAlmostEqual(self.member(pool, self.bob).brought_amount, 0.0)

    def test_attendance_clipped_to_period(self):
        """An attendance across the end of the period counts for the part inside it."""
        pool = self.make_pool(date_from=self.now - timedelta(hours=10), date_to=self.now)
        self.work(self.alice, 8, start=self.now - timedelta(hours=4))   # 4 h of 8 inside
        self.work(self.bob, 2, start=self.now - timedelta(hours=20))    # outside
        self.work(self.bob, 2, start=self.now - timedelta(hours=6))
        self.sell(self.alice, tip=12.0)
        self.close()
        self.env['pos.order'].search([('session_id.config_id', '=', self.config.id)]).date_order = self.now - timedelta(hours=1)
        pool.action_compute()
        self.assertAlmostEqual(self.member(pool, self.alice).hours, 4.0, places=2)
        self.assertAlmostEqual(self.member(pool, self.bob).hours, 2.0, places=2)
        self.assertEqual(self.shares(pool), {'Alice': 8.0, 'Bob': 4.0})

    def test_missing_check_out_and_hours_by_hand(self):
        self.work(self.alice, 4)
        self.work(self.bob, 4, closed=False)
        self.sell(self.alice, tip=10.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        bob = self.member(pool, self.bob)
        self.assertTrue(bob.missing_check_out)
        self.assertIn("Missing check-out", bob.warning)
        self.assertEqual(self.shares(pool), {'Alice': 10.0, 'Bob': 0.0})
        with self.assertRaisesRegex(UserError, "no check-out"):
            pool.action_sign_off()
        bob.hours = 4.0
        self.assertTrue(bob.hours_edited)
        self.assertEqual(self.shares(pool), {'Alice': 5.0, 'Bob': 5.0})
        pool.action_compute()
        self.assertEqual(bob.hours, 4.0)
        self.assertEqual(self.shares(pool), {'Alice': 5.0, 'Bob': 5.0})
        # Alice's hours were not typed: a later attendance is taken when computing again.
        self.assertFalse(self.member(pool, self.alice).hours_edited)
        self.work(self.alice, 4, start=self.now - timedelta(hours=12))
        pool.action_compute()
        self.assertEqual(self.member(pool, self.alice).hours, 8.0)
        self.assertFalse(self.member(pool, self.alice).hours_edited)
        self.assertTrue(any("Bob, Hours" in message.body for message in pool.message_ids))

    def test_people_by_hand(self):
        """Someone taken out by hand stays out; someone added by hand stays in."""
        self.work(self.alice, 4)
        self.work(self.bob, 4)
        self.sell(self.alice, tip=12.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.member(pool, self.bob).unlink()
        self.assertEqual(self.shares(pool), {'Alice': 12.0})
        pool.write({'member_ids': [Command.create({'employee_id': self.dina.id, 'hours': 2.0})]})
        dina = self.member(pool, self.dina)
        self.assertTrue(dina.added_by_hand)
        self.assertEqual(dina.role_id, self.role_runner)
        self.assertEqual(self.shares(pool), {'Alice': 8.0, 'Dina': 4.0})
        pool.action_compute()
        self.assertEqual(self.shares(pool), {'Alice': 8.0, 'Dina': 4.0})

    def test_team_and_roles(self):
        """With a team, only its members are taken from Attendances; without one, only people with a role."""
        nobody = self.env['hr.employee'].create({
            'name': 'Nora', 'company_id': self.company.id, 'resource_calendar_id': self.calendar.id})
        self.work(self.alice, 4)
        self.work(nobody, 4)
        self.sell(self.alice, tip=10.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        self.assertEqual(set(self.shares(pool)), {'Alice'})
        self.policy.employee_ids = nobody
        pool.action_compute()
        self.assertEqual(self.shares(pool), {'Alice': 5.0, 'Nora': 5.0})
        self.assertIn("No tip role", self.member(pool, nobody).warning)

    def test_nobody_to_share_with(self):
        self.sell(self.max, tip=10.0)
        self.close()
        pool = self.make_pool()
        with self.assertRaisesRegex(UserError, "nobody to share"):
            pool.action_compute()

    def test_foreign_currency_till(self):
        """Tips of a till in another currency are converted to the company currency."""
        config = self.pos_config_eur
        self.assertNotEqual(config.currency_id, self.currency)
        config.write({'iface_tipproduct': True, 'tip_product_id': self.tip_product.id})
        # Today's rate: 2 company currency units for 1 unit of the till's currency.
        Rate = self.env['res.currency.rate']
        rate_key = [('currency_id', '=', config.currency_id.id), ('name', '=', self.now.date()),
                    ('company_id', '=', self.company.id)]
        (Rate.search(rate_key) or Rate.create({
            'currency_id': config.currency_id.id, 'name': self.now.date(), 'company_id': self.company.id,
        })).rate = self.currency.rate / 2 if self.currency.rate else 0.5
        self.policy.pos_config_ids |= config
        self.work(self.alice, 4)
        bank = config.payment_method_ids.filtered(lambda method: method.type != 'cash')[:1]
        self.sell(self.alice, tip=10.0, config=config, payments=[(bank, 110.0)])
        self.close(config)
        pool = self.make_pool()
        pool.action_compute()
        expected = config.currency_id._convert(10.0, self.currency, self.company, pool.date_to.date())
        self.assertAlmostEqual(expected, 20.0)
        self.assertAlmostEqual(pool.gross_tips, expected)

    def test_periods(self):
        self.env.user.tz = 'Asia/Kolkata'
        lang = self.env['res.lang']._lang_get(self.env.lang or self.env.user.lang)
        lang.week_start = '1'
        pool = self.env['tip.pool'].with_context(tz='Asia/Kolkata').create({
            'policy_id': self.policy.id, 'period_type': 'day', 'period_date': '2026-06-17'})
        # Midnight in Kolkata is 18:30 UTC the day before.
        self.assertEqual(str(pool.date_from), '2026-06-16 18:30:00')
        self.assertEqual(str(pool.date_to), '2026-06-17 18:30:00')
        pool.write({'period_type': 'week'})
        # 2026-06-17 is a Wednesday: the week starts on Monday the 15th.
        self.assertEqual(str(pool.date_from), '2026-06-14 18:30:00')
        self.assertEqual(str(pool.date_to), '2026-06-21 18:30:00')
        lang.week_start = '7'
        pool.write({'period_date': '2026-06-18'})
        self.assertEqual(str(pool.date_from), '2026-06-13 18:30:00')
        self.assertTrue(pool.name.startswith('TIP/'))

    def test_policy_rules(self):
        with self.assertRaises(ValidationError):
            self.env['tip.policy'].create({'name': 'Bar', 'pos_config_ids': [Command.set(self.config.ids)]})
        with self.assertRaises(ValidationError):
            self.policy.tipout_ids = [Command.create({'role_id': self.role_manager.id, 'percent': 5})]
        # The messages show a single percent sign.
        with self.assertRaisesRegex(ValidationError, r"at most 100%\.$"):
            self.policy.tipout_ids = [Command.create({'role_id': self.role_runner.id, 'percent': 0})]
        with self.assertRaisesRegex(ValidationError, r"between 0 and 100%\.$"):
            self.policy.card_fee_percent = 101
        with self.assertRaisesRegex(ValidationError, r"between 0 and 100%\.$"):
            self.role_server.keep_percent = -1
        # An archived rule frees its points of sale.
        self.policy.active = False
        self.env['tip.policy'].create({'name': 'Bar', 'pos_config_ids': [Command.set(self.config.ids)]})

    def test_pos_tips_cannot_be_edited(self):
        self.work(self.alice, 4)
        self.sell(self.alice, tip=10.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        with self.assertRaisesRegex(UserError, "come from the orders"):
            pool.source_ids.amount = 100.0
        with self.assertRaisesRegex(UserError, "come from the orders"):
            pool.source_ids.unlink()

    # -------------------------------------------------------------------------

    def pool_policy(self, **vals):
        self.policy.write(vals)
