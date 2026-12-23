# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.pos_tip_pool.tests.common import TipPoolCommon


@tagged('post_install', '-at_install')
class TestTipPayroll(TipPoolCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.groups_id += cls.env.ref('hr_payroll.group_hr_payroll_manager')
        cls.policy.payout_mode = 'payroll'
        cls.structure = cls.env.ref('hr_payroll.default_structure')
        for employee in cls.alice | cls.bob:
            cls.env['hr.contract'].create({
                'name': f'Contract {employee.name}',
                'employee_id': employee.id,
                'date_start': cls.now.date() - timedelta(days=365),
                'wage': 2000.0,
                'structure_type_id': cls.structure.type_id.id,
                'state': 'open',
            })

    def payslip(self, employee):
        today = self.now.date()
        return self.env['hr.payslip'].create({
            'name': f'Payslip {employee.name}',
            'employee_id': employee.id,
            'struct_id': self.structure.id,
            'date_from': today - timedelta(days=today.day - 1),
            'date_to': today + timedelta(days=31 - today.day),
        })

    def test_tips_on_payslips(self):
        self.assertEqual(self.policy.payslip_input_type_id.code, 'TIPS')
        self.work(self.alice, 4)
        self.work(self.bob, 4)
        self.sell(self.alice, tip=30.0)
        self.close()
        pool = self.make_pool(date_from=self.now - timedelta(hours=8), date_to=self.now + timedelta(hours=1))
        pool.action_compute()
        pool.action_sign_off()
        alice_slip = self.payslip(self.alice)
        pool.action_payout()
        # Bob has no payslip yet: the pool waits for it.
        self.assertEqual(pool.state, 'signed')
        alice_input = alice_slip.input_line_ids.filtered(lambda line: line.input_type_id == self.policy.payslip_input_type_id)
        self.assertAlmostEqual(alice_input.amount, 15.0)
        self.assertIn('Bob', pool.message_ids[0].body)
        bob_slip = self.payslip(self.bob)
        pool.action_payout()
        self.assertEqual(pool.state, 'done')
        self.assertEqual(len(alice_slip.input_line_ids.filtered(lambda line: line.input_type_id == self.policy.payslip_input_type_id)), 1)
        self.assertAlmostEqual(bob_slip.input_line_ids.filtered(lambda line: line.input_type_id == self.policy.payslip_input_type_id).amount, 15.0)
        self.assertEqual(pool.payslip_input_count, 2)
        self.assertFalse(pool.move_ids)
        # Reopening takes the tips off the draft payslips.
        pool.action_reopen()
        self.assertFalse(alice_slip.input_line_ids.filtered(lambda line: line.input_type_id == self.policy.payslip_input_type_id))
        # Not once a payslip is validated.
        pool.action_sign_off()
        pool.action_payout()
        alice_slip.compute_sheet()
        alice_slip.action_payslip_done()
        with self.assertRaisesRegex(UserError, "no longer drafts"):
            pool.action_reopen()

    def test_journal_mode_still_works(self):
        self.policy.payout_mode = 'journal'
        self.work(self.alice, 4)
        self.sell(self.alice, tip=10.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        pool.action_sign_off()
        pool.action_payout()
        self.assertEqual(len(pool.move_ids), 1)
