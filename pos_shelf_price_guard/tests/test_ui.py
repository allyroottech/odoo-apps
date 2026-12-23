# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged('post_install', '-at_install', 'pos_shelf_price_guard')
class TestShelfPriceUi(TestPointOfSaleHttpCommon):
    """SPG Apple: label printed at 2.00, the till now charges 2.50.
    SPG Oil: 5.00 at the till, MRP 4.50."""

    def events(self, orders):
        return self.env['shelf.price.event'].search([('order_id', 'in', orders.ids)], order='id')

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env.company.write({
            'shelf_price_tax_included': True,
            'shelf_mrp_mode': 'off',
            'shelf_complaint_bonus_factor': 1.0,
        })
        categ = env['product.category'].create({'name': 'SPG Grocery'})

        def product(name, price, **vals):
            return env['product.product'].create(dict({
                'name': name, 'type': 'consu', 'available_in_pos': True, 'categ_id': categ.id,
                'lst_price': price, 'taxes_id': [Command.clear()]}, **vals))

        cls.apple = product('SPG Apple', 2.0, barcode='SPG-APPLE')
        cls.oil = product('SPG Oil', 5.0, shelf_mrp=4.5, barcode='SPG-OIL')
        cls.shop = env['shelf.label.shop'].create({
            'name': 'UI Shop',
            'pos_config_ids': [Command.set(cls.main_pos_config.ids)],
            'pricelist_id': cls.main_pos_config.pricelist_id.id,
            'categ_ids': [Command.set(categ.ids)],
        })
        cls.shop.action_mark_all_on_shelf()
        env['shelf.label'].search([('shop_id', '=', cls.shop.id)]).printed_date = \
            fields.Datetime.now() - timedelta(days=1)
        cls.apple.lst_price = 2.5

    def _last_order(self):
        return self.env['pos.order'].search([('config_id', '=', self.main_pos_config.id)], order='id desc', limit=1)

    def _run(self, tour):
        self.main_pos_config.with_user(self.pos_user).open_ui()
        self.start_pos_tour(tour, login='pos_user')
        return self._last_order()

    def test_ui_honor(self):
        order = self._run('pos_shelf_price_honor_tour')
        self.assertEqual(order.amount_total, 4.0)
        line = {'qty': 1.0, 'price_unit': 2.0, 'shelf_action': 'honored', 'shelf_price': 2.0, 'shelf_till_price': 2.5}
        self.assertRecordValues(order.lines, [line, line])
        event = {'event_type': 'honored', 'verified': True, 'amount': 0.5}
        self.assertRecordValues(self.events(order), [event, event])

    def test_ui_complaint(self):
        order = self._run('pos_shelf_price_complaint_tour')
        self.assertEqual(order.amount_total, 1.5)
        self.assertRecordValues(self.events(order), [{
            'event_type': 'complaint', 'shelf_price': 2.0, 'bonus': 0.5, 'charged_price': 1.5, 'verified': True}])
        label = self.env['shelf.label'].search([('shop_id', '=', self.shop.id), ('product_id', '=', self.apple.id)])
        self.assertEqual((label.state, label.reason), ('to_print', 'complaint'))

    def test_ui_restricted(self):
        self.main_pos_config.write({'restrict_price_control': True, 'shelf_honor_rights': 'price_control'})
        order = self._run('pos_shelf_price_restricted_tour')
        self.assertEqual(order.amount_total, 2.5)
        self.assertRecordValues(self.events(order), [{'event_type': 'overcharge', 'amount': 0.5}])

    def test_ui_mrp_cap(self):
        self.env.company.shelf_mrp_mode = 'cap'
        order = self._run('pos_shelf_price_mrp_cap_tour')
        self.assertEqual(order.amount_total, 4.5)
        self.assertRecordValues(self.events(order), [{
            'event_type': 'mrp_capped', 'shelf_price': 4.5, 'till_price': 5.0, 'verified': True, 'amount': 0.5}])

    def test_ui_mrp_warn(self):
        self.env.company.shelf_mrp_mode = 'warn'
        order = self._run('pos_shelf_price_mrp_warn_tour')
        self.assertEqual(order.amount_total, 4.5)
        self.assertRecordValues(self.events(order), [{'event_type': 'mrp_capped', 'verified': True}])

    def test_ui_audit_scanner(self):
        audit = self.env['shelf.audit'].create({'shop_id': self.shop.id})
        self.start_tour('/odoo/action-pos_shelf_price_guard.action_shelf_audit/%s' % audit.id,
                        'pos_shelf_audit_scanner_tour', login='pos_user')
        self.assertRecordValues(audit, [{
            'state': 'done', 'checked_count': 2, 'wrong_count': 1, 'accuracy': 50.0, 'passed': False}])
        apple = self.env['shelf.label'].search([('shop_id', '=', self.shop.id), ('product_id', '=', self.apple.id)])
        self.assertEqual((apple.state, apple.reason, apple.last_audit_result), ('to_print', 'audit', 'wrong'))

    def test_ui_label_shop(self):
        self.start_tour('/odoo/action-pos_shelf_price_guard.action_shelf_label_shop/%s' % self.shop.id,
                        'pos_shelf_label_shop_tour', login='pos_admin')
