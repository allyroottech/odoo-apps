# -*- coding: utf-8 -*-

from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    tip_pool_id = fields.Many2one('tip.pool', string="Tip Pool", readonly=True, copy=False, index='btree_not_null')
