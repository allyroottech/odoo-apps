# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.tools import float_compare

SHELF_ACTIONS = [
    ('honored', 'Shelf Price Charged'),
    ('complaint', 'Price Complaint'),
    ('mrp_capped', 'Charged at MRP'),
]
CHECKED_STATES = ('paid', 'done', 'invoiced')


class PosOrder(models.Model):
    _inherit = 'pos.order'


    # The POS reads every field of an order as the cashier, who cannot read the events, and writes
    # back the stored ones: the count is computed as superuser and never stored.
    shelf_event_count = fields.Integer(
        string='Shelf Prices', compute='_compute_shelf_event_count', compute_sudo=True)

    def _compute_shelf_event_count(self):
        counts = dict(self.env['shelf.price.event']._read_group(
            [('order_id', 'in', self._origin.ids)], ['order_id'], ['__count']))
        for order in self:
            order.shelf_event_count = counts.get(order._origin, 0)

    def action_open_shelf_events(self):
        """Shelf price events of these orders (managers)."""
        action = self.env['ir.actions.act_window']._for_xml_id('pos_shelf_price_guard.action_shelf_price_event')
        action.update(domain=[('order_id', 'in', self.ids)], context={'create': False})
        return action

    @api.model
    def _process_order(self, order, existing_order):
        order_id = super()._process_order(order, existing_order)
        pos_order = self.browse(order_id)
        if pos_order.state in CHECKED_STATES:
            pos_order.lines._check_shelf_price()
        return order_id


class PosOrderLine(models.Model):
    """What the cashier did about the shelf price, and the server's check of the sale."""

    _inherit = 'pos.order.line'

    shelf_action = fields.Selection(SHELF_ACTIONS, string='Shelf Price Action', readonly=True)
    shelf_price = fields.Float(
        string='Price on Shelf', digits='Product Price', readonly=True,
        help='Price on the shelf (or MRP) the line was charged at, per unit.')
    shelf_till_price = fields.Float(
        string='Till Price Before', digits='Product Price', readonly=True,
        help='Price the till showed before the cashier charged the shelf price or the MRP, per unit.')
    shelf_bonus = fields.Float(string='Complaint Bonus', digits='Product Price', readonly=True)

    @api.model
    def _load_pos_data_fields(self, config_id):
        return super()._load_pos_data_fields(config_id) + [
            'shelf_action', 'shelf_price', 'shelf_till_price', 'shelf_bonus']

    def _shelf_unit_price(self, tax_included, discounted=False):
        """Unit price of the line, with or without taxes, before or after its discount."""
        self.ensure_one()
        currency = self.order_id.currency_id
        price = self.price_unit * (1.0 - (self.discount or 0.0) / 100.0 if discounted else 1.0)
        if self.tax_ids:
            res = self.tax_ids.compute_all(
                price, currency, 1.0, product=self.product_id, partner=self.order_id.partner_id)
            price = res['total_included'] if tax_included else res['total_excluded']
        return currency.round(price)

    def _shelf_price_for_qty(self, promise):
        """Price the shelf promises for the quantity of the line (its quantity prices included)."""
        self.ensure_one()
        price, tiers = promise
        digits = self.env['shelf.unit.price']._get_quantity_digits()
        for min_qty, tier_price in tiers:
            if float_compare(self.qty, min_qty, precision_digits=digits) >= 0:
                price = min(price, tier_price)
        return price

    def _check_shelf_price(self):
        """Log lines charged at the shelf price, complaints, and lines sold above the shelf or MRP.

        A label printed after the sale is skipped: what the shelf showed at the
        time is no longer known. Lines sold at another pricelist than the
        shop's, refunds and combo lines are not compared with the shelf.
        """
        Event = self.env['shelf.price.event'].sudo()
        Event.search([('line_id', 'in', self.ids)]).unlink()
        vals_list = []
        for order in self.order_id:
            company = order.company_id
            currency = order.currency_id
            compare = currency.compare_amounts
            tax_included = company.shelf_price_tax_included
            shop = order.config_id._get_shelf_shop()
            lines = self.filtered(lambda line: line.order_id == order)
            labels = {}
            if shop:
                labels = {label.product_id.id: label for label in self.env['shelf.label'].sudo().search([
                    ('shop_id', '=', shop.id), ('product_id', 'in', lines.product_id.ids)])}
            same_pricelist = bool(shop) and order.pricelist_id == shop.pricelist_id
            employee = order['employee_id'] if 'employee_id' in order._fields else False
            common = {
                'date': order.date_order,
                'company_id': company.id,
                'currency_id': currency.id,
                'shop_id': shop.id,
                'config_id': order.config_id.id,
                'order_id': order.id,
                'user_id': order.user_id.id,
                'cashier': employee.name if employee else order.user_id.name,
            }
            for line in lines:
                if line.qty <= 0 or line.refunded_orderline_id or line.combo_parent_id or line.combo_line_ids:
                    continue
                label = labels.get(line.product_id.id)
                base = dict(common, line_id=line.id, product_id=line.product_id.id,
                            label_id=label.id if label else False, qty=line.qty)
                charged = line._shelf_unit_price(tax_included, discounted=True)
                promise = None
                if label and same_pricelist and label.printed_date and label.printed_date <= order.date_order:
                    promise = label._get_shelf_promise(order.date_order)
                shelf = line._shelf_price_for_qty(promise) if promise else None
                action = line.shelf_action
                if action in ('honored', 'complaint'):
                    till = line.shelf_till_price or line._shelf_unit_price(tax_included)
                    verified = shelf is not None and not compare(line.shelf_price, shelf) and \
                        compare(line._shelf_unit_price(tax_included), line.shelf_price - line.shelf_bonus) <= 0
                    vals_list.append(dict(
                        base, event_type=action, shelf_price=line.shelf_price, till_price=till,
                        charged_price=charged, bonus=line.shelf_bonus,
                        amount=currency.round((till - charged) * line.qty), verified=verified,
                        note=False if verified else self.env._('Shelf price not matching the label printed in Odoo')))
                    if action == 'complaint' and label:
                        label.action_flag_to_print('complaint')
                elif shelf is not None and compare(charged, shelf) > 0:
                    vals_list.append(dict(
                        base, event_type='overcharge', shelf_price=shelf, till_price=charged,
                        charged_price=charged, amount=currency.round((charged - shelf) * line.qty)))
                mrp = line.product_id.shelf_mrp
                if mrp and company.shelf_mrp_mode != 'off':
                    charged_incl = line._shelf_unit_price(True, discounted=True)
                    if action == 'mrp_capped':
                        till = line.shelf_till_price or charged_incl
                        vals_list.append(dict(
                            base, event_type='mrp_capped', shelf_price=mrp, till_price=till,
                            charged_price=charged_incl, amount=currency.round((till - charged_incl) * line.qty),
                            verified=compare(charged_incl, mrp) <= 0))
                    elif compare(charged_incl, mrp) > 0:
                        vals_list.append(dict(
                            base, event_type='above_mrp', shelf_price=mrp, till_price=charged_incl,
                            charged_price=charged_incl, amount=currency.round((charged_incl - mrp) * line.qty)))
        if vals_list:
            Event.create(vals_list)
