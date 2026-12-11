# -*- coding: utf-8 -*-

from odoo import fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    # Plain (non-relational) flags: they are loaded with the POS configuration
    # without loading the kitchen model in the POS.
    food_waste_enabled = fields.Boolean(
        compute='_compute_food_kitchen',
        help='The POS takes stock from a food cost kitchen: waste can be logged.')
    food_spot_count_size = fields.Integer(
        compute='_compute_food_kitchen',
        help='Number of ingredients counted blind at closing (0: no spot count).')
    food_spot_count_required = fields.Boolean(compute='_compute_food_kitchen')

    def _compute_food_kitchen(self):
        Kitchen = self.env['pos.food.kitchen']
        for config in self:
            kitchen = Kitchen._get_for_config(config)
            config.food_waste_enabled = bool(kitchen)
            config.food_spot_count_size = kitchen.spot_count_size if kitchen else 0
            config.food_spot_count_required = kitchen.spot_count_required if kitchen else False
