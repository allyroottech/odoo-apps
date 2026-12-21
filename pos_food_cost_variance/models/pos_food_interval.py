# -*- coding: utf-8 -*-

from collections import defaultdict
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_is_zero, float_round

# Days during which closed intervals are recomputed (POS orders synced late).
RECOMPUTE_DAYS = 7
# A pair of opposite variances is a probable count error when what remains
# after adding them is at most this share of the larger one.
COUNT_ERROR_RESIDUAL = 0.25

STATUS_SELECTION = [
    ('ok', 'OK'),
    ('warning', 'Warning'),
    ('critical', 'Critical'),
    ('count_error', 'Probable count error'),
]


class PosFoodInterval(models.Model):
    """Usage of one ingredient in one kitchen between two consecutive counts.

    ``actual = opening + received - sent - closing`` (physical usage)
    ``unexplained = actual - theoretical - waste``

    Positive unexplained variance means more was used than sales and logged
    waste explain (loss). Negative means less was used (under-portioning or
    unrecorded receipts).
    """

    _name = 'pos.food.interval'
    _description = 'Food Cost Variance Interval'
    _order = 'date_end desc, id desc'
    _rec_name = 'product_id'
    _check_company_auto = True

    kitchen_id = fields.Many2one('pos.food.kitchen', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='kitchen_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    product_id = fields.Many2one('product.product', 'Ingredient', required=True, index=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    start_line_id = fields.Many2one('pos.food.count.line', 'Opening Count', required=True, ondelete='restrict')
    end_line_id = fields.Many2one('pos.food.count.line', 'Closing Count', required=True, ondelete='restrict')
    start_count_id = fields.Many2one(related='start_line_id.count_id', store=True, string='Opening Count Sheet')
    end_count_id = fields.Many2one(related='end_line_id.count_id', store=True, string='Closing Count Sheet')
    date_start = fields.Datetime(required=True, index=True)
    date_end = fields.Datetime(required=True, index=True)
    days = fields.Float(compute='_compute_days', store=True, digits=(16, 4))

    opening_qty = fields.Float('Opening', digits='Product Unit of Measure')
    closing_qty = fields.Float('Closing', digits='Product Unit of Measure')
    received_qty = fields.Float('Received', digits='Product Unit of Measure', help='Receipts, transfers in, production.')
    sent_qty = fields.Float('Sent', digits='Product Unit of Measure', help='Transfers out, deliveries, manufacturing consumption.')
    waste_qty = fields.Float('Waste', digits='Product Unit of Measure', help='Logged scraps.')
    theoretical_qty = fields.Float('Theoretical', digits='Product Unit of Measure', help='Recipe usage of POS sales.')
    direct_qty = fields.Float(
        'Sold As-Is', digits='Product Unit of Measure',
        help='Part of the theoretical usage sold directly (no recipe), e.g. bottled drinks.')
    actual_qty = fields.Float('Actual', digits='Product Unit of Measure', compute='_compute_variance', store=True)
    unexplained_qty = fields.Float('Unexplained', digits='Product Unit of Measure', compute='_compute_variance', store=True)
    unexplained_pct = fields.Float(
        'Unexplained (%)', compute='_compute_variance', store=True, aggregator=False,
        help='Unexplained variance in % of the theoretical usage.')
    unit_cost = fields.Float(digits='Product Price')
    theoretical_value = fields.Monetary(compute='_compute_variance', store=True)
    waste_value = fields.Monetary(compute='_compute_variance', store=True)
    unexplained_value = fields.Monetary(compute='_compute_variance', store=True)

    count_error_suspected = fields.Boolean(readonly=True)
    alert_activity_id = fields.Many2one('mail.activity', readonly=True, ondelete='set null')
    status = fields.Selection(STATUS_SELECTION, compute='_compute_variance', store=True, index=True)
    note = fields.Char(readonly=True)
    usage_ids = fields.One2many('pos.food.interval.usage', 'interval_id', string='Dishes')

    _sql_constraints = [
        ('end_line_unique', 'unique(end_line_id)', 'A count line closes only one interval.'),
    ]

    # -------------------------------------------------------------------------
    # Computes
    # -------------------------------------------------------------------------
    @api.depends('date_start', 'date_end')
    def _compute_days(self):
        for interval in self:
            if interval.date_start and interval.date_end:
                interval.days = (interval.date_end - interval.date_start).total_seconds() / 86400.0
            else:
                interval.days = 0.0

    @api.depends('opening_qty', 'closing_qty', 'received_qty', 'sent_qty', 'waste_qty',
                 'theoretical_qty', 'unit_cost', 'count_error_suspected',
                 'kitchen_id.warning_threshold', 'kitchen_id.critical_threshold')
    def _compute_variance(self):
        for interval in self:
            actual = interval.opening_qty + interval.received_qty - interval.sent_qty - interval.closing_qty
            unexplained = actual - interval.theoretical_qty - interval.waste_qty
            interval.actual_qty = actual
            interval.unexplained_qty = unexplained
            interval.unexplained_pct = (
                100.0 * unexplained / interval.theoretical_qty if interval.theoretical_qty > 0 else 0.0)
            interval.theoretical_value = interval.theoretical_qty * interval.unit_cost
            interval.waste_value = interval.waste_qty * interval.unit_cost
            interval.unexplained_value = unexplained * interval.unit_cost
            interval.status = interval._get_status(unexplained)

    def _get_status(self, unexplained):
        """Status of the interval from its unexplained variance."""
        self.ensure_one()
        if self.count_error_suspected:
            return 'count_error'
        rounding = self.product_id.uom_id.rounding
        if float_is_zero(unexplained, precision_rounding=rounding):
            return 'ok'
        if self.theoretical_qty <= 0:
            # Stock moved without any sale to explain it.
            return 'critical'
        pct = abs(100.0 * unexplained / self.theoretical_qty)
        if pct >= self.kitchen_id.critical_threshold:
            return 'critical'
        if pct >= self.kitchen_id.warning_threshold:
            return 'warning'
        return 'ok'

    # -------------------------------------------------------------------------
    # Creation from counts
    # -------------------------------------------------------------------------
    @api.model
    def _create_from_count(self, count):
        """Create the intervals closed by an applied count.

        For every counted ingredient, the interval starts at its previous
        applied count in the same kitchen. The first count of an ingredient
        only opens its first interval.

        :param count: applied ``pos.food.count``
        :return: created intervals
        """
        CountLine = self.env['pos.food.count.line']
        vals_list = []
        for line in count.line_ids:
            # ``count_id`` orders by the count sheet order (date desc, id desc):
            # the first result is the latest previous count of the ingredient.
            previous = CountLine.search([
                ('count_id.kitchen_id', '=', count.kitchen_id.id),
                ('count_id.state', '=', 'done'),
                ('count_id.date', '<', count.date),
                ('product_id', '=', line.product_id.id),
            ], order='count_id', limit=1)
            if not previous:
                continue
            vals_list.append({
                'kitchen_id': count.kitchen_id.id,
                'product_id': line.product_id.id,
                'start_line_id': previous.id,
                'end_line_id': line.id,
                'date_start': previous.count_id.date,
                'date_end': count.date,
                'opening_qty': previous.counted_qty,
                'closing_qty': line.counted_qty,
                'unit_cost': line.unit_cost,
            })
        intervals = self.create(vals_list)
        intervals._compute_flows()
        intervals._detect_count_errors()
        intervals._notify_critical()
        return intervals

    def _compute_flows(self):
        """(Re)compute theoretical usage, stock flows and dish usage snapshots.

        Intervals sharing the same kitchen and dates are computed together.
        Interval values are system data: they are written as superuser (callers
        check access).
        """
        self = self.sudo()  # noqa: PLW0642
        engine = self.env['pos.food.engine']
        groups = defaultdict(lambda: self.browse())
        for interval in self:
            groups[(interval.kitchen_id, interval.date_start, interval.date_end)] |= interval
        for (kitchen, date_from, date_to), intervals in groups.items():
            products = intervals.product_id
            usage = engine._get_theoretical_usage(kitchen, products, date_from, date_to)
            flows = engine._get_stock_flows(kitchen, products, date_from, date_to)
            for interval in intervals:
                pid = interval.product_id.id
                data = usage.get(pid, {'qty': 0.0, 'usages': {}})
                flow = flows[pid]
                direct = sum(u['qty'] for u in data['usages'].values() if not u['bom_line'])
                interval.usage_ids.unlink()
                interval.write({
                    'theoretical_qty': data['qty'],
                    'direct_qty': direct,
                    'received_qty': flow['in'],
                    'sent_qty': flow['out'],
                    'waste_qty': flow['waste'],
                    'usage_ids': [fields.Command.create({
                        'dish_product_id': u['dish'].id,
                        'bom_id': u['bom'].id or False,
                        'bom_line_id': u['bom_line'].id or False,
                        'bom_line_key': '%s:%s' % (u['dish'].id, u['bom_line'].id) if u['bom_line'] else False,
                        'line_qty_snapshot': u['bom_line'].product_qty if u['bom_line'] else 0.0,
                        'nested': u['nested'],
                        'sold_qty': u['sold_qty'],
                        'trigger_qty': u['triggers'],
                        'theoretical_qty': u['qty'],
                    }) for u in data['usages'].values()],
                })

    def _detect_count_errors(self):
        """Flag pairs of consecutive intervals whose variances cancel out.

        A miscount at count ``c`` shows up as a loss in the interval closed by
        ``c`` and as an equal gain in the next one (or the reverse). Such pairs
        are flagged and no longer reported as losses.
        """
        for interval in self:
            previous = self.search([
                ('end_line_id', '=', interval.start_line_id.id),
            ], limit=1)
            if not previous or previous.count_error_suspected:
                continue
            uom = interval.product_id.uom_id
            u_prev, u_next = previous.unexplained_qty, interval.unexplained_qty
            if (float_is_zero(u_prev, precision_rounding=uom.rounding)
                    or float_is_zero(u_next, precision_rounding=uom.rounding)
                    or (u_prev > 0) == (u_next > 0)):
                continue
            if previous.status not in ('warning', 'critical') and interval.status not in ('warning', 'critical'):
                continue
            if abs(u_prev + u_next) > COUNT_ERROR_RESIDUAL * max(abs(u_prev), abs(u_next)):
                continue
            note = _('Probable miscount at %(count)s: the variance of %(qty)s %(uom)s reverses in the next interval.',
                     count=interval.start_count_id.name,
                     qty=float_round(abs(u_prev), precision_rounding=uom.rounding), uom=uom.name)
            (previous | interval).write({'count_error_suspected': True, 'note': note})
            previous._close_alert(note)

    # -------------------------------------------------------------------------
    # Alerts
    # -------------------------------------------------------------------------
    def _alert_summary(self):
        self.ensure_one()
        uom = self.product_id.uom_id
        return _('Critical food cost variance: %(product)s %(qty)s %(uom)s (%(pct)s%%)',
                 product=self.product_id.display_name,
                 qty=float_round(self.unexplained_qty, precision_rounding=uom.rounding),
                 uom=uom.name, pct=round(self.unexplained_pct, 1))

    def _notify_critical(self):
        """Schedule an activity on the kitchen for each critical interval."""
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for interval in self.filtered(lambda i: i.status == 'critical'):
            kitchen = interval.kitchen_id
            user = kitchen.responsible_id
            if not user or not activity_type:
                continue
            activity = kitchen.sudo().activity_schedule(
                activity_type_id=activity_type.id,
                summary=interval._alert_summary()[:200],
                note=_('Interval %(start)s → %(end)s. Open the Variance report for details.',
                       start=interval.start_count_id.name, end=interval.end_count_id.name),
                user_id=user.id,
            )
            interval.alert_activity_id = activity

    def _close_alert(self, feedback):
        """Mark the alert of this interval done when it turns out to be a miscount."""
        self.ensure_one()
        activity = self.alert_activity_id.sudo()
        if activity.exists():
            activity.action_feedback(feedback=feedback)

    # -------------------------------------------------------------------------
    # Cron
    # -------------------------------------------------------------------------
    @api.model
    def _cron_recompute_recent(self):
        """Recompute recent intervals: POS orders synced after a count (offline
        POS) change the theoretical usage of the interval they belong to."""
        limit = fields.Datetime.now() - timedelta(days=RECOMPUTE_DAYS)
        intervals = self.search([('date_end', '>=', limit), ('count_error_suspected', '=', False)])
        intervals._compute_flows()
        return True

    def action_recompute(self):
        """Recompute sales and stock flows of the selected intervals (manager only)."""
        if not self.env.user.has_group('pos_food_cost_variance.group_food_cost_manager'):
            raise AccessError(_('Only food cost managers can recompute variance.'))
        self._compute_flows()
        return True


class PosFoodIntervalUsage(models.Model):
    """Recipe usage of one dish (and one recipe line) in an interval.

    Snapshot used by the drill-down and as regression input by the explainer.
    """

    _name = 'pos.food.interval.usage'
    _description = 'Food Cost Interval Dish Usage'
    _order = 'theoretical_qty desc, id'

    interval_id = fields.Many2one('pos.food.interval', required=True, ondelete='cascade', index=True)
    product_id = fields.Many2one(related='interval_id.product_id', string='Ingredient')
    dish_product_id = fields.Many2one('product.product', 'Sold Product', required=True)
    bom_id = fields.Many2one('mrp.bom', 'Kit', ondelete='set null')
    bom_line_id = fields.Many2one('mrp.bom.line', 'Recipe Line', ondelete='set null', index='btree_not_null')
    bom_line_key = fields.Char(
        index='btree_not_null',
        help='Stable identifier of (sold product, recipe line), kept even if the line is deleted '
             'later. Empty for products sold as-is.')
    line_qty_snapshot = fields.Float('Recipe Quantity', digits='Product Unit of Measure')
    nested = fields.Boolean('Nested Kit')
    sold_qty = fields.Float('Sold', digits='Product Unit of Measure')
    trigger_qty = fields.Float('Recipe Units', digits=(16, 6))
    theoretical_qty = fields.Float('Theoretical', digits='Product Unit of Measure')
    uom_id = fields.Many2one(related='interval_id.uom_id')
