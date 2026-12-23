# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_duration
from odoo.tools.misc import formatLang

# Changes to these fields are written in the pool's chatter.
LOGGED_FIELDS = ('hours', 'role_id', 'points', 'adjustment', 'adjustment_reason')
# Fields typed by hand that recompute the shares.
SHARE_FIELDS = {'hours', 'role_id', 'points'}


class TipPoolMember(models.Model):
    """One person's part of a pool, and how it was worked out."""

    _name = 'tip.pool.member'
    _description = 'Tip Share'
    _order = 'pool_id desc, employee_id'
    _rec_name = 'employee_id'
    _check_company_auto = True

    pool_id = fields.Many2one('tip.pool', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='pool_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='pool_id.currency_id')
    pool_state = fields.Selection(related='pool_id.state', string="Pool Status")
    policy_id = fields.Many2one(related='pool_id.policy_id', store=True, index=True)
    date = fields.Date(compute='_compute_date', store=True, index=True)
    date_from = fields.Datetime(related='pool_id.date_from')
    date_to = fields.Datetime(related='pool_id.date_to')
    employee_id = fields.Many2one('hr.employee', required=True, index=True, check_company=True, ondelete='restrict')
    role_id = fields.Many2one('tip.role', string="Role", ondelete='restrict')
    points = fields.Float(digits='Tip Points')
    attendance_hours = fields.Float(string="Hours in Attendances", readonly=True)
    hours = fields.Float()
    hours_edited = fields.Boolean(readonly=True, help="Hours typed by hand: kept when the pool is computed again.")
    role_edited = fields.Boolean(readonly=True, help="Role or points changed by hand for this pool.")
    added_by_hand = fields.Boolean(readonly=True)
    missing_check_out = fields.Boolean(readonly=True)
    in_pool = fields.Boolean(string="Shares the Pool", readonly=True, default=True)
    weight = fields.Float(readonly=True, digits='Tip Points')
    share_percent = fields.Float(string="Share (%)", readonly=True, digits='Tip Percentage')
    brought_amount = fields.Monetary(
        string="Tips From Own Orders", readonly=True, help="After the card fee.")
    kept_amount = fields.Monetary(string="Kept", readonly=True)
    tipout_amount = fields.Monetary(string="Tip-Out", readonly=True)
    pool_share = fields.Monetary(string="Pool Share", readonly=True)
    service_share = fields.Monetary(string="Service Charge", readonly=True)
    adjustment = fields.Monetary()
    adjustment_reason = fields.Char(string="Reason")
    amount_total = fields.Monetary(string="Total", compute='_compute_amount_total', store=True)
    move_id = fields.Many2one('account.move', string="Payout Entry", readonly=True, copy=False, index='btree_not_null')
    warning = fields.Char(compute='_compute_warning')

    @api.depends('pool_id.date_from')
    def _compute_date(self):
        tz = self.pool_id._local_tz()
        for member in self:
            start = member.pool_id.date_from
            member.date = start and fields.Datetime.context_timestamp(member.with_context(tz=tz.zone), start).date()

    @api.depends('kept_amount', 'tipout_amount', 'pool_share', 'service_share', 'adjustment')
    def _compute_amount_total(self):
        for member in self:
            member.amount_total = (member.kept_amount + member.tipout_amount + member.pool_share
                                   + member.service_share + member.adjustment)

    @api.depends('missing_check_out', 'hours_edited', 'role_id', 'hours', 'in_pool', 'pool_id.split_method')
    def _compute_warning(self):
        for member in self:
            warnings = []
            if member.missing_check_out and not member.hours_edited:
                warnings.append(self.env._("Missing check-out"))
            if not member.role_id:
                warnings.append(self.env._("No tip role"))
            if member.in_pool and member.pool_id.split_method in ('hours', 'points_hours') and member.hours <= 0:
                warnings.append(self.env._("No hours"))
            member.warning = ", ".join(warnings)

    @api.constrains('hours', 'points')
    def _check_values(self):
        for member in self:
            if member.hours < 0 or member.points < 0:
                raise UserError(self.env._("Hours and points cannot be negative (%(name)s).",
                                           name=member.employee_id.name))

    @api.onchange('role_id')
    def _onchange_role_id(self):
        self.points = self.role_id.points

    @api.model_create_multi
    def create(self, vals_list):
        unlocked = self.env.context.get('tip_pool_unlock')
        if not unlocked:
            Employee = self.env['hr.employee'].sudo()
            for vals in vals_list:
                vals['added_by_hand'] = True
                vals.setdefault('hours_edited', 'hours' in vals)
                vals.setdefault('role_edited', 'role_id' in vals or 'points' in vals)
                if 'role_id' not in vals:
                    role = Employee.browse(vals.get('employee_id')).tip_role_id
                    vals['role_id'] = role.id
                    vals.setdefault('points', role.points)
                elif 'points' not in vals:
                    vals['points'] = self.env['tip.role'].browse(vals['role_id']).points
        members = super().create(vals_list)
        if not unlocked:
            members.pool_id._check_open()
            for pool, added in members.grouped('pool_id').items():
                pool.with_context(tip_pool_unlock=True).removed_employee_ids -= added.employee_id
            if not self.env.context.get('tip_pool_defer'):
                members.pool_id._compute_shares_if_computed()
        return members

    def write(self, vals):
        unlocked = self.env.context.get('tip_pool_unlock')
        if not unlocked:
            self.check_access('write')
            self.pool_id._check_open()
            if 'hours' in vals:
                vals['hours_edited'] = True
            if 'role_id' in vals or 'points' in vals:
                vals['role_edited'] = True
        logged = [name for name in LOGGED_FIELDS if name in vals]
        before = {member: {name: member[name] for name in logged} for member in self} if logged else {}
        result = super().write(vals)
        if logged and not self.env.context.get('tip_pool_no_log'):
            self._log_changes(before, logged)
        if not unlocked and SHARE_FIELDS & set(vals) and not self.env.context.get('tip_pool_defer'):
            self.pool_id._compute_shares_if_computed()
        return result

    def unlink(self):
        if not self.env.context.get('tip_pool_unlock'):
            pools = self.pool_id
            pools._check_open()
            for pool, members in self.grouped('pool_id').items():
                pool.with_context(tip_pool_unlock=True).removed_employee_ids |= members.employee_id
                pool._message_log(body=self.env._(
                    "Taken out of the pool: %(names)s", names=", ".join(members.employee_id.mapped('name'))))
            result = super().unlink()
            if not self.env.context.get('tip_pool_defer'):
                pools.exists()._compute_shares_if_computed()
            return result
        return super().unlink()

    def _log_changes(self, before, logged):
        labels = {name: self._fields[name].get_description(self.env)['string'] for name in logged}
        for pool, members in self.grouped('pool_id').items():
            lines = []
            for member in members:
                for name in logged:
                    old, new = before[member][name], member[name]
                    if old == new:
                        continue
                    lines.append(self.env._(
                        "%(employee)s, %(field)s: %(old)s → %(new)s",
                        employee=member.employee_id.name, field=labels[name],
                        old=member._display_value(name, old), new=member._display_value(name, new)))
            if lines:
                pool._message_log(body=Markup("<br/>").join(lines))

    def _display_value(self, name, value):
        field = self._fields[name]
        if field.type == 'many2one':
            return value.display_name or "-"
        if field.type == 'monetary':
            return formatLang(self.env, value, currency_obj=self.currency_id)
        if name == 'hours':
            return format_duration(value)
        if field.type == 'float':
            return formatLang(self.env, value, dp='Tip Points')
        return value or "-"

    def action_print_statement(self):
        return self.env.ref('pos_tip_pool.action_report_tip_statement').report_action(self)
