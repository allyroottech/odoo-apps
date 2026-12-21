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
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import ReplyWatchCase


@tagged('post_install', '-at_install')
class TestReplyWatch(ReplyWatchCase):

    def test_customer_reply_flags_order(self):
        order = self._order()
        self._customer_writes(order)
        self.assertTrue(order.customer_reply_pending)
        self.assertTrue(order.customer_reply_date)
        self.assertFalse(self._cover_activities(order), "Salesperson is not away: no cover activity")

    def test_cover_gets_activity_when_away(self):
        self.salesperson.sale_cover_user_id = self.cover
        self._set_away(self.salesperson)
        order = self._order()
        self.assertTrue(order.salesperson_away)
        self.assertEqual(order.sales_cover_user_id, self.cover)
        self._customer_writes(order, body="<p>Please change the delivery address.</p>")
        activity = self._cover_activities(order)
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.cover)
        self.assertIn('SARW Salesperson', activity.summary)
        self.assertIn('change the delivery address', activity.note)
        self.assertIn('SARW Customer', activity.note)

    def test_team_leader_is_fallback(self):
        self._set_away(self.salesperson)
        order = self._order()
        self._customer_writes(order)
        self.assertEqual(self._cover_activities(order).user_id, self.leader)

    def test_away_cover_is_skipped(self):
        self.salesperson.sale_cover_user_id = self.cover
        self._set_away(self.salesperson)
        self._set_away(self.cover)
        order = self._order()
        self._customer_writes(order)
        self.assertEqual(self._cover_activities(order).user_id, self.leader)

    def test_cover_without_access_is_skipped(self):
        self.salesperson.sale_cover_user_id = self.own_docs_colleague
        self._set_away(self.salesperson)
        order = self._order()
        self.assertEqual(order.sales_cover_user_id, self.leader)
        self._customer_writes(order)
        self.assertEqual(self._cover_activities(order).user_id, self.leader)

    def test_nobody_to_cover_posts_note(self):
        self._set_away(self.salesperson)
        self.team.user_id = self.salesperson
        order = self._order()
        self.assertFalse(order.sales_cover_user_id)
        self._customer_writes(order)
        self.assertFalse(self._cover_activities(order))
        self.assertTrue(order.customer_reply_pending)
        note = order.message_ids.filtered(lambda m: 'no colleague is set to cover' in (m.body or ''))
        self.assertEqual(len(note), 1)

    def test_one_activity_for_several_replies(self):
        self._set_away(self.salesperson)
        order = self._order()
        self._customer_writes(order, body="First")
        self._customer_writes(order, body="Second")
        self.assertEqual(len(self._cover_activities(order)), 1)

    def test_new_activity_after_previous_one_is_done(self):
        self._set_away(self.salesperson)
        order = self._order()
        self._customer_writes(order)
        self._cover_activities(order).action_feedback(feedback="Called back")
        self._customer_writes(order, body="One more question")
        self.assertEqual(len(self._cover_activities(order)), 1)

    def test_answer_to_customer_clears_flag(self):
        order = self._order()
        self._customer_writes(order)
        order.with_user(self.cover).message_post(
            body="We will deliver on Monday.", message_type='comment',
            subtype_xmlid='mail.mt_comment')
        self.assertFalse(order.customer_reply_pending)

    def test_internal_note_keeps_flag(self):
        order = self._order()
        self._customer_writes(order)
        order.with_user(self.cover).message_post(
            body="Checking with the warehouse", message_type='comment',
            subtype_xmlid='mail.mt_note')
        self.assertTrue(order.customer_reply_pending)

    def test_away_without_end_date(self):
        self.salesperson.sale_away_from = fields.Datetime.now() - timedelta(hours=1)
        self.assertTrue(self.salesperson._sale_is_away())
        self.salesperson.sale_away_from = fields.Datetime.now() + timedelta(days=1)
        self.assertFalse(self.salesperson._sale_is_away(), "Away starts in the future")

    def test_away_dates_order_enforced(self):
        now = fields.Datetime.now()
        with self.assertRaises(Exception), mute_logger('odoo.sql_db'):
            with self.env.cr.savepoint():
                self.salesperson.write({'sale_away_from': now, 'sale_away_to': now - timedelta(days=1)})

    def test_salesperson_sets_own_away_dates(self):
        now = fields.Datetime.now()
        self.salesperson.with_user(self.salesperson).write({
            'sale_away_from': now - timedelta(hours=1),
            'sale_away_to': now + timedelta(days=2),
            'sale_cover_user_id': self.cover.id,
        })
        self.assertTrue(self.salesperson.with_user(self.salesperson).sale_is_away)

    def test_system_messages_ignored(self):
        order = self._order()
        order.message_post(body="Status changed", message_type='notification', author_id=self.customer.id)
        self.assertFalse(order.customer_reply_pending)

    def test_portal_customer_comment(self):
        portal = self.env['res.users'].create({
            'name': 'SARW Portal', 'login': 'sarw_portal', 'email': 'sarw.portal@example.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self._set_away(self.salesperson)
        order = self._order()
        order.message_post(body="Question from the portal", message_type='comment',
                           author_id=portal.partner_id.id, subtype_xmlid='mail.mt_comment')
        self.assertTrue(order.customer_reply_pending)
        self.assertEqual(self._cover_activities(order).user_id, self.leader)

    def test_incoming_email_through_mail_gateway(self):
        self.salesperson.sale_cover_user_id = self.cover
        self._set_away(self.salesperson)
        order = self._order()
        sent = order.with_user(self.salesperson).message_post(
            body="Here is your quotation", message_type='comment', subtype_xmlid='mail.mt_comment',
            partner_ids=self.customer.ids)
        raw = (
            "From: SARW Customer <sarw.customer@example.com>\r\n"
            "To: sales@example.com\r\n"
            "Subject: Re: your quotation\r\n"
            f"In-Reply-To: {sent.message_id}\r\n"
            f"References: {sent.message_id}\r\n"
            "Message-ID: <sarw-reply-1@example.com>\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n"
            "\r\n"
            "Looks good, but can we get 10 more?\r\n"
        )
        thread_id = self.env['mail.thread'].message_process(None, raw)
        self.assertEqual(thread_id, order.id)
        self.assertTrue(order.customer_reply_pending)
        activity = self._cover_activities(order)
        self.assertEqual(activity.user_id, self.cover)
        self.assertIn('10 more', activity.note)

    def test_expired_away_dates_is_not_away(self):
        now = fields.Datetime.now()
        self.salesperson.write({
            'sale_away_from': now - timedelta(days=10),
            'sale_away_to': now - timedelta(days=1),
        })
        order = self._order()
        self.assertFalse(order.salesperson_away)
        self._customer_writes(order)
        self.assertFalse(self._cover_activities(order))

    def test_order_without_salesperson(self):
        order = self._order()
        order.user_id = False
        self._customer_writes(order)
        self.assertTrue(order.customer_reply_pending)
        self.assertFalse(order.salesperson_away)
        self.assertFalse(self._cover_activities(order))

    def test_banner_texts(self):
        self.salesperson.sale_cover_user_id = self.cover
        self._set_away(self.salesperson)
        order = self._order()
        self.assertFalse(order.reply_watch_pending_text)
        self.assertEqual(order.reply_watch_away_text,
                         "SARW Salesperson is away. Customer replies go to SARW Cover.")
        self._customer_writes(order)
        self.assertIn("is waiting for an answer", order.reply_watch_pending_text)
        self.team.user_id = self.salesperson
        self.salesperson.sale_cover_user_id = False
        order.invalidate_recordset()
        self.assertEqual(order.reply_watch_away_text,
                         "SARW Salesperson is away and nobody is set to cover customer replies.")
        self.assertFalse(self._order(user=self.cover).reply_watch_away_text)

    def test_mark_as_handled(self):
        order = self._order()
        self._customer_writes(order)
        order.with_user(self.cover).action_mark_reply_handled()
        self.assertFalse(order.customer_reply_pending)

    def test_flag_not_copied(self):
        order = self._order()
        self._customer_writes(order)
        self.assertFalse(order.copy().customer_reply_pending)

    def test_filters(self):
        self._set_away(self.salesperson)
        away_order = self._order()
        present_order = self._order(user=self.cover)
        self._customer_writes(away_order)
        Order = self.env['sale.order']
        self.assertIn(away_order, Order.search([('customer_reply_pending', '=', True)]))
        self.assertNotIn(present_order, Order.search([('customer_reply_pending', '=', True)]))
        away = Order.search([('salesperson_away', '=', True)])
        self.assertIn(away_order, away)
        self.assertNotIn(present_order, away)
        self.assertIn(present_order, Order.search([('salesperson_away', '=', False)]))
        self.assertIn(present_order, Order.search([('salesperson_away', '!=', True)]))

    def test_salesperson_sets_own_cover(self):
        self.salesperson.with_user(self.salesperson).write({'sale_cover_user_id': self.cover.id})
        self.assertEqual(self.salesperson.sale_cover_user_id, self.cover)
        self.assertIn('sale_cover_user_id', self.salesperson.with_user(self.salesperson).read(
            ['sale_cover_user_id'])[0])

    def test_time_off_counts_as_away(self):
        if 'hr.leave' not in self.env:
            self.skipTest("Time Off (hr_holidays) is not installed")
        employee = self.env['hr.employee'].create({
            'name': 'SARW Salesperson', 'user_id': self.salesperson.id})
        leave_type = self.env['hr.leave.type'].create({
            'name': 'SARW Holiday', 'requires_allocation': 'no', 'leave_validation_type': 'no_validation'})
        today = fields.Date.context_today(self.salesperson)
        leave = self.env['hr.leave'].create({
            'employee_id': employee.id, 'holiday_status_id': leave_type.id,
            'request_date_from': today - timedelta(days=1),
            'request_date_to': today + timedelta(days=1),
        })
        if leave.state != 'validate':
            leave.action_approve()
        self.assertTrue(self.salesperson._sale_is_away())
        order = self._order()
        self._customer_writes(order)
        self.assertEqual(self._cover_activities(order).user_id, self.leader)
