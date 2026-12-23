# -*- coding: utf-8 -*-

from odoo.tests import TransactionCase, tagged

from odoo.addons.pos_tip_pool.models.tip_split import split_amount, split_weight


@tagged('post_install', '-at_install')
class TestSplit(TransactionCase):

    def setUp(self):
        super().setUp()
        self.usd = self.env.ref('base.USD')
        self.jpy = self.env.ref('base.JPY')

    def test_parts_add_up(self):
        parts = split_amount(100.0, [1, 1, 1], self.usd)
        self.assertEqual(parts, [33.34, 33.33, 33.33])
        self.assertAlmostEqual(sum(parts), 100.0)

    def test_largest_remainder(self):
        # 10.00 by 2:1:1 is 5, 2.5, 2.5: exact. 10.01 leaves one cent for the first largest remainder.
        self.assertEqual(split_amount(10.0, [2, 1, 1], self.usd), [5.0, 2.5, 2.5])
        self.assertEqual(split_amount(10.01, [2, 1, 1], self.usd), [5.01, 2.5, 2.5])
        self.assertEqual(split_amount(0.05, [1, 1, 1, 1, 1, 1], self.usd), [0.01] * 5 + [0.0])

    def test_currency_without_cents(self):
        parts = split_amount(1000, [1, 2], self.jpy)
        self.assertEqual(parts, [333, 667])

    def test_negative_and_zero(self):
        self.assertEqual(split_amount(-10.0, [1, 1, 1], self.usd), [-3.34, -3.33, -3.33])
        self.assertEqual(split_amount(0.0, [1, 2], self.usd), [0.0, 0.0])
        self.assertEqual(split_amount(10.0, [0, 0], self.usd), [0.0, 0.0])
        self.assertEqual(split_amount(10.0, [0, 3, -1], self.usd), [0.0, 10.0, 0.0])
        self.assertEqual(split_amount(10.0, [], self.usd), [])

    def test_weights(self):
        self.assertEqual(split_weight('hours', 4, 10), 4)
        self.assertEqual(split_weight('points', 4, 10), 10)
        self.assertEqual(split_weight('points_hours', 4, 10), 40)
        self.assertEqual(split_weight('equal', 4, 10), 1.0)
