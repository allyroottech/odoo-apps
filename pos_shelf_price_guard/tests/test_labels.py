# -*- coding: utf-8 -*-

import io
from datetime import datetime, timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools.pdf import PdfFileReader

from .common import NEXT_OPENING, NOW, ShelfPriceCommon


@tagged('post_install', '-at_install', 'pos_shelf_price_guard')
@freeze_time(NOW)
class TestShelfLabels(ShelfPriceCommon):

    def rule(self, product, price, **vals):
        return self.env['product.pricelist.item'].create(dict({
            'pricelist_id': self.pricelist.id, 'applied_on': '0_product_variant',
            'product_id': product.id, 'compute_price': 'fixed', 'fixed_price': price}, **vals))

    def test_new_labels(self):
        """Every POS product of the shop's categories gets a label to print, with what it must show."""
        self.check()
        self.assertEqual(self.shop.label_ids.product_id, self.apple | self.rice, 'Soap is not in the categories.')
        self.assertRecordValues(self.label(self.apple) | self.label(self.rice), [
            {'state': 'to_print', 'reason': 'new', 'current_price': 2.0, 'current_regular_price': 2.0,
             'current_price_incl': 2.0, 'current_unit_price': 0.0, 'current_unit_label': False,
             'current_name': 'Apple', 'current_barcode': 'SPG-APPLE', 'stale_since': NOW},
            {'state': 'to_print', 'reason': 'new', 'current_price': 4.4, 'current_regular_price': 4.4,
             'current_price_incl': 4.4, 'current_unit_price': 8.8, 'current_unit_label': 'kg',
             'current_name': 'Rice', 'current_barcode': 'SPG-RICE', 'stale_since': NOW},
        ])
        self.assertEqual(self.shop.to_print_count, 2)
        self.shop.categ_ids = False
        self.assertIn(self.soap, self.shop.label_ids.product_id, 'No category: every POS product.')

    def test_tax_and_unit_price_settings(self):
        self.company.shelf_price_tax_included = False
        self.assertEqual(self.label(self.rice).current_price, 4.0)
        self.assertEqual(self.label(self.rice).current_price_incl, 4.4, 'The MRP is compared taxes included.')
        self.env['shelf.unit.price'].create({
            'company_id': self.company.id, 'uom_id': self.env.ref('uom.product_uom_gram').id, 'quantity': 100})
        self.assertRecordValues(self.label(self.rice), [{'current_unit_price': 0.8, 'current_unit_label': '100 g'}])

    def test_unit_price_units(self):
        """Unit prices follow the units of measure: the company's rows first, any kind of unit."""
        UnitPrice = self.env['shelf.unit.price']
        ref = self.env.ref
        rice = self.label(self.rice)
        # 0.5 kg at 4.40: 8.80 per kg (shared rows); per lb once the company has a weight row in lb
        self.assertRecordValues(rice, [{'current_unit_price': 8.8, 'current_unit_label': 'kg'}])
        pound = UnitPrice.create({'company_id': self.company.id, 'uom_id': ref('uom.product_uom_lb').id})
        lb_in_g = ref('uom.product_uom_lb')._compute_quantity(1.0, ref('uom.product_uom_gram'), round=False)
        self.assertAlmostEqual(rice.current_unit_price, self.currency.round(4.4 * lb_in_g / 500), places=2)
        self.assertEqual(rice.current_unit_label, 'lb')
        # a pack of exactly one unit price quantity has no unit price
        self.rice.shelf_net_qty = 1
        self.rice.shelf_net_uom_id = ref('uom.product_uom_lb')
        self.assertRecordValues(rice, [{'current_unit_price': 0.0, 'current_unit_label': False}])
        # no row of this kind of unit: no unit price
        pound.unlink()
        self.rice.write({'shelf_net_qty': 2, 'shelf_net_uom_id': ref('uom.product_uom_hour').id})
        self.assertRecordValues(rice, [{'current_unit_price': 0.0, 'current_unit_label': False}])
        with self.assertRaises(ValidationError):
            UnitPrice.create({'uom_id': ref('uom.product_uom_kgm').id, 'quantity': 0})

    def test_max_quantity_prices(self):
        self.print_labels()
        apple = self.label(self.apple)
        for quantity, price in ((3, 1.6), (6, 1.5), (10, 1.2)):
            self.rule(self.apple, price, min_quantity=quantity)
        self.check()
        self.assertEqual(apple.current_tiers, '3:1.6;6:1.5;10:1.2')
        self.company.shelf_max_tiers = 1
        self.assertEqual(apple.current_tiers, '3:1.6', 'Settings that change labels rebuild them.')
        self.company.shelf_max_tiers = 0
        self.assertFalse(apple.current_tiers)
        with self.assertRaises(ValidationError):
            self.company.shelf_max_tiers = -1

    def test_settings_save_without_change(self):
        """Saving the settings rewrites every field: labels are rebuilt only on a real change."""
        Shop = type(self.env['shelf.label.shop'])
        with patch.object(Shop, '_refresh_labels', autospec=True) as refresh:
            self.company.write({'shelf_price_tax_included': True, 'shelf_max_tiers': self.company.shelf_max_tiers})
            refresh.assert_not_called()
            self.company.shelf_price_tax_included = False
            refresh.assert_called_once()

    def test_printed_then_price_changes(self):
        self.print_labels()
        apple = self.label(self.apple)
        self.assertRecordValues(apple, [{
            'state': 'ok', 'reason': False, 'printed_price': 2.0, 'printed_date': NOW, 'stale_since': False}])
        self.apple.lst_price = 2.5
        self.assertRecordValues(apple, [{
            'state': 'to_print', 'reason': 'price_up', 'current_price': 2.5, 'difference': 0.5, 'stale_since': NOW}])
        self.apple.lst_price = 1.5
        self.assertRecordValues(apple, [{'state': 'to_print', 'reason': 'price_down', 'difference': -0.5}])
        self.apple.lst_price = 2.0
        self.assertRecordValues(apple, [{'state': 'ok', 'reason': False, 'difference': 0.0}])

    def test_other_reasons(self):
        self.print_labels()
        apple = self.label(self.apple)
        for vals, reason in (
            ({'name': 'Green Apple'}, 'name'),
            ({'barcode': 'SPG-APPLE-2'}, 'barcode'),
            ({'shelf_mrp': 3.0}, 'mrp'),
            ({'shelf_net_qty': 250, 'shelf_net_uom_id': self.env.ref('uom.product_uom_gram').id}, 'unit_price'),
        ):
            self.apple.write(vals)
            self.assertEqual((apple.state, apple.reason), ('to_print', reason), vals)
            self.print_labels(self.apple)
            self.assertEqual(apple.state, 'ok')
        self.assertRecordValues(apple, [{'printed_name': 'Green Apple', 'printed_mrp': 3.0, 'printed_unit_price': 8.0}])
        self.rice.taxes_id = False
        self.assertEqual((self.label(self.rice).state, self.label(self.rice).reason), ('to_print', 'price_down'))

    def test_pricelist_rule_dates_and_quantity_prices(self):
        self.print_labels()
        apple = self.label(self.apple)
        self.rule(self.apple, 1.5, date_start=NOW - timedelta(days=1), date_end=NOW + timedelta(days=3))
        self.env['shelf.label.shop']._cron_check_labels()
        self.assertRecordValues(apple, [{'state': 'to_print', 'reason': 'price_down', 'current_price': 1.5}])
        self.print_labels(self.apple)
        with freeze_time(NOW + timedelta(days=4)):
            self.check()
            self.assertRecordValues(apple, [{'state': 'to_print', 'reason': 'price_up', 'current_price': 2.0}])
            self.print_labels(self.apple)
            self.rule(self.apple, 1.6, min_quantity=3)
            self.rule(self.apple, 1.7, min_quantity=6)  # not cheaper than for 3: not shown
            self.rule(self.apple, 1.2, min_quantity=10)
            self.check()
            self.assertRecordValues(apple, [{
                'state': 'to_print', 'reason': 'qty_price', 'current_price': 2.0, 'current_tiers': '3:1.6;10:1.2'}])

    def test_tomorrow_labels(self):
        """A price starting tomorrow is printed today and hung at the opening."""
        self.print_labels()
        apple = self.label(self.apple)
        self.rule(self.apple, 1.5, date_start=datetime(2026, 6, 16))
        self.check()
        self.assertRecordValues(apple, [{
            'state': 'ok', 'next_date': NEXT_OPENING, 'next_price': 1.5, 'next_reason': 'price_down'}])
        self.assertEqual(self.shop.tomorrow_count, 1)
        wizard = self.env['shelf.label.print'].create({'label_ids': [Command.set(apple.ids)], 'mode': 'tomorrow'})
        wizard.action_print()
        self.assertRecordValues(apple, [{'advance_date': NEXT_OPENING, 'printed_price': 2.0, 'state': 'ok'}])
        self.shop.invalidate_recordset(['tomorrow_count'])
        self.assertEqual(self.shop.tomorrow_count, 0)
        self.assertEqual(apple._get_shelf_promise(NOW), (2.0, []), 'Until the opening the shelf shows 2.00.')
        self.assertEqual(apple._get_shelf_promise(NEXT_OPENING), (1.5, []))
        with freeze_time(NEXT_OPENING + timedelta(minutes=5)):
            self.check()
            self.assertRecordValues(apple, [{
                'state': 'ok', 'printed_price': 1.5, 'printed_date': NEXT_OPENING,
                'advance_date': False, 'next_date': False}])

    def test_tomorrow_label_outdated(self):
        """Printed for tomorrow, then the price changed again: the label is to print at the opening."""
        self.print_labels()
        apple = self.label(self.apple)
        rule = self.rule(self.apple, 1.5, date_start=datetime(2026, 6, 16))
        self.check()
        self.env['shelf.label.print'].create({'label_ids': [Command.set(apple.ids)], 'mode': 'tomorrow'}).action_print()
        rule.fixed_price = 1.4
        with freeze_time(NEXT_OPENING + timedelta(minutes=5)):
            self.check()
            self.assertRecordValues(apple, [{
                'state': 'to_print', 'reason': 'price_down', 'printed_price': 2.0, 'advance_date': False}])

    def test_wizard_requires_tomorrow_change(self):
        self.print_labels()
        with self.assertRaises(UserError):
            self.label(self.apple).action_print_tomorrow()

    def test_removed_products(self):
        self.print_labels(self.apple)
        apple, rice = self.label(self.apple), self.label(self.rice)
        (self.apple | self.rice).available_in_pos = False
        self.assertRecordValues(apple | rice, [
            {'state': 'remove', 'reason': 'removed', 'active': True},
            {'state': 'to_print', 'reason': 'new', 'active': False},  # never printed: nothing to take off
        ])
        self.assertEqual(self.shop.remove_count, 1)
        with self.assertRaises(UserError):
            apple.action_print()
        apple.action_done_removing()
        self.assertRecordValues(apple, [{'active': False, 'printed_date': False}])
        self.apple.available_in_pos = True
        self.assertRecordValues(apple, [{'active': True, 'state': 'to_print', 'reason': 'new'}])

    def test_archived_product(self):
        self.print_labels(self.apple)
        self.apple.active = False
        self.assertEqual(self.label(self.apple).state, 'remove')

    def test_mark_all_on_shelf(self):
        self.shop.action_mark_all_on_shelf()
        self.assertEqual(set(self.shop.label_ids.mapped('state')), {'ok'})
        self.assertEqual(self.label(self.rice).printed_price, 4.4)

    def test_audit_and_complaint_flags_stay(self):
        """A label found wrong on the shelf stays to print even when the prices did not change."""
        self.print_labels()
        apple = self.label(self.apple)
        apple.action_flag_to_print('complaint')
        self.check()
        self.assertRecordValues(apple, [{'state': 'to_print', 'reason': 'complaint', 'force_print': True}])
        self.print_labels(self.apple)
        self.assertRecordValues(apple, [{'state': 'ok', 'force_print': False}])

    def test_report(self):
        self.apple.shelf_mrp = 2.5
        self.check()
        self.label(self.apple).facings = 2
        self.label(self.apple).shelf = 'A1'
        action = self.print_labels()
        self.assertEqual(action['report_name'], 'pos_shelf_price_guard.report_shelf_label_a4')
        html = self.env['ir.actions.report']._render_qweb_html(
            'pos_shelf_price_guard.report_shelf_label_a4', self.shop.label_ids.ids, data=action['data'])[0].decode()
        self.assertEqual(html.count('Apple'), 2, 'One copy per label on the shelf.')
        self.assertIn('Rice', html)
        self.assertIn('8.80', html)
        self.assertIn('MRP', html)
        wizard = self.env['shelf.label.print'].create({
            'label_ids': [Command.set(self.shop.label_ids.ids)], 'layout': 'roll', 'use_facings': False})
        self.assertEqual(wizard.label_count, 2)
        action = wizard.action_print()
        html = self.env['ir.actions.report']._render_qweb_html(
            action['report_name'], self.shop.label_ids.ids, data=action['data'])[0].decode()
        self.assertEqual(html.count('Apple'), 1)

    def test_report_layout_follows_paper_format(self):
        """Label size and labels per page come from the paper format of each report."""
        a4 = self.env['report.pos_shelf_price_guard.report_shelf_label_a4']._get_layout()
        self.assertEqual((a4['columns'], a4['per_page']), (3, 24))
        self.assertAlmostEqual(a4['size'][0], 70.0)
        self.assertAlmostEqual(a4['size'][1], 297.0 / 8)
        roll_report = self.env.ref('pos_shelf_price_guard.action_report_shelf_label_roll')
        roll_report.paperformat_id.write({'page_width': 50, 'page_height': 30})
        roll = self.env['report.pos_shelf_price_guard.report_shelf_label_roll']._get_layout()
        self.assertEqual(roll['per_page'], 1)
        self.assertEqual(roll['size'], (50.0, 30.0))
        layouts = dict(self.env['shelf.label.print']._get_layouts())
        self.assertIn('50 x 30 mm', layouts['roll'])
        self.assertIn('24 per page', layouts['a4'])

    def test_shop_constraints(self):
        with self.assertRaises(ValidationError):
            self.env['shelf.label.shop'].create({
                'name': 'Second', 'pos_config_ids': [Command.set(self.config.ids)], 'pricelist_id': self.pricelist.id})
        with self.assertRaises(ValidationError):
            self.shop.opening_time = 24.0
        other_company = self.env['res.company'].create({'name': 'Other Co'})
        with self.assertRaises(ValidationError):
            self.env['shelf.label.shop'].create({
                'name': 'Other', 'company_id': other_company.id, 'pricelist_id': self.pricelist.id,
                'pos_config_ids': [Command.set(self.pos_config_eur.ids)]})
        with self.assertRaises(ValidationError):
            self.company.shelf_accuracy_target = 120
        with self.assertRaises(ValidationError):
            self.company.write({'shelf_complaint_bonus_min': 5, 'shelf_complaint_bonus_max': 2})

    def test_two_shops(self):
        """Each shop prints its own pricelist; a product change updates both."""
        self.other_pricelist.item_ids = [Command.create({
            'applied_on': '0_product_variant', 'product_id': self.apple.id,
            'compute_price': 'fixed', 'fixed_price': 1.8})]
        outlet = self.env['shelf.label.shop'].create({
            'name': 'Outlet', 'pricelist_id': self.other_pricelist.id,
            'categ_ids': [Command.set(self.categ_fruit.ids)]})
        self.check()
        self.assertEqual(outlet.label_ids.product_id, self.apple)
        self.assertEqual(self.label(self.apple, outlet).current_price, 1.8)
        self.assertEqual(self.label(self.apple).current_price, 2.0)
        self.apple.name = 'Red Apple'
        self.assertEqual(self.label(self.apple, outlet).current_name, 'Red Apple')

    def test_label_access(self):
        """A POS user sees, prints and places labels but cannot change shops."""
        user = new_test_user(self.env, login='spg_cashier', groups='base.group_user,point_of_sale.group_pos_user')
        self.check()
        labels = self.shop.label_ids.with_user(user)
        labels.write({'shelf': 'B2'})
        self.env['shelf.label.print'].with_user(user).create({'label_ids': [Command.set(labels.ids)]}).action_print()
        self.assertEqual(set(self.shop.label_ids.mapped('state')), {'ok'})
        with self.assertRaises(Exception):
            self.shop.with_user(user).name = 'Hacked'


@tagged('post_install', '-at_install', 'pos_shelf_price_guard')
class TestShelfLabelPdf(ShelfPriceCommon, HttpCase):
    # wkhtmltopdf loads the report styles from the server: like Odoo's own PDF tests, this needs an HttpCase.

    def test_label_sheets_fit_the_paper(self):
        """A full sheet prints on one page, the next label on a new one, one roll label per page."""
        reports = self.env['ir.actions.report']
        a4, roll = 'pos_shelf_price_guard.report_shelf_label_a4', 'pos_shelf_price_guard.report_shelf_label_roll'
        engine = reports._get_pdf_engine(reports._get_report(a4))
        if reports.get_pdf_engine_state(engine) != 'ok':
            self.skipTest('%s is not installed' % engine)
        label = self.label(self.apple)
        per_page = self.env['report.' + a4]._get_layout()['per_page']

        def pages(report, copies):
            label.facings = copies
            pdf = reports.with_context(force_report_rendering=True)._render_qweb_pdf(
                report, label.ids, data={'use_facings': True})[0]
            return len(PdfFileReader(io.BytesIO(pdf)).pages)

        self.assertEqual(pages(a4, per_page), 1)
        self.assertEqual(pages(a4, per_page + 1), 2)
        self.assertEqual(pages(roll, 3), 3)
        # Odoo's report page (UTF-8, report styles) wraps the labels
        html = reports._render_qweb_html(a4, label.ids)[0].decode()
        self.assertIn('class="article"', html)
