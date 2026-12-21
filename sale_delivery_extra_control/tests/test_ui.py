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

from .common import DeliveryExtraCase


@tagged('post_install', '-at_install')
class TestDeliveryExtraUi(HttpCase, DeliveryExtraCase):

    def test_review_and_add_from_delivery(self):
        order = self._confirmed_order()
        picking = order.picking_ids
        self._add_delivery_line(picking, self.product_extra, 1)
        self._validate(picking)
        self.assertTrue(picking.sale_extra_pending)
        self.start_tour(f'/odoo/action-stock.action_picking_tree_all/{picking.id}',
                        'sale_delivery_extra_control_tour', login='admin')
        self.assertIn(self.product_extra, order.order_line.product_id)
        self.assertFalse(picking.sale_extra_pending)
