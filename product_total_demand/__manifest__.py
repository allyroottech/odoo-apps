# -*- coding: utf-8 -*-
################################################################################
#
#    AllyRoot Tech
#
#    Copyright (C) 2026-TODAY AllyRoot Tech (dev@allyroottech.com).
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
    'name': 'Total Product Demand',
    'version': '18.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'See how much of a product was really sold: on its own plus inside '
               'kits and bills of materials',
    'description': """
        A component sold inside kits or manufactured products never shows up
        in its own sales figures, so planners see only part of its real
        demand.

        - "Total Demand" button on every product: quantity sold in the last
          12 months, directly and inside kits / bills of materials, in the
          product's own unit.
        - Breakdown per sold product with the bill of materials, the level,
          the quantity per unit and the resulting demand. Any period.
        - Multi-level: a part inside a sub-assembly inside a kit is counted.
          Respects BoM quantities, units of measure, variant-specific lines
          and which BoM Odoo really uses for each product.
        - Confirmed sales orders of the selected companies only.
    """,
    'depends': ['sale', 'mrp'],
    'data': [
        'security/ir.model.access.csv',
        'views/product_demand_analysis_views.xml',
        'views/product_views.xml',
    ],
    'assets': {
        'web.assets_tests': [
            'product_total_demand/static/tests/tours/**/*',
        ],
    },
    'author': 'AllyRoot Tech',
    'support': 'dev@allyroottech.com',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
