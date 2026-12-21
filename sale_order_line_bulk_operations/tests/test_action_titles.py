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
class TestBulkActionTitles(BulkOperationsCommon):
    """Every action the wizard hands back to the client must carry a name:
    a dialog opened from a nameless act_window is titled "Odoo"."""

    def setUp(self):
        super().setUp()
        self.order = self._create_order()
        self.line = self._create_line(self.order, self.product_a, price=100.0)

    def _price_wizard(self):
        return self._wizard(self.line, 'price_unit', price_operation_type='set', price_value=150.0)

    def assertWizardAction(self, action, wizard, name):
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual((action['res_model'], action['res_id'], action['target']),
                         (wizard._name, wizard.id, 'new'))
        self.assertEqual(action.get('name'), name)

    def test_preview_action_is_titled(self):
        wizard = self._price_wizard()
        self.assertWizardAction(wizard.action_preview(), wizard, 'Preview Changes')

    def test_back_action_is_titled(self):
        wizard = self._price_wizard()
        wizard.action_preview()
        self.assertWizardAction(wizard.action_back(), wizard, 'Update Multiple Lines')

    def test_filter_actions_are_titled(self):
        wizard = self._price_wizard()
        self.assertWizardAction(wizard.action_apply_filters(), wizard, 'Update Multiple Lines')
        self.assertWizardAction(wizard.action_reset_filters(), wizard, 'Update Multiple Lines')

    def test_result_action_is_titled(self):
        wizard = self._price_wizard()
        wizard.action_preview()
        action = wizard.action_apply()
        self.assertEqual((action['res_model'], action['res_id']),
                         ('sale.order.line.bulk.operation', wizard.operation_id.id))
        self.assertEqual(action.get('name'), 'Bulk Operation')

    def test_entry_actions_are_titled(self):
        self.assertEqual(self.order.action_bulk_update_lines()['name'], 'Update Multiple Lines')
        xml_action = self.env.ref('sale_order_line_bulk_operations.action_sale_order_line_bulk_update_wizard')
        self.assertEqual(xml_action.name, 'Update Multiple Lines')

    def test_every_wizard_step_is_titled(self):
        """Run the whole flow and check no returned action lacks a name."""
        wizard = self._price_wizard()
        actions = [
            wizard.action_apply_filters(),
            wizard.action_reset_filters(),
            wizard.action_preview(),
            wizard.action_back(),
            wizard.action_preview(),
            wizard.action_apply(),
        ]
        for action in actions:
            self.assertTrue(action.get('name'), f"nameless action falls back to 'Odoo': {action}")

    def test_confirmation_dialogs_are_titled(self):
        """The confirm buttons get an explicit, translatable dialog title."""
        for view_xmlid, button in (
            ('sale_order_line_bulk_operations.view_sale_order_line_bulk_update_wizard_form', 'action_apply'),
            ('sale_order_line_bulk_operations.view_bulk_operation_form', 'action_undo'),
        ):
            arch = etree.fromstring(self.env.ref(view_xmlid).arch)
            node = arch.xpath(f"//button[@name='{button}']")[0]
            self.assertTrue(node.get('confirm'))
            self.assertTrue(node.get('confirm-title'), f"{button} confirmation has no title")
