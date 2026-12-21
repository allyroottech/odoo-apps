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
    'name': 'Ready to Invoice Dashboard: Delivered Not Invoiced',
    'version': '20.0.1.0.2',
    'category': 'Sales',
    'summary': 'Invoice dashboard of sales orders to invoice: delivered orders not invoiced yet, '
               'oldest first, with the days since delivery. Uninvoiced sales orders per '
               'salesperson, a Delivered, Not Invoiced filter on Sales Orders and the real last '
               'delivery date, so no pending invoice is forgotten.',
    'description': """
        Tracks Sales Orders that are fully delivered but still have an
        outstanding amount to invoice, so they don't get forgotten and
        quietly turn into lost revenue.

        - "Delivered, Not Invoiced" filter on Sales Orders, so these orders
          are easy to find regardless of who is looking at the list.
        - "Ready to Invoice" dashboard - its own app icon on the home
          screen, a Kanban grouped by Salesperson, so these orders are a
          one-click habitual check instead of something only visible from
          inside each order.

        Nothing is ever blocked. Invoice the order as usual once reviewed.
    """,
    # sale_management (not bare `sale`) is required, same reasoning as
    # sale_order_line_bulk_operations: `sale`/`sale_stock` ship the "Sales"
    # app menus with active=False, and it is sale_management's
    # post_init_hook that activates them. sale_stock is still required on
    # top of it for the delivery/picking fields this module depends on.
    'depends': ['sale_management', 'sale_stock'],
    'data': [
        'security/sale_ready_to_invoice_security.xml',
        'security/ir.access.csv',
        'views/sale_order_views.xml',
        'views/sale_order_dashboard_views.xml',
    ],
    'assets': {
        'web.assets_tests': [
            'sale_ready_to_invoice_dashboard/static/tests/tours/**/*',
        ],
    },
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
