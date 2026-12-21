# -*- coding: utf-8 -*-

from datetime import date, timedelta

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import NOW, ExpiryMarkdownCommon


@tagged('post_install', '-at_install', 'pos_expiry_markdown')
@freeze_time(NOW)
class TestMarkdownItems(ExpiryMarkdownCommon):

    def items(self):
        return self.env['pos.expiry.markdown.item'].search([('company_id', '=', self.company.id)])

    def refresh(self):
        self.env['pos.expiry.markdown.item']._refresh_company(self.company)
        return self.items()

    def test_refresh(self):
        """Lots in a tier today, per location; fresh, sold-out and unruled lots excluded."""
        near = self.lot(self.cheese, 'CH-5', days=5)
        self.put(near, qty=4)
        self.put(near, qty=2, location=self.backroom)
        self.put(self.lot(self.milk, 'MI-0', days=0), qty=3)
        self.put(self.lot(self.cheese, 'CH-30', days=30))
        self.put(self.lot(self.soap, 'SO-1', days=1))
        items = self.refresh()
        self.assertRecordValues(items.sorted(lambda i: (i.days_left, i.location_id.id)), [
            {'lot_id': self.env['stock.lot'].search([('name', '=', 'MI-0')]).id, 'location_id': self.shelf.id,
             'quantity': 3.0, 'days_left': 0, 'action': 'block', 'discount': 0.0, 'list_price': 2.0,
             'markdown_price': 2.0, 'expiry_date': date(2026, 6, 15), 'tier_since': date(2026, 6, 15),
             'label_state': 'to_print'},
            {'lot_id': near.id, 'location_id': self.shelf.id, 'quantity': 4.0, 'days_left': 5,
             'action': 'discount', 'discount': 20.0, 'list_price': 10.0, 'markdown_price': 8.0,
             'expiry_date': date(2026, 6, 20), 'tier_since': date(2026, 6, 15), 'label_state': 'to_print'},
            {'lot_id': near.id, 'location_id': self.backroom.id, 'quantity': 2.0, 'days_left': 5,
             'action': 'discount', 'discount': 20.0, 'list_price': 10.0, 'markdown_price': 8.0,
             'expiry_date': date(2026, 6, 20), 'tier_since': date(2026, 6, 15), 'label_state': 'to_print'},
        ])

    def test_tier_change_and_labels(self):
        """Printing labels marks them printed; a new tier or price asks for new labels."""
        self.put(self.lot(self.cheese, 'CH-3', days=3))
        item = self.refresh()
        item.action_print_labels()
        self.assertEqual(item.label_state, 'printed')

        with freeze_time(NOW + timedelta(hours=10)):  # later the same day: nothing changes
            self.assertEqual((self.refresh(), item.label_state), (item, 'printed'))
        with freeze_time(NOW + timedelta(days=1)):  # 2 days left: -50 %
            self.assertEqual(self.refresh(), item, 'The item is updated, not recreated.')
            self.assertRecordValues(item, [{'days_left': 2, 'discount': 50.0, 'markdown_price': 5.0,
                                            'label_state': 'to_print', 'tier_since': date(2026, 6, 16)}])
            item.action_print_labels()
            self.cheese.lst_price = 12.0
            self.refresh()
            self.assertRecordValues(item, [{'markdown_price': 6.0, 'label_state': 'to_print'}])
        with freeze_time(NOW + timedelta(days=3)):  # expired: blocked, no label
            self.refresh()
            self.assertRecordValues(item, [{'action': 'block', 'days_left': 0}])
            item.label_state = 'to_print'
            with self.assertRaises(UserError):
                item.action_print_labels()
            self.assertEqual(item.label_state, 'to_print', 'Blocked lots get no markdown label.')

    def test_no_label_for_blocked_lots(self):
        """Blocked lots get no label: printing only them is refused, mixed selections skip them."""
        self.put(self.lot(self.cheese, 'CH-0', days=0))
        blocked = self.refresh()
        with self.assertRaises(UserError):
            blocked.action_print_labels()
        self.assertEqual(blocked.label_state, 'to_print')
        self.put(self.lot(self.cheese, 'CH-3', days=3))
        items = self.refresh()
        action = items.with_context(discard_logo_check=True).action_print_labels()
        self.assertEqual(action['context']['active_ids'], (items - blocked).ids)
        self.assertEqual(items.mapped(lambda i: (i.action, i.label_state)),
                         [('block', 'to_print'), ('discount', 'printed')])

    def test_stale_items_removed(self):
        lot = self.lot(self.cheese, 'CH-3', days=3)
        self.put(lot)
        self.assertTrue(self.refresh())
        self.put(lot, qty=-10.0)
        self.assertFalse(self.refresh(), 'Sold out.')
        self.put(lot)
        self.assertTrue(self.refresh())
        self.rule_food.active = False
        self.assertFalse(self.refresh(), 'No rule any more.')

    def test_cron_all_companies(self):
        self.put(self.lot(self.cheese, 'CH-3', days=3))
        cron = self.env.ref('pos_expiry_markdown.ir_cron_refresh_markdown_items')
        cron.ir_actions_server_id.with_user(cron.user_id).run()
        self.assertEqual(len(self.items()), 1)

    def test_label_report_renders(self):
        self.put(self.lot(self.cheese, 'CH-3', days=3))
        items = self.refresh()
        html, _type = self.env['ir.actions.report']._render_qweb_html(
            'pos_expiry_markdown.report_markdown_label', items.ids)
        html = html.decode()
        self.assertIn('CH-3', html)
        self.assertIn('-<span>20</span> %', html)

    def test_access(self):
        """Cashiers see the list and print labels; rules are for POS managers only."""
        self.put(self.lot(self.cheese, 'CH-3', days=3))
        item = self.refresh()
        cashier = new_test_user(self.env, 'markdown_cashier', groups='base.group_user,point_of_sale.group_pos_user')
        item.with_user(cashier).action_print_labels()
        item.with_user(cashier).action_refresh()
        self.assertTrue(self.rule_food.with_user(cashier).tier_summary)
        with self.assertRaises(AccessError):
            self.rule_food.with_user(cashier).write({'name': 'Hacked'})
        with self.assertRaises(AccessError):
            item.with_user(cashier).unlink()
        internal = new_test_user(self.env, 'markdown_internal', groups='base.group_user')
        with self.assertRaises(AccessError):
            item.with_user(internal).read(['lot_id'])

    def test_multi_company(self):
        """Items, rules and tiers of a company are invisible to the other company."""
        self.put(self.lot(self.cheese, 'CH-3', days=3))
        item = self.refresh()
        other_company = self.env['res.company'].create({'name': 'Other Shop'})
        manager = new_test_user(self.env, 'markdown_other_manager', groups='point_of_sale.group_pos_manager',
                                company_id=other_company.id, company_ids=[other_company.id])
        for record in (item, self.rule_food, self.tier_7):
            with self.subTest(model=record._name), self.assertRaises(AccessError):
                record.with_user(manager).check_access('read')
        self.assertFalse(self.env['pos.expiry.markdown.item'].with_user(manager).search([]))
