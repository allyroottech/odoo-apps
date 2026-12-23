# -*- coding: utf-8 -*-

from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # HR officers only: like every field of employees outside their public profile. A cashier's
    # session reads employees too (Point of Sale with Employees) and must never load these fields.
    tip_role_id = fields.Many2one(
        'tip.role', string="Tip Role", index='btree_not_null', groups='hr.group_hr_user',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="The job of this person in the tip pools, and its points.")
    tip_share_count = fields.Integer(compute='_compute_tip_share_count', groups='hr.group_hr_user')

    def _compute_tip_share_count(self):
        counts = dict(self.env['tip.pool.member'].sudo()._read_group(
            [('employee_id', 'in', self.ids)], ['employee_id'], ['__count']))
        for employee in self:
            employee.tip_share_count = counts.get(employee, 0)

    def action_view_tip_shares(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pos_tip_pool.action_tip_pool_member_history')
        action['domain'] = [('employee_id', '=', self.id)]
        action['context'] = {'search_default_group_pool': False}
        return action
