# -*- coding: utf-8 -*-

from datetime import datetime, time, timedelta

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged('post_install', '-at_install', 'pos_expiry_markdown')
class TestExpiryMarkdownUi(TestPointOfSaleHttpCommon):
    """Markdown Cheese (10.00) and Markdown Yogurt (4.00), lot-tracked, Food rule:
    7 days left -20 %, 2 days -50 %, 0 day blocked. Lots in the POS location:
    MD-1 (-50 %), MD-5 (-20 %), MD-0 (blocked), MD-30 (fresh). Yogurt lot
    MD-BACK (-50 %) is in a backroom the POS does not load."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env.company.partner_id.tz = 'UTC'
        env.company.point_of_sale_update_stock_quantities = 'closing'
        cls.main_pos_config.manual_discount = True
        location = cls.main_pos_config.picking_type_id.default_location_src_id
        backroom = env['stock.location'].create({
            'name': 'Backroom', 'location_id': location.warehouse_id.view_location_id.id})
        food = env['product.category'].create({'name': 'Markdown Food'})

        def product(name, price):
            return env['product.product'].create({
                'name': name, 'type': 'consu', 'is_storable': True, 'tracking': 'lot',
                'use_expiration_date': True, 'available_in_pos': True, 'categ_id': food.id,
                'lst_price': price, 'taxes_id': [Command.clear()],
            })

        cls.cheese = product('Markdown Cheese', 10.0)
        cls.yogurt = product('Markdown Yogurt', 4.0)
        cls.rule = env['pos.expiry.markdown.rule'].create({
            'name': 'Food', 'categ_ids': [Command.set(food.ids)],
            'tier_ids': [
                Command.create({'days_left': 7, 'discount': 20}),
                Command.create({'days_left': 2, 'discount': 50}),
                Command.create({'days_left': 0, 'action': 'block'}),
            ],
        })
        today = fields.Datetime.now().date()
        for prod, name, days, loc in ((cls.cheese, 'MD-1', 1, location), (cls.cheese, 'MD-5', 5, location),
                                      (cls.cheese, 'MD-0', 0, location), (cls.cheese, 'MD-30', 30, location),
                                      (cls.yogurt, 'MD-BACK', 1, backroom)):
            lot = env['stock.lot'].create({
                'name': name, 'product_id': prod.id,
                'expiration_date': datetime.combine(today + timedelta(days=days), time(12)),
            })
            env['stock.quant']._update_available_quantity(prod, loc, 5, lot_id=lot)

    def _last_order(self):
        return self.env['pos.order'].search([('config_id', '=', self.main_pos_config.id)], order='id desc', limit=1)

    def test_ui_markdown(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()
        self.start_pos_tour('pos_expiry_markdown_tour', login='pos_user')
        order = self._last_order()
        self.assertEqual(order.amount_total, 15.0)
        self.assertRecordValues(order.lines.sorted('id'), [
            {'product_id': self.cheese.id, 'discount': 50, 'expiry_markdown_pct': 50, 'expiry_check': 'ok'},
            {'product_id': self.cheese.id, 'discount': 20, 'expiry_markdown_pct': 20, 'expiry_check': 'ok'},
            {'product_id': self.yogurt.id, 'discount': 50, 'expiry_markdown_pct': 50, 'expiry_check': 'ok'},
        ])
        self.assertEqual(order.lines.sorted('id').mapped('pack_lot_ids.lot_name'), ['MD-1', 'MD-5', 'MD-BACK'])

    def test_ui_manual_discount(self):
        """A higher manual discount is kept; a discount changed by hand is no markdown any more."""
        self.main_pos_config.with_user(self.pos_user).open_ui()
        self.start_pos_tour('pos_expiry_markdown_manual_tour', login='pos_user')
        order = self._last_order()
        self.assertRecordValues(order.lines.sorted('id'), [
            {'discount': 60, 'expiry_markdown_pct': 0, 'expiry_allowed_pct': 20, 'expiry_check': 'missed'},
            {'discount': 10, 'expiry_markdown_pct': 0, 'expiry_allowed_pct': 50, 'expiry_check': 'missed'},
        ])

    def test_ui_disabled(self):
        self.main_pos_config.expiry_markdown_enabled = False
        self.main_pos_config.with_user(self.pos_user).open_ui()
        self.start_pos_tour('pos_expiry_markdown_disabled_tour', login='pos_user')
        self.assertRecordValues(self._last_order().lines, [{'discount': 0, 'expiry_check': False}])
