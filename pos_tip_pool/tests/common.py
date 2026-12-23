# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import Command, fields

from odoo.addons.point_of_sale.tests.common import CommonPosTest


class TipPoolCommon(CommonPosTest):
    """A restaurant with one till (USD, cash and bank) and five people.

    * Alice and Bob: servers (10 points, keep 30 % of their own tips)
    * Carl: bartender (8 points)
    * Dina: runner (5 points)
    * Max: manager (left out of the pool)
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # The test user also runs HR and Attendances.
        env.user.group_ids += env.ref('hr.group_hr_user') + env.ref('hr_attendance.group_hr_attendance_manager')
        cls.company = env.company
        cls.company.partner_id.tz = 'UTC'
        env.user.tz = 'UTC'
        cls.currency = cls.company.currency_id
        cls.config = cls.pos_config_usd
        cls.tip_product = env.ref('point_of_sale.product_product_tip')
        cls.tip_product.product_tmpl_id.write({'active': True, 'available_in_pos': True, 'taxes_id': [Command.clear()]})
        cls.config.write({'iface_tipproduct': True, 'tip_product_id': cls.tip_product.id})
        cls.food = env['product.product'].create({
            'name': 'Steak', 'type': 'consu', 'available_in_pos': True, 'lst_price': 100.0,
            'taxes_id': [Command.clear()],
        })
        cls.service = env['product.product'].create({
            'name': 'Service 10%', 'type': 'service', 'available_in_pos': True, 'lst_price': 10.0,
            'taxes_id': [Command.clear()],
        })
        Role = env['tip.role']
        cls.role_server = Role.create({'name': 'Server', 'points': 10, 'keep_percent': 30})
        cls.role_bar = Role.create({'name': 'Bartender', 'points': 8})
        cls.role_runner = Role.create({'name': 'Runner', 'points': 5})
        cls.role_manager = Role.create({'name': 'Manager', 'points': 0})
        Employee = env['hr.employee']
        # Flexible hours: Attendances counts every hour worked, with no lunch break taken off.
        cls.calendar = env['resource.calendar'].create({
            'name': 'Flexible', 'calendar_type': 'undefined', 'company_id': cls.company.id})

        def employee(name, role, **vals):
            return Employee.create(dict({
                'name': name, 'tip_role_id': role.id, 'company_id': cls.company.id,
                'resource_calendar_id': cls.calendar.id,
            }, **vals))

        cls.alice = employee('Alice', cls.role_server)
        cls.bob = employee('Bob', cls.role_server)
        cls.carl = employee('Carl', cls.role_bar)
        cls.dina = employee('Dina', cls.role_runner)
        cls.max = employee('Max', cls.role_manager)
        cls.policy = env['tip.policy'].create({
            'name': 'Dining Room',
            'pos_config_ids': [Command.set(cls.config.ids)],
            'split_method': 'hours',
            'excluded_role_ids': [Command.set(cls.role_manager.ids)],
            'payable_account_id': cls.company_data['default_account_payable'].id,
            'payout_journal_id': cls.company_data['default_journal_cash'].id,
        })
        cls.now = fields.Datetime.now().replace(microsecond=0)

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def sell(self, employee, tip=0.0, payments=None, food=1, service=0, config=None):
        """A paid order served by ``employee``: ``food`` steaks, ``service`` service lines and a tip.

        ``payments``: list of (payment method, amount); by default all by bank.
        """
        config = config or self.config
        lines = []
        if food:
            lines.append({'product_id': self.food.id, 'qty': food})
        if service:
            lines.append({'product_id': self.service.id, 'qty': service})
        if tip:
            lines.append({'product_id': self.tip_product.id, 'qty': 1, 'price_unit': tip})
        total = food * self.food.lst_price + service * self.service.lst_price + tip
        payments = payments or [(self.bank_payment_method, total)]
        order, _refund = self.create_backend_pos_order({
            'pos_config': config,
            'order_data': {'employee_id': employee.id if employee else False},
            'line_data': lines,
            'payment_data': [{'payment_method_id': method.id, 'amount': amount} for method, amount in payments],
        })
        return order

    def close(self, config=None):
        session = (config or self.config).current_session_id
        result = session.close_session_from_ui()
        self.assertTrue(result.get('successful', result.get('status', True)), result)
        self.assertEqual(session.state, 'closed')
        return session

    def work(self, employee, hours, start=None, closed=True):
        start = start or self.now - timedelta(hours=hours)
        return self.env['hr.attendance'].create({
            'employee_id': employee.id,
            'check_in': start,
            'check_out': start + timedelta(hours=hours) if closed else False,
        })

    def make_pool(self, policy=None, **vals):
        return self.env['tip.pool'].create(dict({
            'policy_id': (policy or self.policy).id,
            'period_type': 'custom',
            'date_from': self.now - timedelta(days=1),
            'date_to': self.now + timedelta(days=1),
        }, **vals))

    def member(self, pool, employee):
        return pool.member_ids.filtered(lambda member: member.employee_id == employee)

    def shares(self, pool):
        return {member.employee_id.name: member.amount_total for member in pool.member_ids}
