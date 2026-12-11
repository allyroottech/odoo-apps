# -*- coding: utf-8 -*-

from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import Command

from odoo.addons.point_of_sale.tests.common import CommonPosTest


class FoodCostCommon(CommonPosTest):
    """Kitchen with a small menu.

    * Burger (kit): beef 0.15 kg, bun 1, cheese 20 g, sauce 1 (nested kit),
      + 20 g cheese when the no-variant attribute "Extra cheese" is selected
    * Double burger (kit): beef 0.30 kg, bun 1
    * Sauce (kit, nested): mayo 20 g
    * Cola: sold as-is
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # Food cost rights are never implied by POS rights: the test user is a
        # food cost administrator who may also apply counts and recipe changes.
        cls.env.user.group_ids |= (
            env.ref('pos_food_cost_variance.group_food_cost_manager')
            | env.ref('stock.group_stock_user')
            | env.ref('mrp.group_mrp_manager')
        )
        cls.env.company.point_of_sale_update_stock_quantities = 'closing'
        cls.uom_unit = env.ref('uom.product_uom_unit')
        cls.uom_kg = env.ref('uom.product_uom_kgm')
        cls.uom_gram = env.ref('uom.product_uom_gram')
        cls.location = cls.pos_config_usd.picking_type_id.default_location_src_id
        cls.warehouse = cls.location.warehouse_id
        cls.fridge = env['stock.location'].create({'name': 'Fridge', 'location_id': cls.location.id})
        cls.bar = env['stock.location'].create({
            'name': 'Bar', 'location_id': cls.warehouse.view_location_id.id})
        cls.supplier_location = env.ref('stock.stock_location_suppliers')
        cls.kitchen = env['pos.food.kitchen'].create({
            'name': 'Main Kitchen', 'location_id': cls.location.id, 'spot_count_size': 2,
        })

        def ingredient(name, uom, cost):
            return env['product.product'].create({
                'name': name, 'type': 'consu', 'is_storable': True, 'uom_id': uom.id,
                'standard_price': cost,
            })

        cls.beef = ingredient('Beef', cls.uom_kg, 10.0)
        cls.bun = ingredient('Bun', cls.uom_unit, 0.5)
        cls.cheese = ingredient('Cheese', cls.uom_kg, 8.0)
        cls.mayo = ingredient('Mayo', cls.uom_kg, 4.0)
        cls.cola = env['product.product'].create({
            'name': 'Cola', 'type': 'consu', 'is_storable': True, 'available_in_pos': True,
            'standard_price': 1.0, 'lst_price': 2.0, 'taxes_id': [Command.clear()],
        })

        cls.extra_attribute = env['product.attribute'].create({
            'name': 'Extra', 'create_variant': 'no_variant',
            'value_ids': [Command.create({'name': 'Extra cheese'}), Command.create({'name': 'None'})],
        })
        cls.burger = env['product.product'].create({
            'name': 'Burger', 'type': 'consu', 'available_in_pos': True, 'lst_price': 10.0,
            'taxes_id': [Command.clear()],
        })
        cls.burger.product_tmpl_id.attribute_line_ids = [Command.create({
            'attribute_id': cls.extra_attribute.id,
            'value_ids': [Command.set(cls.extra_attribute.value_ids.ids)],
        })]
        cls.ptav_extra = cls.burger.product_tmpl_id.attribute_line_ids.product_template_value_ids.filtered(
            lambda v: v.name == 'Extra cheese')
        cls.double = env['product.product'].create({
            'name': 'Double Burger', 'type': 'consu', 'available_in_pos': True, 'lst_price': 15.0,
            'taxes_id': [Command.clear()],
        })
        cls.sauce = env['product.product'].create({'name': 'Sauce', 'type': 'consu'})

        cls.sauce_bom = env['mrp.bom'].create({
            'product_tmpl_id': cls.sauce.product_tmpl_id.id, 'type': 'phantom', 'product_qty': 1,
            'bom_line_ids': [Command.create({
                'product_id': cls.mayo.id, 'product_qty': 20, 'uom_id': cls.uom_gram.id})],
        })
        cls.burger_bom = env['mrp.bom'].create({
            'product_tmpl_id': cls.burger.product_tmpl_id.id, 'type': 'phantom', 'product_qty': 1,
            'bom_line_ids': [
                Command.create({'product_id': cls.beef.id, 'product_qty': 0.15}),
                Command.create({'product_id': cls.bun.id, 'product_qty': 1}),
                Command.create({'product_id': cls.cheese.id, 'product_qty': 20, 'uom_id': cls.uom_gram.id}),
                Command.create({
                    'product_id': cls.cheese.id, 'product_qty': 20, 'uom_id': cls.uom_gram.id,
                    'bom_product_template_attribute_value_ids': [Command.set(cls.ptav_extra.ids)]}),
                Command.create({'product_id': cls.sauce.id, 'product_qty': 1}),
            ],
        })
        cls.burger_beef_line = cls.burger_bom.bom_line_ids.filtered(lambda l: l.product_id == cls.beef)
        cls.double_bom = env['mrp.bom'].create({
            'product_tmpl_id': cls.double.product_tmpl_id.id, 'type': 'phantom', 'product_qty': 1,
            'bom_line_ids': [
                Command.create({'product_id': cls.beef.id, 'product_qty': 0.30}),
                Command.create({'product_id': cls.bun.id, 'product_qty': 1}),
            ],
        })
        cls.reason = env['stock.scrap.reason.tag'].create({'name': 'Dropped'})
        cls.pos_user = env['res.users'].create({
            'name': 'Cashier', 'login': 'food_cashier',
            'group_ids': [Command.set([env.ref('point_of_sale.group_pos_user').id])],
        })

    def setUp(self):
        super().setUp()
        # Controlled clock: every sale, move and count happens one minute after
        # the previous step, as in a real kitchen.
        self._frozen = freeze_time(datetime(2026, 3, 2, 8, 0, 0))
        self.clock = self._frozen.start()
        self.addCleanup(self._frozen.stop)

    def tick(self, minutes=1):
        self.clock.tick(timedelta(minutes=minutes))

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def new_user(self, login, *groups):
        """Internal user with exactly ``groups`` (XML ids)."""
        return self.env['res.users'].create({
            'name': login, 'login': login,
            'group_ids': [Command.set([self.env.ref(group).id for group in groups])],
        })

    def run_cron(self, xmlid):
        """Run a scheduled action's code as its user, in the test transaction
        (``method_direct_trigger`` uses another transaction, blind to test data)."""
        cron = self.env.ref(xmlid)
        cron.ir_actions_server_id.with_user(cron.user_id).run()
        self.env.invalidate_all()

    def set_stock(self, product, qty, location=None):
        self.env['stock.quant']._update_available_quantity(product, location or self.location, qty)

    def kitchen_qty(self, product):
        return sum(self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id', 'child_of', self.location.id),
        ]).mapped('quantity'))

    def sell(self, lines, config=None, refund_qty=None):
        """Sell ``lines``: list of (product, qty) or (product, qty, attribute values)."""
        self.tick()
        line_data = []
        for entry in lines:
            product, qty = entry[0], entry[1]
            data = {'product_id': product.id, 'qty': qty}
            if len(entry) > 2:
                data['attribute_value_ids'] = [Command.set(entry[2].ids)]
            line_data.append(data)
        order_data = {'pos_config': config or self.pos_config_usd, 'line_data': line_data,
                      'payment_data': [{'payment_method_id': self.cash_payment_method.id}]}
        if refund_qty:
            order_data['refund_data'] = [{'payment_method_id': self.cash_payment_method.id}]
        order, refund = self.create_backend_pos_order(order_data)
        # The helper leaves new sessions in opening control; a real POS opens them first.
        order.session_id.set_opening_control(0, '')
        return order, refund

    def close_session(self, config=None):
        self.tick()
        session = (config or self.pos_config_usd).current_session_id
        result = session.close_session_from_ui()
        self.assertTrue(result.get('status', True), result)
        self.assertEqual(session.state, 'closed')
        return session

    def move(self, product, qty, source, dest):
        self.tick()
        move = self.env['stock.move'].create({
            'product_id': product.id, 'product_uom_qty': qty, 'uom_id': product.uom_id.id,
            'location_id': source.id, 'location_dest_id': dest.id,
        })
        move._action_confirm()
        move.quantity = qty
        move.picked = True
        move._action_done()
        return move

    def count(self, quantities, kitchen=None):
        self.tick()
        count = self.env['pos.food.count'].create({
            'kitchen_id': (kitchen or self.kitchen).id,
            'line_ids': [Command.create({'product_id': p.id, 'counted_qty': q}) for p, q in quantities.items()],
        })
        count.action_validate()
        return count

    def interval(self, count, product):
        return count.interval_ids.filtered(lambda i: i.product_id == product)
