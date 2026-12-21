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

from lxml import etree

from odoo.tests import tagged

from .common import BulkOperationsCommon


@tagged('post_install', '-at_install')
class TestBulkFilterScope(BulkOperationsCommon):
    """The wizard's filter builder shows "N record(s)" next to Edit Domain.
    That count must describe the lines the wizard was opened on (what
    "Apply Filters" will narrow down), not every sale order line in the
    database."""

    def setUp(self):
        super().setUp()
        self.Filter = self.env['sale.order.line.bulk.filter.fields']
        order = self._create_order()
        self.cheap = self._create_line(order, self.product_a, price=50.0)
        self.expensive = self._create_line(order, self.product_a, price=500.0)
        other = self._create_order()
        self.unselected = self._create_line(other, self.product_b, price=900.0)
        self.selected = self.cheap | self.expensive

    def _scoped(self, ids):
        return self.Filter.with_context(bulk_scope_line_ids=ids)

    def test_scope_limits_count_to_selected_lines(self):
        self.assertEqual(self._scoped(self.selected.ids).search_count([]), 2)

    def test_scope_intersects_with_filter_domain(self):
        scoped = self._scoped(self.selected.ids)
        self.assertEqual(scoped.search([('price_unit', '>', 100.0)]).ids, self.expensive.ids)
        # the unselected 900.0 line matches the filter but is out of scope
        self.assertEqual(scoped.search_count([('price_unit', '>', 100.0)]), 1)

    def test_count_matches_apply_filters(self):
        wizard = self._wizard(self.selected, 'price_unit')
        domain = [('price_unit', '>', 100.0)]
        wizard.line_filter_domain = str(domain)
        wizard.action_apply_filters()
        counted = self._scoped(wizard.original_line_ids.ids).search(domain)
        self.assertEqual(set(counted.ids), set(wizard.line_ids.ids))

    def test_without_scope_searches_everything(self):
        # No context key (e.g. any other use of the model): unchanged behaviour.
        ids = self.Filter.search([]).ids
        for line in self.selected | self.unselected:
            self.assertIn(line.id, ids)

    def test_empty_scope_matches_nothing(self):
        self.assertEqual(self._scoped([]).search_count([]), 0)

    def test_scope_ignores_non_integer_values(self):
        # Defensive: a malformed context (e.g. a raw command) must not crash.
        self.assertEqual(self._scoped([self.cheap.id, 'x', None]).search_count([]), 1)

    def test_scope_combines_with_complex_domains(self):
        scoped = self._scoped(self.selected.ids)
        domain = ['|', ('price_unit', '<', 60.0), ('product_id', '=', self.product_b.id)]
        self.assertEqual(scoped.search(domain).ids, self.cheap.ids)

    def test_wizard_view_passes_selected_lines_to_filter_widget(self):
        arch = self.env['sale.order.line.bulk.update.wizard'].get_view(
            self.env.ref('sale_order_line_bulk_operations.view_sale_order_line_bulk_update_wizard_form').id
        )['arch']
        tree = etree.fromstring(arch)
        domain_field = tree.xpath("//field[@name='line_filter_domain']")[0]
        self.assertIn("'bulk_scope_line_ids': original_line_ids", domain_field.get('context', ''))
        self.assertTrue(tree.xpath("//field[@name='original_line_ids']"),
                        "original_line_ids must be in the view so the context can be evaluated")
