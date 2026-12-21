# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import api, fields, models
from odoo.tools import float_compare
from odoo.tools.misc import format_date

MARKDOWN_CHECKS = [
    ('ok', 'Correct'),
    ('over', 'Above the Rule'),
    ('blocked', 'Blocked Lot Sold'),
    ('missed', 'Not Applied'),
    ('unknown', 'Lot or Rule Not Found'),
]
SERVER_FIELDS = (
    'expiry_lot_id', 'expiry_rule_id', 'expiry_tier_id', 'expiry_days_left',
    'expiry_allowed_pct', 'expiry_check', 'expiry_markdown_date',
)


class PosOrder(models.Model):
    _inherit = 'pos.order'

    @api.model
    def _process_order(self, order, existing_order):
        """Check the expiry markdown of every line of a synced order.

        Lots created while the order is processed (a lot name typed or scanned
        at the POS, created by the delivery) only have the default date of
        their product, not the real one: the check treats them as unknown.
        """
        last_lot_id = self.env['stock.lot'].sudo().search([], order='id desc', limit=1).id or 0
        order_id = super()._process_order(order, existing_order)
        self.browse(order_id).lines.with_context(
            expiry_markdown_last_lot_id=last_lot_id)._check_expiry_markdown()
        return order_id

    def _order_receipt_generate_line_data(self):
        """Receipt printed from the backend: same markdown label as the POS."""
        lines_data = super()._order_receipt_generate_line_data()
        for line, line_data in zip(self.lines, lines_data):
            line_data['expiry_markdown_label'] = line._get_expiry_markdown_label()
        return lines_data



class PosOrderLine(models.Model):
    """Markdown applied by the POS, and the server's check of it."""

    _inherit = 'pos.order.line'

    # Set by the POS
    expiry_markdown_pct = fields.Float(
        string='Expiry Markdown (%)', digits='Discount', readonly=True,
        help='Discount the POS applied because the lot is close to its date.')
    expiry_markdown_date = fields.Date(
        string='Expiry Date Used', readonly=True,
        help='Expiration or best-before date the markdown was counted from.')
    # Recomputed by the server from the lot when the order is synced
    expiry_lot_id = fields.Many2one('stock.lot', string='Markdown Lot', readonly=True)
    expiry_rule_id = fields.Many2one(
        'pos.expiry.markdown.rule', string='Markdown Rule', readonly=True,
        index='btree_not_null', ondelete='set null')
    expiry_tier_id = fields.Many2one(
        'pos.expiry.markdown.tier', string='Markdown Tier', readonly=True, ondelete='set null')
    expiry_days_left = fields.Integer(string='Days Left at Sale', readonly=True)
    expiry_sale_date = fields.Date(
        string='Sale Date', readonly=True, index='btree_not_null',
        help='Local date of the sale (lines with a markdown check only).')
    expiry_allowed_pct = fields.Float(
        string='Allowed Markdown (%)', digits='Discount', readonly=True,
        help='Markdown of the rule for this lot on the day of the sale.')
    expiry_check = fields.Selection(
        MARKDOWN_CHECKS, string='Markdown Check', readonly=True,
        help='Correct: the POS applied the rule. Above the Rule: the markdown is higher than '
             'the rule allows. Blocked Lot Sold: the rule blocks this lot. Not Applied: the rule '
             'gives a markdown the POS did not apply. Lot or Rule Not Found: a markdown was '
             'applied to a lot or product the server cannot match.')
    expiry_markdown_amount = fields.Monetary(
        string='Markdown Value', readonly=True, currency_field='currency_id',
        help='Value taken off by the expiry markdown (quantity x unit price x markdown), '
             'negative on refunds.')
    expiry_revenue = fields.Monetary(
        string='Revenue (Tax Excl.)', readonly=True, currency_field='currency_id',
        help='Line subtotal without tax, negative on refunds (lines with a markdown check only).')

    @api.model
    def _load_pos_data_fields(self, config):
        """Send the markdown with lines loaded in the POS (open orders, refunds)."""
        return super()._load_pos_data_fields(config) + ['expiry_markdown_pct', 'expiry_markdown_date']

    def _get_expiry_markdown_label(self):
        """Receipt label of the markdown, like the POS: "Near-expiry markdown (date 06/16/2026)"."""
        self.ensure_one()
        if not self.expiry_markdown_pct:
            return ''
        if self.expiry_markdown_date:
            return self.env._('Near-expiry markdown (date %(date)s)',
                              date=format_date(self.env, self.expiry_markdown_date))
        return self.env._('Near-expiry markdown')

    # -------------------------------------------------------------------------
    # Server check
    # -------------------------------------------------------------------------

    def _check_expiry_markdown(self):
        """Recompute the markdown of synced lines from their lots and the order date."""
        lines = self.filtered(
            lambda l: l.product_id.tracking != 'none' and (l.pack_lot_ids or l.expiry_markdown_pct))
        refunds = lines.filtered('refunded_orderline_id')
        refunds._copy_expiry_markdown_from_refunded()
        by_config = defaultdict(lambda: self.env['pos.order.line'])
        for line in lines - refunds:
            by_config[line.order_id.config_id] |= line
        for config, config_lines in by_config.items():
            config_lines._check_expiry_markdown_for_config(config)

    def _copy_expiry_markdown_from_refunded(self):
        """A refund gives back the markdown of the sale, whatever today's tier."""
        for line in self:
            origin = line.refunded_orderline_id
            if not (origin.expiry_markdown_pct or origin.expiry_check):
                continue
            vals = line._convert_to_write(
                {name: origin[name] for name in SERVER_FIELDS + ('expiry_markdown_pct',)})
            vals['expiry_sale_date'] = line._get_expiry_local_date()
            vals.update(line._get_expiry_amount_vals(vals['expiry_markdown_pct'], checked=True))
            line.write(vals)

    def _get_expiry_amount_vals(self, markdown_pct, checked):
        """Markdown value and revenue of the line, frozen when it is checked.

        Written by the check rather than computed, so installing the module
        never recomputes past POS lines. The POS stores refund subtotals
        unsigned: the revenue takes the sign of the sale, as in pos.order.report.
        """
        self.ensure_one()
        sign = ((self.qty > 0) - (self.qty < 0)) * ((self.price_unit > 0) - (self.price_unit < 0))
        currency = self.currency_id or self.order_id.currency_id
        return {
            'expiry_markdown_amount': currency.round(self.qty * self.price_unit * markdown_pct / 100.0),
            'expiry_revenue': currency.round(sign * abs(self.price_subtotal)) if checked else 0.0,
        }

    def _get_expiry_local_date(self):
        """Local date of the line's order in its company's timezone."""
        self.ensure_one()
        Rule = self.env['pos.expiry.markdown.rule']
        return Rule._to_local_date(self.order_id.date_order, Rule._get_tz_name(self.order_id.company_id))

    def _check_expiry_markdown_for_config(self, config):
        """Check lines sold at ``config``: one rule and lot lookup for all of them."""
        Rule = self.env['pos.expiry.markdown.rule']
        company = config.company_id
        tz_name = Rule._get_tz_name(company)
        rules_by_product = (
            Rule._get_rules_by_product(self.product_id, company, config)
            if config.expiry_markdown_enabled else {}
        )
        domain = [
            ('product_id', 'in', self.product_id.ids),
            ('name', 'in', self.pack_lot_ids.mapped('lot_name')),
            ('company_id', 'in', [False, company.id]),
        ]
        last_lot_id = self.env.context.get('expiry_markdown_last_lot_id')
        if last_lot_id is not None:  # ignore lots created by the order itself
            domain.append(('id', '<=', last_lot_id))
        lots = self.env['stock.lot'].sudo().search(domain)
        lot_by_key = {(lot.product_id.id, lot.name): lot for lot in lots}
        precision = self.env['decimal.precision'].precision_get('Discount')
        for line in self:
            rule = rules_by_product.get(line.product_id.id)
            line_lots = [
                lot_by_key[key] for key in
                ((line.product_id.id, name) for name in line.pack_lot_ids.mapped('lot_name'))
                if key in lot_by_key
            ]
            today = Rule._to_local_date(line.order_id.date_order, tz_name)
            vals = line._get_expiry_markdown_check(rule, line_lots, today, tz_name, precision)
            vals.update(line._get_expiry_amount_vals(line.expiry_markdown_pct, bool(vals['expiry_check'])))
            if line._convert_to_write({name: line[name] for name in vals}) != vals:
                line.write(vals)

    def _get_expiry_markdown_check(self, rule, lots, today, tz_name, precision):
        """Server values of one line, decided like the POS does.

        With several lots (serial numbers) on a line, a blocked lot decides;
        otherwise the lot with the smallest markdown does, so a line is never
        marked down more than its freshest item allows. A lot without date (or
        unknown to the server) counts as a lot without markdown, as at the POS.

        :param rule: rule of the line's product (``None`` when there is none)
        :param list lots: ``stock.lot`` records of the line found on the server
        :param date today: local date of the sale
        """
        self.ensure_one()
        claimed = self.expiry_markdown_pct
        decisive = None
        dated = 0
        for lot in lots if rule else ():
            date = rule._get_lot_date(lot, tz_name)
            if not date:
                continue
            dated += 1
            days_left = (date - today).days
            tier = rule._get_tier(days_left)
            blocked = tier.action == 'block'
            allowed = tier.discount if tier.action == 'discount' else 0.0
            key = (not blocked, allowed)  # blocked first, then smallest markdown
            if decisive is None or key < decisive[0]:
                decisive = (key, lot, tier, date, days_left, allowed, blocked)
        if decisive is None:
            return {
                'expiry_lot_id': False, 'expiry_rule_id': False, 'expiry_tier_id': False,
                'expiry_days_left': 0, 'expiry_allowed_pct': 0.0,
                'expiry_check': 'unknown' if claimed else False,
                'expiry_sale_date': today if claimed else False,
            }
        _key, lot, tier, date, days_left, allowed, blocked = decisive
        if not blocked and allowed and dated < len(set(self.pack_lot_ids.mapped('lot_name'))):
            # Another lot of the line has no date: it has no markdown, so neither has the line.
            lot, tier, date, days_left, allowed = lot.browse(), tier.browse(), False, 0, 0.0
        if blocked:
            check = 'blocked'
        elif float_compare(claimed, allowed, precision_digits=precision) > 0:
            check = 'over'
        elif allowed and not claimed:
            check = 'missed'
        else:
            check = 'ok' if allowed else False
        has_markdown = bool(check)
        return {
            'expiry_lot_id': lot.id if has_markdown else False,
            'expiry_rule_id': rule.id if has_markdown else False,
            'expiry_tier_id': tier.id if has_markdown else False,
            'expiry_days_left': days_left if has_markdown else 0,
            'expiry_allowed_pct': allowed,
            'expiry_check': check,
            'expiry_markdown_date': date if has_markdown and date else self.expiry_markdown_date,
            'expiry_sale_date': today if has_markdown else False,
        }
