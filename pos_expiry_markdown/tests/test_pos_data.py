# -*- coding: utf-8 -*-

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import NOW, ExpiryMarkdownCommon


@tagged('post_install', '-at_install', 'pos_expiry_markdown')
@freeze_time(NOW)
class TestPosData(ExpiryMarkdownCommon):

    def test_preloaded_lots(self):
        """Lots in stock at the POS location (and below) with a rule, fresh ones included."""
        near = self.lot(self.milk, 'MILK-NEAR', days=1)
        fresh = self.lot(self.milk, 'MILK-FRESH', days=40)
        on_location = self.lot(self.cheese, 'CHEESE-LOC', days=5)
        backroom = self.lot(self.cheese, 'CHEESE-BACK', days=5)
        sold_out = self.lot(self.cheese, 'CHEESE-OUT', days=5)
        no_rule = self.lot(self.soap, 'SOAP-1', days=1)
        no_date = self.env['stock.lot'].create({'name': 'MILK-NODATE', 'product_id': self.milk.id})
        no_date.expiration_date = False
        for lot in near | fresh | no_rule | no_date:
            self.put(lot)
        self.put(on_location, location=self.location)
        self.put(backroom, location=self.backroom)
        self.put(sold_out)
        self.put(sold_out, qty=-10.0)

        data = self.config.get_expiry_markdown_data()
        self.assertTrue(data['enabled'])
        self.assertEqual(data['tz'], 'UTC')
        self.assertEqual(data['lots'], {
            str(self.milk.id): {
                'MILK-NEAR': {'date': '2026-06-16', 'rule_id': self.rule_food.id},
                'MILK-FRESH': {'date': '2026-07-25', 'rule_id': self.rule_food.id},
            },
            str(self.cheese.id): {
                'CHEESE-LOC': {'date': '2026-06-20', 'rule_id': self.rule_food.id},
            },
        })
        self.assertEqual(data['product_rules'], {
            str(self.milk.id): self.rule_food.id,
            str(self.cheese.id): self.rule_food.id,
            str(self.vaccine.id): self.rule_food.id,
        }, 'Every tracked POS product with a rule, even without stock.')
        self.assertEqual(data['rules'][self.rule_food.id]['tiers'], [
            {'id': self.tier_0.id, 'days_left': 0, 'action': 'block', 'discount': 0.0},
            {'id': self.tier_2.id, 'days_left': 2, 'action': 'discount', 'discount': 50.0},
            {'id': self.tier_7.id, 'days_left': 7, 'action': 'discount', 'discount': 20.0},
        ])

    def test_lot_lookup(self):
        """Lots the POS did not load (backroom, received later) are found by name."""
        backroom = self.lot(self.cheese, 'CHEESE-BACK', days=1)
        self.put(backroom, location=self.backroom)
        self.lot(self.milk, 'CHEESE-BACK', days=1)  # same name, other product
        data = self.config.get_expiry_markdown_lots(self.cheese.id, ['CHEESE-BACK', 'UNKNOWN'])
        self.assertEqual(data['lots'], {
            str(self.cheese.id): {'CHEESE-BACK': {'date': '2026-06-16', 'rule_id': self.rule_food.id}},
        })
        self.assertIn(self.rule_food.id, data['rules'])

    def test_disabled_or_without_rules(self):
        self.put(self.lot(self.cheese, 'C-1', days=1))
        self.config.expiry_markdown_enabled = False
        self.assertEqual(self.config.get_expiry_markdown_data(), {'enabled': False})
        self.assertEqual(self.config.get_expiry_markdown_lots(self.cheese.id, ['C-1']), {'enabled': False})
        self.config.expiry_markdown_enabled = True
        self.rule_food.active = False
        data = self.config.get_expiry_markdown_data()
        self.assertEqual((data['lots'], data['rules'], data['product_rules']), ({}, {}, {}))

    def test_other_company_lots_excluded(self):
        other_company = self.env['res.company'].create({'name': 'Other Shop'})
        self.env['stock.lot'].create({
            'name': 'C-OTHER', 'product_id': self.cheese.id, 'company_id': other_company.id,
            'expiration_date': NOW})
        self.assertEqual(self.config.get_expiry_markdown_lots(self.cheese.id, ['C-OTHER'])['lots'], {})

    def test_access(self):
        """A POS user (cashier) can load the data; a user without POS rights cannot."""
        self.put(self.lot(self.cheese, 'C-1', days=1))
        cashier = new_test_user(self.env, 'markdown_cashier', groups='base.group_user,point_of_sale.group_pos_user')
        data = self.config.with_user(cashier).get_expiry_markdown_data()
        self.assertIn('C-1', data['lots'][str(self.cheese.id)])
        internal = new_test_user(self.env, 'markdown_internal', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.config.with_user(internal).get_expiry_markdown_data()
        with self.assertRaises(AccessError):
            self.config.with_user(internal).get_expiry_markdown_lots(self.cheese.id, ['C-1'])

    def test_lot_lookup_is_bounded(self):
        names = ['L-%s' % i for i in range(150)]
        self.env['stock.lot'].create([
            {'name': name, 'product_id': self.cheese.id, 'expiration_date': NOW} for name in names])
        data = self.config.get_expiry_markdown_lots(self.cheese.id, names)
        self.assertEqual(len(data['lots'][str(self.cheese.id)]), 100)

    def test_rule_for_one_pos_only(self):
        self.put(self.lot(self.cheese, 'C-1', days=1))
        self.rule_food.pos_config_ids = [Command.set(self.pos_config_eur.ids)]
        self.assertEqual(self.config.get_expiry_markdown_data()['lots'], {})
