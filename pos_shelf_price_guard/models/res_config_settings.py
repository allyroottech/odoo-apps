# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    shelf_price_tax_included = fields.Boolean(
        related='company_id.shelf_price_tax_included', readonly=False)
    shelf_max_tiers = fields.Integer(related='company_id.shelf_max_tiers', readonly=False)
    shelf_accuracy_days = fields.Integer(related='company_id.shelf_accuracy_days', readonly=False)
    shelf_mrp_mode = fields.Selection(related='company_id.shelf_mrp_mode', readonly=False)
    shelf_accuracy_target = fields.Float(related='company_id.shelf_accuracy_target', readonly=False)
    shelf_complaint_bonus_factor = fields.Float(
        related='company_id.shelf_complaint_bonus_factor', readonly=False)
    shelf_complaint_bonus_min = fields.Monetary(
        related='company_id.shelf_complaint_bonus_min', readonly=False)
    shelf_complaint_bonus_max = fields.Monetary(
        related='company_id.shelf_complaint_bonus_max', readonly=False)
    pos_shelf_honor_rights = fields.Selection(
        related='pos_config_id.shelf_honor_rights', readonly=False)
    pos_shelf_refresh_minutes = fields.Integer(
        related='pos_config_id.shelf_refresh_minutes', readonly=False)
