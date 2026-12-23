# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# Product fields shown on a shelf label, or deciding whether a product has one.
TEMPLATE_LABEL_FIELDS = {
    'name', 'list_price', 'taxes_id', 'categ_id', 'type', 'sale_ok', 'available_in_pos',
    'active', 'company_id', 'shelf_mrp', 'shelf_net_qty', 'shelf_net_uom_id',
}
PRODUCT_LABEL_FIELDS = {'barcode', 'lst_price', 'active', 'product_template_attribute_value_ids'}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    shelf_mrp = fields.Monetary(
        string='MRP', currency_field='currency_id',
        help='Maximum Retail Price printed on the pack, taxes included. The POS warns or charges '
             'the MRP when a line costs more, and labels show it.')
    shelf_net_qty = fields.Float(
        string='Net Content', digits='Product Unit of Measure',
        help='Quantity in one unit sold (for example 500 for 500 g). Labels then show the unit price.')
    shelf_net_uom_id = fields.Many2one('uom.uom', string='Net Content Unit')

    @api.constrains('shelf_mrp', 'shelf_net_qty')
    def _check_shelf_values(self):
        for template in self:
            if template.shelf_mrp < 0 or template.shelf_net_qty < 0:
                raise ValidationError(self.env._('MRP and net content cannot be negative.'))

    def write(self, vals):
        # New products get their labels from product.product.create (variants).
        res = super().write(vals)
        if TEMPLATE_LABEL_FIELDS & set(vals):
            self.with_context(active_test=False).product_variant_ids._shelf_refresh_labels()
        return res


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model_create_multi
    def create(self, vals_list):
        products = super().create(vals_list)
        products._shelf_refresh_labels()
        return products

    def write(self, vals):
        res = super().write(vals)
        if PRODUCT_LABEL_FIELDS & set(vals):
            self._shelf_refresh_labels()
        return res

    def _shelf_refresh_labels(self):
        """Bring the labels of these products up to date in every label shop."""
        if not self or self.env.context.get('shelf_no_refresh'):
            return
        shops = self.env['shelf.label.shop'].sudo().search([])
        if shops:
            shops._refresh_labels(products=self.with_context(active_test=False).sudo())
