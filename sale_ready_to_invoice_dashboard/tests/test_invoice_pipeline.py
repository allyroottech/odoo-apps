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

from datetime import date

from freezegun import freeze_time

from odoo.tests import tagged

from .common import ReadyToInvoiceCommon


@tagged('post_install', '-at_install')
class TestInvoicePipeline(ReadyToInvoiceCommon):
    """Which orders enter / leave the 'ready to invoice' pipeline."""

    def test_delivery_policy_full_flow(self):
        order = self._create_order([(self.product, 2)])
        self.assertEqual(order.invoice_status, 'no', "nothing delivered yet")
        self.assertNotIn(order, self._pending())
        self._deliver_all(order, '2026-03-01 10:00:00')
        self.assertEqual(order.invoice_status, 'to invoice')
        self.assertIn(order, self._pending())
        self._invoice(order)
        self.assertEqual(order.invoice_status, 'invoiced')
        self.assertNotIn(order, self._pending(), "fully invoiced orders leave the list")
        self.assertEqual(order.fully_delivery_date, date(2026, 3, 1), "date itself is kept")

    def test_draft_invoice_already_removes_from_list(self):
        order = self._create_order([(self.product, 1)])
        self._deliver_all(order)
        self._invoice(order, post=False)
        self.assertEqual(order.invoice_status, 'invoiced')
        self.assertNotIn(order, self._pending())

    def test_ordered_policy_waits_for_delivery(self):
        order = self._create_order([(self.product_ordered, 2)])
        self.assertEqual(order.invoice_status, 'to invoice')
        self.assertNotIn(order, self._pending(), "invoiceable but not delivered yet")
        self._deliver_all(order, '2026-03-01 10:00:00')
        self.assertIn(order, self._pending())

    def test_ordered_policy_invoiced_before_delivery_never_listed(self):
        order = self._create_order([(self.product_ordered, 2)])
        self._invoice(order)
        self.assertEqual(order.invoice_status, 'invoiced')
        self._deliver_all(order, '2026-03-01 10:00:00')
        self.assertEqual(order.delivery_status, 'full')
        self.assertTrue(order.fully_delivery_date)
        self.assertNotIn(order, self._pending())

    def test_partially_invoiced_then_rest_delivered(self):
        order = self._create_order([(self.product, 4)])
        self._validate(order.picking_ids, quantity=1, backorder='create')
        self._invoice(order)
        self.assertEqual(order.invoice_status, 'no', "delivered part already billed")
        self._validate(self._outgoing(order))
        self.assertEqual(order.delivery_status, 'full')
        self.assertEqual(order.invoice_status, 'to invoice')
        self.assertIn(order, self._pending(), "remaining 3 units still to bill")
        self._invoice(order)
        self.assertNotIn(order, self._pending())

    def test_down_payment_keeps_order_listed(self):
        order = self._create_order([(self.product, 2)])
        self._deliver_all(order)
        wizard = self.env['sale.advance.payment.inv'].with_context(
            active_model='sale.order', active_ids=order.ids, active_id=order.id,
        ).create({'advance_payment_method': 'percentage', 'amount': 30})
        wizard.create_invoices()
        order.invoice_ids.action_post()
        self.assertEqual(order.invoice_status, 'to invoice')
        self.assertIn(order, self._pending(), "a down payment does not bill the delivered goods")

    def test_credit_note_reopens_order(self):
        order = self._create_order([(self.product, 2)])
        self._deliver_all(order, '2026-03-01 10:00:00')
        invoice = self._invoice(order)
        self.assertNotIn(order, self._pending())
        refund = invoice._reverse_moves()
        refund.action_post()
        self.assertEqual(order.invoice_status, 'to invoice')
        self.assertIn(order, self._pending(), "credited order is back to invoice")
        self.assertEqual(order.fully_delivery_date, date(2026, 3, 1))

    def test_upselling_is_not_listed(self):
        order = self._create_order([(self.product_ordered, 1)])
        self._invoice(order)
        self._validate(order.picking_ids, quantity=2)  # over-delivery
        self.assertIn(order.invoice_status, ('upselling', 'invoiced'))
        self.assertNotIn(order, self._pending())


@tagged('post_install', '-at_install')
class TestAgingFilter(ReadyToInvoiceCommon):
    """'Delivered, Not Invoiced (7+ days)' boundary and timezone behaviour."""

    def setUp(self):
        super().setUp()
        self.order = self._create_order([(self.product, 1)])
        self._deliver_all(self.order, '2026-01-01 23:30:00')

    def _aged(self, today, user=None):
        domain = self._aging_filter_domain(user=user, today=today)
        return self.env['sale.order'].search(domain + [('id', '=', self.order.id)])

    def test_stored_date_is_utc_date_of_date_done(self):
        # date_done is 23:30 UTC; the stored date is its UTC calendar date
        self.assertEqual(self.order.fully_delivery_date, date(2026, 1, 1))

    def test_boundary_6_7_8_days(self):
        self.assertFalse(self._aged(date(2026, 1, 7)), "6 days: not yet")
        self.assertTrue(self._aged(date(2026, 1, 8)), "exactly 7 days: included")
        self.assertTrue(self._aged(date(2026, 1, 9)), "8 days: included")
        self.assertFalse(self._aged(date(2026, 1, 1)), "same day")

    def test_filter_requires_pending_pipeline(self):
        self.assertTrue(self._aged(date(2026, 2, 1)))
        self._invoice(self.order)
        self.assertFalse(self._aged(date(2026, 2, 1)), "invoiced orders never match the aging filter")

    def test_context_today_uses_user_timezone(self):
        user = self.salesman_1
        self.order.user_id = user
        # 2026-01-07 20:00 UTC: still Jan 7 in UTC (6 days) but already Jan 8 in Tokyo (7 days)
        with freeze_time('2026-01-07 20:00:00'):
            user.tz = 'UTC'
            self.assertFalse(self._aged(None, user=user))
            user.tz = 'Asia/Tokyo'
            self.assertTrue(self._aged(None, user=user))
            user.tz = 'America/Los_Angeles'
            self.assertFalse(self._aged(None, user=user))
