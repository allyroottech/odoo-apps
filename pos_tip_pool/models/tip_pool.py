# -*- coding: utf-8 -*-

from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero
from odoo.tools.misc import formatLang

from .tip_split import SPLIT_METHODS, split_amount, split_weight

POOL_STATES = [
    ('draft', 'Draft'),
    ('computed', 'To Sign Off'),
    ('signed', 'Signed Off'),
    ('done', 'Paid Out'),
    ('cancel', 'Cancelled'),
]
PERIOD_TYPES = [
    ('day', 'Day'),
    ('week', 'Week'),
    ('custom', 'Shift or Other Period'),
]
# Pools whose figures can still change.
OPEN_STATES = ('draft', 'computed')
# Fields of a pool that may still be written once it is signed off.
LOCKED_WRITABLE = {
    'state', 'signed_by_id', 'signed_date', 'message_main_attachment_id',
    'activity_ids', 'message_follower_ids', 'message_ids',
}


class TipPool(models.Model):
    """The tips of one period on a set of tills, and who gets what."""

    _name = 'tip.pool'
    _description = 'Tip Pool'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True, copy=False, default='/')
    # No company check: the pool takes its company from the rule, so a new pool has none to check
    # against yet; the rules offered are those of the user's companies (record rules).
    policy_id = fields.Many2one(
        'tip.policy', string="Sharing Rule", required=True, index=True, tracking=True, ondelete='restrict')
    company_id = fields.Many2one(related='policy_id.company_id', store=True, index=True, precompute=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    state = fields.Selection(POOL_STATES, default='draft', required=True, copy=False, tracking=True, index=True)
    pos_config_ids = fields.Many2many(
        'pos.config', string="Points of Sale", compute='_compute_from_policy', store=True, readonly=False,
        precompute=True, domain="[('company_id', '=', company_id)]")
    split_method = fields.Selection(
        SPLIT_METHODS, string="Share By", compute='_compute_from_policy', store=True, readonly=False,
        precompute=True, tracking=True)
    period_type = fields.Selection(PERIOD_TYPES, string="Period", required=True, default='day')
    period_date = fields.Date(string="Day", default=fields.Date.context_today)
    date_from = fields.Datetime(
        string="From", required=True, compute='_compute_dates', store=True, readonly=False, precompute=True,
        tracking=True)
    date_to = fields.Datetime(
        string="To", required=True, compute='_compute_dates', store=True, readonly=False, precompute=True,
        tracking=True)
    note = fields.Html()

    source_ids = fields.One2many('tip.pool.source', 'pool_id', string="Tips")
    member_ids = fields.One2many('tip.pool.member', 'pool_id', string="Staff")
    removed_employee_ids = fields.Many2many(
        'hr.employee', 'tip_pool_removed_employee_rel', 'pool_id', 'employee_id', string="Taken Out by Hand",
        copy=False, help="People removed from this pool by hand: not added back when it is computed again.")

    pos_card_tips = fields.Monetary(string="Card Tips", compute='_compute_totals', store=True)
    pos_cash_tips = fields.Monetary(string="Cash Tips", compute='_compute_totals', store=True)
    manual_tips = fields.Monetary(string="Tips Added by Hand", compute='_compute_totals', store=True)
    gross_tips = fields.Monetary(string="Tips Collected", compute='_compute_totals', store=True)
    service_charge = fields.Monetary(compute='_compute_totals', store=True)
    card_fee = fields.Monetary(
        readonly=True, help="Taken off the card tips (POS and added by hand) at the rate of the sharing rule.")
    net_tips = fields.Monetary(string="Tips to Share", readonly=True)
    sales_total = fields.Monetary(
        string="Sales", readonly=True, help="Sales of the orders in the pool, tips and service charge left out.")
    kept_total = fields.Monetary(string="Kept by Staff", compute='_compute_member_totals', store=True)
    tipout_total = fields.Monetary(string="Tip-Outs", compute='_compute_member_totals', store=True)
    shared_total = fields.Monetary(string="Shared", compute='_compute_member_totals', store=True)
    service_shared_total = fields.Monetary(
        string="Service Charge Shared", compute='_compute_member_totals', store=True)
    adjustment_total = fields.Monetary(string="Adjustments", compute='_compute_member_totals', store=True)
    amount_total = fields.Monetary(string="To Pay Out", compute='_compute_member_totals', store=True)
    hours_total = fields.Float(string="Hours", compute='_compute_member_totals', store=True)
    member_count = fields.Integer(string="People", compute='_compute_member_totals', store=True)

    order_count = fields.Integer(string="Orders", readonly=True)
    open_order_count = fields.Integer(
        string="Orders of Open Sessions", readonly=True,
        help="Orders of the period whose session is still open: their tips are left out until the "
             "session is closed and the pool is computed again.")
    skipped_order_count = fields.Integer(
        string="Orders in Other Pools", readonly=True,
        help="Orders of the period already counted in another pool: left out so no tip is paid twice.")
    computed_date = fields.Datetime(string="Computed On", readonly=True, copy=False)
    signed_by_id = fields.Many2one('res.users', string="Signed Off By", readonly=True, copy=False)
    signed_date = fields.Datetime(string="Signed Off On", readonly=True, copy=False)
    warning_count = fields.Integer(compute='_compute_warning_count')
    move_ids = fields.One2many('account.move', 'tip_pool_id', string="Payout Entries", readonly=True)
    move_count = fields.Integer(compute='_compute_move_count')

    # -------------------------------------------------------------------------
    # Computes
    # -------------------------------------------------------------------------

    @api.depends('policy_id')
    def _compute_from_policy(self):
        for pool in self:
            pool.pos_config_ids = pool.policy_id.pos_config_ids
            pool.split_method = pool.policy_id.split_method

    @api.depends('period_type', 'period_date')
    def _compute_dates(self):
        tz = self._local_tz()
        # Week start of the user's language; ISO weeks (Monday) when the language has none.
        week_start = int(self.env['res.lang']._lang_get(self.env.lang or self.env.user.lang).week_start or 1)
        for pool in self:
            if pool.period_type == 'custom' and pool.date_from and pool.date_to:
                continue
            day = pool.period_date or fields.Date.context_today(pool)
            days = 1
            if pool.period_type == 'week':
                # isoweekday(): Monday is 1, like the week start of the language.
                day -= timedelta(days=(day.isoweekday() - week_start) % 7)
                days = 7
            start = tz.localize(datetime.combine(day, time.min))
            end = tz.localize(datetime.combine(day + timedelta(days=days), time.min))
            pool.date_from = start.astimezone(pytz.utc).replace(tzinfo=None)
            pool.date_to = end.astimezone(pytz.utc).replace(tzinfo=None)

    @api.depends('source_ids.amount', 'source_ids.kind', 'source_ids.origin')
    def _compute_totals(self):
        for pool in self:
            sums = defaultdict(float)
            for source in pool.source_ids:
                sums[(source.origin, source.kind)] += source.amount
            pool.pos_card_tips = sums[('pos', 'card')]
            pool.pos_cash_tips = sums[('pos', 'cash')]
            pool.manual_tips = sums[('manual', 'card')] + sums[('manual', 'cash')]
            pool.gross_tips = pool.pos_card_tips + pool.pos_cash_tips + pool.manual_tips
            pool.service_charge = sums[('pos', 'service')] + sums[('manual', 'service')]

    @api.depends('member_ids.kept_amount', 'member_ids.tipout_amount', 'member_ids.pool_share',
                 'member_ids.service_share', 'member_ids.adjustment', 'member_ids.amount_total',
                 'member_ids.hours')
    def _compute_member_totals(self):
        for pool in self:
            members = pool.member_ids
            pool.kept_total = sum(members.mapped('kept_amount'))
            pool.tipout_total = sum(members.mapped('tipout_amount'))
            pool.shared_total = sum(members.mapped('pool_share'))
            pool.service_shared_total = sum(members.mapped('service_share'))
            pool.adjustment_total = sum(members.mapped('adjustment'))
            pool.amount_total = sum(members.mapped('amount_total'))
            pool.hours_total = sum(members.mapped('hours'))
            pool.member_count = len(members)

    def _compute_warning_count(self):
        for pool in self:
            pool.warning_count = len(pool.member_ids.filtered('warning'))

    def _compute_move_count(self):
        for pool in self:
            pool.move_count = len(pool.move_ids)

    # -------------------------------------------------------------------------
    # CRUD
    # -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code('tip.pool') or '/'
        return super().create(vals_list)

    def write(self, vals):
        unlocked = self.env.context.get('tip_pool_unlock')
        if not unlocked and set(vals) - LOCKED_WRITABLE:
            self._check_open()
        if unlocked or self.env.context.get('tip_pool_defer') or not {'member_ids', 'source_ids'} & set(vals):
            return super().write(vals)
        # Lines edited in the form: share once, after all of them are saved.
        result = super(TipPool, self.with_context(tip_pool_defer=True)).write(vals)
        if 'source_ids' in vals:
            self._refresh_after_manual_change()
        else:
            self._compute_shares_if_computed()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.filtered(lambda pool: pool.state not in ('draft', 'cancel')):
            raise UserError(self.env._("Only draft or cancelled pools can be deleted."))

    def _check_open(self):
        locked = self.filtered(lambda pool: pool.state not in OPEN_STATES)
        if locked:
            raise UserError(self.env._(
                "%(pools)s is signed off and cannot be changed. A manager can reopen it while its "
                "payout is not posted.", pools=", ".join(locked.mapped('name'))))

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _local_tz(self):
        tz_name = self.env.context.get('tz') or self.env.user.tz or self.env.company.partner_id.tz
        return pytz.timezone(tz_name or 'UTC')

    def _round(self, amount):
        return self.currency_id.round(amount)

    def _is_zero(self, amount):
        return float_is_zero(amount, precision_rounding=self.currency_id.rounding)

    def _order_domain(self):
        self.ensure_one()
        return [
            ('config_id', 'in', self.pos_config_ids.ids),
            ('date_order', '>=', self.date_from),
            ('date_order', '<', self.date_to),
            ('state', 'not in', ('draft', 'cancel')),
        ]

    def _orders_in_other_pools(self, orders):
        """Orders of ``orders`` already counted in another pool that is not cancelled."""
        if not orders:
            return orders
        sources = self.env['tip.pool.source'].sudo().search([
            ('pos_order_id', 'in', orders.ids),
            ('pool_id', '!=', self.id),
            ('pool_id.state', '!=', 'cancel'),
        ])
        return sources.pos_order_id

    @api.model
    def _employee_of_order(self, order):
        if order.employee_id:
            return order.employee_id
        return order.user_id.employee_ids.filtered(lambda employee: employee.company_id == order.company_id)[:1]

    # -------------------------------------------------------------------------
    # Loading tips, staff and hours
    # -------------------------------------------------------------------------

    def _load_pos_sources(self):
        """Replace the POS tips of the pool with those of the orders of the period."""
        self.ensure_one()
        Order = self.env['pos.order']
        domain = self._order_domain()
        closed = Order.search(domain + [('session_id.state', '=', 'closed')])
        open_count = Order.search_count(domain + [('session_id.state', '!=', 'closed')])
        other = self._orders_in_other_pools(closed)
        orders = closed - other
        tip_products = self.pos_config_ids.tip_product_id
        service_products = self.policy_id.service_product_ids
        line_sums = defaultdict(float)
        in_totals = defaultdict(float)
        # A refund is credited to whoever served the order it refunds, not to the cashier of the refund.
        served_by = {}
        if orders and (tip_products or service_products):
            lines = self.env['pos.order.line'].search([
                ('order_id', 'in', orders.ids), ('product_id', 'in', (tip_products | service_products).ids)])
            for line in lines:
                order = line.order_id
                # A product used both ways counts as a tip on the tills where it is the tip product.
                is_tip = line.product_id == order.config_id.tip_product_id
                in_total = self._line_amount(line)
                in_totals[order] += in_total
                # A tip added after payment without a payment terminal stays out of the order total.
                # Depending on the version its line has no amount: the price of the line is the tip.
                amount = in_total if not order.currency_id.is_zero(in_total) else line.qty * line.price_unit
                line_sums[(order, 'tip' if is_tip else 'service')] += amount
                if line.refunded_orderline_id:
                    served_by[order] = line.refunded_orderline_id.order_id
            # Or its line has the amount of the tip, the order total still without it: what the lines
            # add up to beyond the total is not part of the sales, so it is not taken off them.
            for order in {line.order_id for line in lines if line.order_id.is_tipped}:
                outside = sum(self._line_amount(line) for line in order.lines) - order.amount_total
                if not order.currency_id.is_zero(outside):
                    in_totals[order] -= outside
        paid = defaultdict(float)
        paid_cash = defaultdict(float)
        tipped_orders = {order for order, _kind in line_sums}
        if tipped_orders:
            for order, method, amount in self.env['pos.payment']._read_group(
                    [('pos_order_id', 'in', [order.id for order in tipped_orders])],
                    ['pos_order_id', 'payment_method_id'], ['amount:sum']):
                paid[order] += amount
                if method.type == 'cash':
                    paid_cash[order] += amount

        date = self.date_to.date()
        vals_list = []
        sales = 0.0
        for order in orders:
            tip = line_sums.get((order, 'tip'), 0.0)
            service = line_sums.get((order, 'service'), 0.0)
            convert = self._converter(order.currency_id, date)
            sales += convert(order.amount_total - in_totals.get(order, 0.0))
            if order.currency_id.is_zero(tip) and order.currency_id.is_zero(service):
                continue
            base = {
                'pool_id': self.id,
                'origin': 'pos',
                'pos_order_id': order.id,
                'employee_id': self._employee_of_order(served_by.get(order, order)).id,
                'date': order.date_order,
            }
            if not order.currency_id.is_zero(tip):
                cash_part = 0.0
                if not order.currency_id.is_zero(paid[order]):
                    cash_part = order.currency_id.round(tip * paid_cash[order] / paid[order])
                for kind, amount in (('cash', cash_part), ('card', tip - cash_part)):
                    if not order.currency_id.is_zero(amount):
                        vals_list.append(dict(base, kind=kind, amount=convert(amount)))
            if not order.currency_id.is_zero(service):
                vals_list.append(dict(base, kind='service', amount=convert(service)))

        self.source_ids.filtered(lambda source: source.origin == 'pos').with_context(tip_pool_unlock=True).unlink()
        self.env['tip.pool.source'].with_context(tip_pool_unlock=True).create(vals_list)
        self.write({
            'order_count': len(orders),
            'open_order_count': open_count,
            'skipped_order_count': len(other),
            'sales_total': self._round(sales),
        })

    @api.model
    def _line_amount(self, line):
        """Amount of an order line, taxes included, signed like quantity x price.

        Refunds made from the back office keep the amount of the line they refund: the sign
        comes from the quantity, as it does for the order total.
        """
        amount = abs(line.price_subtotal_incl)
        return -amount if line.qty * line.price_unit < 0 else amount

    def _converter(self, from_currency, date):
        to_currency = self.currency_id
        if from_currency == to_currency:
            return to_currency.round
        return lambda amount: from_currency._convert(amount, to_currency, self.company_id, date)

    def _attendance_hours(self, employees=None):
        """Hours worked in the period, per employee, and employees with a missing check-out.

        An attendance that runs past either end of the period counts for the part inside it,
        in proportion to the hours Attendances counts for the whole of it (breaks included).
        """
        self.ensure_one()
        domain = [
            ('check_in', '<', self.date_to),
            '|', ('check_out', '>', self.date_from), ('check_out', '=', False),
            ('employee_id.company_id', '=', self.company_id.id),
        ]
        if employees is not None:
            domain.append(('employee_id', 'in', employees.ids))
        hours = defaultdict(float)
        open_attendance = self.env['hr.employee']
        for attendance in self.env['hr.attendance'].sudo().search(domain):
            employee = attendance.employee_id
            if not attendance.check_out:
                open_attendance |= employee
                hours[employee] += 0.0
                continue
            length = (attendance.check_out - attendance.check_in).total_seconds()
            start = max(attendance.check_in, self.date_from)
            end = min(attendance.check_out, self.date_to)
            inside = (end - start).total_seconds()
            hours[employee] += attendance.worked_hours * inside / length if length > 0 else 0.0
        return hours, open_attendance

    def _load_members(self):
        """Add the people of the period and refresh hours and roles of those not edited by hand."""
        self.ensure_one()
        policy = self.policy_id
        source_employees = self.source_ids.employee_id
        hours, open_attendance = self._attendance_hours(
            (policy.employee_ids | source_employees) if policy.employee_ids else None)
        # Roles and teams are HR data: read them as the system, Point of Sale users have no HR rights.
        source_employees = source_employees.sudo()
        candidates = self.env['hr.employee'].sudo().browse([employee.id for employee in hours]) | source_employees
        if policy.employee_ids:
            worked = candidates & policy.employee_ids.sudo()
        else:
            worked = candidates.filtered('tip_role_id')
        employees = (worked | source_employees).filtered(
            lambda employee: employee.tip_role_id not in policy.excluded_role_ids) - self.removed_employee_ids.sudo()
        Member = self.env['tip.pool.member'].with_context(tip_pool_unlock=True)
        existing = {member.employee_id: member for member in self.member_ids}
        to_create = []
        for employee in employees:
            vals = {
                'attendance_hours': hours.get(employee, 0.0),
                'missing_check_out': employee in open_attendance,
            }
            member = existing.get(employee)
            if member:
                if not member.hours_edited:
                    vals['hours'] = vals['attendance_hours']
                if not member.role_edited:
                    vals.update(role_id=employee.tip_role_id.id, points=employee.tip_role_id.points)
                member.with_context(tip_pool_unlock=True, tip_pool_no_log=True).write(vals)
            else:
                to_create.append(dict(
                    vals, pool_id=self.id, employee_id=employee.id, hours=vals['attendance_hours'],
                    role_id=employee.tip_role_id.id, points=employee.tip_role_id.points))
        Member.create(to_create)
        gone = self.member_ids.filtered(
            lambda member: member.employee_id not in employees
            and not member.added_by_hand and member.currency_id.is_zero(member.adjustment))
        gone.with_context(tip_pool_unlock=True).unlink()

    def _compute_shares_if_computed(self):
        self.filtered(lambda pool: pool.state == 'computed')._compute_shares()

    def _refresh_after_manual_change(self):
        """Tips added by hand changed: bring in their people and share again."""
        for pool in self.filtered(lambda pool: pool.state == 'computed'):
            pool._load_members()
            pool._compute_shares()

    # -------------------------------------------------------------------------
    # Sharing
    # -------------------------------------------------------------------------

    def _compute_shares(self):
        """Work out every person's share from the tips, hours and points of the pool."""
        for pool in self:
            pool._compute_shares_one()

    def _compute_shares_one(self):
        self.ensure_one()
        policy = self.policy_id
        currency = self.currency_id
        members = self.member_ids
        fee_rate = policy.card_fee_percent / 100.0

        card = self.pos_card_tips + sum(
            self.source_ids.filtered(lambda s: s.origin == 'manual' and s.kind == 'card').mapped('amount'))
        card_fee = self._round(card * fee_rate)
        net_tips = self._round(self.gross_tips - card_fee)

        # What each person keeps of the tips of their own orders, after the card fee.
        kept = dict.fromkeys(members, 0.0)
        brought = defaultdict(float)
        for source in self.source_ids.filtered(lambda s: s.kind in ('card', 'cash') and s.employee_id):
            brought[source.employee_id] += source.amount * (1 - fee_rate if source.kind == 'card' else 1)
        if policy.use_keep_own:
            for member in members:
                kept[member] = self._round(brought.get(member.employee_id, 0.0) * member.role_id.keep_percent / 100.0)

        # Tip-outs to support roles, split between them by hours (equally when nobody has hours).
        tipout = dict.fromkeys(members, 0.0)
        not_in_pool = members.browse()
        for rule in policy.tipout_ids:
            receivers = members.filtered(lambda member: member.role_id == rule.role_id)
            if not receivers:
                continue
            if not rule.also_in_pool:
                not_in_pool |= receivers
            base = net_tips if rule.base == 'tips' else self.sales_total
            amount = self._round(base * rule.percent / 100.0)
            hours = receivers.mapped('hours')
            weights = hours if any(hour > 0 for hour in hours) else [1.0] * len(receivers)
            for member, part in zip(receivers, split_amount(amount, weights, currency)):
                tipout[member] += part

        taken = sum(kept.values()) + sum(tipout.values())
        if net_tips >= 0 and float_compare(taken, net_tips, precision_rounding=currency.rounding) > 0:
            raise UserError(self.env._(
                "%(pool)s: staff keep %(kept)s and tip-outs take %(tipout)s, more than the %(net)s of tips "
                "to share. Lower the tip-out or keep percentages of the sharing rule.",
                pool=self.name, kept=self._format(sum(kept.values())), tipout=self._format(sum(tipout.values())),
                net=self._format(net_tips)))

        service = self.service_charge
        to_share = net_tips - taken
        if policy.service_mode == 'pool':
            to_share += service
        sharers = members - not_in_pool
        pool_share = self._split(to_share, sharers, self.split_method, self.env._("tips"))
        service_share = {}
        if policy.service_mode == 'separate':
            service_share = self._split(service, members, policy.service_split_method, self.env._("service charge"))

        total_weight = sum(weight for _share, weight in pool_share.values())
        for member in members:
            share, weight = pool_share.get(member, (0.0, 0.0))
            member.with_context(tip_pool_unlock=True, tip_pool_no_log=True).write({
                'brought_amount': self._round(brought.get(member.employee_id, 0.0)),
                'kept_amount': kept[member],
                'tipout_amount': tipout[member],
                'weight': weight,
                'share_percent': weight * 100.0 / total_weight if total_weight else 0.0,
                'pool_share': share,
                'service_share': service_share.get(member, (0.0, 0.0))[0],
                'in_pool': member in sharers,
            })
        self.write({'card_fee': card_fee, 'net_tips': net_tips})

    def _split(self, amount, members, method, what):
        """Shares of ``amount`` for ``members``: {member: (share, weight)}."""
        weights = [split_weight(method, member.hours, member.points) for member in members]
        if not self._is_zero(amount) and not any(weight > 0 for weight in weights):
            labels = dict(self._fields['split_method']._description_selection(self.env))
            raise UserError(self.env._(
                "%(pool)s: there is nobody to share the %(what)s with by %(method)s. Check the hours, "
                "the roles and their points.", pool=self.name, what=what, method=labels[method].lower()))
        return {
            member: (share, weight)
            for member, share, weight in zip(members, split_amount(amount, weights, self.currency_id), weights)
        }

    def _format(self, amount):
        return formatLang(self.env, amount, currency_obj=self.currency_id)

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_compute(self):
        for pool in self:
            pool._check_open()
            if pool.date_from >= pool.date_to:
                raise UserError(self.env._("%(pool)s: the period must end after it starts.", pool=pool.name))
            if not pool.pos_config_ids:
                raise UserError(self.env._("%(pool)s: choose the points of sale.", pool=pool.name))
            pool._load_pos_sources()
            pool._load_members()
            pool._compute_shares()
            pool.write({'state': 'computed', 'computed_date': fields.Datetime.now()})
        return True

    def action_sign_off(self):
        self._check_manager()
        for pool in self:
            if pool.state != 'computed':
                raise UserError(self.env._("Compute %(pool)s before signing it off.", pool=pool.name))
            pool._check_before_sign_off()
            pool.write({
                'state': 'signed',
                'signed_by_id': self.env.user.id,
                'signed_date': fields.Datetime.now(),
            })
            pool._message_log(body=self.env._(
                "Signed off: %(amount)s to %(count)s people.",
                amount=pool._format(pool.amount_total), count=pool.member_count))
        return True

    def _check_before_sign_off(self):
        self.ensure_one()
        currency = self.currency_id
        problems = []
        if not self.member_ids:
            problems.append(self.env._("Nobody is in the pool."))
        if not self._is_zero(self.adjustment_total):
            problems.append(self.env._(
                "Adjustments must add up to zero, they add up to %(amount)s.",
                amount=self._format(self.adjustment_total)))
        for member in self.member_ids:
            name = member.employee_id.name
            if not currency.is_zero(member.adjustment) and not member.adjustment_reason:
                problems.append(self.env._("%(name)s: give the reason for the adjustment.", name=name))
            if member.missing_check_out and not member.hours_edited:
                problems.append(self.env._(
                    "%(name)s: an attendance has no check-out. Fix it in Attendances and compute again, or "
                    "type the hours.", name=name))
            if float_compare(member.amount_total, 0.0, precision_rounding=currency.rounding) < 0:
                problems.append(self.env._("%(name)s: the amount to pay cannot be negative.", name=name))
        expected = self.net_tips + (self.service_charge if self.policy_id.service_mode != 'exclude' else 0.0)
        if not problems and float_compare(self.amount_total, expected, precision_rounding=currency.rounding):
            problems.append(self.env._(
                "The shares add up to %(shares)s instead of %(expected)s. Compute the pool again.",
                shares=self._format(self.amount_total), expected=self._format(expected)))
        if problems:
            raise UserError("\n".join([self.env._("%(pool)s cannot be signed off:", pool=self.name)] + problems))

    def action_reopen(self):
        self._check_manager()
        for pool in self:
            if pool.state not in ('signed', 'done'):
                continue
            pool._cancel_payout()
            pool.with_context(tip_pool_unlock=True).write({
                'state': 'computed', 'signed_by_id': False, 'signed_date': False})
            pool._message_log(body=self.env._("Reopened."))
        return True

    def action_payout(self):
        self._check_manager()
        for pool in self:
            if pool.state != 'signed':
                raise UserError(self.env._("Sign off %(pool)s before paying it out.", pool=pool.name))
            pool._payout()
        return True

    def _payout(self):
        """Pay out the signed-off shares; overridden by other payout modes."""
        self.ensure_one()
        policy = self.policy_id
        if not policy.payable_account_id or not policy.payout_journal_id:
            raise UserError(self.env._(
                "Set the tips payable account and the journal to pay from on the sharing rule %(rule)s.",
                rule=policy.name))
        journal = policy.payout_journal_id
        if not journal.default_account_id:
            raise UserError(self.env._("Journal %(journal)s has no default account.", journal=journal.name))
        date = fields.Date.context_today(self)
        vals_list = []
        to_pay = self.member_ids.filtered(lambda member: not member.currency_id.is_zero(member.amount_total))
        for member in to_pay:
            partner = member.employee_id.sudo().work_contact_id
            label = self.env._("Tips %(pool)s: %(name)s", pool=self.name, name=member.employee_id.name)
            vals_list.append({
                'move_type': 'entry',
                'journal_id': journal.id,
                'date': date,
                'ref': label,
                'tip_pool_id': self.id,
                'company_id': self.company_id.id,
                'line_ids': [
                    fields.Command.create({
                        'name': label, 'account_id': policy.payable_account_id.id,
                        'partner_id': partner.id, 'debit': member.amount_total,
                    }),
                    fields.Command.create({
                        'name': label, 'account_id': journal.default_account_id.id,
                        'partner_id': partner.id, 'credit': member.amount_total,
                    }),
                ],
            })
        moves = self.env['account.move'].sudo().create(vals_list)
        for member, move in zip(to_pay, moves):
            member.with_context(tip_pool_unlock=True, tip_pool_no_log=True).move_id = move
        self.write({'state': 'done'})
        self._message_log(body=self.env._(
            "%(count)s draft payout entries created.", count=len(moves)))

    def _cancel_payout(self):
        """Undo the payout of a pool that is reopened; refused once paid for real."""
        self.ensure_one()
        moves = self.sudo().move_ids
        if moves.filtered(lambda move: move.state == 'posted'):
            raise UserError(self.env._(
                "%(pool)s has posted payout entries. Reverse them in Accounting before reopening it.",
                pool=self.name))
        self.member_ids.with_context(tip_pool_unlock=True, tip_pool_no_log=True).write({'move_id': False})
        moves.filtered(lambda move: move.state == 'draft').unlink()
        moves.exists().write({'tip_pool_id': False})

    def action_cancel(self):
        for pool in self:
            if pool.state not in OPEN_STATES:
                raise UserError(self.env._(
                    "%(pool)s is signed off: reopen it before cancelling it.", pool=pool.name))
        self.write({'state': 'cancel'})
        return True

    def action_draft(self):
        self.filtered(lambda pool: pool.state in ('cancel', 'computed')).write({'state': 'draft'})
        return True

    def _check_manager(self):
        if not self.env.user.has_group('point_of_sale.group_pos_manager'):
            raise UserError(self.env._("Only Point of Sale managers can sign off, reopen or pay out tip pools."))

    def action_view_moves(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_journal_line')
        action.update({
            'domain': [('tip_pool_id', '=', self.id)],
            'context': {'default_move_type': 'entry'},
        })
        return action

    def action_view_orders(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('point_of_sale.action_pos_pos_form')
        action['domain'] = [('id', 'in', self.source_ids.pos_order_id.ids)]
        action['context'] = {}
        return action

    def action_print_statements(self):
        return self.env.ref('pos_tip_pool.action_report_tip_statement').report_action(self.member_ids)
