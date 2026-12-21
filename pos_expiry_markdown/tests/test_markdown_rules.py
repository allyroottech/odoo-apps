# -*- coding: utf-8 -*-

from datetime import datetime

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import ExpiryMarkdownCommon


@tagged('post_install', '-at_install', 'pos_expiry_markdown')
class TestMarkdownRules(ExpiryMarkdownCommon):

    def test_tier_boundaries(self):
        """Smallest threshold still >= days left; expired lots use the lowest tier."""
        expected = {10: None, 8: None, 7: self.tier_7, 5: self.tier_7, 3: self.tier_7,
                    2: self.tier_2, 1: self.tier_2, 0: self.tier_0, -1: self.tier_0, -30: self.tier_0}
        for days_left, tier in expected.items():
            with self.subTest(days_left=days_left):
                self.assertEqual(self.rule_food._get_tier(days_left), tier or self.env['pos.expiry.markdown.tier'])

    def test_tier_after_expiry_only_when_configured(self):
        """With a lowest tier above 0, expired lots get that tier's markdown (no block)."""
        rule = self.Rule.create({
            'name': 'Bakery', 'tier_ids': [Command.create({'days_left': 1, 'discount': 30})]})
        self.assertEqual(rule._get_tier(-2).discount, 30)
        self.assertFalse(rule._get_tier(2))

    def test_rule_specificity(self):
        """Product > deeper category > parent category > rule for every product; then sequence."""
        Rule = self.Rule
        tiers = [Command.create({'days_left': 3, 'discount': 10})]
        rule_all = Rule.create({'name': 'All', 'sequence': 1, 'tier_ids': tiers})
        rule_dairy = Rule.create({'name': 'Dairy', 'sequence': 50, 'categ_ids': [Command.set(self.categ_dairy.ids)],
                                  'tier_ids': tiers})
        rules = Rule._get_rules_by_product(self.milk | self.cheese | self.soap, self.company)
        self.assertEqual(rules[self.milk.id], rule_dairy, 'Deeper category wins over Food, whatever the sequence.')
        self.assertEqual(rules[self.cheese.id], self.rule_food)
        self.assertEqual(rules[self.soap.id], rule_all, 'A rule without products and categories applies to all.')

        rule_milk = Rule.create({'name': 'Milk', 'sequence': 99, 'product_tmpl_ids': [Command.set(self.milk.product_tmpl_id.ids)],
                                 'tier_ids': tiers})
        self.assertEqual(Rule._get_rules_by_product(self.milk, self.company)[self.milk.id], rule_milk)

        # Two rules on the same category: the first by sequence wins.
        rule_food_2 = Rule.create({'name': 'Food 2', 'sequence': 0, 'categ_ids': [Command.set(self.categ_food.ids)],
                                   'tier_ids': tiers})
        self.assertEqual(Rule._get_rules_by_product(self.cheese, self.company)[self.cheese.id], rule_food_2)

    def test_rules_ignored(self):
        """Archived rules, rules without tiers and rules of other companies never apply."""
        Rule = self.Rule
        Rule.create({'name': 'No tiers', 'product_tmpl_ids': [Command.set(self.cheese.product_tmpl_id.ids)]})
        archived = Rule.create({
            'name': 'Archived', 'product_tmpl_ids': [Command.set(self.cheese.product_tmpl_id.ids)],
            'tier_ids': [Command.create({'days_left': 3, 'discount': 10})]})
        archived.active = False
        other_company = self.env['res.company'].create({'name': 'Other Shop'})
        Rule.create({'name': 'Other', 'company_id': other_company.id,
                     'tier_ids': [Command.create({'days_left': 3, 'discount': 10})]})
        rules = Rule._get_rules_by_product(self.cheese | self.soap, self.company)
        self.assertEqual(rules, {self.cheese.id: self.rule_food})

    def test_rule_limited_to_points_of_sale(self):
        self.rule_food.pos_config_ids = self.pos_config_eur
        self.assertFalse(self.Rule._get_rules_by_product(self.cheese, self.company, self.config))
        self.assertEqual(
            self.Rule._get_rules_by_product(self.cheese, self.company, self.pos_config_eur)[self.cheese.id],
            self.rule_food)
        self.assertEqual(
            self.Rule._get_rules_by_product(self.cheese, self.company)[self.cheese.id], self.rule_food,
            'Without a POS (near-expiry stock list), POS-limited rules still count.')

    def test_tier_constraints(self):
        for discount in (0, -5, 100.5):
            with self.subTest(discount=discount), self.assertRaises(ValidationError), self.cr.savepoint():
                self.rule_food.tier_ids = [Command.create({'days_left': 5, 'action': 'discount', 'discount': discount})]
        self.rule_food.tier_ids = [Command.create({'days_left': 5, 'action': 'discount', 'discount': 100})]
        self.rule_food.tier_ids = [Command.create({'days_left': -3, 'action': 'block'})]
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['pos.expiry.markdown.tier'].create({'rule_id': self.rule_food.id, 'days_left': 7, 'discount': 5})

    def test_tier_summary(self):
        self.assertEqual(self.rule_food.tier_summary, '≤ 7 d: -20 % · ≤ 2 d: -50 % · ≤ 0 d: block')

    def test_local_date_follows_company_timezone(self):
        """A lot expiring at 20:00 UTC expires the next day in Asia/Kolkata (UTC+5:30)."""
        lot = self.lot(self.cheese, 'TZ-1', days=3, hour=20)
        self.assertEqual(self.rule_food._get_lot_date(lot, 'UTC'), datetime(2026, 6, 18).date())
        self.assertEqual(self.rule_food._get_lot_date(lot, 'Asia/Kolkata'), datetime(2026, 6, 19).date())
        self.company.partner_id.tz = 'Asia/Kolkata'
        self.assertEqual(self.Rule._get_tz_name(self.company), 'Asia/Kolkata')

    def test_best_before_date(self):
        """A rule counting from the best-before date ignores the expiration date."""
        lot = self.lot(self.cheese, 'BB-1', days=30, use_days=1)
        self.assertEqual(self.rule_food._get_lot_date(lot, 'UTC'), datetime(2026, 7, 15).date())
        self.rule_food.date_field = 'use_date'
        self.assertEqual(self.rule_food._get_lot_date(lot, 'UTC'), datetime(2026, 6, 16).date())
        lot.use_date = False
        self.assertFalse(self.rule_food._get_lot_date(lot, 'UTC'), 'No best-before date: no markdown.')
