# -*- coding: utf-8 -*-

from odoo import Command
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestFoodCostUi(TestPointOfSaleHttpCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # Food cost rights are never implied by POS rights.
        cls.env.user.group_ids |= env.ref('pos_food_cost_variance.group_food_cost_manager')
        cls.location = cls.main_pos_config.picking_type_id.default_location_src_id
        cls.beef = env['product.product'].create({
            'name': 'Food Beef', 'type': 'consu', 'is_storable': True,
            'uom_id': env.ref('uom.product_uom_kgm').id, 'standard_price': 10,
        })
        cls.bun = env['product.product'].create({
            'name': 'Food Bun', 'type': 'consu', 'is_storable': True, 'standard_price': 0.5,
        })
        cls.burger = env['product.product'].create({
            'name': 'Food Burger', 'type': 'consu', 'available_in_pos': True,
            'lst_price': 10, 'taxes_id': [Command.clear()],
        })
        env['mrp.bom'].create({
            'product_tmpl_id': cls.burger.product_tmpl_id.id, 'type': 'phantom',
            'bom_line_ids': [
                Command.create({'product_id': cls.beef.id, 'product_qty': 0.15}),
                Command.create({'product_id': cls.bun.id, 'product_qty': 1}),
            ],
        })
        env['stock.quant']._update_available_quantity(cls.beef, cls.location, 10)
        env['stock.quant']._update_available_quantity(cls.bun, cls.location, 50)
        env['stock.scrap.reason.tag'].create({'name': 'Dropped'})
        # Odoo 20 core: exploding a kit as a user without any Inventory group fails
        # (``mrp`` copies ``stock.move.scrap_reason_tag_ids`` and the user cannot
        # read scrap reason tags), with or without this module. The cashier of
        # this kitchen therefore also has Inventory / User, as a real one would.
        cls.pos_user.group_ids = [Command.link(env.ref('stock.group_stock_user').id)]
        cls.kitchen = env['pos.food.kitchen'].create({
            'name': 'Kitchen', 'location_id': cls.location.id, 'spot_count_size': 2,
        })

    def _kitchen_qty(self, product):
        return sum(self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id', 'child_of', self.location.id),
        ]).mapped('quantity'))

    def test_ui_waste_and_spot_count(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        self.start_pos_tour('pos_food_cost_waste_and_spot_count', login='pos_user')

        self.assertEqual(session.state, 'closed')
        waste = self.env['pos.food.waste'].search([('session_id', '=', session.id)])
        self.assertEqual(len(waste), 1)
        self.assertEqual(waste.product_id, self.burger)
        self.assertEqual(waste.quantity, 2)
        self.assertEqual(waste.reason_ids.name, 'Dropped')
        self.assertTrue(waste.move_ids and all(m.state == 'done' and m.is_scrap for m in waste.move_ids))

        count = self.env['pos.food.count'].search([('session_id', '=', session.id)])
        self.assertEqual(count.state, 'done')
        self.assertEqual(count.origin, 'pos_closing')
        self.assertEqual(set(count.line_ids.product_id), {self.beef, self.bun})
        self.assertEqual(sorted(count.line_ids.mapped('counted_qty')), [3.0, 4.0])
        # Counted during closing: the sale is pending only when stock is posted at
        # closing. Either way the stock ends up equal to what was counted.
        for line in count.line_ids:
            per_burger = 0.15 if line.product_id == self.beef else 1.0
            expected_pending = per_burger if session.update_stock_at_closing else 0.0
            self.assertAlmostEqual(line.pending_qty, expected_pending)
            self.assertAlmostEqual(self._kitchen_qty(line.product_id), line.counted_qty)

    def test_ui_spot_count_stock_at_closing(self):
        """Same flow with stock posted at closing: the pending sale is added back."""
        self.env.company.point_of_sale_update_stock_quantities = 'closing'
        self.test_ui_waste_and_spot_count()

    def test_ui_skip_spot_count(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        self.start_pos_tour('pos_food_cost_skip_spot_count', login='pos_user')
        self.assertEqual(session.state, 'closed')
        # The drawn sample is kept, cancelled, as the trace of the skip.
        self.assertEqual(self.env['pos.food.count'].search([('session_id', '=', session.id)]).state, 'cancel')
        self.assertIn('skipped', self.kitchen.message_ids[:1].body)

    def test_ui_required_spot_count(self):
        self.kitchen.spot_count_required = True
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        self.start_pos_tour('pos_food_cost_required_spot_count', login='pos_user')
        self.assertEqual(session.state, 'closed')
        self.assertEqual(self.env['pos.food.count'].search([('session_id', '=', session.id)]).state, 'done')
