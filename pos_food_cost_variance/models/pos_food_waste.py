# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class PosFoodWaste(models.Model):
    """Waste logged from the POS.

    Each record posts standard scrap moves (``stock.move`` with ``is_scrap``)
    from the kitchen. Odoo 20 does not scrap kits, so the waste of a dish is
    exploded with Odoo's own ``mrp.bom.explode`` (the call a sale uses) into one
    scrap move per ingredient: the variance report sees the waste per ingredient.
    """

    _name = 'pos.food.waste'
    _description = 'Food Cost Waste'
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Reference', required=True, readonly=True, copy=False, default=lambda self: _('New'))
    date = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now)
    kitchen_id = fields.Many2one('pos.food.kitchen', required=True, readonly=True, index=True)
    company_id = fields.Many2one(related='kitchen_id.company_id', store=True, index=True)
    session_id = fields.Many2one('pos.session', readonly=True, index='btree_not_null')
    config_id = fields.Many2one(related='session_id.config_id', store=True)
    user_id = fields.Many2one('res.users', 'Logged By', readonly=True, default=lambda self: self.env.user)
    employee_name = fields.Char(
        'Employee Name', readonly=True,
        help='Employee logged in the POS (Odoo Point of Sale HR), recorded by the server.')
    product_id = fields.Many2one('product.product', required=True, readonly=True)
    is_kit = fields.Boolean('Dish (Kit)', readonly=True)
    quantity = fields.Float(required=True, readonly=True, digits='Product Unit')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    reason_ids = fields.Many2many('stock.scrap.reason.tag', string='Reasons', readonly=True)
    note = fields.Char(readonly=True)
    move_ids = fields.One2many('stock.move', 'food_waste_id', string='Scrap Moves', readonly=True)
    value = fields.Monetary(compute='_compute_value', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')

    @api.depends('move_ids.state', 'move_ids.quantity', 'move_ids.uom_id')
    def _compute_value(self):
        for waste in self:
            value = 0.0
            for move in waste.move_ids.filtered(lambda m: m.state == 'done'):
                qty = move.uom_id._compute_quantity(move.quantity, move.product_id.uom_id, round=False)
                value += qty * waste.kitchen_id._get_unit_cost(move.product_id)
            waste.value = value

    @api.model
    def _get_scrap_components(self, product, quantity, bom):
        """Ingredients to scrap for ``quantity`` of ``product``.

        A kit is exploded exactly like ``stock.move.action_explode`` does for a
        sale (same factor, same ``explode`` call, nested kits included): the
        waste deducts what a sale of the same dishes would have deducted.

        :param product: wasted ``product.product``
        :param float quantity: wasted quantity in the product's UoM
        :param bom: kit ``mrp.bom`` of the product (empty if sold as-is)
        :return: list of ``(product, quantity, uom, bom_line)``
        """
        if not bom:
            return [(product, quantity, product.uom_id, self.env['mrp.bom.line'])]
        factor = product.uom_id._compute_quantity(quantity, bom.uom_id) / bom.product_qty
        _boms, lines = bom.sudo().explode(product, factor, picking_type=bom.picking_type_id)
        return [
            (line.product_id, data['qty'], line.uom_id, line)
            for line, data in lines
            if line.product_id.type == 'consu' and not line.uom_id.is_zero(data['qty'])
        ]

    @api.model
    def _estimate_value(self, kitchen, product, quantity):
        """Cost of wasting ``quantity`` of ``product`` before it is scrapped.

        A dish is valued through its recipe (same explosion as the variance
        report), an ingredient at its own cost.

        :return: float, in the kitchen's company currency
        """
        engine = self.env['pos.food.engine']
        if not engine._get_kit_bom(product, kitchen.company_id):
            return quantity * kitchen._get_unit_cost(product)
        return sum(
            part['qty'] * kitchen._get_unit_cost(part['component'])
            for part in engine._explode_recipe(product, quantity, kitchen.company_id)
        )

    @api.model
    def _log(self, kitchen, product, quantity, reasons, note=False, session=False, extra_vals=None):
        """Post the scrap of wasted food from the kitchen and record the waste.

        Callers are responsible for access checks (see
        ``pos.session.food_log_waste``).

        Every scrap move is a standard one, posted with ``_action_scrap`` (even
        when Odoo's stock is short: a kitchen throws away what is physically
        there, whatever the books say).

        :param kitchen: ``pos.food.kitchen``
        :param product: wasted ``product.product`` (a dish kit or an ingredient)
        :param float quantity: wasted quantity in the product's UoM (> 0)
        :param reasons: ``stock.scrap.reason.tag`` records
        :param dict extra_vals: values identifying who logged the waste
            (``employee_name`` with Point of Sale HR)
        :return: created ``pos.food.waste``
        """
        if quantity <= 0 or product.uom_id.is_zero(quantity):
            raise ValidationError(_('The wasted quantity must be positive.'))
        if product.type != 'consu':
            raise ValidationError(_('Only goods can be logged as waste.'))
        bom = self.env['pos.food.engine']._get_kit_bom(product, kitchen.company_id)
        if not bom and not product.is_storable:
            raise ValidationError(_('%s is not tracked in stock: there is nothing to scrap.', product.display_name))
        components = self._get_scrap_components(product, quantity, bom)
        tracked = [comp for comp, _qty, _uom, _line in components if comp.tracking in ('lot', 'serial')]
        if tracked:
            raise ValidationError(_(
                'Products tracked by lot or serial number must be scrapped from Inventory: %s',
                ', '.join(p.display_name for p in tracked)))
        if not components:
            raise ValidationError(_('%s has no ingredient to scrap.', product.display_name))
        waste = self.sudo().create({
            **(extra_vals or {}),
            'kitchen_id': kitchen.id,
            'session_id': session.id if session else False,
            'product_id': product.id,
            'is_kit': bool(bom),
            'quantity': quantity,
            'reason_ids': [fields.Command.set(reasons.ids)],
            'note': note or False,
        })
        moves = self.env['stock.move'].sudo().create([{
            'is_scrap': True,
            'product_id': component.id,
            'uom_id': uom.id,
            'quantity': qty,
            'bom_line_id': bom_line.id,
            'location_id': kitchen.location_id.id,
            'company_id': kitchen.company_id.id,
            'origin': session.name if session else False,
            'scrap_reason_tag_ids': [fields.Command.set(reasons.ids)],
            'food_waste_id': waste.id,
        } for component, qty, uom, bom_line in components])
        # ``_prepare_scrap_move_vals`` works on one move: post them one by one.
        for move in moves:
            move._action_scrap()
        if any(move.state != 'done' for move in moves):
            raise UserError(_('The scrap of %s could not be posted.', product.display_name))
        waste.name = moves[0].reference or waste.name
        return waste
