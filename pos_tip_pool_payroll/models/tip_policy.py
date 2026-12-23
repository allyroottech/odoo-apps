# -*- coding: utf-8 -*-

from odoo import fields, models


class TipPolicy(models.Model):
    _inherit = 'tip.policy'

    payout_mode = fields.Selection(
        selection_add=[('payroll', 'Payslip Inputs')], ondelete={'payroll': 'set default'})
    payslip_input_type_id = fields.Many2one(
        'hr.payslip.input.type', string="Payslip Input",
        default=lambda self: self.env.ref('pos_tip_pool_payroll.input_type_tips', raise_if_not_found=False),
        help="Input added to the payslips. Your salary structure needs a rule that uses its code.")
