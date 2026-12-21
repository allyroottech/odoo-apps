# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    """Expose the per-POS switch in the Point of Sale settings."""

    _inherit = 'res.config.settings'

    pos_expiry_markdown_enabled = fields.Boolean(
        related='pos_config_id.expiry_markdown_enabled', readonly=False)
