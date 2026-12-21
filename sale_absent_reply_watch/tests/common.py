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
from odoo.tests import TransactionCase


class ReplyWatchCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        own = cls.env.ref('sales_team.group_sale_salesman')
        everything = cls.env.ref('sales_team.group_sale_salesman_all_leads')

        def user(login, name, group):
            return cls.env['res.users'].create({
                'name': name, 'login': login, 'email': f'{login}@example.com',
                'group_ids': [(6, 0, [group.id])],
            })

        cls.salesperson = user('sarw_sales', 'SARW Salesperson', own)
        cls.cover = user('sarw_cover', 'SARW Cover', everything)
        cls.leader = user('sarw_leader', 'SARW Leader', everything)
        cls.own_docs_colleague = user('sarw_own', 'SARW Own Docs', own)
        cls.team = cls.env['crm.team'].create({'name': 'SARW Team', 'user_id': cls.leader.id})
        cls.customer = cls.env['res.partner'].create({
            'name': 'SARW Customer', 'email': 'sarw.customer@example.com'})
        cls.product = cls.env['product.product'].create({'name': 'SARW Product', 'list_price': 10})
        cls.activity_type = cls.env.ref('sale_absent_reply_watch.mail_activity_type_customer_reply')

    def _order(self, user=None):
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'user_id': (user or self.salesperson).id,
            'team_id': self.team.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1})],
        })

    @staticmethod
    def _set_away(user, days_back=1, until_days=5):
        now = fields.Datetime.now()
        user.write({
            'out_of_office_from': now - timedelta(days=days_back),
            'out_of_office_to': now + timedelta(days=until_days),
        })

    def _customer_writes(self, order, body="Can you deliver next week?", author=None):
        return order.message_post(
            body=body, message_type='email',
            author_id=(author or self.customer).id, subtype_xmlid='mail.mt_comment')

    def _cover_activities(self, order):
        return order.activity_ids.filtered(lambda a: a.activity_type_id == self.activity_type)
