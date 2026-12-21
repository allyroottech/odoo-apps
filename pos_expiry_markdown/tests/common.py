# -*- coding: utf-8 -*-

import uuid
from datetime import datetime, timedelta

from odoo import Command, fields

from odoo.addons.point_of_sale.tests.common import TestPoSCommon

# Every test runs on this frozen "now" (UTC, company timezone UTC unless changed).
NOW = datetime(2026, 6, 15, 10, 0, 0)
TODAY = NOW.date()


class ExpiryMarkdownCommon(TestPoSCommon):
    """Grocery POS selling lot-tracked products.

    * Food (category) rule: 7 days left -20 %, 2 days -50 %, 0 day: block
    * Dairy is a sub-category of Food
    * Milk (Dairy, lot), Cheese (Food, lot), Vaccine (Food, serial)
    * Soap: lot-tracked, in a category without rule
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.company.partner_id.tz = 'UTC'
        # Stock moves at closing: syncing an order never creates lots, so an
        # unknown lot name stays unknown to the markdown check.
        cls.company.point_of_sale_update_stock_quantities = 'closing'
        cls.config = cls.basic_config
        cls.other_config = cls.other_currency_config
        cls.location = cls.config.picking_type_id.default_location_src_id
        cls.shelf = env['stock.location'].create({'name': 'Shelf', 'location_id': cls.location.id})
        cls.backroom = env['stock.location'].create({
            'name': 'Backroom', 'location_id': cls.location.warehouse_id.view_location_id.id})
        cls.categ_food = env['product.category'].create({'name': 'Food'})
        cls.categ_dairy = env['product.category'].create({'name': 'Dairy', 'parent_id': cls.categ_food.id})
        cls.categ_other = env['product.category'].create({'name': 'Household'})

        def product(name, categ, price, tracking='lot'):
            return env['product.product'].create({
                'name': name, 'type': 'consu', 'is_storable': True, 'tracking': tracking,
                'use_expiration_date': True, 'available_in_pos': True, 'categ_id': categ.id,
                'lst_price': price, 'taxes_id': [Command.clear()],
            })

        cls.milk = product('Milk', cls.categ_dairy, 2.0)
        cls.cheese = product('Cheese', cls.categ_food, 10.0)
        cls.vaccine = product('Vaccine', cls.categ_food, 30.0, tracking='serial')
        cls.soap = product('Soap', cls.categ_other, 3.0)
        cls.rule_food = env['pos.expiry.markdown.rule'].create({
            'name': 'Food',
            'categ_ids': [Command.set(cls.categ_food.ids)],
            'tier_ids': [
                Command.create({'days_left': 7, 'action': 'discount', 'discount': 20}),
                Command.create({'days_left': 2, 'action': 'discount', 'discount': 50}),
                Command.create({'days_left': 0, 'action': 'block'}),
            ],
        })
        cls.tier_7, cls.tier_2, cls.tier_0 = cls.rule_food.tier_ids.sorted('days_left', reverse=True)
        cls.Rule = env['pos.expiry.markdown.rule']

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def lot(self, product, name, days, use_days=None, hour=12):
        """Lot expiring ``days`` after TODAY (best before ``use_days`` after)."""
        expiration = datetime.combine(TODAY + timedelta(days=days), datetime.min.time()) + timedelta(hours=hour)
        vals = {'name': name, 'product_id': product.id, 'expiration_date': expiration}
        if use_days is not None:
            vals['use_date'] = expiration + timedelta(days=use_days - days)
        return self.env['stock.lot'].create(vals)

    def put(self, lot, qty=10.0, location=None):
        self.env['stock.quant']._update_available_quantity(lot.product_id, location or self.shelf, qty, lot_id=lot)

    def open_session(self, config=None):
        config = config or self.config
        if not config.current_session_id:
            config.open_ui()
            config.current_session_id.set_opening_control(0, '')
        return config.current_session_id

    def sync_order(self, lines, date_order=None, config=None):
        """Sync a paid order as the POS does (``pos.order.sync_from_ui``).

        ``lines``: dicts with ``product``, optional ``qty`` (1), ``lots`` (lot
        names), ``markdown`` (POS markdown %), ``discount`` (line discount,
        defaults to the markdown), ``date`` (expiry date sent by the POS) and
        ``refund_of`` (refunded pos.order.line).
        """
        config = config or self.config
        session = self.open_session(config)
        order_lines, total = [], 0.0
        for spec in lines:
            product = spec['product']
            qty = spec.get('qty', 1.0)
            price = spec.get('price', product.lst_price)
            discount = spec.get('discount', spec.get('markdown', 0.0))
            subtotal = qty * price * (1 - discount / 100.0)
            total += subtotal
            vals = {
                'uuid': str(uuid.uuid4()),
                'product_id': product.id,
                'qty': qty,
                'price_unit': price,
                'discount': discount,
                'price_subtotal': subtotal,
                'price_subtotal_incl': subtotal,
                'tax_ids': [Command.clear()],
                'pack_lot_ids': [Command.create({'lot_name': name}) for name in spec.get('lots', [])],
                'expiry_markdown_pct': spec.get('markdown', 0.0),
                'expiry_markdown_date': spec.get('date', False),
            }
            if spec.get('refund_of'):
                vals['refunded_orderline_id'] = spec['refund_of'].id
            order_lines.append(Command.create(vals))
        order_uuid = str(uuid.uuid4())
        data = {
            'uuid': order_uuid,
            'name': 'Order %s' % order_uuid[:8],
            'session_id': session.id,
            'company_id': config.company_id.id,
            'user_id': self.env.uid,
            'date_order': fields.Datetime.to_string(date_order or NOW),
            'pricelist_id': config.pricelist_id.id,
            'fiscal_position_id': False,
            'lines': order_lines,
            'amount_paid': total,
            'amount_total': total,
            'amount_tax': 0.0,
            'amount_return': 0.0,
            'payment_ids': [Command.create({
                'amount': total,
                'payment_method_id': config.payment_method_ids.filtered('is_cash_count')[:1].id,
                'payment_date': fields.Datetime.to_string(date_order or NOW),
            })],
            'state': 'paid',
            'last_order_preparation_change': '{}',
        }
        self.env['pos.order'].sync_from_ui([data])
        return self.env['pos.order'].search([('uuid', '=', order_uuid)])
