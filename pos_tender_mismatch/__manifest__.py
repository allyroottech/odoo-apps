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
    'name': 'POS Tender Mismatch Detector',
    'version': '19.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Detect payments recorded under the wrong method (cash vs card/UPI) at session closing and fix them in one click',
    'description': """
POS Tender Mismatch Detector
============================
When a cashier records a card / UPI payment as cash (or the other way round), the
session closes with a cash shortage and an equal card overage. Odoo books both as
loss/profit and nobody knows which order caused it.

This module:

* Asks the cashier for the real counted total of non-integrated bank methods
  (card machine batch total, UPI app total) instead of pre-filling the expected amount.
* Detects mirror differences between payment methods at closing and lists the
  payments that most likely were recorded under the wrong method.
* Lets an authorised user fix the payment method in one click, before the session
  is posted, so no fake loss/profit entries are created.
* Keeps a full audit log of every correction, with a per-cashier report.
    """,
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'images': [
        'static/description/banner.gif',
    ],
    'depends': ['point_of_sale'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/pos_payment_method_views.xml',
        'views/pos_tender_correction_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_tender_mismatch/static/src/app/**/*',
        ],
        'web.assets_tests': [
            'pos_tender_mismatch/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
