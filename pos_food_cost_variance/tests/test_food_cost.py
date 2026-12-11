# -*- coding: utf-8 -*-

from datetime import datetime, timedelta

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import FoodCostCommon


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestRecipeExplosion(FoodCostCommon):

    def test_explosion_matches_odoo(self):
        """Unrounded explosion = Odoo's ``mrp.bom.explode`` (nested kit, attribute line, UoM)."""
        engine = self.env['pos.food.engine']
        for attributes in (self.env['product.template.attribute.value'], self.ptav_extra):
            parts = engine._explode_recipe(self.burger, 3.0, self.env.company, attributes)
            ours = {}
            for part in parts:
                ours[part['component']] = ours.get(part['component'], 0.0) + part['qty']
            _boms, lines = self.burger_bom.explode(self.burger, 3.0, never_attribute_values=attributes)
            odoo = {}
            for line, data in lines:
                qty = line.uom_id._compute_quantity(data['qty'], line.product_id.uom_id)
                odoo[line.product_id] = odoo.get(line.product_id, 0.0) + qty
            self.assertEqual(set(ours), set(odoo))
            for product, qty in odoo.items():
                self.assertAlmostEqual(ours[product], qty, places=6)
        cheese = sum(p['qty'] for p in engine._explode_recipe(self.burger, 3.0, self.env.company, self.ptav_extra)
                     if p['component'] == self.cheese)
        self.assertAlmostEqual(cheese, 0.12)
        mayo = [p for p in engine._explode_recipe(self.burger, 3.0, self.env.company) if p['component'] == self.mayo]
        self.assertEqual(len(mayo), 1)
        self.assertTrue(mayo[0]['nested'])
        self.assertAlmostEqual(mayo[0]['qty'], 0.06)
        self.assertAlmostEqual(mayo[0]['triggers'], 3.0)

    def test_product_sold_as_is(self):
        parts = self.env['pos.food.engine']._explode_recipe(self.cola, 4.0, self.env.company)
        self.assertEqual(len(parts), 1)
        self.assertEqual(parts[0]['component'], self.cola)
        self.assertFalse(parts[0]['bom_line'])
        self.assertEqual(parts[0]['qty'], 4.0)

    def test_bom_with_batch_size(self):
        """A kit made for 2 units consumes half per unit sold."""
        self.double_bom.product_qty = 2
        parts = self.env['pos.food.engine']._explode_recipe(self.double, 4.0, self.env.company)
        beef = sum(p['qty'] for p in parts if p['component'] == self.beef)
        self.assertAlmostEqual(beef, 0.60)


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestVarianceInterval(FoodCostCommon):

    def test_full_interval(self):
        """Every flow lands in its bucket and the unexplained variance is the real loss."""
        for product, qty in ((self.beef, 10), (self.bun, 100), (self.cheese, 5), (self.mayo, 2), (self.cola, 50)):
            self.set_stock(product, qty)
        first = self.count({self.beef: 10, self.bun: 100, self.cheese: 5, self.mayo: 2, self.cola: 50})
        self.assertFalse(first.interval_ids, 'A first count only opens intervals.')

        self.sell([(self.burger, 3), (self.burger, 1, self.ptav_extra), (self.double, 2), (self.cola, 5)])
        self.close_session()
        self.move(self.beef, 2, self.supplier_location, self.location)         # receipt
        self.move(self.beef, 1, self.location, self.fridge)                    # internal: ignored
        self.move(self.beef, 0.5, self.fridge, self.bar)                       # sent out
        self.env['pos.food.waste']._log(self.kitchen, self.burger, 1, self.reason)

        # Physical beef: 10 - 1.2 sold + 2 - 0.5 - 0.15 waste - 0.4 stolen = 9.75
        second = self.count({self.beef: 9.75, self.bun: 93, self.cheese: 4.88, self.mayo: 1.9, self.cola: 45})
        beef = self.interval(second, self.beef)
        self.assertAlmostEqual(beef.opening_qty, 10)
        self.assertAlmostEqual(beef.received_qty, 2)
        self.assertAlmostEqual(beef.sent_qty, 0.5)
        self.assertAlmostEqual(beef.theoretical_qty, 1.2)
        self.assertAlmostEqual(beef.waste_qty, 0.15)
        self.assertAlmostEqual(beef.actual_qty, 1.75)
        self.assertAlmostEqual(beef.unexplained_qty, 0.4)
        self.assertAlmostEqual(beef.unexplained_value, 4.0)
        self.assertEqual(beef.status, 'critical')
        self.assertTrue(beef.alert_activity_id)
        line = second.line_ids.filtered(lambda l: l.product_id == self.beef)
        self.assertAlmostEqual(line.system_qty, 10.15)
        self.assertAlmostEqual(line.pending_qty, 0)
        self.assertAlmostEqual(line.difference_qty, -0.4)
        self.assertAlmostEqual(self.kitchen_qty(self.beef), 9.75)

        bun = self.interval(second, self.bun)
        self.assertAlmostEqual(bun.theoretical_qty, 6)
        self.assertAlmostEqual(bun.waste_qty, 1)
        self.assertAlmostEqual(bun.unexplained_qty, 0)
        self.assertEqual(bun.status, 'ok')
        cheese = self.interval(second, self.cheese)
        self.assertAlmostEqual(cheese.theoretical_qty, 0.10)    # 4 x 20 g + 1 extra x 20 g
        self.assertAlmostEqual(cheese.waste_qty, 0.02)
        self.assertAlmostEqual(cheese.unexplained_qty, 0)
        mayo = self.interval(second, self.mayo)
        self.assertAlmostEqual(mayo.theoretical_qty, 0.08)      # nested sauce kit
        self.assertAlmostEqual(mayo.unexplained_qty, 0)
        cola = self.interval(second, self.cola)
        self.assertAlmostEqual(cola.theoretical_qty, 5)
        self.assertAlmostEqual(cola.direct_qty, 5)
        self.assertEqual(cola.status, 'ok')
        usage = beef.usage_ids.filtered(lambda u: u.dish_product_id == self.burger)
        self.assertAlmostEqual(usage.sold_qty, 4)
        self.assertAlmostEqual(usage.trigger_qty, 4)
        self.assertEqual(usage.bom_line_key, '%s:%s' % (self.burger.id, self.burger_beef_line.id))

    def test_count_during_open_session_closing_mode(self):
        """Counting mid-shift neither shows a false gain nor deducts stock twice."""
        self.set_stock(self.beef, 10)
        self.count({self.beef: 10})
        self.sell([(self.burger, 4)])
        session = self.pos_config_usd.current_session_id
        self.assertTrue(session.update_stock_at_closing)
        second = self.count({self.beef: 9.4})
        line = second.line_ids
        self.assertAlmostEqual(line.system_qty, 10)
        self.assertAlmostEqual(line.pending_qty, 0.6)
        self.assertAlmostEqual(line.difference_qty, 0)
        self.assertAlmostEqual(self.interval(second, self.beef).unexplained_qty, 0)
        self.close_session()
        self.assertAlmostEqual(self.kitchen_qty(self.beef), 9.4)

    def test_count_real_time_mode(self):
        self.env.company.point_of_sale_update_stock_quantities = 'real'
        self.set_stock(self.beef, 10)
        self.count({self.beef: 10})
        self.sell([(self.burger, 4)])
        self.assertFalse(self.pos_config_usd.current_session_id.update_stock_at_closing)
        second = self.count({self.beef: 9.4})
        self.assertAlmostEqual(second.line_ids.pending_qty, 0)
        self.assertAlmostEqual(second.line_ids.system_qty, 9.4)
        self.assertAlmostEqual(self.kitchen_qty(self.beef), 9.4)
        self.close_session()
        self.assertAlmostEqual(self.kitchen_qty(self.beef), 9.4)

    def test_refund_reduces_usage(self):
        self.set_stock(self.beef, 10)
        self.count({self.beef: 10})
        self.sell([(self.burger, 3)], refund_qty=True)
        self.close_session()
        second = self.count({self.beef: 10})
        self.assertAlmostEqual(self.interval(second, self.beef).theoretical_qty, 0)
        self.assertAlmostEqual(self.kitchen_qty(self.beef), 10)

    def test_uncounted_ingredient_has_no_interval(self):
        self.count({self.beef: 1, self.bun: 5})
        second = self.count({self.beef: 1})
        self.assertEqual(second.interval_ids.product_id, self.beef)
        self.assertFalse(self.env['pos.food.interval'].search([('product_id', '=', self.bun.id)]))

    def test_count_error_detection(self):
        """A miscount reverses at the next count: flagged, alert closed, not a loss."""
        self.set_stock(self.beef, 10)
        self.count({self.beef: 10})
        wrong = self.count({self.beef: 9})
        loss = self.interval(wrong, self.beef)
        self.assertEqual(loss.status, 'critical')
        activity = loss.alert_activity_id
        self.assertTrue(activity)
        right = self.count({self.beef: 10})
        gain = self.interval(right, self.beef)
        self.assertTrue(loss.count_error_suspected)
        self.assertTrue(gain.count_error_suspected)
        self.assertEqual(loss.status, 'count_error')
        self.assertEqual(gain.status, 'count_error')
        self.assertFalse(gain.alert_activity_id)
        self.assertFalse(activity.exists() and activity.active)

    def test_late_synced_order_recompute(self):
        """An order dated before a count but synced after it is picked up by the recompute."""
        self.set_stock(self.beef, 10)
        self.count({self.beef: 10})
        second = self.count({self.beef: 9.85})
        interval = self.interval(second, self.beef)
        self.assertAlmostEqual(interval.unexplained_qty, 0.15)
        order, _refund = self.sell([(self.burger, 1)])
        order.date_order = interval.date_end - timedelta(seconds=30)
        self.run_cron('pos_food_cost_variance.ir_cron_recompute_intervals')
        self.assertAlmostEqual(interval.theoretical_qty, 0.15)
        self.assertAlmostEqual(interval.unexplained_qty, 0)


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestCountRules(FoodCostCommon):

    def test_rules(self):
        tracked = self.env['product.product'].create({
            'name': 'Tracked', 'type': 'consu', 'is_storable': True, 'tracking': 'lot'})
        count = self.env['pos.food.count'].create({
            'kitchen_id': self.kitchen.id,
            'line_ids': [Command.create({'product_id': tracked.id, 'counted_qty': 1})],
        })
        with self.assertRaises(ValidationError):
            count.action_validate()
        with self.assertRaises(ValidationError):
            self.env['pos.food.count'].create({
                'kitchen_id': self.kitchen.id,
                'line_ids': [Command.create({'product_id': self.beef.id, 'counted_qty': -1})],
            })
        empty = self.env['pos.food.count'].create({
            'kitchen_id': self.kitchen.id,
            'line_ids': [Command.create({'product_id': self.beef.id})],
        })
        self.assertFalse(empty.line_ids.counted)
        with self.assertRaises(UserError):
            empty.action_validate()
        zero = self.count({self.beef: 0})
        self.assertTrue(zero.line_ids.counted, 'An explicit 0 is a count.')
        with self.assertRaises(UserError):
            zero.unlink()
        with self.assertRaises(UserError):
            zero.line_ids.counted_qty = 5
        with self.assertRaises(UserError):
            zero.line_ids.unlink()

    def test_load_products(self):
        self.set_stock(self.beef, 3)
        self.sell([(self.burger, 1)])
        count = self.env['pos.food.count'].create({'kitchen_id': self.kitchen.id})
        count.action_load_products()
        self.assertTrue({self.beef, self.bun, self.cheese, self.mayo} <= set(count.line_ids.product_id))
        self.assertNotIn(self.burger, count.line_ids.product_id)
        self.assertFalse(any(count.line_ids.mapped('counted')))

    def test_kitchen_constraints(self):
        with self.assertRaises(ValidationError):
            self.env['pos.food.kitchen'].create({'name': 'Nested', 'location_id': self.fridge.id})
        with self.assertRaises(ValidationError):
            self.kitchen.write({'warning_threshold': 10, 'critical_threshold': 5})
        self.assertIn(self.pos_config_usd, self.kitchen.pos_config_ids)
        self.assertTrue(self.pos_config_usd.food_waste_enabled)
        self.assertEqual(self.pos_config_usd.food_spot_count_size, 2)

    def test_kitchen_location_locked_after_counts(self):
        """Once counts are applied, the kitchen cannot move to other stock."""
        other = self.env['stock.location'].create({
            'name': 'Second Kitchen', 'location_id': self.warehouse.view_location_id.id})
        self.kitchen.location_id = other  # no count yet: allowed
        self.kitchen.location_id = self.location
        self.set_stock(self.beef, 5)
        self.count({self.beef: 5})
        self.kitchen.write({'name': 'Renamed', 'location_id': self.location.id})  # unchanged: allowed
        with self.assertRaises(UserError):
            self.kitchen.location_id = other
        with self.assertRaises(UserError):
            self.kitchen.company_id = self.env['res.company'].create({'name': 'Moved Co'})
        # To move: archive the kitchen and create a new one.
        self.kitchen.active = False
        self.assertTrue(self.env['pos.food.kitchen'].create({'name': 'New Kitchen', 'location_id': other.id}))

    def test_archived_kitchen(self):
        """An archived kitchen leaves the POS and the scheduled explainer; its history stays."""
        self.kitchen.spot_count_required = True
        self.set_stock(self.beef, 5)
        count = self.count({self.beef: 5})
        self.sell([(self.burger, 1)])
        session = self.pos_config_usd.current_session_id
        self.kitchen.active = False
        self.pos_config_usd.invalidate_recordset()
        self.assertFalse(self.pos_config_usd.food_waste_enabled)
        self.assertFalse(self.pos_config_usd.food_spot_count_required)
        with self.assertRaises(UserError):
            session.with_user(self.pos_user).food_log_waste(self.burger.id, 1)
        self.assertFalse(session._food_get_missing_spot_count_kitchen())
        self.close_session()  # not blocked by the archived kitchen's required spot count
        self.run_cron('pos_food_cost_variance.ir_cron_run_explainer')
        self.assertFalse(self.env['pos.food.explanation'].search([('kitchen_id', '=', self.kitchen.id)]))
        self.assertEqual(count.state, 'done')
        self.assertEqual(count.kitchen_id, self.kitchen)

    def test_multi_company_isolation(self):
        """Users of another company see nothing of this company's food cost data."""
        self.set_stock(self.beef, 5)
        self.count({self.beef: 5})
        self.count({self.beef: 4})
        self.sell([(self.burger, 1)])
        self.pos_config_usd.current_session_id.with_user(self.pos_user).food_log_waste(self.burger.id, 1)
        self.kitchen.action_run_explainer()
        other = self.env['res.company'].create({'name': 'Other Food Co'})
        user = self.env['res.users'].create({
            'name': 'Other Food Admin', 'login': 'other_food_admin',
            'company_id': other.id, 'company_ids': [Command.set(other.ids)],
            'group_ids': [Command.set([
                self.env.ref('pos_food_cost_variance.group_food_cost_manager').id,
                self.env.ref('stock.group_stock_user').id])],
        })
        for model in ('pos.food.kitchen', 'pos.food.count', 'pos.food.count.line', 'pos.food.interval',
                      'pos.food.waste', 'pos.food.explanation'):
            records = self.env[model].search([])
            self.assertTrue(records, model)
            self.assertFalse(self.env[model].with_user(user).search([]), model)
            with self.assertRaises(AccessError, msg=model):
                records[:1].with_user(user).check_access('read')

    def test_access(self):
        count = self.env['pos.food.count'].create({
            'kitchen_id': self.kitchen.id,
            'line_ids': [Command.create({'product_id': self.beef.id, 'counted_qty': 1})],
        })
        with self.assertRaises(AccessError):
            count.with_user(self.pos_user).action_validate()
        food_user = self.new_user('food_user', 'pos_food_cost_variance.group_food_cost_user')
        with self.assertRaises(AccessError):
            count.with_user(food_user).action_validate()
        # Applying a count is an inventory adjustment: Inventory / User is required too.
        food_admin = self.new_user('food_admin', 'pos_food_cost_variance.group_food_cost_manager')
        with self.assertRaises(AccessError):
            count.with_user(food_admin).action_validate()
        food_admin.group_ids = [Command.link(self.env.ref('stock.group_stock_user').id)]
        count.with_user(food_admin).action_validate()
        self.assertEqual(count.state, 'done')
        # POS administrators get no food cost right implicitly.
        pos_admin = self.new_user('pos_admin', 'point_of_sale.group_pos_manager')
        self.assertFalse(pos_admin.has_group('pos_food_cost_variance.group_food_cost_user'))
        self.assertTrue(self.env.ref('base.user_admin').has_group('pos_food_cost_variance.group_food_cost_manager'))

        self.sell([(self.burger, 1)])
        session = self.pos_config_usd.current_session_id
        internal = self.new_user('not_pos', 'base.group_user')
        with self.assertRaises(AccessError):
            session.with_user(internal).food_log_waste(self.burger.id, 1)


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestPosServices(FoodCostCommon):

    def test_log_waste_from_pos(self):
        self.sell([(self.burger, 1)])
        session = self.pos_config_usd.current_session_id.with_user(self.pos_user)
        options = session.food_get_waste_options()
        by_id = {p['id']: p for p in options['products']}
        self.assertTrue(by_id[self.burger.id]['is_kit'])
        self.assertIn(self.beef.id, by_id)
        self.assertIn(self.mayo.id, by_id, 'Ingredients of nested kits are proposed too.')
        self.assertIn(self.reason.id, [r['id'] for r in options['reasons']])

        result = session.food_log_waste(self.burger.id, 2, [self.reason.id], 'dropped')
        waste = self.env['pos.food.waste'].search([('name', '=', result['name'])])
        self.assertFalse(waste.employee_name, 'No POS HR: the user is the actor (user_id).')
        self.assertEqual(waste.user_id, self.pos_user)
        self.assertTrue(waste.is_kit)
        moves = waste.move_ids
        self.assertEqual(set(moves.product_id), {self.beef, self.bun, self.cheese, self.mayo})
        self.assertTrue(all(m.state == 'done' and m.is_scrap for m in moves))
        self.assertTrue(all(m.location_dest_id.usage == 'inventory' for m in moves))
        self.assertTrue(all(moves.mapped('reference')))
        self.assertIn(waste.name, moves.mapped('reference'))
        self.assertEqual(moves.scrap_reason_tag_ids, self.reason)
        self.assertTrue(all(m.bom_line_id for m in moves), 'Kit waste keeps the recipe line.')
        # 0.30 kg beef * 10 + 2 buns * 0.5 + 0.04 kg cheese * 8 + 0.04 kg mayo * 4
        self.assertAlmostEqual(waste.value, 4.48)
        with self.assertRaises(ValidationError):
            session.food_log_waste(self.burger.id, 0)
        with self.assertRaises(ValidationError):
            session.food_log_waste(self.burger.id, 'abc')
        with self.assertRaises(ValidationError):
            session.food_log_waste(None, 1)
        with self.assertRaises(ValidationError):
            session.food_log_waste(999999999, 1)

    def test_log_waste_only_offered_products(self):
        """Products the popup does not offer are refused (RPC cannot bypass the list)."""
        self.sell([(self.cola, 1)])
        session = self.pos_config_usd.current_session_id.with_user(self.pos_user)
        not_in_pos = self.env['product.product'].create({
            'name': 'Back office only', 'type': 'consu', 'is_storable': True})
        other_company = self.env['res.company'].create({'name': 'Other food company'})
        foreign = self.env['product.product'].create({
            'name': 'Foreign', 'type': 'consu', 'is_storable': True, 'available_in_pos': True,
            'company_id': other_company.id})
        service = self.env['product.product'].create({
            'name': 'Delivery', 'type': 'service', 'available_in_pos': True})
        offered = {p['id'] for p in session.food_get_waste_options()['products']}
        count = self.env['pos.food.waste'].search_count([])
        for product in (not_in_pos, foreign, service):
            self.assertNotIn(product.id, offered)
            with self.assertRaises(ValidationError):
                session.food_log_waste(product.id, 1)
        self.assertEqual(self.env['pos.food.waste'].search_count([]), count)
        self.assertIn(self.cola.id, offered)
        session.food_log_waste(self.cola.id, 1)

    def test_log_waste_value_limit(self):
        """Cashiers are limited per entry; POS managers are not; 0 is no limit."""
        self.sell([(self.cola, 1)])
        session = self.pos_config_usd.current_session_id
        self.kitchen.waste_max_value = 4.0
        cashier = session.with_user(self.pos_user)
        # Burger: 0.15 * 10 + 0.5 + 0.02 * 8 + 0.02 * 4 = 2.24
        self.assertAlmostEqual(self.env['pos.food.waste']._estimate_value(self.kitchen, self.burger, 1), 2.24)
        cashier.food_log_waste(self.burger.id, 1)
        with self.assertRaises(ValidationError):
            cashier.food_log_waste(self.burger.id, 2)
        with self.assertRaises(ValidationError):
            cashier.food_log_waste(self.beef.id, 0.5)
        pos_manager = self.new_user('pos_mgr', 'point_of_sale.group_pos_manager')
        session.with_user(pos_manager).food_log_waste(self.burger.id, 2)
        self.kitchen.waste_max_value = 0
        cashier.food_log_waste(self.burger.id, 2)
        with self.assertRaises(ValidationError):
            self.kitchen.waste_max_value = -1

    def test_log_waste_single_ingredient_and_tracked(self):
        """Waste of an ingredient scraps that ingredient only; a dish with a
        lot-tracked ingredient is refused before anything is posted."""
        self.sell([(self.cola, 1)])
        session = self.pos_config_usd.current_session_id.with_user(self.pos_user)
        before = self.kitchen_qty(self.beef)
        result = session.food_log_waste(self.beef.id, 0.25, [], False)
        waste = self.env['pos.food.waste'].search([('name', '=', result['name'])])
        self.assertFalse(waste.is_kit)
        self.assertEqual(waste.move_ids.product_id, self.beef)
        self.assertAlmostEqual(self.kitchen_qty(self.beef), before - 0.25)
        self.assertAlmostEqual(waste.value, 2.5)

        self.bun.tracking = 'lot'
        count = self.env['pos.food.waste'].search_count([])
        with self.assertRaises(ValidationError):
            session.food_log_waste(self.burger.id, 1)
        with self.assertRaises(ValidationError):
            session.food_log_waste(self.bun.id, 1)
        self.assertEqual(self.env['pos.food.waste'].search_count([]), count)

    def _spot_setup(self):
        self.set_stock(self.beef, 10)
        self.set_stock(self.bun, 50)
        self.sell([(self.burger, 4), (self.double, 2)])
        return self.pos_config_usd.current_session_id

    def test_spot_count(self):
        session = self._spot_setup().with_user(self.pos_user)
        spot = session.food_get_spot_count()
        self.assertEqual(len(spot['items']), 2)
        self.assertEqual(spot, session.food_get_spot_count(), 'Stable when the popup reopens.')
        self.assertFalse(spot['required'])
        self.assertTrue(spot['can_skip'])
        self.assertFalse(spot['done'])
        product_ids = [item['product_id'] for item in spot['items']]
        draft = self.env['pos.food.count'].search([('session_id', '=', session.id)])
        self.assertEqual(draft.state, 'draft', 'The drawn sample is stored.')
        self.assertEqual(set(draft.line_ids.product_id.ids), set(product_ids))

        # Only the requested ingredients, and all of them.
        not_requested = ({self.beef, self.bun, self.cheese, self.mayo} - set(draft.line_ids.product_id)).pop()
        counts = [{'product_id': pid, 'qty': 1} for pid in product_ids]
        with self.assertRaises(ValidationError):
            session.food_submit_spot_count([{'product_id': self.burger.id, 'qty': 1}])
        with self.assertRaises(ValidationError, msg='Recently used but not requested.'):
            session.food_submit_spot_count(counts + [{'product_id': not_requested.id, 'qty': 1}])
        with self.assertRaises(ValidationError):
            session.food_submit_spot_count(counts[:1])
        with self.assertRaises(ValidationError):
            session.food_submit_spot_count([{'product_id': product_ids[0], 'qty': -1}, counts[1]])
        with self.assertRaises(ValidationError):
            session.food_submit_spot_count([{'product_id': 'x', 'qty': 1}])
        result = session.food_submit_spot_count(counts)
        count = self.env['pos.food.count'].search([('name', '=', result['name'])])
        self.assertEqual(count, draft)
        self.assertEqual(count.state, 'done')
        self.assertEqual(count.origin, 'pos_closing')
        self.assertEqual(count.session_id, session)
        self.assertEqual(count.user_id, self.pos_user)
        self.assertTrue(session.food_get_spot_count()['done'])
        duplicate = count.copy()
        self.assertEqual((duplicate.origin, duplicate.session_id, duplicate.state), ('backend', self.env['pos.session'], 'draft'))
        self.assertEqual(session.food_submit_spot_count([], skipped=True), {'name': count.name},
                         'A retried closing does not count twice.')

    def test_spot_count_skip(self):
        self.sell([(self.burger, 1)])
        session = self.pos_config_usd.current_session_id.with_user(self.pos_user)
        self.assertEqual(session.food_submit_spot_count(skipped=True), {'skipped': True})
        self.assertIn('skipped', self.kitchen.message_ids[:1].body)
        count = self.env['pos.food.count'].search([('session_id', '=', session.id)])
        self.assertEqual(count.state, 'cancel', 'The skipped sample is kept as cancelled.')
        spot = session.food_get_spot_count()
        self.assertTrue(spot['skipped'])
        self.kitchen.spot_count_required = True
        self.assertFalse(session.food_get_spot_count()['can_skip'])
        with self.assertRaises(UserError):
            session.food_submit_spot_count(skipped=True)
        # Required after an earlier skip: the same sample is counted.
        counts = [{'product_id': line.product_id.id, 'qty': 1} for line in count.line_ids]
        session.food_submit_spot_count(counts)
        self.assertEqual(count.state, 'done')

    def test_required_spot_count_blocks_closing(self):
        """A required spot count is enforced by the server for every closing path."""
        self.kitchen.spot_count_required = True
        session = self._spot_setup()
        pos_admin = self.new_user('pos_admin2', 'point_of_sale.group_pos_manager')
        # POS closing screen and back office both call ``close_session_from_ui``.
        with self.assertRaisesRegex(UserError, 'spot count'):
            session.with_user(pos_admin).close_session_from_ui()
        self.assertEqual(session.state, 'opened')
        # Counting unblocks it.
        cashier_session = session.with_user(self.pos_user)
        items = cashier_session.food_get_spot_count()['items']
        cashier_session.food_submit_spot_count([{'product_id': i['product_id'], 'qty': 1} for i in items])
        self.assertFalse(session._food_get_missing_spot_count_kitchen())
        self.close_session()

    def test_required_spot_count_admin_override(self):
        """Food cost administrators may close without it; this is logged."""
        self.kitchen.spot_count_required = True
        session = self._spot_setup()
        self.close_session()
        self.assertIn('without its required spot count', self.kitchen.message_ids[:1].body)
        self.assertEqual(session.state, 'closed')

    def test_required_spot_count_nothing_to_count(self):
        """Nothing stocked was used recently: nothing to count, closing is not blocked."""
        self.kitchen.spot_count_required = True
        coffee = self.env['product.product'].create({
            'name': 'Coffee', 'type': 'consu', 'available_in_pos': True, 'lst_price': 2.0,
            'taxes_id': [Command.clear()],
        })
        self.sell([(coffee, 1)])
        session = self.pos_config_usd.current_session_id
        self.assertEqual(session.with_user(self.pos_user).food_get_spot_count()['items'], [])
        self.assertFalse(session._food_get_missing_spot_count_kitchen())
        self.close_session()
        self.assertNotIn('without its required', self.kitchen.message_ids[:1].body or '')

    def test_spot_count_disabled_and_closed_session(self):
        self.kitchen.spot_count_size = 0
        self.sell([(self.burger, 1)])
        session = self.pos_config_usd.current_session_id
        self.assertEqual(session.with_user(self.pos_user).food_get_spot_count()['items'], [])
        self.close_session()
        with self.assertRaises(UserError):
            session.with_user(self.pos_user).food_log_waste(self.burger.id, 1)
        with self.assertRaises(UserError):
            session.with_user(self.pos_user).food_get_spot_count()

    def test_two_sessions_on_one_kitchen(self):
        """Two POS of one kitchen closing at the same moment: each session has its
        own spot count, and the counts are applied one after the other."""
        self.assertEqual(self.env['pos.food.kitchen']._get_for_config(self.pos_config_eur), self.kitchen)
        self.kitchen.spot_count_size = 4  # every used ingredient: both sessions count the same ones
        self.sell([(self.burger, 2)])
        usd = self.pos_config_usd.current_session_id
        self.pos_config_eur.open_ui()
        eur = self.pos_config_eur.current_session_id
        eur.set_opening_control(0, '')
        spots = {session: session.with_user(self.pos_user).food_get_spot_count() for session in usd | eur}
        self.assertTrue(all(spot['items'] for spot in spots.values()))
        counts = self.env['pos.food.count'].search([('session_id', 'in', (usd | eur).ids)])
        self.assertEqual(counts.session_id, usd | eur)
        for session, spot in spots.items():  # same frozen clock: same moment
            session.with_user(self.pos_user).food_submit_spot_count(
                [{'product_id': item['product_id'], 'qty': 1} for item in spot['items']])
        self.assertEqual(set(counts.mapped('state')), {'done'})
        self.assertNotEqual(counts[0].date, counts[1].date, 'Counts are applied one after the other.')
        first, second = counts.sorted('date')
        common = first.line_ids.product_id & second.line_ids.product_id
        self.assertTrue(common)
        for product in common:
            interval = second.interval_ids.filtered(lambda i, p=product: i.product_id == p)
            self.assertEqual(interval.start_count_id, first, 'Intervals chain, never overlap.')
        # One closing spot count per session.
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['pos.food.count'].create({
                'kitchen_id': self.kitchen.id, 'origin': 'pos_closing', 'session_id': usd.id})
            self.env.flush_all()

    def test_actor_employee_login_without_employee(self):
        """Employee login enabled on the POS but no Point of Sale HR employee
        (module not installed, or nobody logged in): the user acts."""
        self.sell([(self.cola, 1)])
        session = self.pos_config_usd.current_session_id
        # Set in SQL: writing it through the ORM installs Point of Sale HR
        # (core ``_check_modules_to_install``), which tests cannot do. This is
        # also what a setting left over from an uninstalled Point of Sale HR looks like.
        self.env.cr.execute('UPDATE pos_config SET module_pos_hr = TRUE WHERE id = %s', [self.pos_config_usd.id])
        self.pos_config_usd.invalidate_recordset(['module_pos_hr'])
        self.assertTrue(self.pos_config_usd.module_pos_hr)
        if 'employee_id' in session._fields:
            session.employee_id = False
        actor = session.with_user(self.pos_user)._food_get_actor()
        self.assertEqual((actor['role'], actor['name'], actor['employee_name']),
                         ('cashier', self.pos_user.name, False))


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestExplainer(FoodCostCommon):
    """End to end: 20 days of sales and counts where the burger really uses
    0.18 kg beef (recipe says 0.15) and 0.2 kg beef disappears every day."""

    TRUE_BURGER = 0.18
    TRUE_DOUBLE = 0.30
    TRUE_LEAKAGE = 0.2
    BURGERS = [12, 7, 15, 9, 20, 5, 11, 17, 8, 14, 6, 19, 10, 13, 16, 4, 18, 9, 12, 7, 15]
    DOUBLES = [3, 9, 4, 11, 2, 8, 6, 3, 10, 5, 12, 4, 7, 2, 9, 11, 3, 6, 10, 4, 8]

    START = datetime(2026, 3, 2)

    def _simulate(self, days=20, run=True):
        """Simulate ``days`` days, then run the explainer (if ``run``).

        The true beef quantity at the end is left in ``self.physical_beef``.
        """
        start = self.START
        physical = 500.0
        self.set_stock(self.beef, physical)
        self.clock.move_to(start + timedelta(hours=22))
        self.count({self.beef: physical})
        for day in range(1, days + 1):
            burgers, doubles = self.BURGERS[day], self.DOUBLES[day]
            self.clock.move_to(start + timedelta(days=day, hours=12))
            self.sell([(self.burger, burgers), (self.double, doubles)])
            self.close_session()
            physical -= burgers * self.TRUE_BURGER + doubles * self.TRUE_DOUBLE + self.TRUE_LEAKAGE
            self.clock.move_to(start + timedelta(days=day, hours=22))
            self.count({self.beef: round(physical, 2)})
        self.physical_beef = physical
        self.clock.move_to(start + timedelta(days=days, hours=23))
        if run:
            self.kitchen.action_run_explainer()
        return self._beef_explanation()

    def _beef_explanation(self):
        return self.env['pos.food.explanation'].search([
            ('kitchen_id', '=', self.kitchen.id), ('product_id', '=', self.beef.id)])

    def test_explainer_rejects_wrong_closing_spot_count(self):
        """A typo in the latest count (here a closing spot count) is rejected
        instead of being spread over the recipe and leakage estimates."""
        self.kitchen.write({'explainer_window_days': 3650, 'spot_count_size': 10})
        self._simulate(run=False)
        self.clock.move_to(self.START + timedelta(days=21, hours=12))
        self.sell([(self.burger, 10)])
        session = self.pos_config_usd.current_session_id.with_user(self.pos_user)
        items = session.food_get_spot_count()['items']
        products = self.env['product.product'].browse([item['product_id'] for item in items])
        self.assertIn(self.beef, products)
        # Every other ingredient is counted right; beef gets a 3 kg typo.
        engine = self.env['pos.food.engine']
        system = engine._get_system_qty(self.kitchen, products)
        pending = engine._get_pending_usage(self.kitchen, products, datetime.now())
        true_beef = self.physical_beef - 10 * self.TRUE_BURGER - self.TRUE_LEAKAGE * 14 / 24
        counts = [{
            'product_id': product.id,
            'qty': true_beef + 3.0 if product == self.beef
            else max(system.get(product.id, 0.0) - pending.get(product.id, 0.0), 0.0),
        } for product in products]
        spot = self.env['pos.food.count'].search([('name', '=', session.food_submit_spot_count(counts)['name'])])
        self.close_session()
        self.clock.move_to(self.START + timedelta(days=21, hours=23))
        self.kitchen.action_run_explainer()

        explanation = self._beef_explanation()
        self.assertEqual(explanation.state, 'ok', explanation.message)
        self.assertEqual(explanation.excluded_count_ids, spot)
        self.assertEqual(explanation.interval_count, 20, 'The interval closed by the typo is left out.')
        self.assertAlmostEqual(explanation.leakage_per_day, self.TRUE_LEAKAGE, delta=0.01)
        burger = explanation.line_ids.filtered(lambda l: l.dish_product_id == self.burger)
        double = explanation.line_ids.filtered(lambda l: l.dish_product_id == self.double)
        self.assertAlmostEqual(burger.estimated_qty, self.TRUE_BURGER, delta=0.005)
        self.assertAlmostEqual(double.estimated_qty, self.TRUE_DOUBLE, delta=0.005)

    def test_scheduled_run(self):
        """The scheduled action gives the same result as the button, and
        replaces (archives) the previous result."""
        self.kitchen.explainer_window_days = 3650
        by_button = self._simulate()
        self.run_cron('pos_food_cost_variance.ir_cron_run_explainer')
        scheduled = self._beef_explanation()
        self.assertEqual(len(scheduled), 1)
        self.assertNotEqual(scheduled, by_button)
        self.assertFalse(by_button.active)
        self.assertEqual(scheduled.state, 'ok', scheduled.message)
        self.assertAlmostEqual(scheduled.leakage_per_day, by_button.leakage_per_day, places=6)
        self.assertEqual(scheduled.line_ids.mapped('estimated_qty'), by_button.line_ids.mapped('estimated_qty'))

    def test_explainer_finds_drift_and_leakage(self):
        self.kitchen.explainer_window_days = 3650
        explanation = self._simulate()
        self.assertEqual(len(explanation), 1)
        self.assertEqual(explanation.state, 'ok', explanation.message)
        self.assertEqual(explanation.interval_count, 20)
        self.assertLessEqual(explanation.leakage_ci_low, self.TRUE_LEAKAGE)
        self.assertGreaterEqual(explanation.leakage_ci_high, self.TRUE_LEAKAGE)
        self.assertTrue(explanation.leakage_significant)

        burger = explanation.line_ids.filtered(lambda l: l.dish_product_id == self.burger)
        self.assertEqual(burger.bom_line_id, self.burger_beef_line)
        self.assertLessEqual(burger.ci_low, self.TRUE_BURGER)
        self.assertGreaterEqual(burger.ci_high, self.TRUE_BURGER)
        self.assertAlmostEqual(burger.estimated_qty, self.TRUE_BURGER, delta=0.005)
        self.assertEqual(burger.grade, 'reliable')
        self.assertTrue(burger.significant)
        self.assertTrue(burger.can_apply)
        self.assertGreater(burger.drift_value, 0)

        double = explanation.line_ids.filtered(lambda l: l.dish_product_id == self.double)
        self.assertLessEqual(double.ci_low, self.TRUE_DOUBLE)
        self.assertGreaterEqual(double.ci_high, self.TRUE_DOUBLE)
        self.assertFalse(double.significant)
        self.assertFalse(double.can_apply)

        # Food cost users read suggestions (recipe lines included) without MRP rights.
        food_user = self.new_user('food_reader', 'pos_food_cost_variance.group_food_cost_user')
        data = explanation.line_ids.with_user(food_user).web_read(
            {'bom_line_id': {'fields': {'display_name': {}}}, 'can_apply': {}, 'estimated_qty': {}})
        self.assertEqual(len(data), len(explanation.line_ids))
        self.assertFalse(burger.with_user(food_user).can_apply)
        # Changing a recipe needs Food Cost Administrator and Manufacturing Administrator.
        with self.assertRaises(AccessError):
            burger.with_user(self.pos_user).action_apply()
        food_admin = self.new_user('food_admin_mrp', 'pos_food_cost_variance.group_food_cost_manager')
        self.assertFalse(burger.with_user(food_admin).can_apply)
        with self.assertRaises(AccessError):
            burger.with_user(food_admin).action_apply()
        food_admin.group_ids = [Command.link(self.env.ref('mrp.group_mrp_manager').id)]
        self.assertTrue(burger.with_user(food_admin).can_apply)
        burger.with_user(food_admin).action_apply()
        self.assertAlmostEqual(self.burger_beef_line.product_qty, 0.18)
        self.assertAlmostEqual(burger.previous_qty, 0.15)
        self.assertIn('Variance Explainer', self.burger_bom.message_ids[:1].body)
        self.assertFalse(burger.can_apply)
        burger.action_revert()
        self.assertAlmostEqual(self.burger_beef_line.product_qty, 0.15)
        with self.assertRaises(UserError):
            burger.action_revert()

        # Re-run archives the previous result.
        self.kitchen.action_run_explainer()
        self.assertFalse(explanation.active)

    def test_stale_recipe_cannot_be_applied(self):
        self.kitchen.explainer_window_days = 3650
        explanation = self._simulate()
        burger = explanation.line_ids.filtered(lambda l: l.dish_product_id == self.burger)
        self.burger_beef_line.product_qty = 0.16
        self.assertFalse(burger.can_apply)
        with self.assertRaises(UserError):
            burger.action_apply()

    def test_insufficient_data(self):
        self.kitchen.explainer_window_days = 3650
        explanation = self._simulate(days=5)
        self.assertEqual(explanation.state, 'insufficient')
        self.assertTrue(explanation.message)
        self.assertTrue(all(line.grade == 'insufficient' for line in explanation.line_ids))
        self.assertFalse(any(explanation.line_ids.mapped('can_apply')))

    def test_nested_line_is_never_applied(self):
        line = self.env['pos.food.explanation.line'].new({
            'grade': 'reliable', 'significant': True, 'nested': True,
            'bom_line_id': self.sauce_bom.bom_line_ids.id,
            'recipe_qty': self.sauce_bom.bom_line_ids.product_qty,
        })
        self.assertFalse(line.can_apply)
