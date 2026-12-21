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

from odoo.tests import HttpCase, tagged

from .common import TotalDemandCase


@tagged('post_install', '-at_install')
class TestTotalDemandUi(HttpCase, TotalDemandCase):

    def test_total_demand_button(self):
        self._sell(self.screw, 10)
        self._sell(self.kit, 3)
        self._sell(self.table, 1, days_ago=200)  # 8 screws, outside "Last 30 days"
        self.start_tour(f'/odoo/action-product.product_template_action/{self.screw.product_tmpl_id.id}',
                        'product_total_demand_tour', login='admin')
