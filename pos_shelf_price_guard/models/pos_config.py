# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError

HONOR_RIGHTS = [
    ('all', 'Every Cashier'),
    ('price_control', 'Cashiers Allowed to Change Prices'),
]


class PosConfig(models.Model):
    _inherit = 'pos.config'

    # Not required: while modules load one by one, records of this model can be created before
    # this module is loaded; an empty value means the default.
    shelf_shop_ids = fields.Many2many(
        'shelf.label.shop', 'shelf_label_shop_pos_config_rel', 'config_id', 'shop_id',
        string='Label Shops', readonly=True)
    shelf_honor_rights = fields.Selection(
        HONOR_RIGHTS, string='Charge Shelf Price', default='all',
        help='Who may charge the shelf price or settle a price complaint at this till. '
             '"Cashiers Allowed to Change Prices" follows the "Restrict price modification '
             'to managers" option.')
    shelf_refresh_minutes = fields.Integer(
        string='Shelf Price Refresh (Minutes)', default=60,
        help='How often an open till loads the labels printed and the prices changed since it started. '
             'Empty: the default.')

    @api.constrains('shelf_refresh_minutes')
    def _check_shelf_refresh_minutes(self):
        if any(config.shelf_refresh_minutes < 0 for config in self):
            raise ValidationError(self.env._('The shelf price refresh cannot be negative.'))

    def _get_shelf_shop(self):
        self.ensure_one()
        return self.sudo().shelf_shop_ids.filtered('active')[:1]

    def get_shelf_price_data(self):
        """Shelf prices of this till's label shop and MRPs, as the POS uses them.

        ``labels``: {product id: [shelf price for one unit, [[min quantity, price], ...]]},
        prices as the company shows them on shelves (with or without taxes).
        ``mrp``: {product id: MRP with taxes}.
        """
        self.ensure_one()
        self.check_access('read')
        company = self.company_id
        shop = self._get_shelf_shop()
        labels = {}
        if shop:
            now = fields.Datetime.now()
            for label in self.env['shelf.label'].sudo().search([
                    ('shop_id', '=', shop.id), ('printed_date', '!=', False), ('state', '!=', 'remove')]):
                promise = label._get_shelf_promise(now)
                if promise:
                    labels[str(label.product_id.id)] = [promise[0], [list(tier) for tier in promise[1]]]
        mrp = {}
        if company.shelf_mrp_mode != 'off':
            products = self.env['product.product'].sudo().search([
                ('available_in_pos', '=', True), ('shelf_mrp', '>', 0),
                ('company_id', 'in', [False, company.id])])
            mrp = {str(product.id): product.shelf_mrp for product in products}
        return {
            'enabled': bool(shop) or bool(mrp),
            'shop_id': shop.id,
            'pricelist_id': shop.pricelist_id.id,
            'tax_included': company.shelf_price_tax_included,
            'mrp_mode': company.shelf_mrp_mode,
            'honor_rights': self.shelf_honor_rights,
            'qty_digits': self.env['shelf.unit.price']._get_quantity_digits(),
            'refresh_minutes': self.shelf_refresh_minutes or self._fields['shelf_refresh_minutes'].default(self),
            'bonus': {
                'factor': company.shelf_complaint_bonus_factor,
                'min': company.shelf_complaint_bonus_min,
                'max': company.shelf_complaint_bonus_max,
            },
            'labels': labels,
            'mrp': mrp,
        }
