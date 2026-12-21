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

from odoo.tests import HttpCase, tagged

from .common import ReplyWatchCase


@tagged('post_install', '-at_install')
class TestReplyWatchUi(HttpCase, ReplyWatchCase):

    def test_banners_and_mark_handled(self):
        self.salesperson.sale_cover_user_id = self.cover
        self._set_away(self.salesperson)
        order = self._order()
        self._customer_writes(order)
        self.start_tour(f'/odoo/action-sale.action_quotations_with_onboarding/{order.id}',
                        'sale_absent_reply_watch_tour', login='admin')
        self.assertFalse(order.customer_reply_pending)

    def test_reply_from_chatter_clears_banner(self):
        order = self._order()
        self._customer_writes(order)
        self.start_tour(f'/odoo/action-sale.action_quotations_with_onboarding/{order.id}',
                        'sale_absent_reply_watch_reply_tour', login='admin')
        self.assertFalse(order.customer_reply_pending)
        self.assertTrue(order.message_ids.filtered(lambda m: 'next Monday' in (m.body or '')))
