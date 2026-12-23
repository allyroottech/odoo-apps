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
    'name': 'POS Shelf Price Guard',
    'version': '18.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Shelf labels that follow every price change, a till warning when the shelf shows '
               'a lower price, shelf audits by phone, accuracy score and MRP guard',
    'description': """
POS Shelf Price Guard
=====================
Keep shelf labels and till prices the same, and prove it.

* Label shops: the tills that sell from the same shelves, their pricelist, the
  products labelled. Odoo keeps what each label shows.
* Labels to print: every change of price, dated pricelist rule, automatic POS
  promotion, quantity price, MRP, unit price, name or barcode puts the label on
  the list, with the reason, the old and the new price. Printed in shelf order.
* Tomorrow's labels: changes that start before tomorrow's opening, printed the
  evening before.
* At the till: a line whose shelf label shows a lower price is flagged, and the
  cashier charges the shelf price in one tap. Price complaints refund the
  difference, with an optional bonus. Lines above the MRP are flagged or capped.
* Shelf audits with the phone camera or a scanner: full, random sample or one
  aisle; accuracy score against your target and a PDF report.
* Every synced sale is checked on the server: lines sold above the shelf price
  or the MRP are logged.
    """,
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'depends': ['point_of_sale'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'data/shelf_unit_price_data.xml',
        'report/report_paperformat.xml',
        'report/shelf_label_report.xml',
        'report/shelf_audit_report.xml',
        'wizard/shelf_label_print_views.xml',
        'views/shelf_audit_views.xml',
        'views/shelf_label_shop_views.xml',
        'views/shelf_label_views.xml',
        'views/shelf_price_event_views.xml',
        'views/shelf_unit_price_views.xml',
        'views/product_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_shelf_price_guard/static/src/app/**/*',
        ],
        'web.assets_backend': [
            'pos_shelf_price_guard/static/src/backend/**/*',
        ],
        'web.report_assets_common': [
            'pos_shelf_price_guard/static/src/report/**/*',
        ],
        'web.assets_tests': [
            'pos_shelf_price_guard/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'price': 25.0,
    'currency': 'USD',
}
