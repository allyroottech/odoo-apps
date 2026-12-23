# -*- coding: utf-8 -*-

from odoo import fields, models

EVENT_TYPES = [
    ('honored', 'Shelf Price Charged'),
    ('complaint', 'Price Complaint'),
    ('overcharge', 'Sold Above Shelf Price'),
    ('mrp_capped', 'Charged at MRP'),
    ('above_mrp', 'Sold Above MRP'),
]


class ShelfPriceEvent(models.Model):
    """A sale where the till and the shelf (or the MRP) did not agree."""

    _name = 'shelf.price.event'
    _description = 'Shelf Price Event'
    _order = 'date desc, id desc'
    _rec_name = 'product_id'

    event_type = fields.Selection(EVENT_TYPES, string='Event', required=True, index=True)
    date = fields.Datetime(required=True, index=True, default=fields.Datetime.now)
    company_id = fields.Many2one('res.company', required=True, index=True)
    currency_id = fields.Many2one('res.currency', required=True)
    shop_id = fields.Many2one('shelf.label.shop', string='Label Shop', index=True, ondelete='set null')
    config_id = fields.Many2one('pos.config', string='Point of Sale', index=True, ondelete='set null')
    order_id = fields.Many2one('pos.order', string='Order', index=True, ondelete='cascade')
    line_id = fields.Many2one('pos.order.line', string='Order Line', ondelete='cascade')
    product_id = fields.Many2one('product.product', required=True, index=True, ondelete='cascade')
    label_id = fields.Many2one('shelf.label', ondelete='set null')
    user_id = fields.Many2one('res.users', string='Cashier User')
    cashier = fields.Char(string='Cashier', help='Employee logged in at the till, or the user.')
    qty = fields.Float(string='Quantity', digits='Product Unit of Measure')
    shelf_price = fields.Monetary(
        string='Shelf Price', help='Price the shelf label showed (the MRP for MRP events), per unit.')
    till_price = fields.Monetary(string='Till Price', help='Price the till charged first, per unit.')
    charged_price = fields.Monetary(string='Price Charged', help='Price finally charged, per unit.')
    bonus = fields.Monetary(help='Bonus given on a price complaint, per unit.')
    amount = fields.Monetary(
        string='Customer Difference',
        help='Overcharge given back (charged, complaint, MRP) or kept (sold above), for the whole line.')
    verified = fields.Boolean(
        help='Charged shelf prices: the price shown at the till matches the label printed in Odoo.')
    note = fields.Char()
