# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_is_zero


class PosFoodWaste(models.Model):
    """Waste logged from the POS.

    Each record posts one standard scrap of the wasted product from the
    kitchen. Scrapping a kit (a dish) is exploded into its ingredients by Odoo
    itself, exactly like a sale, so the variance report sees the waste per
    ingredient.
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
    quantity = fields.Float(required=True, readonly=True, digits='Product Unit of Measure')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    reason_ids = fields.Many2many('stock.scrap.reason.tag', string='Reasons', readonly=True)
    note = fields.Char(readonly=True)
    scrap_id = fields.Many2one('stock.scrap', readonly=True)
    value = fields.Monetary(compute='_compute_value', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')

    @api.depends('scrap_id.move_ids.state', 'scrap_id.move_ids.quantity')
    def _compute_value(self):
        for waste in self:
            value = 0.0
            for move in waste.scrap_id.move_ids.filtered(lambda m: m.state == 'done'):
                qty = move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id, round=False)
                value += qty * waste.kitchen_id._get_unit_cost(move.product_id)
            waste.value = value

    @api.model
    def _get_tracked_components(self, product, quantity, bom):
        """Products of the scrap that are tracked by lot or serial number.

        The scrap of a kit is exploded by Odoo (``mrp.bom.explode``, the call
        used here, read-only) and a tracked ingredient would need a lot: such
        waste must be scrapped from Inventory.

        :return: ``product.product`` records
        """
        if not bom:
            products = product
        else:
            factor = product.uom_id._compute_quantity(quantity, bom.product_uom_id) / bom.product_qty
            _boms, lines = bom.sudo().explode(product, factor, picking_type=bom.picking_type_id)
            products = self.env['product.product'].union(*(line.product_id for line, _data in lines))
        return products.filtered(lambda p: p.tracking in ('lot', 'serial'))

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
        """Post a scrap from the kitchen and record the waste.

        Callers are responsible for access checks (see
        ``pos.session.food_log_waste``).

        :param kitchen: ``pos.food.kitchen``
        :param product: wasted ``product.product`` (a dish kit or an ingredient)
        :param float quantity: wasted quantity in the product's UoM (> 0)
        :param reasons: ``stock.scrap.reason.tag`` records
        :param dict extra_vals: values identifying who logged the waste
            (``employee_name`` with Point of Sale HR)
        :return: created ``pos.food.waste``
        """
        if quantity <= 0 or float_is_zero(quantity, precision_rounding=product.uom_id.rounding):
            raise ValidationError(_('The wasted quantity must be positive.'))
        if product.type != 'consu':
            raise ValidationError(_('Only goods can be logged as waste.'))
        bom = self.env['pos.food.engine']._get_kit_bom(product, kitchen.company_id)
        if not bom and not product.is_storable:
            raise ValidationError(_('%s is not tracked in stock: there is nothing to scrap.', product.display_name))
        tracked = self._get_tracked_components(product, quantity, bom)
        if tracked:
            raise ValidationError(_(
                'Products tracked by lot or serial number must be scrapped from Inventory: %s',
                ', '.join(p.display_name for p in tracked)))
        is_kit = bool(bom)
        scrap = self.env['stock.scrap'].sudo().create({
            'product_id': product.id,
            'product_uom_id': product.uom_id.id,
            'scrap_qty': quantity,
            'location_id': kitchen.location_id.id,
            'company_id': kitchen.company_id.id,
            'origin': session.name if session else False,
            'scrap_reason_tag_ids': [fields.Command.set(reasons.ids)],
        })
        # ``do_scrap`` posts the scrap even when Odoo's stock is short: a kitchen
        # throws away what is physically there, whatever the books say.
        scrap.do_scrap()
        if scrap.state != 'done':
            raise UserError(_('The scrap of %s could not be posted.', product.display_name))
        return self.sudo().create({
            **(extra_vals or {}),
            'name': scrap.name,
            'kitchen_id': kitchen.id,
            'session_id': session.id if session else False,
            'product_id': product.id,
            'is_kit': is_kit,
            'quantity': quantity,
            'reason_ids': [fields.Command.set(reasons.ids)],
            'note': note or False,
            'scrap_id': scrap.id,
        })
