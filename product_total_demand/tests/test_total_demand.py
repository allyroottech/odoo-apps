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

from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import TotalDemandCase


@tagged('post_install', '-at_install')
class TestTotalDemand(TotalDemandCase):

    def test_direct_sales_only(self):
        self._sell(self.screw, 10)
        result = self._demand(self.screw)
        self.assertEqual(result['direct'], 10)
        self.assertEqual(result['indirect'], 0)

    def test_bom_usage_structure(self):
        usages = {(u['parent'], u['bom']): u for u in self.screw._get_bom_usage() if len(u['path']) == 1}
        self.assertEqual(usages[(self.bracket, self.bom_bracket)]['factor'], 4)
        self.assertEqual(usages[(self.kit, self.bom_kit)]['factor'], 6)
        self.assertEqual(usages[(self.table, self.bom_table)]['factor'], 8)
        # Through the bracket inside the kit: 2 x 4.
        through = [u for u in self.screw._get_bom_usage()
                   if u['parent'] == self.kit and u['path'] == self.bracket | self.kit]
        self.assertEqual(len(through), 1)
        self.assertEqual(through[0]['factor'], 8)
        self.assertEqual(len(self.screw._get_bom_usage()), 4)

    def test_multi_level_demand(self):
        self._sell(self.screw, 10)
        self._sell(self.kit, 3)
        self._sell(self.table, 2)
        self._sell(self.bracket, 1)
        result = self._demand(self.screw)
        self.assertEqual(result['direct'], 10)
        # kit: 3 x (6 + 2 x 4) = 42, table: 2 x 8 = 16, bracket: 1 x 4 = 4
        self.assertEqual(result['indirect'], 62)
        bracket = self._demand(self.bracket)
        self.assertEqual(bracket['direct'], 1)
        self.assertEqual(bracket['indirect'], 6)

    def test_unconfirmed_and_cancelled_orders_ignored(self):
        self._sell(self.kit, 5, confirm=False)
        cancelled = self._sell(self.table, 4)
        cancelled._action_cancel()
        self.assertEqual(cancelled.state, 'cancel')
        self.assertEqual(self._demand(self.screw)['indirect'], 0)

    def test_period(self):
        self._sell(self.table, 1, days_ago=30)
        self._sell(self.table, 2, days_ago=400)
        self.assertEqual(self._demand(self.screw)['indirect'], 8)
        self.assertEqual(self._demand(self.screw, days=500)['indirect'], 24)

    def test_bom_producing_several_units(self):
        pack = self.env['product.product'].create({'name': 'PTD Pack', 'list_price': 3})
        self._bom(pack, 'phantom', [(self.screw, 10)], qty=5)
        self._sell(pack, 3)
        self.assertEqual(self._demand(self.screw)['indirect'], 6)

    def test_units_of_measure(self):
        box = self.env['product.product'].create({'name': 'PTD Box', 'list_price': 3})
        # one box holds one dozen screws, entered in dozens on the BoM line
        self._bom(box, 'phantom', [(self.screw, 1, self.dozen)])
        # sold: 2 dozen boxes
        self._sell(box, 2, uom=self.dozen)
        self.assertEqual(self._demand(self.screw)['indirect'], 2 * 12 * 12)
        self.assertEqual(self._demand(box)['direct'], 24)

    def test_only_the_bom_odoo_uses_counts(self):
        other = self._bom(self.table, 'normal', [(self.screw, 100)], sequence=99)
        self.bom_table.sequence = 1
        self._sell(self.table, 1)
        self.assertEqual(self._demand(self.screw)['indirect'], 8)
        self.assertFalse([u for u in self.screw._get_bom_usage() if u['bom'] == other])

    def test_archived_bom_ignored(self):
        self.bom_table.active = False
        self._sell(self.table, 1)
        self.assertEqual(self._demand(self.screw)['indirect'], 0)

    def test_template_bom_applies_to_all_variants(self):
        color = self.env['product.attribute'].create({
            'name': 'PTD Color',
            'value_ids': [(0, 0, {'name': 'Red'}), (0, 0, {'name': 'Blue'})],
        })
        chair_tmpl = self.env['product.template'].create({
            'name': 'PTD Chair', 'list_price': 40,
            'attribute_line_ids': [(0, 0, {
                'attribute_id': color.id, 'value_ids': [(6, 0, color.value_ids.ids)]})],
        })
        red, blue = chair_tmpl.product_variant_ids.sorted(
            lambda p: p.product_template_attribute_value_ids.name)[::-1]
        self.assertEqual(red.product_template_attribute_value_ids.name, 'Red')
        red_ptav = red.product_template_attribute_value_ids
        self.env['mrp.bom'].create({
            'product_tmpl_id': chair_tmpl.id,
            'type': 'normal',
            'bom_line_ids': [
                (0, 0, {'product_id': self.screw.id, 'product_qty': 2}),
                (0, 0, {'product_id': self.bracket.id, 'product_qty': 1,
                        'bom_product_template_attribute_value_ids': [(6, 0, red_ptav.ids)]}),
            ],
        })
        self._sell(red, 1)
        self._sell(blue, 3)
        # screws: (1 + 3) x 2 = 8 ; brackets only for red: 1
        self.assertEqual(self._demand(self.screw)['indirect'], 8 + 4 * 1)  # + 1 red bracket x 4 screws
        self.assertEqual(self._demand(self.bracket)['indirect'], 1)

    def test_cyclic_bom_does_not_loop(self):
        part_a = self.env['product.product'].create({'name': 'PTD Cycle A'})
        part_b = self.env['product.product'].create({'name': 'PTD Cycle B'})
        part_c = self.env['product.product'].create({'name': 'PTD Cycle C'})
        self._bom(part_a, 'normal', [(part_b, 1)])
        bom_b = self._bom(part_b, 'normal', [(part_c, 1)])
        # Odoo refuses cyclic bills of materials in the UI; force one in the
        # database (as an import or old data could) to prove the walk stops.
        self.env.cr.execute(
            "UPDATE mrp_bom_line SET product_id = %s WHERE id = %s", (part_a.id, bom_b.bom_line_ids.id))
        self.env.invalidate_all()
        self.assertEqual(bom_b.bom_line_ids.product_id, part_a)
        self._sell(part_a, 2)
        self._sell(part_b, 3)
        self.assertEqual(self._demand(part_b)['indirect'], 2)   # inside A
        self.assertEqual(self._demand(part_a)['indirect'], 3)   # inside B (forced cycle)

    def test_other_company_sales_ignored(self):
        company_b = self.env['res.company'].create({'name': 'PTD Company B'})
        self.env.user.company_ids |= company_b
        self._sell(self.table, 5, company=company_b)
        self._sell(self.table, 1)
        only_a = self.screw.with_context(allowed_company_ids=[self.env.company.id])
        self.assertEqual(self._demand(only_a)['indirect'], 8)
        both = self.screw.with_context(allowed_company_ids=[self.env.company.id, company_b.id])
        self.assertEqual(self._demand(both)['indirect'], 48)

    def test_smart_button_fields(self):
        self._sell(self.screw, 10)
        self._sell(self.table, 1)
        self.assertEqual(self.screw.total_demand_qty, 18)
        self.assertEqual(self.screw.product_tmpl_id.total_demand_qty, 18)

    def test_template_sums_variants(self):
        size = self.env['product.attribute'].create({
            'name': 'PTD Size', 'value_ids': [(0, 0, {'name': 'S'}), (0, 0, {'name': 'L'})]})
        tmpl = self.env['product.template'].create({
            'name': 'PTD Bolt', 'attribute_line_ids': [(0, 0, {
                'attribute_id': size.id, 'value_ids': [(6, 0, size.value_ids.ids)]})]})
        small, large = tmpl.product_variant_ids
        self._sell(small, 2)
        self._sell(large, 5)
        self.assertEqual(tmpl.total_demand_qty, 7)

    def test_analysis_window(self):
        self._sell(self.screw, 10)
        self._sell(self.kit, 3)
        action = self.screw.product_tmpl_id.action_open_total_demand()
        analysis = self.env['product.demand.analysis'].browse(action['res_id'])
        self.assertEqual(analysis.direct_qty, 10)
        self.assertEqual(analysis.indirect_qty, 42)
        self.assertEqual(analysis.total_qty, 52)
        self.assertEqual(analysis.uom_id, self.unit)
        self.assertEqual(analysis.display_name, "Total Demand: PTD Screw")
        direct = analysis.line_ids.filtered(lambda line: line.source == 'direct')
        self.assertEqual(direct.demand_qty, 10)
        kit_lines = analysis.line_ids.filtered(lambda line: line.sold_product_id == self.kit)
        self.assertEqual(sorted(kit_lines.mapped('demand_qty')), [18, 24])
        self.assertEqual(set(kit_lines.mapped('bom_type')), {'phantom'})
        self.assertIn('PTD Bracket › PTD Shelf Kit', kit_lines.mapped('path'))
        self.assertEqual(sum(analysis.line_ids.mapped('demand_qty')), analysis.total_qty)

    def test_analysis_refresh_and_dates(self):
        self._sell(self.table, 1, days_ago=200)
        analysis = self.env['product.demand.analysis'].browse(
            self.screw.action_open_total_demand()['res_id'])
        self.assertEqual(analysis.indirect_qty, 8)
        with Form(analysis) as form:
            form.date_from = self.today - timedelta(days=100)
        analysis.action_refresh()
        self.assertEqual(analysis.indirect_qty, 0)
        self.assertFalse(analysis.line_ids)
        analysis.date_from = self.today + timedelta(days=5)
        with self.assertRaises(UserError):
            analysis.action_refresh()

    def test_period_change_then_recompute(self):
        self._sell(self.table, 1, days_ago=10)
        self._sell(self.table, 2, days_ago=60)
        self._sell(self.table, 4, days_ago=200)
        analysis = self.env['product.demand.analysis'].browse(
            self.screw.action_open_total_demand()['res_id'])
        self.assertEqual(analysis.period, '365')
        self.assertEqual(analysis.total_qty, 56)
        self.assertFalse(analysis.needs_recompute)
        with Form(analysis) as form:
            form.period = '30'
            self.assertEqual(fields.Date.to_date(form.date_to), self.today)
            self.assertEqual(fields.Date.to_date(form.date_from), self.today - timedelta(days=30))
            self.assertTrue(form.needs_recompute, "The user is told to recompute")
            self.assertEqual(form.total_qty, 56, "Figures only change on Recompute")
        analysis.action_refresh()
        self.assertEqual(analysis.total_qty, 8)
        self.assertFalse(analysis.needs_recompute)
        with Form(analysis) as form:
            form.period = '90'
        analysis.action_refresh()
        self.assertEqual(analysis.total_qty, 24)
        self.assertEqual(analysis.line_ids.sold_qty, 3)
        with Form(analysis) as form:
            form.date_from = self.today - timedelta(days=250)
            self.assertEqual(form.period, 'custom', "A hand-picked date switches to Custom")
        analysis.action_refresh()
        self.assertEqual(analysis.total_qty, 56)

    def test_wrong_date_order_warns(self):
        self._sell(self.table, 1)
        analysis = self.env['product.demand.analysis'].browse(
            self.screw.action_open_total_demand()['res_id'])
        analysis.date_from = self.today + timedelta(days=3)
        result = analysis._onchange_dates()
        self.assertEqual(result['warning']['title'], "Check the period")

    def test_open_sales_action(self):
        order = self._sell(self.kit, 3)
        analysis = self.env['product.demand.analysis'].browse(
            self.screw.action_open_total_demand()['res_id'])
        line = analysis.line_ids.filtered(lambda line: line.sold_product_id == self.kit)[:1]
        action = line.action_open_sales()
        self.assertEqual(action['res_model'], 'sale.report')
        rows = self.env['sale.report'].search(action['domain'])
        self.assertEqual(rows.order_reference, order)

    def test_mrp_user_without_sales_rights(self):
        planner = self.env['res.users'].create({
            'name': 'PTD Planner', 'login': 'ptd_planner',
            'groups_id': [(6, 0, [self.env.ref('mrp.group_mrp_user').id])],
        })
        self._sell(self.table, 2)
        screw = self.screw.with_user(planner)
        self.assertEqual(screw.total_demand_qty, 16)
        action = screw.action_open_total_demand()
        analysis = self.env['product.demand.analysis'].with_user(planner).browse(action['res_id'])
        self.assertEqual(analysis.total_qty, 16)

    def test_salesman_sees_all_orders(self):
        salesman = self.env['res.users'].create({
            'name': 'PTD Salesman', 'login': 'ptd_salesman',
            'groups_id': [(6, 0, [self.env.ref('sales_team.group_sale_salesman').id])],
        })
        self._sell(self.table, 2)  # salesperson: admin
        self.assertEqual(self.screw.with_user(salesman).total_demand_qty, 16)

    def test_new_product_record(self):
        product = self.env['product.product'].new({'name': 'PTD New'})
        self.assertEqual(product.total_demand_qty, 0)
