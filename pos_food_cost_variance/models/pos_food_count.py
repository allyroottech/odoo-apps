# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_is_zero

# Window used to propose ingredients when loading a count sheet.
LOAD_USAGE_DAYS = 30


class PosFoodCount(models.Model):
    """A physical count of ingredients in a kitchen.

    Validating a count:

    1. records, per ingredient, what Odoo has on hand and the POS usage that is
       not posted to stock yet (snapshots);
    2. sets the stock to *counted + pending POS usage* through Odoo's standard
       inventory adjustment, so the stock is right once the pending POS
       pickings are posted (no double deduction when counting mid-shift);
    3. closes one variance interval per ingredient since its previous count.

    Counted quantities are never shown next to the expected quantity before
    validation (blind count).
    """

    _name = 'pos.food.count'
    _description = 'Food Cost Count'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        'Reference', required=True, readonly=True, copy=False, default=lambda self: _('New'))
    kitchen_id = fields.Many2one(
        'pos.food.kitchen', required=True, index=True, check_company=True, tracking=True,
        domain="[('company_id', '=', company_id)]")
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company, index=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Applied'), ('cancel', 'Cancelled')],
        default='draft', required=True, readonly=True, copy=False, tracking=True, index=True)
    date = fields.Datetime(
        'Count Date', readonly=True, copy=False, index=True,
        help='Moment the count was applied. Usage is split between intervals at this moment.')
    origin = fields.Selection(
        [('backend', 'Back office'), ('pos_closing', 'POS closing spot count')],
        default='backend', required=True, readonly=True, copy=False)
    session_id = fields.Many2one('pos.session', readonly=True, index='btree_not_null', copy=False)
    user_id = fields.Many2one('res.users', 'Counted By', default=lambda self: self.env.user)
    counted_by_name = fields.Char(
        'Counted By (POS)', readonly=True,
        help='Employee logged in the POS when the spot count was submitted (set by the server).')
    note = fields.Text()
    line_ids = fields.One2many('pos.food.count.line', 'count_id', string='Lines', copy=True)
    interval_ids = fields.One2many('pos.food.interval', 'end_count_id', string='Intervals')
    interval_count = fields.Integer(compute='_compute_interval_count')

    # The spot count of a session is drawn once and kept (draft until counted,
    # cancelled when skipped), so the POS can only submit what was requested.
    # A session can only have one closing spot count (partial unique index,
    # created in ``init``: Odoo 18 has no declaration for it).
    def init(self):
        super().init()
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS pos_food_count_session_spot_count_unique
                ON pos_food_count (session_id) WHERE (origin = 'pos_closing')
        """)

    # -------------------------------------------------------------------------
    # ORM
    # -------------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pos.food.count') or _('New')
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_applied(self):
        if any(count.state == 'done' for count in self):
            raise UserError(_('An applied count cannot be deleted: its quantities are in the stock.'))

    def _compute_interval_count(self):
        data = dict(self.env['pos.food.interval']._read_group(
            [('end_count_id', 'in', self.ids)], ['end_count_id'], ['__count']))
        for count in self:
            count.interval_count = data.get(count, 0)

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------
    def action_load_products(self):
        """Add the ingredients of the kitchen that are in stock or were used recently."""
        for count in self:
            if count.state != 'draft':
                raise UserError(_('Only draft counts can be filled.'))
            kitchen = count.kitchen_id
            engine = self.env['pos.food.engine']
            Quant = self.env['stock.quant'].sudo()
            products = Quant.search([
                ('location_id', 'child_of', kitchen.location_id.id), ('quantity', '!=', 0),
            ]).product_id
            date_to = fields.Datetime.now()
            usage = engine._get_theoretical_usage(
                kitchen, None, date_to - timedelta(days=LOAD_USAGE_DAYS), date_to)
            products |= self.env['product.product'].browse(list(usage))
            products = products.filtered(count._is_countable_product) - count.line_ids.product_id
            count.line_ids = [fields.Command.create({'product_id': p.id}) for p in products.sorted('display_name')]
        return True

    def action_validate(self):
        """Apply the count to stock.

        Requires Food Cost / Administrator and, like any inventory adjustment
        in Odoo (``stock.quant._is_inventory_mode``), Inventory / User.
        """
        user = self.env.user
        if not (user.has_group('pos_food_cost_variance.group_food_cost_manager')
                and user.has_group('stock.group_stock_user')):
            raise AccessError(_(
                'Applying a count adjusts the stock: only food cost administrators who are also '
                'Inventory users can do it.'))
        for count in self:
            count._validate()
        return True

    def action_cancel(self):
        if any(count.state != 'draft' for count in self):
            raise UserError(_('Only draft counts can be cancelled.'))
        self.state = 'cancel'

    def action_draft(self):
        if any(count.state != 'cancel' for count in self):
            raise UserError(_('Only cancelled counts can be reset to draft.'))
        self.state = 'draft'

    def action_view_intervals(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pos_food_cost_variance.action_pos_food_interval')
        action['domain'] = [('end_count_id', '=', self.id)]
        action['context'] = {}
        return action

    # -------------------------------------------------------------------------
    # Validation
    # -------------------------------------------------------------------------
    @api.model
    def _is_countable_product(self, product):
        """Ingredients that can be counted: storable, not tracked by lot/serial."""
        return product.type == 'consu' and product.is_storable and product.tracking not in ('lot', 'serial')

    def _lock_kitchen(self):
        """Serialize count validations of a kitchen (row lock until commit)."""
        self.env.cr.execute(
            'SELECT id FROM pos_food_kitchen WHERE id = %s FOR UPDATE', [self.kitchen_id.id])

    def _get_count_date(self):
        """Validation moment, strictly after the last applied count of the kitchen
        (so intervals never overlap or have zero length)."""
        now = fields.Datetime.now()
        last = self.search([
            ('kitchen_id', '=', self.kitchen_id.id), ('state', '=', 'done'), ('id', '!=', self.id),
        ], order='date desc', limit=1)
        if last and last.date >= now:
            now = last.date + timedelta(seconds=1)
        return now

    def _validate(self):
        """Apply the count. Callers are responsible for access checks."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_('Count %s is not a draft.', self.name))
        lines = self.line_ids.filtered('counted')
        if not lines:
            raise UserError(_('Count at least one ingredient before applying %s.', self.name))
        invalid = lines.product_id.filtered(lambda p: not self._is_countable_product(p))
        if invalid:
            raise ValidationError(_(
                'These products cannot be counted here (they must be storable and not tracked '
                'by lot or serial number): %s', ', '.join(invalid.mapped('display_name'))))
        self._lock_kitchen()
        kitchen = self.kitchen_id
        date = self._get_count_date()
        engine = self.env['pos.food.engine']
        products = lines.product_id
        system = engine._get_system_qty(kitchen, products)
        pending = engine._get_pending_usage(kitchen, products, date)

        for line in lines:
            product = line.product_id
            line.write({
                'system_qty': system.get(product.id, 0.0),
                'pending_qty': pending.get(product.id, 0.0),
                'unit_cost': kitchen._get_unit_cost(product),
            })
        (self.line_ids - lines).unlink()
        self._apply_to_stock(lines)
        self.write({'state': 'done', 'date': date})
        # Intervals are system records: nobody creates them by hand.
        self.env['pos.food.interval'].sudo()._create_from_count(self)
        return True

    def _apply_to_stock(self, lines):
        """Set the stock of each counted ingredient to *counted + pending*.

        The difference is applied on the quant at the kitchen location itself
        (no lot, package or owner) with a standard inventory adjustment, so the
        total of the kitchen and all its sub-locations matches the count.
        """
        self.ensure_one()
        location = self.kitchen_id.location_id
        Quant = self.env['stock.quant'].sudo().with_context(inventory_mode=True)
        quants = Quant.browse()
        for line in lines:
            product = line.product_id
            target_total = line.counted_qty + line.pending_qty
            diff = target_total - line.system_qty
            if float_is_zero(diff, precision_rounding=product.uom_id.rounding):
                continue
            quant = Quant._gather(product, location, strict=True)[:1]
            if quant:
                quant.inventory_quantity = quant.quantity + diff
            else:
                quant = Quant.create({
                    'product_id': product.id,
                    'location_id': location.id,
                    'inventory_quantity': diff,
                })
            quants |= quant
        if quants:
            quants.with_context(inventory_name=_('Food cost count %s', self.name))._apply_inventory()


class PosFoodCountLine(models.Model):
    _name = 'pos.food.count.line'
    _description = 'Food Cost Count Line'
    _order = 'count_id, product_id'
    _check_company_auto = True

    count_id = fields.Many2one('pos.food.count', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='count_id.company_id', store=True, index=True)
    state = fields.Selection(related='count_id.state')
    product_id = fields.Many2one(
        'product.product', 'Ingredient', required=True, index=True, check_company=True,
        domain="[('is_storable', '=', True), ('tracking', 'not in', ['lot', 'serial'])]")
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    counted = fields.Boolean(
        'Is Counted', default=False, help='Ticked once the ingredient has been counted (also for a count of 0).')
    counted_qty = fields.Float('Counted', digits='Product Unit of Measure')

    # Snapshots taken when the count is applied
    system_qty = fields.Float('On Hand (Odoo)', digits='Product Unit of Measure', readonly=True)
    pending_qty = fields.Float(
        'Pending POS Usage', digits='Product Unit of Measure', readonly=True,
        help='Usage of paid POS orders not posted to stock yet when the count was applied.')
    expected_qty = fields.Float(
        'Expected', digits='Product Unit of Measure', compute='_compute_difference', store=True,
        help='On hand minus pending POS usage: what should physically be there.')
    difference_qty = fields.Float(
        'Difference', digits='Product Unit of Measure', compute='_compute_difference', store=True)
    unit_cost = fields.Float('Unit Cost', digits='Product Price', readonly=True)
    difference_value = fields.Monetary(compute='_compute_difference', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')

    _sql_constraints = [
        ('product_count_unique', 'unique(count_id, product_id)',
         'An ingredient can only appear once per count.'),
    ]

    @api.depends('system_qty', 'pending_qty', 'counted_qty', 'unit_cost', 'count_id.state')
    def _compute_difference(self):
        for line in self:
            if line.count_id.state != 'done':
                line.expected_qty = line.difference_qty = line.difference_value = 0.0
                continue
            line.expected_qty = line.system_qty - line.pending_qty
            line.difference_qty = line.counted_qty - line.expected_qty
            line.difference_value = line.difference_qty * line.unit_cost

    @api.constrains('counted_qty')
    def _check_counted_qty(self):
        if any(line.counted_qty < 0 for line in self):
            raise ValidationError(_('A counted quantity cannot be negative.'))

    @api.onchange('counted_qty')
    def _onchange_counted_qty(self):
        self.counted = True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'counted_qty' in vals and 'counted' not in vals:
                vals['counted'] = True
        lines = super().create(vals_list)
        lines._check_editable()
        return lines

    def write(self, vals):
        self._check_editable()
        if 'counted_qty' in vals and 'counted' not in vals:
            vals = dict(vals, counted=True)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_applied(self):
        if any(line.count_id.state == 'done' for line in self):
            raise UserError(_('Lines of an applied count cannot be deleted.'))

    def _check_editable(self):
        """Lines of applied or cancelled counts are frozen."""
        if any(line.count_id.state != 'draft' for line in self):
            raise UserError(_('Only lines of draft counts can be changed.'))
