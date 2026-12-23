# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class TipRole(models.Model):
    """The job someone does on the floor, and its weight in the tip pool."""

    _name = 'tip.role'
    _description = 'Tip Role'
    _order = 'sequence, name, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', index=True,
        help="Leave empty to use this role in every company.")
    points = fields.Float(
        default=1.0, digits='Tip Points',
        help="Weight of this role when the pool is shared by role points: a role with 2 points "
             "gets twice the share of a role with 1 point for the same hours.")
    keep_percent = fields.Float(
        string="Keeps of Own Tips (%)", digits='Tip Percentage',
        help="Part of the tips from their own orders that people in this role keep before the "
             "rest goes into the pool. Used by sharing rules that let staff keep part of their tips.")
    employee_ids = fields.One2many('hr.employee', 'tip_role_id', string="Employees")
    employee_count = fields.Integer(compute='_compute_employee_count')

    @api.depends('employee_ids')
    def _compute_employee_count(self):
        counts = dict(self.env['hr.employee'].sudo()._read_group(
            [('tip_role_id', 'in', self.ids)], ['tip_role_id'], ['__count']))
        for role in self:
            role.employee_count = counts.get(role, 0)

    @api.constrains('points', 'keep_percent')
    def _check_values(self):
        for role in self:
            if role.points < 0:
                raise ValidationError(self.env._("The points of role %(role)s cannot be negative.", role=role.name))
            if not 0 <= role.keep_percent <= 100:
                raise ValidationError(self.env._(
                    "Role %(role)s: the part of their own tips staff keep must be between 0 and 100%%.",
                    role=role.name))

    def action_view_employees(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'hr.employee',
            'view_mode': 'list,form',
            'domain': [('tip_role_id', '=', self.id)],
            'context': {'default_tip_role_id': self.id},
        }
