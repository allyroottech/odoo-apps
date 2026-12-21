# -*- coding: utf-8 -*-

import logging
from collections import OrderedDict
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare, float_round

_logger = logging.getLogger(__name__)

GRADE_SELECTION = [
    ('reliable', 'Reliable'),
    ('indicative', 'Indicative'),
    ('insufficient', 'Insufficient data'),
    ('not_separable', 'Cannot be separated'),
]


class PosFoodExplanation(models.Model):
    """Variance Explainer result for one ingredient of one kitchen.

    Splits the unexplained usage of the ingredient into a fixed leakage per day
    and the real quantity used per recipe line (see
    ``tools/variance_estimator.py`` for the statistical model). Only the latest
    run is active; older runs are archived for history.
    """

    _name = 'pos.food.explanation'
    _description = 'Food Cost Variance Explanation'
    _order = 'leakage_value_per_day desc, id desc'
    _rec_name = 'product_id'
    _check_company_auto = True

    active = fields.Boolean(default=True)
    kitchen_id = fields.Many2one('pos.food.kitchen', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='kitchen_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    product_id = fields.Many2one('product.product', 'Ingredient', required=True, index=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    run_date = fields.Datetime(required=True, default=fields.Datetime.now)
    date_from = fields.Datetime('Data From')
    date_to = fields.Datetime('Data To')
    state = fields.Selection(
        [('ok', 'Estimated'), ('insufficient', 'Insufficient data')], required=True, default='ok')
    message = fields.Char()
    confidence_level = fields.Float(digits=(3, 2))
    interval_count = fields.Integer('Intervals Used')
    excluded_count_ids = fields.Many2many(
        'pos.food.count', string='Rejected Counts',
        help='Counts rejected as gross count errors and left out of the analysis: the '
             'two intervals around such a count are merged; for the first or the latest '
             'count, its interval is left out.')
    degrees_of_freedom = fields.Integer()
    sigma_count = fields.Float(
        'Count Error (std)', digits='Product Unit of Measure',
        help='Estimated standard deviation of one count error.')
    sigma_process = fields.Float(
        'Random Loss per Day (std)', digits='Product Unit of Measure',
        help='Estimated standard deviation of random usage per day not explained by the model.')

    leakage_per_day = fields.Float('Fixed Leakage / Day', digits='Product Unit of Measure')
    leakage_ci_low = fields.Float('Leakage Low', digits='Product Unit of Measure')
    leakage_ci_high = fields.Float('Leakage High', digits='Product Unit of Measure')
    leakage_reference = fields.Float(
        'Theoretical / Day', digits='Product Unit of Measure',
        help='Average theoretical usage per day over the analysed intervals.')
    leakage_grade = fields.Selection(GRADE_SELECTION)
    leakage_significant = fields.Boolean(
        help='The confidence interval of the leakage excludes zero.')
    leakage_value_per_day = fields.Monetary('Leakage Value / Day')
    unit_cost = fields.Float(digits='Product Price')
    line_ids = fields.One2many('pos.food.explanation.line', 'explanation_id', string='Recipe Lines')

    # -------------------------------------------------------------------------
    # Run
    # -------------------------------------------------------------------------
    @api.model
    def _cron_run(self):
        self._run_for_kitchens(self.env['pos.food.kitchen'].search([]))
        return True

    @api.model
    def _run_for_kitchens(self, kitchens):
        """Run the explainer for every ingredient of the given kitchens."""
        if not self.env.su and not self.env.user.has_group('pos_food_cost_variance.group_food_cost_manager'):
            raise AccessError(_('Only food cost managers can run the Variance Explainer.'))
        from ..tools import variance_estimator  # noqa: PLC0415 (heavy, imported on use)

        # Results are system records (no manual creation): write them as superuser
        # once the caller has been checked above.
        Explanation = self.sudo()
        for kitchen in kitchens.sudo():
            date_from = fields.Datetime.now() - timedelta(days=kitchen.explainer_window_days)
            intervals = self.env['pos.food.interval'].sudo().search([
                ('kitchen_id', '=', kitchen.id), ('date_end', '>=', date_from),
            ], order='date_end, id')
            by_product = OrderedDict()
            for interval in intervals:
                by_product.setdefault(interval.product_id, self.env['pos.food.interval'])
                by_product[interval.product_id] |= interval
            for product, product_intervals in by_product.items():
                chain = Explanation._latest_chain(product_intervals)
                vals = Explanation._estimate(kitchen, product, chain, variance_estimator)
                Explanation.search([('kitchen_id', '=', kitchen.id), ('product_id', '=', product.id)]).active = False
                Explanation.create(vals)
        return True

    @api.model
    def _latest_chain(self, intervals):
        """Latest run of consecutive intervals (each opens where the previous closed).

        :param intervals: intervals of one ingredient ordered by date
        """
        chain = intervals[-1:]
        for interval in reversed(intervals[:-1]):
            if interval.end_line_id != chain[0].start_line_id:
                break
            chain = interval | chain
        return chain.sorted(lambda i: (i.date_end, i.id))

    @api.model
    def _estimate(self, kitchen, product, chain, estimator):
        """Run the estimator on a chain of intervals and build the record values."""
        keys = OrderedDict()
        for usage in chain.usage_ids.filtered('bom_line_key'):
            keys.setdefault(usage.bom_line_key, usage)
        columns = list(keys)
        rows, y, days = [], [], []
        for interval in chain:
            by_key = {}
            direct = 0.0
            for usage in interval.usage_ids:
                if usage.bom_line_key:
                    by_key[usage.bom_line_key] = by_key.get(usage.bom_line_key, 0.0) + usage.trigger_qty
                else:
                    direct += usage.theoretical_qty
            rows.append([by_key.get(key, 0.0) for key in columns])
            y.append(interval.actual_qty - interval.waste_qty - direct)
            days.append(interval.days)

        confidence = float(kitchen.confidence_level)
        result = estimator.estimate(
            y, days, rows if columns else [[] for _row in y], confidence=confidence,
            min_dof=kitchen.min_degrees_of_freedom)

        total_days = sum(days) or 1.0
        reference = sum(chain.mapped('theoretical_qty')) / total_days
        unit_cost = kitchen._get_unit_cost(product)
        excluded = self.env['pos.food.count']
        for index in result.excluded_counts:
            # -1 is the count opening the first interval, else the count closing interval ``index``.
            excluded |= chain[0].start_count_id if index < 0 else chain[index].end_count_id
        vals = {
            'kitchen_id': kitchen.id,
            'product_id': product.id,
            'date_from': chain[:1].date_start,
            'date_to': chain[-1:].date_end,
            'state': result.status,
            'message': result.message or False,
            'confidence_level': confidence,
            'interval_count': result.n_intervals,
            'excluded_count_ids': [fields.Command.set(excluded.ids)],
            'degrees_of_freedom': result.dof,
            'sigma_count': result.sigma_count or 0.0,
            'sigma_process': result.sigma_process or 0.0,
            'leakage_reference': reference,
            'unit_cost': unit_cost,
        }
        leak = result.leakage
        precision = kitchen.reliable_precision / 100.0
        if result.status == 'ok' and leak['separable']:
            vals.update({
                'leakage_per_day': leak['estimate'],
                'leakage_ci_low': leak['ci_low'],
                'leakage_ci_high': leak['ci_high'],
                'leakage_value_per_day': leak['estimate'] * unit_cost,
                'leakage_significant': leak['ci_low'] > 0 or leak['ci_high'] < 0,
                'leakage_grade': self._grade(leak, reference, precision),
            })
        else:
            vals['leakage_grade'] = 'not_separable' if result.status == 'ok' else 'insufficient'
        line_vals = []
        for key, coef in zip(columns, result.coefficients):
            usage = keys[key]
            line_vals.append(self.env['pos.food.explanation.line']._prepare_vals(
                usage, coef, result.status, precision,
                chain.usage_ids.filtered(lambda u, k=key: u.bom_line_key == k)))
        vals['line_ids'] = [fields.Command.create(v) for v in line_vals]
        return vals

    @api.model
    def _grade(self, coefficient, reference, precision):
        """Reliable when the confidence half-width is within ``precision`` of ``reference``."""
        half = (coefficient['ci_high'] - coefficient['ci_low']) / 2.0
        if reference > 0 and half <= precision * reference:
            return 'reliable'
        return 'indicative'


class PosFoodExplanationLine(models.Model):
    """Real usage of an ingredient per trigger of one recipe line."""

    _name = 'pos.food.explanation.line'
    _description = 'Food Cost Variance Explanation Line'
    _order = 'drift_value desc, id'

    explanation_id = fields.Many2one('pos.food.explanation', required=True, ondelete='cascade', index=True)
    kitchen_id = fields.Many2one(related='explanation_id.kitchen_id', store=True)
    company_id = fields.Many2one(related='explanation_id.company_id', store=True)
    currency_id = fields.Many2one(related='explanation_id.currency_id')
    product_id = fields.Many2one(related='explanation_id.product_id', string='Ingredient', store=True)
    dish_product_id = fields.Many2one('product.product', 'Sold Product')
    bom_id = fields.Many2one('mrp.bom', 'Kit', ondelete='set null')
    bom_line_id = fields.Many2one('mrp.bom.line', 'Recipe Line', ondelete='set null')
    nested = fields.Boolean('Nested Kit', help='The line belongs to a kit used inside the sold product.')
    uom_id = fields.Many2one('uom.uom', 'Recipe Unit')
    sold_qty = fields.Float('Sold', digits='Product Unit of Measure')
    trigger_total = fields.Float(
        'Recipe Units', digits=(16, 6),
        help='Number of recipe units of the kit triggered by the analysed sales.')
    recipe_qty = fields.Float('Recipe Qty', digits=(16, 6), help='Recipe quantity when the analysis ran.')
    estimated_qty = fields.Float('Real Qty', digits=(16, 6), help='Estimated real usage per recipe unit.')
    ci_low = fields.Float('Real Qty Low', digits=(16, 6))
    ci_high = fields.Float('Real Qty High', digits=(16, 6))
    drift_qty = fields.Float('Drift', digits=(16, 6), compute='_compute_drift', store=True)
    drift_pct = fields.Float('Drift (%)', compute='_compute_drift', store=True, aggregator=False)
    drift_value = fields.Monetary(
        'Drift Value', compute='_compute_drift', store=True,
        help='Cost of the drift over the analysed sales (positive: over-portioning).')
    grade = fields.Selection(GRADE_SELECTION, required=True)
    significant = fields.Boolean(help='The confidence interval excludes the recipe quantity.')
    can_apply = fields.Boolean(compute='_compute_can_apply')
    applied = fields.Boolean(readonly=True)
    applied_qty = fields.Float(digits=(16, 6), readonly=True)
    previous_qty = fields.Float(digits=(16, 6), readonly=True)
    applied_by_id = fields.Many2one('res.users', readonly=True)
    applied_date = fields.Datetime(readonly=True)
    reverted = fields.Boolean(readonly=True)

    @api.depends('estimated_qty', 'recipe_qty', 'grade', 'trigger_total', 'explanation_id.unit_cost')
    def _compute_drift(self):
        for line in self:
            if line.grade in ('insufficient', 'not_separable') or not line.uom_id:
                line.drift_qty = line.drift_pct = line.drift_value = 0.0
                continue
            line.drift_qty = line.estimated_qty - line.recipe_qty
            line.drift_pct = 100.0 * line.drift_qty / line.recipe_qty if line.recipe_qty else 0.0
            drift_product_uom = line.uom_id._compute_quantity(
                line.drift_qty, line.product_id.uom_id, round=False)
            line.drift_value = drift_product_uom * line.trigger_total * line.explanation_id.unit_cost

    @api.depends('grade', 'significant', 'nested', 'bom_line_id', 'bom_line_id.product_qty',
                 'bom_line_id.bom_id.type', 'recipe_qty', 'applied')
    @api.depends_context('uid')
    def _compute_can_apply(self):
        """Whether the current user can apply the suggestion now.

        The recipe line is only read here (as superuser, so food cost users
        without Manufacturing rights can open suggestions); writing it in
        :meth:`action_apply` uses the user's own rights.
        """
        user = self.env.user
        allowed = (user.has_group('pos_food_cost_variance.group_food_cost_manager')
                   and user.has_group('mrp.group_mrp_manager'))
        for line in self:
            bom_line = line.bom_line_id.sudo()
            line.can_apply = bool(
                allowed and line.grade == 'reliable' and line.significant and not line.nested
                and not line.applied and bom_line
                and bom_line.bom_id.type == 'phantom'
                and not float_compare(bom_line.product_qty, line.recipe_qty, precision_digits=6))

    @api.model
    def _prepare_vals(self, usage, coefficient, status, precision, usages):
        """Values of an explanation line.

        :param usage: one ``pos.food.interval.usage`` of the recipe line (for its
            dish, BoM and line)
        :param dict coefficient: estimator result for the line (ingredient UoM)
        :param str status: estimator status
        :param float precision: reliable precision as a ratio
        :param usages: all usages of the line in the analysed intervals
        """
        line = usage.bom_line_id
        product = usage.product_id
        uom = line.product_uom_id if line else product.uom_id
        recipe_qty = line.product_qty if line else usage.line_qty_snapshot
        vals = {
            'dish_product_id': usage.dish_product_id.id,
            'bom_id': usage.bom_id.id,
            'bom_line_id': line.id,
            'nested': usage.nested,
            'uom_id': uom.id,
            'sold_qty': sum(usages.mapped('sold_qty')),
            'recipe_qty': recipe_qty,
            'trigger_total': sum(usages.mapped('trigger_qty')),
        }
        if status != 'ok':
            vals['grade'] = 'insufficient'
            return vals
        if not coefficient['separable']:
            vals['grade'] = 'not_separable'
            return vals

        def to_recipe_uom(qty):
            return product.uom_id._compute_quantity(qty, uom, round=False)

        estimate = to_recipe_uom(coefficient['estimate'])
        low, high = sorted((to_recipe_uom(coefficient['ci_low']), to_recipe_uom(coefficient['ci_high'])))
        half = (high - low) / 2.0
        vals.update({
            'estimated_qty': estimate,
            'ci_low': low,
            'ci_high': high,
            'significant': not (low <= recipe_qty <= high),
            'grade': 'reliable' if recipe_qty > 0 and half <= precision * recipe_qty else 'indicative',
        })
        return vals

    # -------------------------------------------------------------------------
    # Recipe correction
    # -------------------------------------------------------------------------
    def _check_manager(self):
        """Recipe corrections write bills of materials: they require Food Cost /
        Administrator and the Odoo right to edit BoMs (Manufacturing /
        Administrator). The BoM line is then written with the user's own
        rights, so record rules and customizations of ``mrp.bom.line`` apply."""
        user = self.env.user
        if not (user.has_group('pos_food_cost_variance.group_food_cost_manager')
                and user.has_group('mrp.group_mrp_manager')):
            raise AccessError(_(
                'Changing a recipe requires the Food Cost Administrator and Manufacturing '
                'Administrator rights.'))

    def _get_rounded_qty(self, qty):
        """Round ``qty`` to the precision of BoM line quantities."""
        digits = self.env['decimal.precision'].precision_get('Product Unit of Measure')
        return float_round(qty, precision_digits=digits)

    def action_apply(self):
        """Set the recipe line quantity to the estimated real usage.

        Only the quantity of that single kit line is written; the previous value
        is kept so the change can be reverted, and both are logged on the BoM.
        """
        self._check_manager()
        for line in self:
            if not line.can_apply:
                raise UserError(_(
                    'This suggestion cannot be applied: it must be reliable and significant, belong '
                    'directly to the sold kit, and the recipe must not have changed since the analysis.'))
            bom_line = line.bom_line_id
            new_qty = line._get_rounded_qty(line.estimated_qty)
            if not float_compare(new_qty, bom_line.product_qty, precision_digits=6):
                raise UserError(_(
                    'The estimated quantity rounds to the current recipe quantity (%s %s). '
                    'Increase the precision of "Product Unit of Measure" or use a smaller unit on the recipe line.',
                    bom_line.product_qty, bom_line.product_uom_id.name))
            previous = bom_line.product_qty
            bom_line.product_qty = new_qty
            line.write({
                'applied': True, 'applied_qty': new_qty, 'previous_qty': previous,
                'applied_by_id': self.env.user.id, 'applied_date': fields.Datetime.now(),
            })
            bom_line.bom_id.message_post(body=Markup(
                '<p>%s</p><ul><li>%s</li><li>%s</li><li>%s</li></ul>') % (
                _('Recipe line updated by the Food Cost Variance Explainer.'),
                _('%(component)s: %(old)s → %(new)s %(uom)s',
                  component=bom_line.product_id.display_name, old=previous, new=new_qty,
                  uom=bom_line.product_uom_id.name),
                _('Estimated real usage %(est)s (%(conf)s%% confidence: %(low)s to %(high)s) over %(n)s count intervals.',
                  est=round(line.estimated_qty, 6), conf=round(line.explanation_id.confidence_level * 100),
                  low=round(line.ci_low, 6), high=round(line.ci_high, 6), n=line.explanation_id.interval_count),
                _('Applied by %s.', self.env.user.name),
            ))
        return True

    def action_revert(self):
        """Restore the recipe quantity that was replaced by :meth:`action_apply`."""
        self._check_manager()
        for line in self:
            bom_line = line.bom_line_id
            if not line.applied or line.reverted or not bom_line:
                raise UserError(_('Only applied suggestions whose recipe line still exists can be reverted.'))
            if float_compare(bom_line.product_qty, line.applied_qty, precision_digits=6):
                raise UserError(_(
                    'The recipe line was changed after the suggestion was applied; revert it manually.'))
            bom_line.product_qty = line.previous_qty
            line.reverted = True
            bom_line.bom_id.message_post(body=_(
                'Recipe line %(component)s reverted to %(qty)s %(uom)s by %(user)s (Food Cost Variance Explainer).',
                component=bom_line.product_id.display_name, qty=line.previous_qty,
                uom=bom_line.product_uom_id.name, user=self.env.user.name))
        return True
