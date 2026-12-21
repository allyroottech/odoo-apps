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

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import tagged
from odoo.tests.common import new_test_user

from .common import ReadyToInvoiceCommon

OWN_ACTION = 'sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_action'
ALL_ACTION = 'sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_all_action'
ROOT_MENU = 'sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_menu_root'
ALL_MENU = 'sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_all_menu'
SEE_ALL = 'sale_ready_to_invoice_dashboard.group_ready_to_invoice_see_all'


@tagged('post_install', '-at_install')
class TestReadyToInvoiceSecurity(ReadyToInvoiceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.see_all_user = new_test_user(cls.env, 'rti_see_all', groups=f'sales_team.group_sale_salesman,{SEE_ALL}')
        cls.see_all_only = new_test_user(cls.env, 'rti_see_all_only', groups=f'base.group_user,{SEE_ALL}')
        cls.manager = new_test_user(cls.env, 'rti_manager', groups='sales_team.group_sale_manager')
        cls.internal = new_test_user(cls.env, 'rti_internal', groups='base.group_user')

    def setUp(self):
        super().setUp()
        self.order_1 = self._create_order([(self.product, 1)], user=self.salesman_1)
        self.order_2 = self._create_order([(self.product, 1)], user=self.salesman_2)
        self._deliver_all(self.order_1)
        self._deliver_all(self.order_2)
        self.orders = self.order_1 | self.order_2

    def _search_action(self, xmlid, user):
        domain = self._action_domain(xmlid, user)
        return self.env['sale.order'].with_user(user).search(domain + [('id', 'in', self.orders.ids)])

    def test_group_definition(self):
        group = self.env.ref(SEE_ALL)
        # v19: the group widens visibility only; it does not grant Sales rights itself
        self.assertFalse(group.implied_ids)
        self.assertNotIn(group, self.env.ref('sales_team.group_sale_manager').all_implied_ids,
                         "must be granted explicitly, not via Sales Administrator")
        rule = self.env.ref('sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_rule_see_all')
        self.assertEqual(rule._name, 'ir.rule')
        self.assertEqual((rule.model_id.model, rule.groups, rule.domain_force),
                         ('sale.order', group, "[(1, '=', 1)]"))
        self.assertFalse(self.env['ir.model.access'].search([('group_id', '=', group.id)]),
                         "model access still comes from the Sales groups")

    def test_own_action_shows_only_own_orders(self):
        self.assertEqual(self._search_action(OWN_ACTION, self.salesman_1), self.order_1)
        self.assertEqual(self._search_action(OWN_ACTION, self.salesman_2), self.order_2)

    def test_own_action_own_only_even_for_manager_and_see_all(self):
        self.assertFalse(self._search_action(OWN_ACTION, self.manager), "uid baked in the domain")
        self.assertFalse(self._search_action(OWN_ACTION, self.see_all_user))

    def test_all_action_restricted_by_access_for_plain_salesman(self):
        self.assertEqual(self._search_action(ALL_ACTION, self.salesman_1), self.order_1)

    def test_all_action_with_see_all_group(self):
        self.assertEqual(self._search_action(ALL_ACTION, self.see_all_user), self.orders)
        # widening is model-wide (documented trade-off): plain read works too
        self.order_2.with_user(self.see_all_user).check_access('read')
        self.order_2.with_user(self.see_all_user).check_access('write')
        with self.assertRaises(AccessError):
            self.order_2.with_user(self.see_all_user).check_access('unlink')

    def test_see_all_alone_grants_no_sales_access(self):
        # v19 semantics (unlike v20, where the group implies the basic Sales
        # right): the group only widens the record rules of a Sales user; on
        # its own it gives neither model access nor the app menu.
        self.assertFalse(self.see_all_only.has_group('sales_team.group_sale_salesman'))
        with self.assertRaises(AccessError):
            self._search_action(ALL_ACTION, self.see_all_only)
        self.assertNotIn(self.env.ref(ROOT_MENU).id,
                         self.env['ir.ui.menu'].with_user(self.see_all_only)._visible_menu_ids())

    def test_plain_salesman_cannot_read_others(self):
        with self.assertRaises(AccessError):
            self.order_2.with_user(self.salesman_1).check_access('read')

    def test_internal_user_without_sales_has_no_access(self):
        with self.assertRaises(AccessError):
            self.env['sale.order'].with_user(self.internal).search([])

    def test_menu_visibility(self):
        root = self.env.ref(ROOT_MENU)
        sub = self.env.ref(ALL_MENU)

        def visible(user):
            return self.env['ir.ui.menu'].with_user(user)._visible_menu_ids()

        self.assertNotIn(root.id, visible(self.internal), "only sales users see the app")
        self.assertIn(root.id, visible(self.salesman_1))
        self.assertNotIn(sub.id, visible(self.salesman_1))
        self.assertNotIn(sub.id, visible(self.manager), "manager needs the explicit group")
        self.assertIn(root.id, visible(self.see_all_user))
        self.assertIn(sub.id, visible(self.see_all_user))
        self.assertEqual(root.web_icon, 'sale_ready_to_invoice_dashboard,static/description/icon.png')
        self.assertFalse(root.parent_id, "standalone app (root menu)")

    def test_multi_company(self):
        company_b = self.env['res.company'].create({'name': 'RTI Company B'})
        user_b = new_test_user(
            self.env, 'rti_see_all_ab', groups=f'sales_team.group_sale_salesman,{SEE_ALL}',
            company_id=self.company.id, company_ids=[Command.set((self.company | company_b).ids)],
        )
        order_b = self.env['sale.order'].with_company(company_b).create({
            'partner_id': self.partner.id, 'user_id': self.salesman_1.id, 'company_id': company_b.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1})],
        })
        order_b.action_confirm()
        self._validate(order_b.picking_ids)
        self.assertEqual(order_b.delivery_status, 'full')
        self.orders |= order_b
        # see-all user restricted to company A: still never sees company B
        self.assertEqual(self._search_action(ALL_ACTION, self.see_all_user), self.order_1 | self.order_2)
        # same user rights, both companies allowed but only A active
        domain = self._action_domain(ALL_ACTION, user_b)

        def search_as_b(company_ids):
            return self.env['sale.order'].with_user(user_b).with_context(
                allowed_company_ids=company_ids).search(domain + [('id', 'in', self.orders.ids)])

        self.assertEqual(search_as_b(self.company.ids), self.order_1 | self.order_2)
        self.assertEqual(search_as_b(company_b.ids), order_b)
        self.assertEqual(search_as_b((self.company | company_b).ids), self.orders)
