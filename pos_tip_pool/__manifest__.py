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
    'name': 'POS Tip Pool',
    'version': '18.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Share POS and cash tips fairly by hours from Attendances and role points, '
               'with tip-outs, card fees, manager sign-off, payout entries and a My Tips page',
    'description': """
POS Tip Pool
============
Share the tips of your tills between the staff who earned them, and show
everyone how their share was worked out.

* Tips from POS orders of closed sessions, card and cash kept apart, with the
  employee who served each order. Cash tips, card terminal totals and event
  tips are added by hand.
* Service charge products: added to the tips, shared on their own or kept out.
* Card fee: an optional percentage taken off card tips before sharing.
* Sharing rules: hours, role points, points x hours or equal shares. Hours
  come from Attendances; hours typed by hand are kept; missing check-outs are
  flagged.
* Staff keep part of their own tips; tip-outs to support roles as a percentage
  of the tips or of the sales; roles left out of the pool.
* Shares are rounded to the currency and always add up to the pool.
* Manager adjustments that net to zero, each with a reason; sign-off locks the
  pool; every change is logged.
* Payout as draft journal entries, or as payslip inputs with Odoo Payroll.
* Distribution sheet with a signature column and a statement per employee.
* My Tips: every employee sees their own shares and how each was worked out.
    """,
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'depends': ['pos_hr', 'hr_attendance'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/ir_sequence_data.xml',
        'data/tip_role_data.xml',
        'report/tip_pool_reports.xml',
        'report/tip_pool_sheet.xml',
        'report/tip_statement.xml',
        'views/tip_role_views.xml',
        'views/tip_policy_views.xml',
        'views/tip_pool_member_views.xml',
        'views/tip_pool_views.xml',
        'views/hr_employee_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_tests': [
            'pos_tip_pool/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'price': 0.0,
    'currency': 'USD',
}
