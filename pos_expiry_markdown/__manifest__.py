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
    'name': 'POS Near-Expiry Auto Markdown',
    'version': '19.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Automatic tiered discounts at the POS for lots close to their expiry or '
               'best-before date, with blocking of expired lots, markdown labels and audit',
    'description': """
POS Near-Expiry Auto Markdown
=============================
Sell short-dated stock instead of throwing it away, without stickers.

* Markdown rules per product, product category or for every product, with
  tiers such as "7 days left: 20 %", "2 days left: 50 %", "expired: block".
* Days are counted from the lot's expiration date or best-before date.
* At the POS the discount is applied automatically as soon as a lot is set on
  a line: lot popup, automatic lot selection, lot or GS1 barcode (AI 17 / 15),
  editing the lot of a line. Works offline. Shown on the line and the receipt.
* The server recomputes every markdown from the lot when the order is synced
  and flags discounts above the rule and blocked lots that were sold.
* Near-expiry stock list refreshed every day, with printable markdown labels
  for lots entering a new tier.
* Markdown report: revenue recovered and discount given per product and POS.
    """,
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'depends': ['point_of_sale', 'product_expiry'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'views/pos_expiry_markdown_rule_views.xml',
        'views/pos_expiry_markdown_item_views.xml',
        'views/pos_order_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
        'report/markdown_label_report.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_expiry_markdown/static/src/app/**/*',
        ],
        'web.assets_tests': [
            'pos_expiry_markdown/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'price': 15.0,
    'currency': 'USD',
}
