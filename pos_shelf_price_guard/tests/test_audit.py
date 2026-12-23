# -*- coding: utf-8 -*-

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .common import NOW, ShelfPriceCommon


@tagged('post_install', '-at_install', 'pos_shelf_price_guard')
@freeze_time(NOW)
class TestShelfAudit(ShelfPriceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pear = cls.env['product.product'].create({
            'name': 'Pear', 'type': 'consu', 'available_in_pos': True, 'categ_id': cls.categ_fruit.id,
            'lst_price': 3.0, 'barcode': 'SPG-PEAR', 'taxes_id': [Command.clear()]})
        cls.shop.action_mark_all_on_shelf()
        cls.label(cls, cls.apple).shelf = 'Aisle 1 / A'
        cls.label(cls, cls.pear).shelf = 'Aisle 1 / B'
        cls.label(cls, cls.rice).shelf = 'Aisle 2 / A'

    def audit(self, **vals):
        return self.env['shelf.audit'].create(dict({'shop_id': self.shop.id}, **vals))

    def test_scan_as_you_go(self):
        audit = self.audit()
        self.assertFalse(audit.line_ids)
        self.assertEqual(audit.target, 90.0)
        self.assertTrue(audit.name.startswith('AUDIT/'))
        self.assertIn('error', audit.scan_barcode('NOPE'))
        self.assertIn('error', audit.scan_barcode('  '))
        line_id = audit.scan_barcode('SPG-APPLE')['line_id']
        self.assertEqual(audit.scan_barcode('SPG-APPLE')['line_id'], line_id, 'Scanned twice: same line.')
        data = audit.record_result(line_id, 'correct')
        self.assertEqual((data['checked'], data['accuracy']), (1, 100.0))
        rice = audit.scan_barcode('SPG-RICE')['line_id']
        audit.record_result(rice, 'wrong', 3.9)
        pear = audit.scan_barcode('SPG-PEAR')['line_id']
        audit.record_result(pear, 'wrong', 3.0)  # same as the till: counted correct
        self.assertRecordValues(audit, [{
            'checked_count': 3, 'correct_count': 2, 'wrong_count': 1, 'overcharge_count': 1, 'passed': False}])
        self.assertAlmostEqual(audit.accuracy, 66.7, places=2)
        self.assertRecordValues(audit.line_ids.filtered(lambda l: l.id == rice), [{
            'expected_price': 4.4, 'seen_price': 3.9, 'difference': 0.5, 'overcharge': True}])
        with self.assertRaises(UserError):
            audit.record_result(rice, 'wrong')  # no price
        audit.action_done()
        self.assertRecordValues(self.label(self.rice), [{
            'state': 'to_print', 'reason': 'audit', 'last_audit_result': 'wrong'}])
        self.assertEqual(self.label(self.apple).state, 'ok')
        with self.assertRaises(UserError):
            audit.scan_barcode('SPG-APPLE')
        self.assertEqual(self.shop.accuracy_checked, 3)

    def test_sample_and_shelf(self):
        sample = self.audit(mode='sample', sample_size=2)
        self.assertEqual(len(sample.line_ids), 2)
        self.assertEqual(sample.todo_count, 2)
        aisle = self.audit(mode='shelf', shelf_filter='aisle 1')
        self.assertEqual(aisle.line_ids.product_id, self.apple | self.pear)
        self.assertIn('error', aisle.scan_barcode('SPG-RICE'), 'Not part of this audit.')
        with self.assertRaises(UserError):
            self.audit(mode='shelf', shelf_filter='Aisle 9')
        with self.assertRaises(UserError):
            aisle.action_done()  # nothing checked yet

    def test_missing_label_and_report(self):
        audit = self.audit()
        audit.record_result(audit.scan_barcode('SPG-APPLE')['line_id'], 'missing')
        audit.record_result(audit.scan_barcode('SPG-PEAR')['line_id'], 'correct')
        audit.action_done()
        self.assertEqual(self.label(self.apple).reason, 'audit')
        html = self.env['ir.actions.report']._render_qweb_html(
            'pos_shelf_price_guard.report_shelf_audit', audit.ids)[0].decode()
        self.assertIn(audit.name, html)
        self.assertIn('Apple', html)
        self.assertIn('NOT PASSED', html)

    def test_price_changed_since_last_check(self):
        """The audit compares with the price in force when the label is scanned."""
        audit = self.audit()
        self.env['product.product'].browse(self.apple.id).with_context(shelf_no_refresh=True).lst_price = 2.2
        line_id = audit.scan_barcode('SPG-APPLE')['line_id']
        audit.record_result(line_id, 'wrong', 2.0)
        self.assertRecordValues(audit.line_ids, [{'expected_price': 2.2, 'result': 'wrong'}])

    def test_cashier_can_audit(self):
        user = new_test_user(self.env, login='spg_auditor', groups='base.group_user,point_of_sale.group_pos_user')
        audit = self.env['shelf.audit'].with_user(user).create({'shop_id': self.shop.id})
        audit.record_result(audit.scan_barcode('SPG-APPLE')['line_id'], 'correct')
        audit.action_done()
        self.assertEqual(audit.state, 'done')
