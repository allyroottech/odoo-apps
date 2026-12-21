# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class PosFoodKitchen(models.Model):
    """A stock location whose ingredients are tracked for food cost variance.

    Every POS whose operation type takes stock from this location (or one of
    its sub-locations) consumes from the kitchen.
    """

    _name = 'pos.food.kitchen'
    _description = 'Food Cost Kitchen'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name, id'
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company, index=True)
    location_id = fields.Many2one(
        'stock.location', string='Stock Location', required=True, tracking=True, check_company=True,
        domain="[('usage', '=', 'internal')]",
        help='Ingredients are counted in this location and all its sub-locations.')
    pos_config_ids = fields.Many2many(
        'pos.config', string='Point of Sales', compute='_compute_pos_config_ids',
        help='Points of sale whose operation type takes stock from this kitchen.')
    responsible_id = fields.Many2one(
        'res.users', string='Responsible', default=lambda self: self.env.user, tracking=True,
        domain="[('share', '=', False)]",
        help='Receives an activity when a critical variance is found.')

    # Variance thresholds (unexplained variance in % of theoretical usage)
    warning_threshold = fields.Float(
        'Warning Threshold (%)', default=3.0, tracking=True,
        help='Intervals whose unexplained variance exceeds this percentage of the '
             'theoretical usage are marked as warning.')
    critical_threshold = fields.Float(
        'Critical Threshold (%)', default=8.0, tracking=True,
        help='Intervals above this percentage are critical and notify the responsible.')

    # Spot counts at POS closing
    spot_count_size = fields.Integer(
        'Spot Count Items', default=3, tracking=True,
        help='Number of ingredients the cashier counts blind when closing a session. '
             '0 disables spot counts.')
    spot_count_required = fields.Boolean(
        'Spot Count Required', default=False, tracking=True,
        help='If set, the session cannot be closed without the spot count. Otherwise '
             'the cashier may skip it (the skip is logged).')

    # Waste logged from the POS
    currency_id = fields.Many2one(related='company_id.currency_id')
    waste_max_value = fields.Monetary(
        'Max Waste Value per Entry', tracking=True,
        help='Highest cost one waste entry may have when logged by a cashier. POS managers '
             'are not limited. 0 means no limit.')

    # Variance Explainer
    explainer_window_days = fields.Integer(
        'Analysis Window (days)', default=120, tracking=True,
        help='Only count intervals that ended within this many days are analysed.')
    confidence_level = fields.Selection(
        [('0.90', '90%'), ('0.95', '95%'), ('0.99', '99%')],
        string='Confidence Level', default='0.95', required=True, tracking=True)
    reliable_precision = fields.Float(
        'Reliable Precision (%)', default=10.0, tracking=True,
        help='A result is reliable when the half-width of its confidence interval is at '
             'most this percentage of the recipe quantity (or of the daily usage for leakage).')
    min_degrees_of_freedom = fields.Integer(
        'Minimum Degrees of Freedom', default=5, tracking=True,
        help='Minimal number of count intervals beyond the number of estimated values. '
             'Below this, nothing is reported.')

    count_ids = fields.One2many('pos.food.count', 'kitchen_id', string='Counts')
    interval_ids = fields.One2many('pos.food.interval', 'kitchen_id', string='Intervals')
    count_count = fields.Integer(compute='_compute_statistics')
    critical_count = fields.Integer(compute='_compute_statistics')
    explanation_count = fields.Integer(compute='_compute_statistics')

    _sql_constraints = [
        ('location_company_unique', 'unique(location_id, company_id)',
         'A stock location can only belong to one kitchen.'),
    ]

    # -------------------------------------------------------------------------
    # Computes
    # -------------------------------------------------------------------------
    @api.depends('location_id', 'company_id')
    def _compute_pos_config_ids(self):
        for kitchen in self:
            kitchen.pos_config_ids = kitchen._get_pos_configs()

    def _compute_statistics(self):
        counts = dict(self.env['pos.food.count']._read_group(
            [('kitchen_id', 'in', self.ids)], ['kitchen_id'], ['__count']))
        critical = dict(self.env['pos.food.interval']._read_group(
            [('kitchen_id', 'in', self.ids), ('status', '=', 'critical')], ['kitchen_id'], ['__count']))
        explanations = dict(self.env['pos.food.explanation']._read_group(
            [('kitchen_id', 'in', self.ids)], ['kitchen_id'], ['__count']))
        for kitchen in self:
            kitchen.count_count = counts.get(kitchen, 0)
            kitchen.critical_count = critical.get(kitchen, 0)
            kitchen.explanation_count = explanations.get(kitchen, 0)

    # -------------------------------------------------------------------------
    # Constraints
    # -------------------------------------------------------------------------
    @api.constrains('warning_threshold', 'critical_threshold')
    def _check_thresholds(self):
        for kitchen in self:
            if not 0 < kitchen.warning_threshold < kitchen.critical_threshold:
                raise ValidationError(_(
                    'The warning threshold must be positive and lower than the critical threshold.'))

    @api.constrains('spot_count_size', 'explainer_window_days', 'reliable_precision',
                    'min_degrees_of_freedom', 'waste_max_value')
    def _check_explainer_settings(self):
        for kitchen in self:
            if not 0 <= kitchen.spot_count_size <= 20:
                raise ValidationError(_('Spot count items must be between 0 and 20.'))
            if kitchen.explainer_window_days < 14:
                raise ValidationError(_('The analysis window must be at least 14 days.'))
            if not 0 < kitchen.reliable_precision <= 100:
                raise ValidationError(_('The reliable precision must be between 0 and 100%.'))
            if kitchen.min_degrees_of_freedom < 3:
                raise ValidationError(_('At least 3 degrees of freedom are required.'))
            if kitchen.waste_max_value < 0:
                raise ValidationError(_('The maximal waste value cannot be negative.'))

    @api.constrains('location_id', 'company_id', 'active')
    def _check_location_overlap(self):
        """Kitchens of a company must not share stock (no nested locations),
        otherwise the same usage would be counted twice."""
        for kitchen in self.filtered('active'):
            others = self.search([
                ('id', '!=', kitchen.id), ('company_id', '=', kitchen.company_id.id),
            ])
            path = kitchen.location_id.parent_path
            for other in others:
                other_path = other.location_id.parent_path
                if path.startswith(other_path) or other_path.startswith(path):
                    raise ValidationError(_(
                        'The location of kitchen "%(kitchen)s" overlaps with kitchen "%(other)s". '
                        'Kitchens must use separate stock locations.',
                        kitchen=kitchen.name, other=other.name))

    # -------------------------------------------------------------------------
    # CRUD
    # -------------------------------------------------------------------------
    def write(self, vals):
        """The stock location and the company cannot change once counts are
        applied: the next count would be compared with counts of other stock."""
        moved = self.browse()
        for kitchen in self:
            if (('location_id' in vals and vals['location_id'] != kitchen.location_id.id)
                    or ('company_id' in vals and vals['company_id'] != kitchen.company_id.id)):
                moved |= kitchen
        if moved and self.env['pos.food.count'].sudo().search_count(
                [('kitchen_id', 'in', moved.ids), ('state', '=', 'done')], limit=1):
            raise UserError(_(
                'The stock location and company of a kitchen with applied counts cannot be '
                'changed: new counts would be compared with counts of other stock. Archive '
                'this kitchen and create a new one instead.'))
        return super().write(vals)

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def _get_pos_configs(self):
        """Points of sale consuming from this kitchen.

        :return: ``pos.config`` records (sudo) whose operation type source
            location is the kitchen location or a child of it
        """
        self.ensure_one()
        if not self.location_id:
            return self.env['pos.config']
        return self.env['pos.config'].sudo().with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id),
            ('picking_type_id.default_location_src_id', 'child_of', self.location_id.id),
        ])

    @api.model
    def _get_for_config(self, config):
        """Kitchen a POS consumes from (or an empty recordset).

        Cashiers have no stock access: the POS stock settings are read as superuser.
        """
        config = config.sudo()
        location = config.picking_type_id.default_location_src_id
        if not location:
            return self.browse()
        kitchens = self.sudo().search([
            ('company_id', '=', config.company_id.id),
            ('location_id', 'parent_of', location.id),
        ])
        # Locations cannot overlap, so there is at most one kitchen.
        return kitchens[:1]

    def _get_unit_cost(self, product):
        """Cost of one unit of ``product`` (in its UoM) for this kitchen's company."""
        self.ensure_one()
        return product.with_company(self.company_id).sudo().standard_price

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------
    def action_view_counts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pos_food_cost_variance.action_pos_food_count')
        action['domain'] = [('kitchen_id', '=', self.id)]
        action['context'] = {'default_kitchen_id': self.id}
        return action

    def action_view_intervals(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pos_food_cost_variance.action_pos_food_interval')
        action['domain'] = [('kitchen_id', '=', self.id)]
        action['context'] = {'search_default_filter_critical': 1}
        return action

    def action_view_explanations(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pos_food_cost_variance.action_pos_food_explanation')
        action['domain'] = [('kitchen_id', '=', self.id)]
        return action

    def action_run_explainer(self):
        """Run the Variance Explainer for these kitchens now."""
        self.env['pos.food.explanation']._run_for_kitchens(self)
        if len(self) == 1:
            return self.action_view_explanations()
        return True
