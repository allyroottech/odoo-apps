# -*- coding: utf-8 -*-

from odoo import fields, models


class TipPolicy(models.Model):
    _inherit = 'tip.policy'

    payout_mode = fields.Selection(
        selection_add=[('payroll', 'Payslip Inputs')], ondelete={'payroll': 'set default'})
    payslip_rule_id = fields.Many2one(
        'hr.salary.rule', string="Salary Rule",
        domain="['|', '|', ('condition_select', '=', 'property_input'), ('amount_select', '=', 'property_input'), "
               "('input_usage_payslip', '=', True)]",
        help="Salary rule that takes the tips as its input value on the payslips. It must belong to the "
             "structure of the payslips.")
