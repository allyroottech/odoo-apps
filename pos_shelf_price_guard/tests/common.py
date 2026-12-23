# -*- coding: utf-8 -*-

import uuid
from datetime import datetime

from odoo import Command, fields

from odoo.addons.point_of_sale.tests.common import TestPoSCommon

# Every test runs on this frozen "now" (UTC; the company timezone is UTC).
NOW = datetime(2026, 6, 15, 10, 0, 0)
# The label shop opens at 08:00: the next opening is the day after at 08:00.
NEXT_OPENING = datetime(2026, 6, 16, 8, 0, 0)


class ShelfPriceCommon(TestPoSCommon):
    """A grocery selling from one label shop.

    * Apple (Food, 2.00, no tax)
    * Rice (Food, 4.00 + 10 % tax = 4.40, 500 g pack)
    * Soap (Household, 3.00, no tax): not in the shop's categories
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.company.partner_id.tz = 'UTC'
        cls.company.point_of_sale_update_stock_quantities = 'closing'
        # Odoo 18 has no CommonPosTest: same names on the TestPoSCommon records.
        cls.pos_config_usd = cls.basic_config
        cls.pos_config_eur = cls.other_currency_config
        cls.cash_payment_method = cls.cash_pm1
        cls.tax_ten_excl = env['account.tax'].create({
            'name': 'Shelf 10 % excl.', 'amount': 10, 'amount_type': 'percent', 'price_include_override': 'tax_excluded'})
        cls.company.write({
            'shelf_price_tax_included': True,
            'shelf_max_tiers': 3,
            'shelf_mrp_mode': 'warn',
            'shelf_accuracy_target': 90.0,
        })
        cls.currency = cls.company.currency_id
        cls.pricelist = env['product.pricelist'].create({'name': 'Shelf Prices', 'currency_id': cls.currency.id})
        cls.other_pricelist = env['product.pricelist'].create({'name': 'Members', 'currency_id': cls.currency.id})
        cls.config = cls.pos_config_usd
        cls.config.write({
            'use_pricelist': True,
            'pricelist_id': cls.pricelist.id,
            'available_pricelist_ids': [Command.set((cls.pricelist | cls.other_pricelist).ids)],
        })
        cls.categ_food = env['product.category'].create({'name': 'Food'})
        cls.categ_fruit = env['product.category'].create({'name': 'Fruit', 'parent_id': cls.categ_food.id})
        cls.categ_other = env['product.category'].create({'name': 'Household'})

        def product(name, categ, price, barcode, taxes=None, **vals):
            return env['product.product'].create(dict({
                'name': name, 'type': 'consu', 'available_in_pos': True, 'categ_id': categ.id,
                'lst_price': price, 'barcode': barcode, 'taxes_id': [Command.set(taxes.ids if taxes else [])],
            }, **vals))

        cls.apple = product('Apple', cls.categ_fruit, 2.0, 'SPG-APPLE')
        cls.rice = product('Rice', cls.categ_food, 4.0, 'SPG-RICE', cls.tax_ten_excl,
                           shelf_net_qty=500, shelf_net_uom_id=env.ref('uom.product_uom_gram').id)
        cls.soap = product('Soap', cls.categ_other, 3.0, 'SPG-SOAP')
        cls.shop = env['shelf.label.shop'].create({
            'name': 'Main Street',
            'pos_config_ids': [Command.set(cls.config.ids)],
            'pricelist_id': cls.pricelist.id,
            'categ_ids': [Command.set(cls.categ_food.ids)],
            'opening_time': 8.0,
            'lang': 'en_US',
        })

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def events(self, orders):
        return self.env['shelf.price.event'].search([('order_id', 'in', orders.ids)], order='id')

    def label(self, product, shop=None):
        return self.env['shelf.label'].with_context(active_test=False).search([
            ('shop_id', '=', (shop or self.shop).id), ('product_id', '=', product.id)])

    def check(self, shop=None):
        (shop or self.shop)._refresh_labels()

    def print_labels(self, *products):
        """Print the labels of ``products`` (all labels of the shop when none) with the wizard."""
        self.check()
        labels = self.shop.label_ids if not products else self.env['shelf.label'].union(
            *(self.label(product) for product in products))
        wizard = self.env['shelf.label.print'].create({'label_ids': [Command.set(labels.ids)]})
        return wizard.action_print()

    def open_session(self, config=None):
        config = config or self.config
        if not config.current_session_id:
            config.open_ui()
            config.current_session_id.set_opening_control(0, '')
        return config.current_session_id

    def sync_order(self, lines, date_order=None, pricelist=None, config=None):
        """Sync a paid order as the POS does (``pos.order.sync_from_ui``).

        ``lines``: dicts with ``product``, optional ``qty`` (1), ``price``
        (unit price before taxes, defaults to the sales price), ``discount``,
        ``refund_of`` and the shelf fields ``shelf_action``, ``shelf_price``,
        ``shelf_till_price``, ``shelf_bonus``.
        """
        config = config or self.config
        session = self.open_session(config)
        order_lines, total, total_tax = [], 0.0, 0.0
        for spec in lines:
            product = spec['product']
            qty = spec.get('qty', 1.0)
            price = spec.get('price', product.lst_price) * (1 - spec.get('discount', 0.0) / 100.0)
            # New products also get the default taxes of the other companies: keep this company's.
            taxes = self.env['account.tax'].browse(product.sudo().taxes_id._filter_taxes_by_company(self.company).ids)
            res = taxes.compute_all(price, self.currency, qty, product=product) if taxes else None
            subtotal = res['total_excluded'] if res else qty * price
            subtotal_incl = res['total_included'] if res else qty * price
            total += subtotal_incl
            total_tax += subtotal_incl - subtotal
            vals = {
                'uuid': str(uuid.uuid4()),
                'product_id': product.id,
                'qty': qty,
                'price_unit': spec.get('price', product.lst_price),
                'discount': spec.get('discount', 0.0),
                'price_subtotal': subtotal,
                'price_subtotal_incl': subtotal_incl,
                'tax_ids': [Command.set(taxes.ids)],
            }
            for key in ('shelf_action', 'shelf_price', 'shelf_till_price', 'shelf_bonus'):
                if key in spec:
                    vals[key] = spec[key]
            if spec.get('refund_of'):
                vals['refunded_orderline_id'] = spec['refund_of'].id
            order_lines.append(Command.create(vals))
        order_uuid = str(uuid.uuid4())
        date = fields.Datetime.to_string(date_order or fields.Datetime.now())
        data = {
            'uuid': order_uuid,
            'name': 'Order %s' % order_uuid[:8],
            'session_id': session.id,
            'company_id': config.company_id.id,
            'user_id': self.env.uid,
            'date_order': date,
            'pricelist_id': (pricelist or config.pricelist_id).id,
            'fiscal_position_id': False,
            'lines': order_lines,
            'amount_paid': total,
            'amount_total': total,
            'amount_tax': total_tax,
            'amount_return': 0.0,
            'payment_ids': [Command.create({
                'amount': total,
                'payment_method_id': self.cash_payment_method.id,
                'payment_date': date,
            })],
            'state': 'paid',
            'last_order_preparation_change': '{}',
        }
        self.env['pos.order'].sync_from_ui([data])
        return self.env['pos.order'].search([('uuid', '=', order_uuid)])
