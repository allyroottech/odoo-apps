# -*- coding: utf-8 -*-

from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import Command, fields

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


class FoodCostCommon(TestPoSCommon):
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
        # Names of the Odoo 19 test fixtures, used by every test of this module.
        cls.pos_config_usd = cls.basic_config
        cls.pos_config_eur = cls.other_currency_config
        cls.cash_payment_method = cls.cash_pm1
        # Food cost rights are never implied by POS rights: the test user is a
        # food cost administrator who may also apply counts and recipe changes.
        cls.env.user.groups_id |= (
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
        # Odoo 18: records returned by product.product.create keep the context
        # create_product_product=False, which skips creating the attribute values.
        env['product.template'].browse(cls.burger.product_tmpl_id.id).attribute_line_ids = [Command.create({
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
                'product_id': cls.mayo.id, 'product_qty': 20, 'product_uom_id': cls.uom_gram.id})],
        })
        cls.burger_bom = env['mrp.bom'].create({
            'product_tmpl_id': cls.burger.product_tmpl_id.id, 'type': 'phantom', 'product_qty': 1,
            'bom_line_ids': [
                Command.create({'product_id': cls.beef.id, 'product_qty': 0.15}),
                Command.create({'product_id': cls.bun.id, 'product_qty': 1}),
                Command.create({'product_id': cls.cheese.id, 'product_qty': 20, 'product_uom_id': cls.uom_gram.id}),
                Command.create({
                    'product_id': cls.cheese.id, 'product_qty': 20, 'product_uom_id': cls.uom_gram.id,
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
            'groups_id': [Command.set([env.ref('point_of_sale.group_pos_user').id])],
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
            'name': login, 'login': login, 'email': '%s@example.com' % login,  # Odoo 18 chatter needs it
            'groups_id': [Command.set([self.env.ref(group).id for group in groups])],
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

    def create_backend_pos_order(self, data):
        """Paid POS order (and its paid refund) created from the back-end, as
        Odoo 19's ``CommonPosTest.create_backend_pos_order`` does."""
        pos_config = data['pos_config']
        products = self.env['product.product'].browse([line['product_id'] for line in data['line_data']])
        product_by_id = {product.id: product for product in products}
        if not pos_config.current_session_id:
            pos_config.open_ui()
        order = self.env['pos.order'].create({
            'amount_total': 0,
            'amount_paid': 0,
            'amount_tax': 0,
            'amount_return': 0,
            'date_order': fields.Datetime.to_string(fields.Datetime.now()),
            'company_id': self.env.company.id,
            'session_id': pos_config.current_session_id.id,
            'lines': [
                Command.create({
                    'price_unit': product_by_id[line['product_id']].lst_price,
                    'price_subtotal': product_by_id[line['product_id']].lst_price,
                    'tax_ids': [Command.set(product_by_id[line['product_id']].taxes_id.ids)],
                    'price_subtotal_incl': 0,
                    **line,
                }) for line in data['line_data']
            ],
        })
        order.lines._onchange_amount_line_all()
        order._compute_prices()
        self._pay_backend_order(order, data['payment_data'])
        refund = False
        if data.get('refund_data'):
            refund = self.env['pos.order'].browse(order.refund()['res_id'])
            self._pay_backend_order(refund, data['refund_data'])
        return order, refund

    def _pay_backend_order(self, order, payments):
        context = {'active_ids': order.ids, 'active_id': order.id}
        for payment in payments:
            wizard = self.env['pos.make.payment'].with_context(**context).create(payment)
            wizard.with_context(**context).check()

    def close_session(self, config=None):
        self.tick()
        session = (config or self.pos_config_usd).current_session_id
        session.action_pos_session_closing_control()
        self.assertEqual(session.state, 'closed')
        return session

    def move(self, product, qty, source, dest):
        self.tick()
        move = self.env['stock.move'].create({
            'product_id': product.id, 'product_uom_qty': qty, 'product_uom': product.uom_id.id,
            'location_id': source.id, 'location_dest_id': dest.id,
            'name': product.name,  # required in Odoo 18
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
