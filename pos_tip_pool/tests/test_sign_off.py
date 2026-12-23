# -*- coding: utf-8 -*-

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TipPoolCommon


@tagged('post_install', '-at_install')
class TestSignOff(TipPoolCommon):

    def setUp(self):
        super().setUp()
        self.work(self.alice, 4)
        self.work(self.bob, 4)
        self.sell(self.alice, tip=30.0)
        self.close()
        self.pool = self.make_pool()
        self.pool.action_compute()

    def test_adjustments_net_to_zero_with_reason(self):
        pool = self.pool
        alice, bob = self.member(pool, self.alice), self.member(pool, self.bob)
        alice.adjustment = 2.0
        with self.assertRaisesRegex(UserError, "add up to zero"):
            pool.action_sign_off()
        bob.adjustment = -2.0
        with self.assertRaisesRegex(UserError, "reason"):
            pool.action_sign_off()
        alice.adjustment_reason = "Closed alone"
        bob.adjustment_reason = "Left early"
        pool.action_sign_off()
        self.assertEqual(pool.state, 'signed')
        self.assertEqual(self.shares(pool), {'Alice': 17.0, 'Bob': 13.0})
        self.assertEqual(pool.signed_by_id, self.env.user)
        # The adjustment is in the chatter.
        self.assertTrue(any("Alice, Adjustment" in message.body for message in pool.message_ids))
        # Recomputing keeps the adjustments.

    def test_recompute_keeps_adjustments(self):
        pool = self.pool
        self.member(pool, self.alice).write({'adjustment': 1.0, 'adjustment_reason': "Extra"})
        self.member(pool, self.bob).write({'adjustment': -1.0, 'adjustment_reason': "Extra"})
        pool.action_compute()
        self.assertEqual(self.shares(pool), {'Alice': 16.0, 'Bob': 14.0})

    def test_negative_total_refused(self):
        pool = self.pool
        self.member(pool, self.alice).write({'adjustment': 20.0, 'adjustment_reason': "x"})
        self.member(pool, self.bob).write({'adjustment': -20.0, 'adjustment_reason': "x"})
        with self.assertRaisesRegex(UserError, "cannot be negative"):
            pool.action_sign_off()

    def test_locked_after_sign_off(self):
        pool = self.pool
        pool.action_sign_off()
        alice = self.member(pool, self.alice)
        with self.assertRaisesRegex(UserError, "signed off"):
            alice.hours = 10
        with self.assertRaisesRegex(UserError, "signed off"):
            alice.adjustment = 1
        with self.assertRaisesRegex(UserError, "signed off"):
            pool.source_ids = [Command.create({'kind': 'cash', 'amount': 5})]
        with self.assertRaisesRegex(UserError, "signed off"):
            pool.date_to = pool.date_from
        with self.assertRaisesRegex(UserError, "signed off"):
            pool.action_compute()
        with self.assertRaisesRegex(UserError, "reopen"):
            pool.action_cancel()
        with self.assertRaises(UserError):
            pool.unlink()
        # The chatter still works.
        pool.message_post(body="Paid in envelopes")

    def test_payout_entries_and_reopen(self):
        pool = self.pool
        pool.action_sign_off()
        pool.action_payout()
        self.assertEqual(pool.state, 'done')
        moves = pool.move_ids
        self.assertEqual(len(moves), 2)
        self.assertEqual(set(moves.mapped('state')), {'draft'})
        for member in pool.member_ids:
            move = member.move_id
            self.assertEqual(move.amount_total, member.amount_total)
            self.assertEqual(move.line_ids.partner_id, member.employee_id.work_contact_id)
            payable = move.line_ids.filtered(lambda line: line.account_id == self.policy.payable_account_id)
            self.assertAlmostEqual(payable.debit, member.amount_total)
        # Reopen deletes the draft entries.
        pool.action_reopen()
        self.assertEqual(pool.state, 'computed')
        self.assertFalse(moves.exists())
        self.assertFalse(pool.member_ids.move_id)
        # Once an entry is posted, reopening is refused.
        pool.action_sign_off()
        pool.action_payout()
        pool.move_ids[0].action_post()
        with self.assertRaisesRegex(UserError, "posted payout"):
            pool.action_reopen()

    def test_payout_needs_accounts(self):
        self.policy.payout_journal_id = False
        self.pool.action_sign_off()
        with self.assertRaisesRegex(UserError, "journal"):
            self.pool.action_payout()

    def test_zero_share_gets_no_entry(self):
        pool = self.pool
        pool.member_ids = [Command.create({'employee_id': self.dina.id, 'hours': 0.0})]
        pool.action_sign_off()
        pool.action_payout()
        self.assertEqual(len(pool.move_ids), 2)

    def test_manager_only(self):
        user = self.env['res.users'].create({
            'name': 'Waiter', 'login': 'tip_pos_user',
            'group_ids': [Command.set([self.env.ref('base.group_user').id, self.env.ref('point_of_sale.group_pos_user').id])],
            'company_id': self.company.id, 'company_ids': [Command.set(self.company.ids)],
        })
        pool = self.pool.with_user(user)
        with self.assertRaisesRegex(UserError, "managers"):
            pool.action_sign_off()
        # A Point of Sale user prepares pools.
        pool.action_compute()
        self.member(pool, self.alice).hours = 2.0

    def test_cash_tips_by_hand(self):
        pool = self.pool
        pool.source_ids = [Command.create({'kind': 'cash', 'name': 'Tip jar', 'amount': 10.0})]
        self.assertAlmostEqual(pool.net_tips, 40.0)
        self.assertEqual(self.shares(pool), {'Alice': 20.0, 'Bob': 20.0})
        # Declared by Dina, who did not work: she joins the pool.
        pool.source_ids = [Command.create({'kind': 'cash', 'amount': 2.0, 'employee_id': self.dina.id})]
        self.assertTrue(self.member(pool, self.dina))
        manual = pool.source_ids.filtered(lambda source: source.origin == 'manual')
        manual.unlink()
        self.assertAlmostEqual(pool.net_tips, 30.0)

    def test_statement_and_sheet_values(self):
        self.pool.action_sign_off()
        html = self.env['ir.actions.report']._render_qweb_html(
            'pos_tip_pool.report_tip_pool_sheet', self.pool.ids)[0].decode()
        self.assertIn('Alice', html)
        self.assertIn('Signature', html)
        html = self.env['ir.actions.report']._render_qweb_html(
            'pos_tip_pool.report_tip_statement', self.member(self.pool, self.alice).ids)[0].decode()
        self.assertIn('Your pool share', html)
