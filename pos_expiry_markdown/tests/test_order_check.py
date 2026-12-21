# -*- coding: utf-8 -*-

from datetime import date, timedelta

from freezegun import freeze_time

from odoo import Command
from odoo.tests import tagged

from .common import NOW, ExpiryMarkdownCommon


@tagged('post_install', '-at_install', 'pos_expiry_markdown')
@freeze_time(NOW)
class TestOrderCheck(ExpiryMarkdownCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cheese_5 = cls.lot(cls, cls.cheese, 'CH-5', days=5)      # -20 %
        cls.cheese_1 = cls.lot(cls, cls.cheese, 'CH-1', days=1)      # -50 %
        cls.cheese_0 = cls.lot(cls, cls.cheese, 'CH-0', days=0)      # blocked
        cls.cheese_30 = cls.lot(cls, cls.cheese, 'CH-30', days=30)   # fresh
        for lot in cls.cheese_5 | cls.cheese_1 | cls.cheese_0 | cls.cheese_30:
            cls.put(cls, lot)

    def line(self, order):
        self.assertEqual(len(order.lines), 1)
        return order.lines

    def test_markdown_applied(self):
        line = self.line(self.sync_order([{'product': self.cheese, 'lots': ['CH-1'], 'markdown': 50}]))
        self.assertRecordValues(line, [{
            'discount': 50.0,
            'expiry_markdown_pct': 50.0,
            'expiry_allowed_pct': 50.0,
            'expiry_check': 'ok',
            'expiry_lot_id': self.cheese_1.id,
            'expiry_rule_id': self.rule_food.id,
            'expiry_tier_id': self.tier_2.id,
            'expiry_days_left': 1,
            'expiry_markdown_date': date(2026, 6, 16),
            'expiry_sale_date': date(2026, 6, 15),
            'expiry_markdown_amount': 5.0,
            'expiry_revenue': 5.0,
            'price_subtotal': 5.0,
        }])

    def test_receipt_from_backend(self):
        """The receipt printed from the backend shows the markdown like the POS."""
        order = self.sync_order([
            {'product': self.cheese, 'lots': ['CH-1'], 'markdown': 50, 'date': '2026-06-16'},
            {'product': self.cheese, 'lots': ['CH-30']},
            {'product': self.cheese, 'lots': ['CH-5'], 'markdown': 20},
        ])
        lines_data = order._order_receipt_generate_line_data()
        # The third line got no date from the POS: the server check sets the lot's date.
        self.assertEqual([data['expiry_markdown_label'] for data in lines_data], [
            'Near-expiry markdown (date 06/16/2026)', '', 'Near-expiry markdown (date 06/20/2026)',
        ])
        html = self.env['ir.qweb']._render('point_of_sale.pos_orderline_receipt_information', {
            'line': lines_data[0], 'conditions': {'basic_receipt': False}})
        self.assertIn('expiry-markdown', html)
        self.assertIn('Near-expiry markdown (date 06/16/2026)', html)

    def test_markdown_above_rule(self):
        line = self.line(self.sync_order([{'product': self.cheese, 'lots': ['CH-5'], 'markdown': 50}]))
        self.assertRecordValues(line, [{'expiry_check': 'over', 'expiry_allowed_pct': 20.0, 'expiry_markdown_pct': 50.0}])

    def test_blocked_lot_sold(self):
        line = self.line(self.sync_order([{'product': self.cheese, 'lots': ['CH-0']}]))
        self.assertRecordValues(line, [{
            'expiry_check': 'blocked', 'expiry_tier_id': self.tier_0.id, 'expiry_days_left': 0,
            'expiry_lot_id': self.cheese_0.id}])

    def test_markdown_not_applied(self):
        line = self.line(self.sync_order([{'product': self.cheese, 'lots': ['CH-5']}]))
        self.assertRecordValues(line, [{'expiry_check': 'missed', 'expiry_allowed_pct': 20.0, 'expiry_markdown_pct': 0.0}])

    def test_fresh_lot_and_untracked(self):
        order = self.sync_order([
            {'product': self.cheese, 'lots': ['CH-30']},
            {'product': self.cheese, 'lots': ['CH-30'], 'discount': 10.0},  # manual discount only
        ])
        self.assertEqual(order.lines.mapped('expiry_check'), [False, False])
        self.assertEqual(order.lines.mapped('expiry_markdown_amount'), [0.0, 0.0])
        self.assertEqual(order.lines.mapped('expiry_revenue'), [0.0, 0.0])
        self.assertEqual(order.lines.mapped('expiry_sale_date'), [False, False])

    def test_unknown_lot_or_rule(self):
        order = self.sync_order([
            {'product': self.cheese, 'lots': ['NOPE'], 'markdown': 20},
            {'product': self.soap, 'lots': ['SOAP-1'], 'markdown': 20},
            {'product': self.cheese, 'lots': ['NOPE']},
        ])
        self.assertEqual(order.lines.mapped('expiry_check'), ['unknown', 'unknown', False])

    def test_lot_created_by_the_sale(self):
        """A lot name unknown to the server, created by the delivery of the sale itself,
        only has its product's default date: it stays unknown, never "blocked"."""
        self.company.point_of_sale_update_stock_quantities = 'real'
        self.config.picking_type_id.use_create_lots = True
        order = self.sync_order([{'product': self.cheese, 'lots': ['CH-NEW'], 'markdown': 50, 'date': '2026-06-16'}])
        created = self.env['stock.lot'].search([('name', '=', 'CH-NEW'), ('product_id', '=', self.cheese.id)])
        self.assertTrue(created, 'The delivery of the sale created the lot.')
        self.assertRecordValues(order.lines, [{
            'expiry_check': 'unknown', 'expiry_lot_id': False, 'expiry_allowed_pct': 0.0,
            'expiry_markdown_date': date(2026, 6, 16)}])

    def test_disabled_point_of_sale(self):
        self.config.expiry_markdown_enabled = False
        order = self.sync_order([
            {'product': self.cheese, 'lots': ['CH-1'], 'markdown': 50},
            {'product': self.cheese, 'lots': ['CH-0']},
        ])
        self.assertEqual(order.lines.mapped('expiry_check'), ['unknown', False])

    def test_offline_order_uses_sale_date(self):
        """An order made offline two days ago is checked against the tier of that day."""
        order = self.sync_order([{'product': self.cheese, 'lots': ['CH-1'], 'markdown': 20}],
                                date_order=NOW - timedelta(days=2))
        self.assertRecordValues(order.lines, [{
            'expiry_days_left': 3, 'expiry_allowed_pct': 20.0, 'expiry_check': 'ok',
            'expiry_sale_date': date(2026, 6, 13)}])

    def test_company_timezone(self):
        """At 22:00 UTC it is already the next day in Asia/Kolkata: one day less is left."""
        self.company.partner_id.tz = 'Asia/Kolkata'
        order = self.sync_order([{'product': self.cheese, 'lots': ['CH-1'], 'markdown': 50}],
                                date_order=NOW.replace(hour=22))
        self.assertRecordValues(order.lines, [{'expiry_days_left': 0, 'expiry_check': 'blocked'}])

    def test_serial_numbers(self):
        """Several serial numbers on a line: a blocked one decides, else the smallest markdown."""
        v5, v1, v0 = (self.lot(self.vaccine, name, days=days) for name, days in (('V-5', 5), ('V-1', 1), ('V-0', 0)))
        for lot in v5 | v1 | v0:
            self.put(lot, qty=1.0)
        order = self.sync_order([
            {'product': self.vaccine, 'qty': 2, 'lots': ['V-5', 'V-1'], 'markdown': 20},
            {'product': self.vaccine, 'qty': 2, 'lots': ['V-1', 'V-0'], 'markdown': 50},
        ])
        self.assertRecordValues(order.lines, [
            {'expiry_check': 'ok', 'expiry_allowed_pct': 20.0, 'expiry_lot_id': v5.id},
            {'expiry_check': 'blocked', 'expiry_allowed_pct': 0.0, 'expiry_lot_id': v0.id},
        ])

    def test_serial_numbers_without_date(self):
        """A serial number without date (or unknown) has no markdown, so neither has its line."""
        v1 = self.lot(self.vaccine, 'V-1', days=1)
        v_none = self.env['stock.lot'].create({'name': 'V-NODATE', 'product_id': self.vaccine.id})
        v0 = self.lot(self.vaccine, 'V-0', days=0)
        for lot in v1 | v_none | v0:
            self.put(lot, qty=1.0)
        v_none.expiration_date = False
        order = self.sync_order([
            {'product': self.vaccine, 'qty': 2, 'lots': ['V-1', 'V-NODATE']},
            {'product': self.vaccine, 'qty': 2, 'lots': ['V-1', 'V-UNKNOWN'], 'markdown': 50},
            {'product': self.vaccine, 'qty': 2, 'lots': ['V-0', 'V-UNKNOWN']},
            {'product': self.vaccine, 'qty': 1, 'lots': ['V-1'], 'markdown': 50},
        ])
        self.assertRecordValues(order.lines, [
            {'expiry_check': False, 'expiry_allowed_pct': 0.0, 'expiry_lot_id': False, 'expiry_tier_id': False},
            {'expiry_check': 'over', 'expiry_allowed_pct': 0.0, 'expiry_lot_id': False, 'expiry_tier_id': False},
            {'expiry_check': 'blocked', 'expiry_allowed_pct': 0.0, 'expiry_lot_id': v0.id, 'expiry_tier_id': self.tier_0.id},
            {'expiry_check': 'ok', 'expiry_allowed_pct': 50.0, 'expiry_lot_id': v1.id, 'expiry_tier_id': self.tier_2.id},
        ])

    def test_refund_keeps_sale_markdown(self):
        """A refund gives back the markdown of the sale, even once the lot is blocked."""
        sale = self.sync_order([{'product': self.cheese, 'qty': 2, 'lots': ['CH-1'], 'markdown': 50}])
        with freeze_time(NOW + timedelta(days=3)):
            refund = self.sync_order([{
                'product': self.cheese, 'qty': -2, 'lots': ['CH-1'], 'discount': 50,
                'refund_of': sale.lines}], date_order=NOW + timedelta(days=3))
        self.assertRecordValues(refund.lines, [{
            'expiry_markdown_pct': 50.0, 'expiry_allowed_pct': 50.0, 'expiry_check': 'ok',
            'expiry_tier_id': self.tier_2.id, 'expiry_markdown_amount': -10.0, 'expiry_revenue': -10.0,
            'expiry_sale_date': date(2026, 6, 18)}])
        lines = self.env['pos.order.line'].search([('expiry_lot_id', '=', self.cheese_1.id)])
        self.assertEqual(sum(lines.mapped('expiry_markdown_amount')), 0.0, 'Sale and refund net out.')
        self.assertEqual(sum(lines.mapped('expiry_revenue')), 0.0, 'Revenue of sale and refund nets out too.')

    def test_resync_is_stable(self):
        """Saving a draft order then paying it gives the same result."""
        order = self.sync_order([{'product': self.cheese, 'lots': ['CH-1'], 'markdown': 50}])
        values = order.lines.read(['expiry_check', 'expiry_allowed_pct', 'expiry_tier_id'])
        order.lines._check_expiry_markdown()
        self.assertEqual(order.lines.read(['expiry_check', 'expiry_allowed_pct', 'expiry_tier_id']), values)

    def test_rule_changed_after_sale(self):
        """Report values stay those of the day of the sync, rules can change later."""
        order = self.sync_order([{'product': self.cheese, 'lots': ['CH-1'], 'markdown': 50}])
        self.tier_2.discount = 40
        self.assertEqual(order.lines.expiry_allowed_pct, 50.0)
        self.rule_food.tier_ids = [Command.clear()]
        self.assertFalse(order.lines.expiry_tier_id)
        self.assertEqual(order.lines.expiry_check, 'ok')
