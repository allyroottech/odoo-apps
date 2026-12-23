# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import UserError

SOURCE_KINDS = [
    ('card', 'Card Tip'),
    ('cash', 'Cash Tip'),
    ('service', 'Service Charge'),
]
SOURCE_ORIGINS = [
    ('pos', 'Point of Sale'),
    ('manual', 'Added by Hand'),
]


class TipPoolSource(models.Model):
    """Money that goes into a pool: the tip of a POS order or tips added by hand."""

    _name = 'tip.pool.source'
    _description = 'Tip Pool Tip'
    _order = 'date, id'
    _check_company_auto = True

    pool_id = fields.Many2one('tip.pool', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='pool_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='pool_id.currency_id')
    origin = fields.Selection(SOURCE_ORIGINS, required=True, default='manual', readonly=True)
    kind = fields.Selection(SOURCE_KINDS, string="Type", required=True, default='cash')
    name = fields.Char(string="Description", help="Tip jar, card terminal total, private event...")
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    amount = fields.Monetary(required=True)
    pos_order_id = fields.Many2one('pos.order', string="Order", readonly=True, index='btree_not_null')
    employee_id = fields.Many2one(
        'hr.employee', string="Earned By", check_company=True,
        help="Who served the order or declared the tips. Leave empty for tips nobody brought in alone.")

    @api.model_create_multi
    def create(self, vals_list):
        sources = super().create(vals_list)
        if not self.env.context.get('tip_pool_unlock'):
            sources.pool_id._check_open()
            sources._check_manual()
            if not self.env.context.get('tip_pool_defer'):
                sources.pool_id._refresh_after_manual_change()
        return sources

    def _check_manual(self):
        if self.filtered(lambda source: source.origin == 'pos'):
            raise UserError(self.env._(
                "Tips of POS orders come from the orders: change the order, then compute the pool again."))

    def write(self, vals):
        pools = self.pool_id
        if not self.env.context.get('tip_pool_unlock'):
            pools._check_open()
            self._check_manual()
        result = super().write(vals)
        if not self.env.context.get('tip_pool_unlock') and not self.env.context.get('tip_pool_defer'):
            (pools | self.pool_id)._refresh_after_manual_change()
        return result

    def unlink(self):
        pools = self.pool_id
        if not self.env.context.get('tip_pool_unlock'):
            pools._check_open()
            self._check_manual()
        result = super().unlink()
        if not self.env.context.get('tip_pool_unlock') and not self.env.context.get('tip_pool_defer'):
            pools.exists()._refresh_after_manual_change()
        return result
