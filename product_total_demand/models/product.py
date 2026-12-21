# -*- coding: utf-8 -*-
################################################################################
#
#    AllyRoot Tech
#
#    Copyright (C) 2026-TODAY AllyRoot Tech (info@allyroottech.com).
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import api, fields, models

MAX_BOM_DEPTH = 20
DEFAULT_PERIOD_DAYS = 365
TOTAL_DEMAND_HELP = (
    "Quantity sold in the last 12 months on confirmed sales orders: sold on "
    "its own, plus contained in kits and products with a bill of materials "
    "that were sold."
)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    total_demand_qty = fields.Float(
        string="Total Demand",
        compute='_compute_total_demand_qty',
        digits='Product Unit of Measure',
        help=TOTAL_DEMAND_HELP,
    )

    def _compute_total_demand_qty(self):
        date_to = fields.Date.context_today(self)
        date_from = date_to - timedelta(days=DEFAULT_PERIOD_DAYS)
        for product in self:
            if not product.id:
                product.total_demand_qty = 0.0
                continue
            result = product._get_total_demand(date_from, date_to)
            product.total_demand_qty = result['direct'] + result['indirect']

    # ------------------------------------------------------------------ engine
    def _get_bom_usage(self):
        """Every product that contains this product through bills of
        materials, at any level, with the quantity of this product needed
        per unit of it.

        :return: list of dicts ``{parent, factor, bom, path}``; ``path`` is
            the recordset of products from the direct parent up to ``parent``.
        """
        self.ensure_one()
        Bom = self.env['mrp.bom']
        BomLine = self.env['mrp.bom.line']
        company_id = self.env.company.id
        bom_cache = {}

        def applicable_bom(parent):
            if parent not in bom_cache:
                bom_cache[parent] = Bom._bom_find(parent, company_id=company_id)[parent]
            return bom_cache[parent]

        usages = []
        stack = [(self, 1.0, self.env['product.product'])]
        while stack:
            component, factor, path = stack.pop()
            if len(path) >= MAX_BOM_DEPTH:
                continue
            lines = BomLine.search([('product_id', '=', component.id)])
            for line in lines:
                bom = line.bom_id
                parents = bom.product_id or bom.product_tmpl_id.product_variant_ids
                for parent in parents:
                    if parent == self or parent in path:
                        continue  # cyclic bill of materials
                    if line._skip_bom_line(parent) or applicable_bom(parent) != bom:
                        continue
                    line_qty = line.product_uom_id._compute_quantity(
                        line.product_qty, component.uom_id, round=False)
                    bom_qty = bom.product_uom_id._compute_quantity(
                        bom.product_qty, parent.uom_id, round=False)
                    if not bom_qty:
                        continue
                    parent_factor = factor * line_qty / bom_qty
                    parent_path = path | parent
                    usages.append({
                        'parent': parent, 'factor': parent_factor,
                        'bom': bom, 'path': parent_path,
                    })
                    stack.append((parent, parent_factor, parent_path))
        return usages

    @api.model
    def _get_sold_quantities(self, products, date_from, date_to):
        """Quantity sold per product (in its own unit) on confirmed sales
        orders of the allowed companies, order dates included."""
        if not products:
            return {}
        start = datetime.combine(date_from, time.min)
        stop = datetime.combine(date_to + timedelta(days=1), time.min)
        # sale.report is an SQL view: pending changes must reach the database.
        self.env['sale.order'].flush_model()
        self.env['sale.order.line'].flush_model()
        groups = self.env['sale.report'].sudo()._read_group(
            [
                ('product_id', 'in', products.ids),
                ('state', '=', 'sale'),
                ('date', '>=', start),
                ('date', '<', stop),
                ('company_id', 'in', self.env.companies.ids),
            ],
            ['product_id'],
            ['product_uom_qty:sum'],
        )
        return {product: qty for product, qty in groups}

    def _get_total_demand(self, date_from, date_to):
        """Direct and indirect (bill of materials) demand of this product.

        :return: dict ``{direct, indirect, usages}``; each usage of
            :meth:`_get_bom_usage` gets ``sold_qty`` and ``demand_qty``.
        """
        self.ensure_one()
        usages = self._get_bom_usage()
        parents = self.env['product.product'].browse({u['parent'].id for u in usages})
        sold = self._get_sold_quantities(self | parents, date_from, date_to)
        indirect = 0.0
        for usage in usages:
            usage['sold_qty'] = sold.get(usage['parent'], 0.0)
            usage['demand_qty'] = usage['sold_qty'] * usage['factor']
            indirect += usage['demand_qty']
        return {'direct': sold.get(self, 0.0), 'indirect': indirect, 'usages': usages}

    def action_open_total_demand(self):
        self.ensure_one()
        return self.env['product.demand.analysis']._open_for(self)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    total_demand_qty = fields.Float(
        string="Total Demand",
        compute='_compute_total_demand_qty',
        digits='Product Unit of Measure',
        help=TOTAL_DEMAND_HELP,
    )

    def _compute_total_demand_qty(self):
        totals = defaultdict(float)
        variants = self.product_variant_ids
        for variant, qty in zip(variants, variants.mapped('total_demand_qty')):
            totals[variant.product_tmpl_id] += qty
        for template in self:
            template.total_demand_qty = totals[template]

    def action_open_total_demand(self):
        self.ensure_one()
        return self.env['product.demand.analysis']._open_for(self.product_variant_ids)
