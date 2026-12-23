# -*- coding: utf-8 -*-

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import TipPoolCommon


@tagged('post_install', '-at_install')
class TestMyTips(TipPoolCommon):
    """Employees see their own signed-off shares, nothing else."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.alice_user = cls.env['res.users'].create({
            'name': 'Alice', 'login': 'tip_alice',
            'group_ids': [Command.set([cls.env.ref('base.group_user').id])],
            'company_id': cls.company.id, 'company_ids': [Command.set(cls.company.ids)],
        })
        cls.alice.user_id = cls.alice_user

    def test_cashier_reads_employees(self):
        """A cashier without HR rights loads employees in the POS (Point of Sale with Employees)."""
        cashier = self.env['res.users'].create({
            'name': 'Cashier', 'login': 'tip_cashier',
            'group_ids': [Command.set([self.env.ref('base.group_user').id, self.env.ref('point_of_sale.group_pos_user').id])],
            'company_id': self.company.id, 'company_ids': [Command.set(self.company.ids)],
        })
        employees = self.env['hr.employee'].with_user(cashier).search([('company_id', '=', self.company.id)])
        self.assertIn(self.alice, employees)
        employees.read(['name', 'user_id', 'work_contact_id'])
        self.assertEqual(self.role_server.with_user(cashier).employee_count, 2)

    def test_own_shares_only_once_signed(self):
        self.work(self.alice, 4)
        self.work(self.bob, 4)
        self.sell(self.alice, tip=30.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        Member = self.env['tip.pool.member'].with_user(self.alice_user)
        self.assertFalse(Member.search([]))
        pool.action_sign_off()
        mine = Member.search([])
        self.assertEqual(mine.employee_id, self.alice)
        self.assertAlmostEqual(mine.amount_total, 15.0)
        self.assertEqual(mine.pool_id.name, pool.name)
        bob = self.member(pool, self.bob).with_user(self.alice_user)
        with self.assertRaises(AccessError):
            bob.read(['amount_total'])
        with self.assertRaises(AccessError):
            mine.write({'adjustment': 5.0})
        with self.assertRaises(AccessError):
            self.env['tip.pool.source'].with_user(self.alice_user).search([])
        # The statement prints for her own share.
        html = self.env['ir.actions.report'].with_user(self.alice_user)._render_qweb_html(
            'pos_tip_pool.report_tip_statement', mine.ids)[0].decode()
        self.assertIn('Alice', html)
