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

{
    'name': 'Customer Reply Cover: Salesperson Out of Office',
    'version': '18.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'When the salesperson is out of office, on vacation or on time off, a customer '
               'reply on a quotation or sales order goes to a colleague as an activity. Customer '
               'reply notification with a Customer Replied banner, Customer Replied and '
               'Salesperson Away filters, and a note on the order of an absent salesperson when '
               'nobody covers. Email and portal replies.',
    'description': """
        When a customer replies on a quotation or sales order while the
        salesperson is on holiday, the message only reaches the salesperson.
        Unless a colleague happens to open that order, nobody answers.

        - Adds "Away From" / "Away Until" dates to each user (My Profile)
          and, if Time Off is installed, uses approved time off too.
        - A colleague gets an activity with the customer's message: the
          salesperson's "Sales Cover" (set in My Profile) or else the sales
          team leader.
        - Every order shows "Customer Replied" until someone answers the
          customer, with a list column and a "Customer Replied" filter.
        - Banner on the order when its salesperson is away, and a
          "Salesperson Away" filter.
    """,
    'depends': ['sale'],
    'data': [
        'data/mail_activity_type_data.xml',
        'views/res_users_views.xml',
        'views/sale_order_views.xml',
    ],
    'assets': {
        'web.assets_tests': [
            'sale_absent_reply_watch/static/tests/tours/**/*',
        ],
    },
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
