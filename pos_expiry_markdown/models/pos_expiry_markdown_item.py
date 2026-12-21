# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PosExpiryMarkdownItem(models.Model):
    """A lot in stock that is in a markdown tier today, per stock location.

    Rebuilt every day (and on demand). A lot entering a new tier, or whose
    marked-down price changes, gets a new label to print.
    """

    _name = 'pos.expiry.markdown.item'
    _description = 'Near-Expiry Stock'
    _order = 'days_left, product_id, id'

    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    lot_id = fields.Many2one(
        'stock.lot', string='Lot/Serial Number', required=True, readonly=True, ondelete='cascade')
    product_id = fields.Many2one(
        'product.product', required=True, readonly=True, index=True, ondelete='cascade')
    location_id = fields.Many2one(
        'stock.location', required=True, readonly=True, ondelete='cascade')
    quantity = fields.Float(digits='Product Unit of Measure', readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    expiry_date = fields.Date(string='Date', readonly=True)
    days_left = fields.Integer(readonly=True)
    rule_id = fields.Many2one(
        'pos.expiry.markdown.rule', string='Rule', required=True, readonly=True, ondelete='cascade')
    tier_id = fields.Many2one(
        'pos.expiry.markdown.tier', string='Tier', required=True, readonly=True, ondelete='cascade')
    action = fields.Selection(
        [('discount', 'Discount'), ('block', 'Block Sale')], readonly=True)
    discount = fields.Float(string='Discount (%)', digits='Discount', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    list_price = fields.Monetary(string='Sales Price', readonly=True)
    markdown_price = fields.Monetary(string='Marked-Down Price', readonly=True)
    tier_since = fields.Date(string='In Tier Since', readonly=True)
    label_state = fields.Selection(
        [('to_print', 'To Print'), ('printed', 'Printed')],
        string='Label', default='to_print', required=True, readonly=True)

    _sql_constraints = [
        ('lot_location_unique', 'unique(lot_id, location_id)',
         'A lot appears once per location in the near-expiry stock.'),
    ]

    @api.model
    def _cron_refresh(self):
        """Daily job: rebuild the near-expiry stock of every company."""
        for company in self.env['res.company'].sudo().search([]):
            self._refresh_company(company)
        return True

    def action_refresh(self):
        """Rebuild the near-expiry stock of the companies selected by the user."""
        for company in self.env.companies:
            self._refresh_company(company)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_print_labels(self):
        """Print markdown labels (blocked lots excluded) and mark them printed."""
        items = self.filtered(lambda i: i.action == 'discount')
        if not items:
            raise UserError(_('No label to print: blocked lots cannot be sold, so they get no markdown label.'))
        items.label_state = 'printed'
        return self.env.ref('pos_expiry_markdown.action_report_markdown_label').report_action(items)

    def action_mark_to_print(self):
        """Put the labels back in the "To Print" list."""
        self.label_state = 'to_print'

    @api.model
    def _refresh_company(self, company):
        """Rebuild the near-expiry stock of ``company`` for today."""
        Rule = self.env['pos.expiry.markdown.rule']
        Item = self.sudo().with_company(company)
        existing = Item.search([('company_id', '=', company.id)])
        tz_name = Rule._get_tz_name(company)
        today = Rule._to_local_date(fields.Datetime.now(), tz_name)
        desired = {}
        if Rule._get_rules(company):
            groups = self.env['stock.quant'].sudo()._read_group(
                domain=[
                    ('company_id', '=', company.id),
                    ('location_id.usage', '=', 'internal'),
                    ('quantity', '>', 0),
                    ('lot_id', '!=', False),
                ],
                groupby=['lot_id', 'location_id'],
                aggregates=['quantity:sum'],
            )
            lots = self.env['stock.lot'].sudo().browse(list({lot.id for lot, _location, _qty in groups}))
            products = lots.product_id.with_company(company)
            rules_by_product = Rule._get_rules_by_product(products, company)
            prices = {product.id: product.lst_price for product in products}  # one batch
            currency = company.currency_id
            for lot, location, quantity in groups:
                rule = rules_by_product.get(lot.product_id.id)
                date = rule and rule._get_lot_date(lot, tz_name)
                if not date:
                    continue
                days_left = (date - today).days
                tier = rule._get_tier(days_left)
                if not tier:
                    continue
                discount = tier.discount if tier.action == 'discount' else 0.0
                list_price = prices[lot.product_id.id]
                desired[(lot.id, location.id)] = {
                    'company_id': company.id,
                    'lot_id': lot.id,
                    'product_id': lot.product_id.id,
                    'location_id': location.id,
                    'quantity': quantity,
                    'expiry_date': date,
                    'days_left': days_left,
                    'rule_id': rule.id,
                    'tier_id': tier.id,
                    'action': tier.action,
                    'discount': discount,
                    'list_price': list_price,
                    'markdown_price': currency.round(list_price * (1 - discount / 100.0)),
                }
        stale_ids = []
        for item in existing:
            vals = desired.pop((item.lot_id.id, item.location_id.id), None)
            if vals is None:
                stale_ids.append(item.id)  # out of stock, back out of every tier, or no rule any more
                continue
            if item.tier_id.id != vals['tier_id'] or item.currency_id.compare_amounts(
                    item.markdown_price, vals['markdown_price']):
                vals.update(tier_since=today, label_state='to_print')
            if item._convert_to_write({name: item[name] for name in vals}) != vals:
                item.write(vals)
        Item.browse(stale_ids).unlink()
        Item.create([
            {**vals, 'tier_since': today, 'label_state': 'to_print'} for vals in desired.values()
        ])
