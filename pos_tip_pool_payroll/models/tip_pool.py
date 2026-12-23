# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields, models
from odoo.exceptions import UserError

# Payslips that still take new inputs.
OPEN_PAYSLIP_STATES = ('draft',)


class TipPool(models.Model):
    _inherit = 'tip.pool'

    payslip_input_count = fields.Integer(compute='_compute_payslip_input_count')

    def _compute_payslip_input_count(self):
        for pool in self:
            pool.payslip_input_count = len(pool.member_ids.payslip_input_id)

    def _payout(self):
        if self.policy_id.payout_mode != 'payroll':
            return super()._payout()
        self.ensure_one()
        rule = self.policy_id.payslip_rule_id
        if not rule:
            raise UserError(self.env._(
                "Choose the salary rule on the sharing rule %(rule)s.", rule=self.policy_id.name))
        # The local day the period ends on decides the payslip.
        last_day = fields.Datetime.context_timestamp(
            self.with_context(tz=self._local_tz().zone), self.date_to - timedelta(seconds=1)).date()
        to_pay = self.member_ids.filtered(
            lambda member: not member.payslip_input_id and not member.currency_id.is_zero(member.amount_total))
        Payslip = self.env['hr.payslip'].sudo()
        # Structures holding the rule, read from the structures: the rule's own list only shows
        # structures of the rule's country.
        structures = self.env['hr.payroll.structure'].sudo().search([('rule_ids', 'in', rule.ids)])
        slips = Payslip.search([
            ('employee_id', 'in', to_pay.employee_id.ids),
            ('struct_id', 'in', structures.ids),
            ('state', 'in', OPEN_PAYSLIP_STATES),
            ('company_id', '=', self.company_id.id),
            ('date_from', '<=', last_day),
            ('date_to', '>=', last_day),
        ], order='date_from desc, id desc')
        slip_by_employee = {}
        for slip in slips:
            slip_by_employee.setdefault(slip.employee_id, slip)
        missing = to_pay.browse()
        name = self.env._("Tips %(pool)s", pool=self.name)
        paid, vals_list = [], []
        for member in to_pay:
            slip = slip_by_employee.get(member.employee_id)
            if not slip:
                missing |= member
                continue
            paid.append(member)
            vals_list.append({
                'payslip_id': slip.id,
                'salary_rule_id': rule.id,
                'name': name,
                'amount': member.amount_total,
            })
        lines = self.env['hr.payslip.input'].sudo().create(vals_list)
        for member, line in zip(paid, lines):
            member.with_context(tip_pool_unlock=True, tip_pool_no_log=True).payslip_input_id = line
        added = to_pay - missing
        if added:
            self._message_log(body=self.env._(
                "Tips added to %(count)s payslips.", count=len(added)))
        if missing:
            self._message_log(body=self.env._(
                "No draft payslip with the rule %(rule)s covering %(day)s yet for: %(names)s. Pay out again "
                "once their payslips exist.", rule=rule.display_name,
                day=fields.Date.to_string(last_day), names=", ".join(missing.employee_id.mapped('name'))))
        else:
            self.write({'state': 'done'})

    def _cancel_payout(self):
        lines = self.sudo().member_ids.payslip_input_id
        if lines.filtered(lambda line: line.payslip_id.state not in OPEN_PAYSLIP_STATES):
            raise UserError(self.env._(
                "%(pool)s is on payslips that are no longer drafts. Correct them in Payroll before reopening it.",
                pool=self.name))
        self.member_ids.with_context(tip_pool_unlock=True, tip_pool_no_log=True).write({'payslip_input_id': False})
        lines.unlink()
        return super()._cancel_payout()

    def action_view_payslips(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Payslips"),
            'res_model': 'hr.payslip',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.member_ids.payslip_input_id.payslip_id.ids)],
        }


class TipPoolMember(models.Model):
    _inherit = 'tip.pool.member'

    payslip_input_id = fields.Many2one('hr.payslip.input', string="Payslip Input", readonly=True, copy=False,
                                       ondelete='set null', index='btree_not_null')
    payslip_id = fields.Many2one(related='payslip_input_id.payslip_id', string="Payslip")
