# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import api, models

# Maximal depth of nested kits. Odoo forbids recursive BoMs; this is only a
# safety net against corrupted data.
MAX_KIT_DEPTH = 50
# POS order states whose lines consume stock.
CONSUMING_ORDER_STATES = ('paid', 'done')
# Picking states that will still move stock.
OPEN_PICKING_STATES = ('draft', 'waiting', 'confirmed', 'assigned')


class PosFoodEngine(models.AbstractModel):
    """Read-only computations shared by counts, intervals and the explainer.

    Nothing in this model writes stock, BoMs or POS data. All quantities are
    returned in the unit of measure of the product they belong to.
    """

    _name = 'pos.food.engine'
    _description = 'Food Cost Variance Engine'

    # -------------------------------------------------------------------------
    # Recipes
    # -------------------------------------------------------------------------
    @api.model
    def _get_kit_bom(self, product, company, picking_type=False, cache=None):
        """Return the kit (phantom) BoM Odoo would use for ``product``.

        Uses the exact lookup of ``stock.move._action_explode`` so the result is
        the recipe Odoo deducts from stock.

        :param product: ``product.product`` record
        :param company: ``res.company`` record (or empty)
        :param picking_type: ``stock.picking.type`` used to filter BoMs (nested kits)
        :param dict cache: optional cache ``{(product_id, company_id, picking_type_id): bom}``
        :return: ``mrp.bom`` record (possibly empty)
        """
        key = (product.id, company.id, picking_type.id if picking_type else False)
        if cache is not None and key in cache:
            return cache[key]
        bom = self.env['mrp.bom'].sudo()._bom_find(
            product, picking_type=picking_type or None, company_id=company.id, bom_type='phantom',
        )[product]
        if cache is not None:
            cache[key] = bom
        return bom

    @api.model
    def _explode_recipe(self, product, quantity, company, never_attribute_values=None, cache=None):
        """Explode ``quantity`` of ``product`` into the ingredients it consumes.

        Mirrors ``mrp.bom.explode`` (same BoM lookup, same attribute filtering,
        same unit conversions, same handling of nested kits) but **without
        rounding**: the result is the physical recipe quantity, not the rounded
        quantity of a stock move.

        :param product: sold ``product.product``
        :param float quantity: quantity sold, in the product's unit of measure
            (negative for refunds)
        :param company: company of the sale
        :param never_attribute_values: ``product.template.attribute.value`` of
            ``no_variant`` attributes selected on the sale line
        :param dict cache: BoM lookup cache shared between calls
        :return: list of dicts with keys

            * ``component``: ingredient ``product.product``
            * ``qty``: quantity of the ingredient, in its unit of measure
            * ``bom_line``: ``mrp.bom.line`` that consumed it (empty for direct sales)
            * ``bom``: kit BoM the line belongs to (empty for direct sales)
            * ``triggers``: number of BoM units of ``bom`` that triggered the line
              (for direct sales: the quantity itself)
            * ``nested``: True when the line belongs to a nested kit
        """
        never_attribute_values = never_attribute_values or self.env['product.template.attribute.value']
        root_bom = self._get_kit_bom(product, company, cache=cache)
        if not root_bom:
            return [{
                'component': product, 'qty': quantity, 'bom_line': self.env['mrp.bom.line'],
                'bom': self.env['mrp.bom'], 'triggers': quantity, 'nested': False,
            }]
        factor = product.uom_id._compute_quantity(
            quantity, root_bom.product_uom_id, round=False) / root_bom.product_qty
        # Same picking type / company as ``mrp.bom.explode`` when it preloads nested kits.
        picking_type = root_bom.picking_type_id
        bom_company = root_bom.company_id
        result = []
        # Depth-first, same order as Odoo: (line, product owning the line, BoM units, depth)
        stack = [(line, product, factor, 0) for line in root_bom.bom_line_ids]
        while stack:
            line, owner_product, bom_units, depth = stack.pop(0)
            if line._skip_bom_line(owner_product, never_attribute_values):
                continue
            line_qty = bom_units * line.product_qty
            sub_bom = self._get_kit_bom(line.product_id, bom_company, picking_type, cache=cache)
            if sub_bom and depth < MAX_KIT_DEPTH:
                sub_units = line.product_uom_id._compute_quantity(
                    line_qty / sub_bom.product_qty, sub_bom.product_uom_id, round=False)
                stack = [(sub_line, line.product_id, sub_units, depth + 1)
                         for sub_line in sub_bom.bom_line_ids] + stack
                continue
            result.append({
                'component': line.product_id,
                'qty': line.product_uom_id._compute_quantity(
                    line_qty, line.product_id.uom_id, round=False),
                'bom_line': line,
                'bom': line.bom_id,
                'triggers': bom_units,
                'nested': depth > 0,
            })
        return result

    # -------------------------------------------------------------------------
    # POS sales
    # -------------------------------------------------------------------------
    @api.model
    def _no_variant_values(self, line):
        """``no_variant`` attribute values of a POS line, as Odoo passes them to kit moves."""
        return line.attribute_value_ids.filtered(lambda a: a.attribute_id.create_variant == 'no_variant')

    @api.model
    def _consuming_lines_domain(self, configs):
        """Domain of POS order lines that consume stock of the given POS configs.

        Orders delivered later (``shipping_date``) are excluded: their stock is
        moved by a regular delivery, which is counted as an ordinary stock flow.
        """
        return [
            ('order_id.config_id', 'in', configs.ids),
            ('order_id.state', 'in', CONSUMING_ORDER_STATES),
            ('order_id.shipping_date', '=', False),
            ('product_id.type', '=', 'consu'),
            ('qty', '!=', 0),
        ]

    @api.model
    def _aggregate_usage(self, lines, products=None):
        """Explode POS lines and aggregate the ingredient usage.

        Lines are first grouped by (product, no-variant values, company); the
        unrounded explosion is linear in the quantity, so one explosion per
        group gives exactly the sum of the per-line explosions.

        :param lines: ``pos.order.line`` records
        :param products: optional ``product.product`` records to keep
        :return: ``{component_id: {'qty': float, 'usages': {key: usage_dict}}}``
            where ``key`` is ``(dish_id, bom_line_id or False)`` and ``usage_dict``
            holds ``dish``, ``bom``, ``bom_line``, ``sold_qty``, ``triggers``,
            ``qty`` and ``nested``.
        """
        keep_ids = set(products.ids) if products is not None else None
        groups = defaultdict(float)
        records = {}
        for line in lines:
            never_values = self._no_variant_values(line)
            key = (line.product_id.id, tuple(sorted(never_values.ids)), line.order_id.company_id.id)
            groups[key] += line.qty
            records.setdefault(key, (line.product_id, never_values, line.order_id.company_id))
        cache = {}
        result = defaultdict(lambda: {'qty': 0.0, 'usages': {}})
        for key, quantity in groups.items():
            if not quantity:
                continue
            dish, never_values, company = records[key]
            counted_sales = set()
            for part in self._explode_recipe(dish, quantity, company, never_values, cache=cache):
                component = part['component']
                if keep_ids is not None and component.id not in keep_ids:
                    continue
                entry = result[component.id]
                entry['qty'] += part['qty']
                usage_key = (dish.id, part['bom_line'].id or False)
                usage = entry['usages'].setdefault(usage_key, {
                    'dish': dish, 'bom': part['bom'], 'bom_line': part['bom_line'],
                    'nested': part['nested'], 'sold_qty': 0.0, 'triggers': 0.0, 'qty': 0.0,
                })
                # A nested kit used twice reaches the same line twice: count the sale once.
                if (component.id, usage_key) not in counted_sales:
                    counted_sales.add((component.id, usage_key))
                    usage['sold_qty'] += quantity
                usage['triggers'] += part['triggers']
                usage['qty'] += part['qty']
        return result

    @api.model
    def _get_theoretical_usage(self, kitchen, products, date_from, date_to):
        """Recipe usage of POS sales with ``date_from < date_order <= date_to``.

        :param products: ingredients to keep, or ``None`` for all of them
        :return: see :meth:`_aggregate_usage`
        """
        configs = kitchen._get_pos_configs()
        if not configs or (products is not None and not products):
            return {}
        domain = self._consuming_lines_domain(configs) + [('order_id.date_order', '<=', date_to)]
        if date_from:
            domain.append(('order_id.date_order', '>', date_from))
        lines = self.env['pos.order.line'].sudo().search(domain)
        return self._aggregate_usage(lines, products)

    @api.model
    def _is_order_pending(self, order):
        """Whether the stock usage of a paid POS order is not posted yet.

        * Orders with their own pickings (real-time mode, or forced real-time):
          pending while one of them is neither done nor cancelled.
        * Orders posted at session closing: pending while the session is not
          closed, or while one of its closing pickings is not done.
        """
        if order.picking_ids:
            return any(p.state not in ('done', 'cancel') for p in order.picking_ids)
        session = order.session_id
        if not session.update_stock_at_closing:
            return False
        if session.state != 'closed':
            return True
        closing_pickings = session.picking_ids.filtered(lambda p: not p.pos_order_id)
        return any(p.state not in ('done', 'cancel') for p in closing_pickings)

    @api.model
    def _get_pending_usage(self, kitchen, products, date_to):
        """Usage of POS orders paid up to ``date_to`` that is not in stock yet.

        This is what Odoo will still deduct from the kitchen once the pending
        pickings are created/validated. Adding it back when a count is applied
        keeps the stock right after those pickings arrive.

        :return: ``{product_id: qty}``
        """
        configs = kitchen._get_pos_configs()
        if not configs or not products:
            return {}
        Order = self.env['pos.order'].sudo()
        base = [
            ('config_id', 'in', configs.ids),
            ('state', 'in', CONSUMING_ORDER_STATES),
            ('shipping_date', '=', False),
            ('date_order', '<=', date_to),
        ]
        # Superset of the pending orders (positive operators only, so the
        # x2many semantics are unambiguous); the exact rule is applied below.
        candidates = Order.search(base + [
            '|', '|',
            ('picking_ids.state', 'in', OPEN_PICKING_STATES),
            ('session_id.state', '!=', 'closed'),
            ('session_id.picking_ids.state', 'in', OPEN_PICKING_STATES),
        ])
        pending_orders = candidates.filtered(self._is_order_pending)
        lines = pending_orders.lines.filtered(lambda l: l.product_id.type == 'consu' and l.qty)
        usage = self._aggregate_usage(lines, products)
        return {product_id: data['qty'] for product_id, data in usage.items()}

    # -------------------------------------------------------------------------
    # Stock
    # -------------------------------------------------------------------------
    @api.model
    def _in_location(self, location, root):
        """Whether ``location`` is ``root`` or one of its children."""
        return bool(location) and location.parent_path.startswith(root.parent_path)

    @api.model
    def _is_pos_move(self, move):
        """Whether a stock move is the POS consumption of an order (already
        covered by the theoretical usage computed from the orders)."""
        picking = move.picking_id
        if not picking:
            return False
        if picking.pos_order_id:
            return not picking.pos_order_id.shipping_date
        return bool(picking.pos_session_id)

    @api.model
    def _is_waste_move(self, move):
        """Whether a done stock move is a scrap."""
        return bool(move.scrap_id)

    @api.model
    def _get_stock_flows(self, kitchen, products, date_from, date_to):
        """Stock moved in and out of the kitchen, except POS sales and inventory
        adjustments, with ``date_from < date <= date_to``.

        :return: ``{product_id: {'in': qty, 'out': qty, 'waste': qty}}``
        """
        result = defaultdict(lambda: {'in': 0.0, 'out': 0.0, 'waste': 0.0})
        if not products:
            return result
        root = kitchen.location_id
        domain = [
            ('state', '=', 'done'),
            ('product_id', 'in', products.ids),
            ('is_inventory', '=', False),
            ('date', '<=', date_to),
            '|', ('location_id', 'child_of', root.id), ('location_dest_id', 'child_of', root.id),
        ]
        if date_from:
            domain.append(('date', '>', date_from))
        for move in self.env['stock.move'].sudo().search(domain):
            inside_src = self._in_location(move.location_id, root)
            inside_dest = self._in_location(move.location_dest_id, root)
            if inside_src == inside_dest or self._is_pos_move(move):
                continue
            qty = move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id, round=False)
            flows = result[move.product_id.id]
            if inside_src and self._is_waste_move(move):
                flows['waste'] += qty
            elif inside_src:
                flows['out'] += qty
            else:
                flows['in'] += qty
        return result

    @api.model
    def _get_system_qty(self, kitchen, products):
        """On-hand quantity recorded by Odoo in the kitchen (all sub-locations,
        lots and packages).

        :return: ``{product_id: qty}``
        """
        result = defaultdict(float)
        if not products:
            return result
        groups = self.env['stock.quant'].sudo()._read_group(
            [('product_id', 'in', products.ids), ('location_id', 'child_of', kitchen.location_id.id)],
            ['product_id'], ['quantity:sum'],
        )
        for product, quantity in groups:
            result[product.id] = quantity
        return result
