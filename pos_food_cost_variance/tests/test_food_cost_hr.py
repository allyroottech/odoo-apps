# -*- coding: utf-8 -*-

import unittest

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.pos_food_cost_variance.tests.common import FoodCostCommon


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestFoodCostHr(FoodCostCommon):
    """With Point of Sale HR (optional, not a dependency), the employee logged
    in the session acts, with its Point of Sale HR level (Odoo 18: basic or
    advanced, plus the POS administrator group of its user)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'employee_id' not in cls.env['pos.session']._fields:
            raise unittest.SkipTest('Point of Sale HR is not installed')
        Employee = cls.env['hr.employee'].sudo()  # test data: the test user has no HR rights
        cls.emp_cashier = Employee.create({'name': 'Ann Cashier'})
        cls.emp_manager = Employee.create({'name': 'Cid Manager'})
        pos_admin = cls.env['res.users'].create({
            'name': 'Dee Admin', 'login': 'food_hr_pos_admin',
            'groups_id': [Command.set([cls.env.ref('point_of_sale.group_pos_manager').id])],
        })
        cls.emp_admin_user = Employee.create({'name': 'Dee Admin', 'user_id': pos_admin.id})
        cls.pos_config_usd.write({
            'module_pos_hr': True,
            'basic_employee_ids': [Command.set((cls.emp_cashier | cls.emp_admin_user).ids)],
            'advanced_employee_ids': [Command.set(cls.emp_manager.ids)],
        })

    def _session(self, employee):
        """Open session with ``employee`` logged in (as Point of Sale HR does)."""
        self.sell([(self.cola, 1)])
        session = self.pos_config_usd.current_session_id
        session.employee_id = employee
        return session.with_user(self.pos_user)

    def test_actor_roles(self):
        session = self._session(self.emp_cashier)
        self.assertEqual(session._food_get_actor()['role'], 'cashier')
        session.sudo().employee_id = self.emp_admin_user  # basic access, but a POS administrator
        self.assertEqual(session._food_get_actor()['role'], 'manager')
        session.sudo().employee_id = self.emp_manager
        self.assertEqual(session._food_get_actor()['role'], 'manager')
        # No employee logged in, or POS HR disabled: the user acts.
        session.sudo().employee_id = False
        actor = session._food_get_actor()
        self.assertEqual((actor['role'], actor['employee_name'], actor['vals']), ('cashier', False, {}))
        # Odoo 18 refuses to switch POS HR off while a session is open: use a
        # POS without employee login, whose session still holds an employee.
        self.pos_config_eur.sudo().module_pos_hr = False
        self.pos_config_eur.open_ui()
        other = self.pos_config_eur.current_session_id
        other.sudo().employee_id = self.emp_manager
        self.assertEqual(other.with_user(self.pos_user)._food_get_actor()['role'], 'cashier')

    def test_waste_linked_to_logged_employee(self):
        session = self._session(self.emp_cashier)
        self.assertTrue(session.food_get_waste_options()['products'])
        result = session.food_log_waste(self.burger.id, 1)
        waste = self.env['pos.food.waste'].search([('name', '=', result['name'])])
        self.assertEqual(waste.employee_name, 'Ann Cashier')
        self.assertEqual(waste.user_id, self.pos_user)

    def test_basic_employee_counts_and_may_skip(self):
        """Odoo 18 has no minimal access level: a basic employee is a cashier."""
        session = self._session(self.emp_cashier)
        spot = session.food_get_spot_count()
        self.assertTrue(spot['can_skip'])
        result = session.food_submit_spot_count(
            [{'product_id': item['product_id'], 'qty': 1} for item in spot['items']])
        count = self.env['pos.food.count'].search([('name', '=', result['name'])])
        self.assertEqual(count.state, 'done')
        self.assertEqual(count.counted_by_name, 'Ann Cashier')

    def test_skip_linked_to_employee(self):
        session = self._session(self.emp_cashier)
        self.assertEqual(session.food_submit_spot_count(skipped=True), {'skipped': True})
        count = self.env['pos.food.count'].search([('session_id', '=', session.id)])
        self.assertEqual((count.state, count.counted_by_name), ('cancel', 'Ann Cashier'))
        self.assertIn('Ann Cashier', self.kitchen.message_ids[:1].body)

    def test_waste_limit_follows_employee_level(self):
        self.kitchen.waste_max_value = 1.0
        session = self._session(self.emp_manager)
        session.food_log_waste(self.burger.id, 1)  # 2.24, manager level: no limit
        session.sudo().employee_id = self.emp_cashier
        with self.assertRaises(ValidationError):
            session.food_log_waste(self.burger.id, 1)
