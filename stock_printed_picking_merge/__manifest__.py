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
    'name': 'Printed Delivery Merge & Reprint Alert',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Merge delivery lines into the printed picking: a new line on a confirmed sale '
               'order is added to the existing delivery order instead of a second delivery. '
               'Reprint delivery alert with a Changed After Printing banner, a note of the added '
               'lines and a reprint picking filter. On or off per company.',
    'description': """
        Odoo never adds new stock moves to a transfer that was already
        printed. A line added to a confirmed sales order (or a quantity
        increased) after the delivery slip was printed therefore gets its
        own, second delivery for the same order.

        - New moves join the open transfer of the same order and route,
          printed or not (draft, waiting, ready - never done or cancelled).
        - The transfer is flagged "Changed After Printing", shows a warning
          banner and logs which lines were added, so the warehouse knows to
          print it again. Printing it again clears the flag.
        - "Changed After Printing" filter on transfers.
        - Per-company switch in Inventory settings (on after install).
    """,
    'depends': ['stock'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/stock_picking_views.xml',
    ],
    'assets': {
        'web.assets_tests': [
            'stock_printed_picking_merge/static/tests/tours/**/*',
        ],
    },
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
