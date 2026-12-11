# -*- coding: utf-8 -*-

from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    food_waste_id = fields.Many2one(
        'pos.food.waste', string='POS Waste', readonly=True, copy=False,
        index='btree_not_null', ondelete='set null',
        help='Waste logged from the POS that posted this scrap.')
