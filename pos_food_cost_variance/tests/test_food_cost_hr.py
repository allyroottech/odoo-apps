# -*- coding: utf-8 -*-

import unittest

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from odoo.addons.pos_food_cost_variance.tests.common import FoodCostCommon


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestFoodCostHr(FoodCostCommon):
    """With Point of Sale HR (optional, not a dependency), the employee logged
    in the session acts, with its Point of Sale HR level."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'employee_id' not in cls.env['pos.session']._fields:
            raise unittest.SkipTest('Point of Sale HR is not installed')
        Employee = cls.env['hr.employee'].sudo()  # test data: the test user has no HR rights
        cls.emp_cashier = Employee.create({'name': 'Ann Cashier'})
        cls.emp_minimal = Employee.create({'name': 'Bob Minimal'})
        cls.emp_supervised = Employee.create({'name': 'Dee Supervised'})
        cls.emp_no_level = Employee.create({'name': 'Eve Nolevel'})
        cls.emp_manager = Employee.create({'name': 'Cid Manager'})
        cls.pos_config_usd.write({
            'module_pos_hr': True,
            'cashier_employee_ids': [Command.set(cls.emp_cashier.ids)],
            'restrictive_employee_ids': [Command.set(cls.emp_minimal.ids)],
            'supervised_employee_ids': [Command.set(cls.emp_supervised.ids)],
            'manager_employee_ids': [Command.set(cls.emp_manager.ids)],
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
        session.sudo().employee_id = self.emp_minimal
        self.assertEqual(session._food_get_actor()['role'], 'restricted')
        session.sudo().employee_id = self.emp_supervised
        self.assertEqual(session._food_get_actor()['role'], 'restricted')
        session.sudo().employee_id = self.emp_no_level
        self.assertEqual(session._food_get_actor()['role'], 'restricted')
        session.sudo().employee_id = self.emp_manager
        self.assertEqual(session._food_get_actor()['role'], 'manager')
        # No employee logged in, or POS HR disabled: the user acts.
        session.sudo().employee_id = False
        actor = session._food_get_actor()
        self.assertEqual((actor['role'], actor['employee_name'], actor['vals']), ('cashier', False, {}))
        session.sudo().employee_id = self.emp_minimal
        self.pos_config_usd.sudo().module_pos_hr = False
        self.assertEqual(session._food_get_actor()['role'], 'cashier')

    def test_waste_linked_to_logged_employee(self):
        session = self._session(self.emp_cashier)
        self.assertTrue(session.food_get_waste_options()['products'])
        result = session.food_log_waste(self.burger.id, 1)
        waste = self.env['pos.food.waste'].search([('name', '=', result['name'])])
        self.assertEqual(waste.employee_name, 'Ann Cashier')
        self.assertEqual(waste.user_id, self.pos_user)

    def test_minimal_employee_cannot_log_waste_or_skip(self):
        session = self._session(self.emp_minimal)
        with self.assertRaises(AccessError):
            session.food_get_waste_options()
        with self.assertRaises(AccessError):
            session.food_log_waste(self.burger.id, 1)
        spot = session.food_get_spot_count()
        self.assertFalse(spot['can_skip'])
        with self.assertRaises(AccessError):
            session.food_submit_spot_count(skipped=True)
        # Counting stays possible, and is linked to the employee.
        result = session.food_submit_spot_count(
            [{'product_id': item['product_id'], 'qty': 1} for item in spot['items']])
        count = self.env['pos.food.count'].search([('name', '=', result['name'])])
        self.assertEqual(count.state, 'done')
        self.assertEqual(count.counted_by_name, 'Bob Minimal')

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
