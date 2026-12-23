# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare, float_is_zero, float_repr


class ShelfUnitPrice(models.Model):
    """A unit labels show unit prices in, such as per kg or per 100 g.

    A product whose net content is in a unit of the same kind (weight, volume,
    length...) gets its unit price in the first matching row of its company.
    """

    _name = 'shelf.unit.price'
    _description = 'Unit Price on Labels'
    _order = 'sequence, id'

    sequence = fields.Integer(default=lambda self: self._default_sequence())
    company_id = fields.Many2one(
        'res.company', index=True, help='Empty: every company without a row of the same kind.')
    uom_id = fields.Many2one('uom.uom', string='Unit', required=True, ondelete='cascade')
    quantity = fields.Float(
        string='Per', default=1.0, required=True, digits='Product Unit of Measure',
        help='Unit prices are shown for this quantity of the unit, for example 100 for "per 100 g".')
    name = fields.Char(string='Shown As', compute='_compute_name')

    @api.model
    def _default_sequence(self):
        last = self.search([], order='sequence desc', limit=1)
        return last.sequence + 1 if last else 0

    @api.depends('uom_id', 'quantity')
    def _compute_name(self):
        for row in self:
            if not row.uom_id:
                row.name = False
            elif float_compare(row.quantity, 1.0, precision_digits=row._get_quantity_digits()):
                row.name = '%s %s' % (float_repr(row.quantity, row._get_quantity_digits()).rstrip('0').rstrip('.'),
                                      row.uom_id.name)
            else:
                row.name = row.uom_id.name

    @api.model
    def _get_quantity_digits(self):
        """Digits quantities are rounded to (decimal accuracy of product quantities)."""
        return self.env['decimal.precision'].precision_get('Product Unit of Measure')

    @api.constrains('quantity')
    def _check_quantity(self):
        for row in self:
            if float_compare(row.quantity, 0.0, precision_digits=row._get_quantity_digits()) <= 0:
                raise ValidationError(self.env._('The quantity of a unit price must be positive.'))

    @api.model
    def _same_kind(self, first, second):
        """Whether quantities can be converted between these two units."""
        return first.category_id == second.category_id

    @api.model
    def _get_unit_price(self, company, net_qty, net_uom, price):
        """Unit price of a product of ``net_qty`` ``net_uom`` sold at ``price``: (unit price, shown as).

        (0, '') when no row of the company matches the unit, or when the pack
        holds exactly the quantity of the row (the unit price is the price).
        """
        digits = self._get_quantity_digits()
        if not net_uom or float_is_zero(net_qty, precision_digits=digits):
            return 0.0, ''
        rows = self.sudo().search([('company_id', 'in', [False, company.id])])
        rows = rows.filtered('company_id') + rows.filtered(lambda row: not row.company_id)
        for row in rows:
            if not self._same_kind(net_uom, row.uom_id):
                continue
            quantity = net_uom._compute_quantity(net_qty, row.uom_id, round=False)
            if float_is_zero(quantity, precision_digits=digits) or not float_compare(
                    quantity, row.quantity, precision_digits=digits):
                return 0.0, ''
            return company.currency_id.round(price * row.quantity / quantity), row.name
        return 0.0, ''

    @api.model
    def _refresh_shop_labels(self, companies=None):
        """Rebuild the labels of the label shops of ``companies`` (all shops when None)."""
        domain = [] if companies is None else [('company_id', 'in', companies.ids)]
        self.env['shelf.label.shop'].sudo().search(domain)._refresh_labels()

    def _get_label_companies(self):
        """Companies whose labels these rows decide (None: rows shared by every company)."""
        return None if not all(self.mapped('company_id')) else self.company_id

    @api.model_create_multi
    def create(self, vals_list):
        rows = super().create(vals_list)
        self._refresh_shop_labels(rows._get_label_companies())
        return rows

    def write(self, vals):
        before = self._get_label_companies()
        res = super().write(vals)
        if {'uom_id', 'quantity', 'company_id', 'sequence'} & set(vals):
            after = self._get_label_companies()
            self._refresh_shop_labels(None if before is None or after is None else before | after)
        return res

    def unlink(self):
        companies = self._get_label_companies()
        res = super().unlink()
        self._refresh_shop_labels(companies)
        return res
