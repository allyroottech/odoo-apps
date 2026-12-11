# -*- coding: utf-8 -*-

import random
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_amount

# Sales window used to rank ingredients for spot counts.
SPOT_USAGE_DAYS = 14
# Variance history window used to rank ingredients for spot counts.
SPOT_HISTORY_DAYS = 90
# Baseline loss rate assumed for ingredients without variance history.
SPOT_BASE_RATE = 0.02
# Days after which an uncounted ingredient doubles its priority.
SPOT_STALENESS_DAYS = 7.0
# Cap on the waste product list sent to the POS.
WASTE_OPTION_LIMIT = 2000

# Role of the person at the POS (see ``_food_get_actor``):
# * manager: logs waste without value limit, may skip an optional spot count;
# * cashier: logs waste up to the kitchen limit, may skip an optional spot count;
# * restricted: counts only (no waste, no skip).
ROLES_LOGGING_WASTE = ('manager', 'cashier')
# Point of Sale HR access-level fields read by ``_food_get_employee_role``.
POS_HR_CONFIG_FIELDS = ('advanced_employee_ids', 'minimal_employee_ids')


class PosSession(models.Model):
    _inherit = 'pos.session'

    # -------------------------------------------------------------------------
    # Access helpers
    # -------------------------------------------------------------------------
    def _food_check_access(self, states=('opened', 'closing_control')):
        """Check that the current user may act for this session.

        Same rule as Odoo's own POS services: a Point of Sale user who can read
        the session (record rules apply).

        :return: the kitchen of the session's POS (sudo)
        :raise AccessError: user is not a POS user or cannot read the session
        :raise UserError: session not open, or POS not linked to a kitchen
        """
        self.ensure_one()
        if not self.env.user.has_group('point_of_sale.group_pos_user'):
            raise AccessError(_('Only Point of Sale users can do this.'))
        self.check_access('read')
        if self.state not in states:
            raise UserError(_('Session %s is not open.', self.name))
        kitchen = self.env['pos.food.kitchen']._get_for_config(self.config_id)
        if not kitchen:
            raise UserError(_('This Point of Sale does not take stock from a food cost kitchen.'))
        return kitchen.sudo()

    def _food_get_actor(self):
        """Who acts at the POS of this session, decided by the server (never
        taken from the browser).

        When Point of Sale HR logged an employee in the session, that employee
        acts with its Point of Sale HR access level (see
        ``_food_get_employee_role``). Otherwise the logged-in user acts, with
        Odoo's POS role rule: manager if member of the POS manager group, else
        cashier.

        :return: dict with

            * ``role``: ``'manager'``, ``'cashier'`` or ``'restricted'``
            * ``name``: name used in messages
            * ``employee_name``: employee name to store, or False
            * ``vals``: extra values stored on waste and counts (extension hook)
        """
        self.ensure_one()
        employee = self._food_get_pos_employee()
        if employee:
            role = self._food_get_employee_role(employee)
            return {'role': role, 'name': employee.name, 'employee_name': employee.name, 'vals': {}}
        user = self.env.user
        manager_group = self.sudo().config_id.group_pos_manager_id
        role = 'manager' if manager_group and manager_group in user.all_group_ids else 'cashier'
        return {'role': role, 'name': user.name, 'employee_name': False, 'vals': {}}

    def _food_get_pos_employee(self):
        """Employee logged in this session by Point of Sale HR.

        Point of Sale HR is optional (not a dependency): its
        ``pos.session.employee_id`` (written by its POS login screen, never sent
        with our requests) is only read when Point of Sale HR is loaded, i.e.
        the session has an ``employee_id`` to ``hr.employee`` and the POS has
        every access-level field used for the role, and employee login is
        enabled on the POS.

        :return: ``hr.employee`` record (sudo), or False
        """
        self.ensure_one()
        session = self.sudo()
        field = session._fields.get('employee_id')
        if not (field and field.type == 'many2one' and field.comodel_name == 'hr.employee'):
            return False
        config = session.config_id
        if not all(name in config._fields for name in POS_HR_CONFIG_FIELDS):
            return False
        if not config.module_pos_hr:
            return False
        return session.employee_id

    def _food_get_employee_role(self, employee):
        """Role of a Point of Sale HR employee, same rule as
        ``hr.employee._load_pos_data_read``:

        * POS manager group or advanced access: ``manager``
        * minimal access: ``restricted``
        * otherwise: ``cashier``
        """
        config = self.sudo().config_id
        if (config.group_pos_manager_id in employee.user_id.all_group_ids
                or employee in config.advanced_employee_ids):
            return 'manager'
        if employee in config.minimal_employee_ids:
            return 'restricted'
        return 'cashier'

    def _food_check_can_log_waste(self, actor):
        """:raise AccessError: the actor's role does not allow logging waste"""
        if actor['role'] not in ROLES_LOGGING_WASTE:
            raise AccessError(_('Your access level in this Point of Sale does not allow logging waste.'))

    # -------------------------------------------------------------------------
    # Waste
    # -------------------------------------------------------------------------
    def _food_get_waste_products(self, kitchen):
        """Products the POS may log as waste.

        * dishes: kits available in the POS;
        * ingredients: storable products available in the POS, and the
          ingredients of those kits (nested kits included).

        Products tracked by lot or serial number and products of another
        company are excluded.

        :return: tuple ``(kits, ingredients)`` of ``product.product`` (sudo)
        """
        Product = self.env['product.product'].sudo()
        engine = self.env['pos.food.engine']
        company = kitchen.company_id
        cache = {}
        dishes = Product.search([
            ('available_in_pos', '=', True), ('type', '=', 'consu'), ('tracking', 'not in', ['lot', 'serial']),
            '|', ('company_id', '=', False), ('company_id', '=', company.id),
        ], limit=WASTE_OPTION_LIMIT)
        kits = dishes.filtered(lambda p: engine._get_kit_bom(p, company, cache=cache))
        ingredients = Product.browse()
        for kit in kits:
            parts = engine._explode_recipe(kit, 1.0, company, cache=cache)
            ingredients |= Product.browse([part['component'].id for part in parts])
        storable = ((dishes - kits) | ingredients).filtered(
            lambda p: p.is_storable and p.tracking not in ('lot', 'serial')
            and (not p.company_id or p.company_id == company))
        return kits, storable

    def food_get_waste_options(self):
        """Products that can be logged as waste and the available reasons.

        :return: dict with ``products`` (list of ``{id, name, uom, is_kit}``)
            and ``reasons`` (list of ``{id, name}``)
        """
        kitchen = self._food_check_access()
        self._food_check_can_log_waste(self._food_get_actor())
        kits, storable = self._food_get_waste_products(kitchen)
        products = [
            {'id': p.id, 'name': p.display_name, 'uom': p.uom_id.name, 'is_kit': p in kits}
            for p in (kits | storable).sorted('display_name')
        ]
        reasons = [{'id': r.id, 'name': r.name} for r in self.env['stock.scrap.reason.tag'].sudo().search([])]
        return {'products': products[:WASTE_OPTION_LIMIT], 'reasons': reasons}

    def food_log_waste(self, product_id, quantity, reason_ids=None, note=False):
        """Log waste from the POS (scrap from the kitchen).

        Only products offered by :meth:`food_get_waste_options` are accepted.
        Cashiers are limited to the kitchen's maximal value per entry.

        :param int product_id: wasted product (dish kit or ingredient)
        :param float quantity: quantity in the product's unit
        :param list reason_ids: ``stock.scrap.reason.tag`` ids
        :param str note: free note
        :return: dict with the waste reference
        """
        kitchen = self._food_check_access()
        actor = self._food_get_actor()
        self._food_check_can_log_waste(actor)
        try:
            product = self.env['product.product'].sudo().browse(int(product_id)).exists()
            quantity = float(quantity)
        except (TypeError, ValueError):
            raise ValidationError(_('The wasted product or quantity is not valid.')) from None
        if not product:
            raise ValidationError(_('This product does not exist anymore.'))
        kits, storable = self._food_get_waste_products(kitchen)
        if product not in kits and product not in storable:
            raise ValidationError(_(
                '%s cannot be logged as waste from this Point of Sale.', product.display_name))
        Waste = self.env['pos.food.waste']
        if actor['role'] != 'manager' and kitchen.waste_max_value and quantity > 0:
            value = Waste._estimate_value(kitchen, product, quantity)
            currency = kitchen.currency_id
            if currency.compare_amounts(value, kitchen.waste_max_value) > 0:
                raise ValidationError(_(
                    'This waste is worth %(value)s, above the limit of %(limit)s per entry. '
                    'Ask a Point of Sale manager to log it.',
                    value=format_amount(self.env, value, currency),
                    limit=format_amount(self.env, kitchen.waste_max_value, currency)))
        reasons = self.env['stock.scrap.reason.tag'].sudo().browse(
            [int(r) for r in (reason_ids or [])]).exists()
        waste = Waste._log(
            kitchen, product, quantity, reasons, note=note, session=self,
            extra_vals={'employee_name': actor['employee_name'], **actor['vals']})
        return {'name': waste.name}

    # -------------------------------------------------------------------------
    # Spot counts at closing
    # -------------------------------------------------------------------------
    def _food_spot_candidates(self, kitchen):
        """Risk weight of every ingredient the kitchen used recently.

        ``weight = (variance value per day + base rate * usage value per day)
        * (1 + days since last count / staleness days)``

        :return: ``{product: weight}``
        """
        now = fields.Datetime.now()
        engine = self.env['pos.food.engine']
        configs = kitchen._get_pos_configs()
        groups = self.env['pos.order.line'].sudo()._read_group(
            engine._consuming_lines_domain(configs) + [
                ('order_id.date_order', '>', now - timedelta(days=SPOT_USAGE_DAYS))],
            ['product_id'], ['qty:sum'])
        usage = defaultdict(float)
        cache = {}
        for dish, qty in groups:
            if not qty:
                continue
            for part in engine._explode_recipe(dish, qty, kitchen.company_id, cache=cache):
                usage[part['component']] += part['qty'] / SPOT_USAGE_DAYS
        products = self.env['product.product'].browse([p.id for p in usage]).filtered(
            lambda p: p.is_storable and p.tracking not in ('lot', 'serial'))
        if not products:
            return {}
        history = defaultdict(float)
        intervals = self.env['pos.food.interval'].sudo().search([
            ('kitchen_id', '=', kitchen.id), ('product_id', 'in', products.ids),
            ('date_end', '>', now - timedelta(days=SPOT_HISTORY_DAYS)),
            ('count_error_suspected', '=', False),
        ])
        days = defaultdict(float)
        for interval in intervals:
            history[interval.product_id] += abs(interval.unexplained_value)
            days[interval.product_id] += interval.days
        last_counts = {}
        for line in self.env['pos.food.count.line'].sudo().search([
            ('count_id.kitchen_id', '=', kitchen.id), ('count_id.state', '=', 'done'),
            ('product_id', 'in', products.ids),
        ]):
            date = line.count_id.date
            if date and (line.product_id not in last_counts or date > last_counts[line.product_id]):
                last_counts[line.product_id] = date
        weights = {}
        for product in products:
            cost = kitchen._get_unit_cost(product)
            exposure = usage[product] * cost
            variance = history[product] / days[product] if days[product] else 0.0
            last = last_counts.get(product)
            stale_days = (now - last).total_seconds() / 86400.0 if last else SPOT_HISTORY_DAYS
            weights[product] = (variance + SPOT_BASE_RATE * exposure) * (1.0 + stale_days / SPOT_STALENESS_DAYS)
        return weights

    def _food_spot_count_draw(self, kitchen):
        """Draw the ingredients of the spot count.

        Weighted random sampling without replacement (Efraimidis-Spirakis),
        seeded with the session: it cannot be predicted before closing.

        :return: ``product.product`` records (at most ``spot_count_size``)
        """
        weights = self._food_spot_candidates(kitchen)
        rng = random.Random('%s-%s' % (self.id, self.start_at))
        keys = []
        for product, weight in sorted(weights.items(), key=lambda item: item[0].id):
            u = rng.random() or 1e-12
            # Products without weight still get a (tiny) chance to be picked.
            keys.append((u ** (1.0 / max(weight, 1e-9)), product))
        keys.sort(key=lambda item: item[0], reverse=True)
        return self.env['product.product'].union(*(product for _key, product in keys[:kitchen.spot_count_size]))

    def _food_get_spot_count_record(self, kitchen, create=True):
        """The closing spot count of this session (sudo).

        Drawn on first request and stored as a draft count, so the POS can
        only submit the requested ingredients, and the list stays the same
        when the closing screen reopens. One per session (unique index).

        :param bool create: draw and store it if it does not exist yet
        :return: ``pos.food.count`` (empty when there is nothing to count)
        """
        self.ensure_one()
        Count = self.env['pos.food.count'].sudo()
        count = Count.search([('session_id', '=', self.id), ('origin', '=', 'pos_closing')], limit=1)
        if count or not create or not kitchen.spot_count_size:
            return count
        products = self._food_spot_count_draw(kitchen)
        if not products:
            return count
        return Count.create({
            'kitchen_id': kitchen.id,
            'company_id': kitchen.company_id.id,
            'origin': 'pos_closing',
            'session_id': self.id,
            'user_id': self.env.user.id,
            'line_ids': [fields.Command.create({'product_id': product.id}) for product in products],
        })

    def food_get_spot_count(self):
        """Ingredients to count blind at closing.

        :return: dict with ``required``, ``can_skip``, ``done`` (already
            applied, e.g. closing retried), ``skipped`` and ``items``
            (``{product_id, name, uom}``)
        """
        kitchen = self._food_check_access()
        actor = self._food_get_actor()
        count = self._food_get_spot_count_record(kitchen)
        required = kitchen.spot_count_required
        return {
            'required': required,
            'can_skip': not required and actor['role'] in ROLES_LOGGING_WASTE,
            'done': count.state == 'done',
            'skipped': count.state == 'cancel' and not required,
            'items': [
                {'product_id': line.product_id.id, 'name': line.product_id.display_name,
                 'uom': line.product_id.uom_id.name}
                for line in count.line_ids
            ],
        }

    def food_submit_spot_count(self, counts=None, skipped=False):
        """Apply the spot count entered at closing, or log that it was skipped.

        Every requested ingredient must be counted, and only those.

        :param list counts: ``[{'product_id': int, 'qty': float}]``
        :param bool skipped: the spot count is skipped
        :return: dict with the count reference (or ``skipped``)
        """
        kitchen = self._food_check_access()
        actor = self._food_get_actor()
        count = self._food_get_spot_count_record(kitchen)
        if count.state == 'done':
            # Closing retried after a later step failed: the count is already applied.
            return {'name': count.name}
        if skipped:
            if kitchen.spot_count_required:
                raise UserError(_('The spot count is required to close this session.'))
            if actor['role'] not in ROLES_LOGGING_WASTE:
                raise AccessError(_('Your access level in this Point of Sale does not allow skipping the spot count.'))
            body = Markup('%s') % _(
                'Spot count skipped at closing of %(session)s by %(user)s.', session=self.name, user=actor['name'])
            if count.state == 'draft':
                count.write({'state': 'cancel', 'counted_by_name': actor['employee_name'], **actor['vals']})
                count.message_post(body=body)
            kitchen.message_post(body=body)
            return {'skipped': True}
        if not count:
            raise ValidationError(_('There is nothing to count for this session.'))
        requested = {line.product_id.id: line for line in count.line_ids}
        quantities = {}
        for entry in counts or []:
            try:
                product_id = int(entry.get('product_id'))
                qty = float(entry.get('qty'))
            except (AttributeError, TypeError, ValueError):
                raise ValidationError(_('Counted quantities must be numbers.')) from None
            if product_id not in requested:
                raise ValidationError(_('This ingredient was not requested in the spot count.'))
            if qty < 0:
                raise ValidationError(_('A counted quantity cannot be negative.'))
            quantities[product_id] = qty
        missing = [line.product_id.display_name for pid, line in requested.items() if pid not in quantities]
        if missing:
            raise ValidationError(_('Count every requested ingredient: %s', ', '.join(missing)))
        if count.state == 'cancel':
            count.state = 'draft'
        for product_id, qty in quantities.items():
            requested[product_id].write({'counted_qty': qty, 'counted': True})
        count.write({'user_id': self.env.user.id, 'counted_by_name': actor['employee_name'], **actor['vals']})
        count._validate()
        return {'name': count.name}

    # -------------------------------------------------------------------------
    # Closing
    # -------------------------------------------------------------------------
    def _food_get_missing_spot_count_kitchen(self):
        """Kitchen whose required spot count blocks the closing of this session.

        :return: ``pos.food.kitchen`` (sudo), empty when closing may proceed
        """
        self.ensure_one()
        Kitchen = self.env['pos.food.kitchen']
        if self.rescue or self.state == 'closed':
            return Kitchen
        kitchen = Kitchen._get_for_config(self.config_id)
        if not (kitchen and kitchen.spot_count_size and kitchen.spot_count_required):
            return Kitchen
        count = self._food_get_spot_count_record(kitchen, create=False)
        if count.state == 'done' or (not count and not self._food_spot_count_draw(kitchen)):
            return Kitchen
        return kitchen

    def _food_spot_count_missing_message(self):
        return _(
            'The kitchen spot count is required to close %s. Count the requested ingredients in '
            'the closing screen of the Point of Sale, or ask a food cost administrator to close it.',
            self.name)

    def _cannot_close_session(self, bank_payment_method_diffs=None):
        """Closing from the POS waits for the required spot count (the closing
        screen submits it before closing)."""
        result = super()._cannot_close_session(bank_payment_method_diffs)
        if result:
            return result
        is_admin = self.env.user.has_group('pos_food_cost_variance.group_food_cost_manager')
        if not is_admin and self._food_get_missing_spot_count_kitchen():
            return {'successful': False, 'message': self._food_spot_count_missing_message(), 'redirect': False}
        return result

    def action_pos_session_closing_control(self, balancing_account=False, amount_to_balance=0,
                                           bank_payment_method_diffs=None):
        """Every closing (POS or back office) checks the required spot count.

        Food cost administrators may close without it; this is logged on the
        kitchen.
        """
        is_admin = self.env.user.has_group('pos_food_cost_variance.group_food_cost_manager')
        overridden = []
        for session in self:
            kitchen = session._food_get_missing_spot_count_kitchen()
            if not kitchen:
                continue
            if not is_admin:
                raise UserError(session._food_spot_count_missing_message())
            overridden.append((session, kitchen))
        result = super().action_pos_session_closing_control(
            balancing_account, amount_to_balance, bank_payment_method_diffs)
        for session, kitchen in overridden:
            if session.state == 'closed':
                kitchen.message_post(body=Markup('%s') % _(
                    '%(session)s was closed without its required spot count by %(user)s.',
                    session=session.name, user=self.env.user.name))
        return result
