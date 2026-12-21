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
    'name': 'POS Food Cost Variance Explainer',
    'version': '18.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Actual vs theoretical food cost for POS kitchens, with a statistical explainer '
               'that finds which recipe is over-portioned and how much leaks every day',
    'description': """
POS Food Cost Variance Explainer
================================
Compares what POS sales should have used (kit bills of materials) with what was
really used between two stock counts, per ingredient and per kitchen.

* Theoretical usage from POS orders, exploded through kit BoMs exactly like Odoo
  does (nested kits, variant and no-variant attribute lines, units of measure).
* Counts at any time, even during an open session: POS usage that is not posted
  to stock yet is added back, so stock is never deducted twice.
* Waste logged from the POS (whole dish or single ingredient, with a reason)
  as standard scraps.
* Blind, risk-based spot counts at session closing.
* Variance Explainer: regression over count intervals (REML / GLS with
  Kenward-Roger small-sample correction) that splits unexplained loss into
  portioning drift per recipe line and fixed leakage per day, with confidence
  intervals, gross count-error detection and one-click recipe correction.
    """,
    'author': 'AllyRoot Tech',
    'support': 'info@allyroottech.com',
    'depends': ['pos_mrp'],
    'external_dependencies': {
        'python': ['numpy', 'scipy'],
    },
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'views/pos_food_kitchen_views.xml',
        'views/pos_food_count_views.xml',
        'views/pos_food_interval_views.xml',
        'views/pos_food_explanation_views.xml',
        'views/pos_food_waste_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_food_cost_variance/static/src/app/**/*',
        ],
        'web.assets_tests': [
            'pos_food_cost_variance/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'price': 35.0,
    'currency': 'USD',
}
