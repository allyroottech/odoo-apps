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
    'name': 'POS Tip Pool - Payroll',
    'version': '19.0.1.0.0',
    'category': 'Human Resources/Payroll',
    'summary': 'Pay signed-off tip shares through payslips: one Tips input on each employee\'s draft payslip',
    'description': """
POS Tip Pool - Payroll
======================
Link between POS Tip Pool and Odoo Payroll, installed on its own when both are.

* Sharing rules can pay out through payslips instead of journal entries.
* Paying out a signed-off pool adds a Tips input to the draft payslip of each
  employee for the period. People without a draft payslip yet are listed; pay
  out again once their payslip exists.
* Reopening a pool removes its inputs from payslips that are still drafts.
    """,
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'depends': ['pos_tip_pool', 'hr_payroll'],
    'data': [
        'data/hr_payslip_input_type_data.xml',
        'views/tip_policy_views.xml',
        'views/tip_pool_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'price': 0.0,
    'currency': 'USD',
}
