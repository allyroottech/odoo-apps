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

from datetime import timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user
from odoo.tools.safe_eval import safe_eval

from .common import ReadyToInvoiceCommon

OWN_ACTION = 'sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_action'
ALL_ACTION = 'sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_all_action'
SEE_ALL = 'sale_ready_to_invoice_dashboard.group_ready_to_invoice_see_all'


@tagged('post_install', '-at_install')
class TestReadyToInvoiceViews(ReadyToInvoiceCommon):

    def test_actions_and_views_load(self):
        user = new_test_user(self.env, 'rti_views', groups=f'sales_team.group_sale_salesman,{SEE_ALL}')
        kanban = self.env.ref('sale_ready_to_invoice_dashboard.sale_order_ready_to_invoice_kanban_view')
        for xmlid in (OWN_ACTION, ALL_ACTION):
            action = self.env.ref(xmlid)
            self.assertEqual(action.res_model, 'sale.order')
            self.assertEqual(action.view_mode, 'kanban,list,form')
            self.assertEqual(action.view_ids.sorted('sequence')[:1].view_id, kanban)
            self.assertEqual(action.search_view_id, self.env.ref('sale.sale_order_view_search_inherit_sale'))
            context = safe_eval(action.context)
            self.assertEqual(context.get('search_default_delivered_not_invoiced_aging'), 1)
            views = [(v.view_id.id, v.view_mode) for v in action.view_ids] + [(False, 'list'), (False, 'form')]
            result = self.env['sale.order'].with_user(user).get_views(
                views + [(action.search_view_id.id, 'search')], {'action_id': action.id})
            self.assertIn('fully_delivery_date', result['models']['sale.order']['fields'])
            self.assertIn('user_id', result['models']['sale.order']['fields'])
            self.assertIn('fully_delivery_date', result['views']['kanban']['arch'])
            self.assertIn('remaining_days', result['views']['kanban']['arch'])
            self.assertIn('delivered_not_invoiced_aging', result['views']['search']['arch'])
        self.assertEqual(safe_eval(self.env.ref(ALL_ACTION).context).get('group_by'), 'user_id')

    def test_grouped_kanban_read(self):
        o1 = self._create_order([(self.product, 1)], user=self.salesman_1)
        o2 = self._create_order([(self.product, 1)], user=self.salesman_2)
        old = fields.Datetime.now() - timedelta(days=10)
        self._deliver_all(o1, old)
        self._deliver_all(o2, old)
        domain = self._action_domain(ALL_ACTION, self.env.user) + self._aging_filter_domain()
        res = self.env['sale.order'].web_read_group(
            domain + [('id', 'in', (o1 | o2).ids)], ['user_id'], ['__count'],
            auto_unfold=True, unfold_read_specification={'fully_delivery_date': {}, 'amount_total': {}},
        )
        groups = {g['user_id'][0]: g for g in res['groups']}
        self.assertEqual(set(groups), {self.salesman_1.id, self.salesman_2.id})
        self.assertEqual(groups[self.salesman_1.id]['__count'], 1)

    def test_fields_metadata(self):
        field = self.env['sale.order']._fields['fully_delivery_date']
        self.assertTrue(field.store)
        self.assertEqual(field.type, 'date')
        self.assertIn('fully_delivery_date', self.env['sale.order'].fields_get(['fully_delivery_date']))


@tagged('post_install', '-at_install')
class TestComputePerformance(ReadyToInvoiceCommon):

    def _make_delivered(self, count):
        orders = self.env['sale.order'].create([{
            'partner_id': self.partner.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1})],
        } for _i in range(count)])
        orders.action_confirm()
        pickings = orders.picking_ids
        pickings.move_ids.write({'quantity': 1, 'picked': True})
        pickings.button_validate()
        self.assertTrue(all(o.delivery_status == 'full' for o in orders))
        return orders

    def _recompute_queries(self, orders):
        self.env.invalidate_all()
        field = orders._fields['fully_delivery_date']
        self.env.add_to_compute(field, orders)
        start = self.cr.sql_log_count
        orders.flush_recordset(['fully_delivery_date'])
        return self.cr.sql_log_count - start

    def test_recompute_is_batched(self):
        small = self._make_delivered(5)
        big = self._make_delivered(60)
        q_small = self._recompute_queries(small)
        q_big = self._recompute_queries(big)
        # prefetching: query count must not grow linearly with the number of orders
        self.assertLessEqual(q_big, q_small + 10, f"{q_small} queries for 5 orders vs {q_big} for 60")
        self.assertTrue(all(big.mapped('fully_delivery_date')))


@tagged('post_install', '-at_install')
class TestReadyToInvoiceTour(HttpCase, ReadyToInvoiceCommon):

    def test_tour(self):
        seller_a = new_test_user(self.env, 'rti_tour_a', name='RTI Tour Seller A',
                                 groups=f'sales_team.group_sale_salesman,{SEE_ALL}')
        seller_b = new_test_user(self.env, 'rti_tour_b', name='RTI Tour Seller B',
                                 groups='sales_team.group_sale_salesman')
        old = fields.Datetime.now() - timedelta(days=10)
        for name, user, dt in (('RTI Tour Customer A', seller_a, old),
                               ('RTI Tour Customer B', seller_b, old),
                               ('RTI Tour Customer Recent', seller_a, fields.Datetime.now())):
            order = self._create_order([(self.product, 1)], user=user,
                                       partner_id=self.env['res.partner'].create({'name': name}).id)
            self._deliver_all(order, dt)
            self.assertIn(order, self._pending())
        self.start_tour('/odoo', 'sale_ready_to_invoice_dashboard_tour', login='rti_tour_a')
