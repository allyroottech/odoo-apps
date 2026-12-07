# -*- coding: utf-8 -*-

from odoo import fields, models


class PosTenderCorrection(models.Model):
    _name = 'pos.tender.correction'
    _description = 'POS Tender Correction'
    _order = 'create_date desc, id desc'

    session_id = fields.Many2one('pos.session', string='Session', required=True, index=True, ondelete='cascade')
    config_id = fields.Many2one(related='session_id.config_id', string='Point of Sale', store=True)
    order_id = fields.Many2one('pos.order', string='Order', required=True, index=True, ondelete='cascade')
    payment_id = fields.Many2one('pos.payment', string='Payment', ondelete='set null')
    amount = fields.Monetary(string='Amount', required=True, currency_field='currency_id')
    currency_id = fields.Many2one(related='session_id.currency_id', store=True)
    company_id = fields.Many2one(related='session_id.company_id', store=True)
    old_payment_method_id = fields.Many2one('pos.payment.method', string='Recorded As', required=True)
    new_payment_method_id = fields.Many2one('pos.payment.method', string='Corrected To', required=True)
    cashier_id = fields.Many2one('res.users', string='Order Cashier',
                                 help="User responsible for the order on which the payment was recorded.")
    corrected_by_id = fields.Many2one('res.users', string='Corrected By', required=True,
                                      default=lambda self: self.env.user)
    reason = fields.Char(string='Reason')
    payment_date = fields.Datetime(string='Payment Date')
