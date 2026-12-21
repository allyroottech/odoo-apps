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
    'name': 'Delivery Extras Control: Stop Extra Sale Order Lines',
    'version': '20.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Delivery extra product control: an extra product or unplanned product on a '
               'picking is held for review instead of being added to the sales order. Stop '
               'delivery adding sale order lines, with a warning, a to-do for the salesperson and'
               ' an Add to Sales Order button. Delivery control per company.',
    'description': """
        When a product that is not on the sales order is added to its
        delivery (or returned on it) and the delivery is validated, Odoo
        silently creates a new sales order line for it.

        - The sales order stays unchanged when the delivery is validated.
        - The delivery and the sales order are flagged, a note lists the
          products, and the salesperson gets a "check delivered products"
          activity.
        - "Add to Sales Order" button on the delivery adds them on request,
          the same way Odoo would have done.
        - "Extras Not on Sales Order" filter on transfers and "Delivered
          Extras to Review" filter on sales orders.
        - Per-company setting in Sales to go back to the Odoo standard.
    """,
    'depends': ['sale_stock'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
    ],
    'assets': {
        'web.assets_tests': [
            'sale_delivery_extra_control/static/tests/tours/**/*',
        ],
    },
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
