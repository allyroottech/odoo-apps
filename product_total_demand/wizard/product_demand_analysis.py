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

from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.product import DEFAULT_PERIOD_DAYS


class ProductDemandAnalysis(models.TransientModel):
    _name = 'product.demand.analysis'
    _description = "Total Product Demand"

    product_ids = fields.Many2many(
        'product.product', string="Products", required=True, readonly=True)
    product_tmpl_id = fields.Many2one(
        'product.template', string="Product", compute='_compute_product_tmpl_id')
    uom_id = fields.Many2one('uom.uom', string="Unit", compute='_compute_product_tmpl_id')
    period = fields.Selection(
        [('30', "Last 30 days"), ('90', "Last 90 days"), ('365', "Last 12 months"), ('custom', "Custom")],
        required=True, default='365')
    date_from = fields.Date(
        string="From", required=True,
        default=lambda self: fields.Date.context_today(self) - timedelta(days=DEFAULT_PERIOD_DAYS))
    date_to = fields.Date(
        string="To", required=True, default=fields.Date.context_today)
    needs_recompute = fields.Boolean(
        help="The period changed since the figures were computed.")
    line_ids = fields.One2many(
        'product.demand.analysis.line', 'analysis_id', string="Demand", readonly=True)
    direct_qty = fields.Float(string="Sold Directly", digits='Product Unit of Measure', readonly=True)
    indirect_qty = fields.Float(
        string="Sold in Kits / BoMs", digits='Product Unit of Measure', readonly=True)
    total_qty = fields.Float(string="Total Demand", digits='Product Unit of Measure', readonly=True)

    @api.depends('product_tmpl_id')
    def _compute_display_name(self):
        for analysis in self:
            analysis.display_name = self.env._(
                "Total Demand: %(product)s", product=analysis.product_tmpl_id.display_name or '')

    @api.depends('product_ids')
    def _compute_product_tmpl_id(self):
        for analysis in self:
            analysis.product_tmpl_id = analysis.product_ids.product_tmpl_id[:1]
            analysis.uom_id = analysis.product_ids.uom_id[:1]

    @api.model
    def _open_for(self, products):
        analysis = self.create({'product_ids': [(6, 0, products.ids)]})
        analysis._compute_demand()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Total Demand: %(product)s", product=analysis.product_tmpl_id.display_name),
            'res_model': self._name,
            'res_id': analysis.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_refresh(self):
        self._compute_demand()
        return True

    # The figures are computed on the server only (Recompute), never in an
    # onchange: lines built in an onchange are unsaved rows, and their
    # "Sales" button would act on a row that no longer exists after saving.
    @api.onchange('period')
    def _onchange_period(self):
        if self.period and self.period != 'custom':
            self.date_to = fields.Date.context_today(self)
            self.date_from = self.date_to - timedelta(days=int(self.period))

    @api.onchange('date_from', 'date_to')
    def _onchange_dates(self):
        if not (self.date_from and self.date_to):
            return None
        if self.period != 'custom' and (
                self.date_to != fields.Date.context_today(self)
                or (self.date_to - self.date_from).days != int(self.period)):
            self.period = 'custom'
        if self._origin and (self.date_from, self.date_to) != (self._origin.date_from, self._origin.date_to):
            self.needs_recompute = True
        if self.date_from > self.date_to:
            return {'warning': {
                'title': self.env._("Check the period"),
                'message': self.env._("The start date must be before the end date."),
            }}
        return None

    def _compute_demand(self):
        for analysis in self:
            if analysis.date_from > analysis.date_to:
                raise UserError(self.env._("The start date must be before the end date."))
            analysis.write(dict(analysis._demand_values(), needs_recompute=False))

    def _demand_values(self):
        self.ensure_one()
        lines = [(5, 0, 0)]
        direct = indirect = 0.0
        for product in self.product_ids:
            result = product._get_total_demand(self.date_from, self.date_to)
            direct += result['direct']
            indirect += result['indirect']
            if result['direct']:
                lines.append((0, 0, {
                    'source': 'direct',
                    'product_id': product.id,
                    'sold_product_id': product.id,
                    'sold_qty': result['direct'],
                    'factor': 1.0,
                    'demand_qty': result['direct'],
                }))
            for usage in result['usages']:
                if not usage['demand_qty']:
                    continue
                lines.append((0, 0, {
                    'source': 'bom',
                    'product_id': product.id,
                    'sold_product_id': usage['parent'].id,
                    'bom_id': usage['bom'].id,
                    'path': ' › '.join(usage['path'].mapped('display_name')),
                    'level': len(usage['path']),
                    'sold_qty': usage['sold_qty'],
                    'factor': usage['factor'],
                    'demand_qty': usage['demand_qty'],
                }))
        return {
            'line_ids': lines,
            'direct_qty': direct,
            'indirect_qty': indirect,
            'total_qty': direct + indirect,
        }


class ProductDemandAnalysisLine(models.TransientModel):
    _name = 'product.demand.analysis.line'
    _description = "Total Product Demand Line"
    _order = 'demand_qty desc, id'

    analysis_id = fields.Many2one('product.demand.analysis', required=True, ondelete='cascade')
    source = fields.Selection(
        [('direct', "Sold Directly"), ('bom', "In Kit / BoM")], required=True)
    product_id = fields.Many2one('product.product', required=True)
    sold_product_id = fields.Many2one('product.product', required=True)
    bom_id = fields.Many2one('mrp.bom', string="Bill of Materials")
    bom_type = fields.Selection(related='bom_id.type', string="BoM Type")
    path = fields.Char(string="Contained In")
    level = fields.Integer()
    sold_qty = fields.Float(string="Qty Sold", digits='Product Unit of Measure')
    sold_uom_id = fields.Many2one(related='sold_product_id.uom_id', string="Sold Unit")
    factor = fields.Float(string="Qty per Unit Sold", digits='Product Unit of Measure')
    demand_qty = fields.Float(digits='Product Unit of Measure')
    uom_id = fields.Many2one(related='product_id.uom_id', string="Unit")

    def action_open_sales(self):
        self.ensure_one()
        analysis = self.analysis_id
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Sales of %(product)s", product=self.sold_product_id.display_name),
            'res_model': 'sale.report',
            'view_mode': 'list,pivot',
            'domain': [
                ('product_id', '=', self.sold_product_id.id),
                ('state', '=', 'sale'),
                ('date', '>=', datetime.combine(analysis.date_from, time.min)),
                ('date', '<', datetime.combine(analysis.date_to + timedelta(days=1), time.min)),
            ],
        }
