# -*- coding: utf-8 -*-

from freezegun import freeze_time

from odoo import Command
from odoo.tests import new_test_user, tagged

from .common import NOW, ShelfPriceCommon


@tagged('post_install', '-at_install', 'pos_shelf_price_guard')
@freeze_time(NOW)
class TestPosData(ShelfPriceCommon):

    def test_payload(self):
        self.rice.shelf_mrp = 4.2
        self.print_labels(self.apple)  # rice is never printed: nothing promised yet
        data = self.config.get_shelf_price_data()
        self.assertEqual(data['labels'], {str(self.apple.id): [2.0, []]})
        self.assertEqual(data['mrp'], {str(self.rice.id): 4.2})
        self.assertEqual((data['enabled'], data['shop_id'], data['pricelist_id'], data['tax_included'],
                          data['mrp_mode'], data['honor_rights']),
                         (True, self.shop.id, self.pricelist.id, True, 'warn', 'all'))
        self.company.shelf_mrp_mode = 'off'
        self.assertEqual(self.config.get_shelf_price_data()['mrp'], {})

    def test_payload_after_change(self):
        """After a price change the POS still compares with what the shelf shows."""
        self.print_labels()
        self.apple.lst_price = 2.5
        self.assertEqual(self.config.get_shelf_price_data()['labels'][str(self.apple.id)], [2.0, []])
        self.print_labels(self.apple)
        self.assertEqual(self.config.get_shelf_price_data()['labels'][str(self.apple.id)], [2.5, []])

    def test_no_shop(self):
        self.shop.action_archive()
        data = self.pos_config_eur.get_shelf_price_data()
        self.assertFalse(data['enabled'])
        self.assertEqual(data['labels'], {})

    def test_cashier_access(self):
        user = new_test_user(self.env, login='spg_cashier_data', groups='base.group_user,point_of_sale.group_pos_user')
        self.print_labels()
        data = self.config.with_user(user).get_shelf_price_data()
        self.assertEqual(data['labels'][str(self.apple.id)], [2.0, []])

    def test_loaded_order_line_fields(self):
        fields_list = self.env['pos.order.line']._load_pos_data_fields(self.config)
        for name in ('shelf_action', 'shelf_price', 'shelf_till_price', 'shelf_bonus'):
            self.assertIn(name, fields_list)
