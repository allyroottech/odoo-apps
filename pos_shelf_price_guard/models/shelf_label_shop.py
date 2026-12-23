# -*- coding: utf-8 -*-

from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools import float_compare, split_every

from odoo.addons.base.models.res_partner import _lang_get

# Shop fields deciding which products get a label and what it shows.
SHOP_LABEL_FIELDS = {'active', 'company_id', 'pricelist_id', 'fiscal_position_id', 'categ_ids', 'lang', 'opening_time'}


class ShelfLabelShop(models.Model):
    """A sales floor: its shelves, the tills selling from them, the labelled products."""

    _name = 'shelf.label.shop'
    _description = 'Label Shop'
    _order = 'sequence, name, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    pos_config_ids = fields.Many2many(
        'pos.config', 'shelf_label_shop_pos_config_rel', 'shop_id', 'config_id',
        string='Points of Sale', domain="[('company_id', '=', company_id)]",
        help='Tills that sell from these shelves. Their cashiers see the shelf price warnings.')
    pricelist_id = fields.Many2one(
        'product.pricelist', string='Pricelist on Labels', required=True,
        domain="[('company_id', 'in', [False, company_id])]",
        help='Prices printed on the labels: the pricelist the tills of this shop sell at.')
    currency_id = fields.Many2one(related='pricelist_id.currency_id')
    fiscal_position_id = fields.Many2one(
        'account.fiscal.position', string='Fiscal Position',
        domain="[('company_id', 'in', [False, company_id])]",
        help='Taxes of the labels follow this fiscal position, as at the tills.')
    categ_ids = fields.Many2many(
        'product.category', string='Product Categories',
        help='Products of these categories (and their sub-categories) get a label. '
             'Empty: every product available in the Point of Sale.')
    lang = fields.Selection(
        _lang_get, string='Label Language', default=lambda self: self.env.lang or 'en_US',
        required=True)
    opening_time = fields.Float(
        string='Opening Time', default=8.0,
        help="Tomorrow's labels show the prices in force at this time, in the company timezone.")
    label_ids = fields.One2many('shelf.label', 'shop_id', string='Labels')
    label_count = fields.Integer(compute='_compute_counts')
    to_print_count = fields.Integer(string='Labels to Print', compute='_compute_counts')
    remove_count = fields.Integer(string='Labels to Remove', compute='_compute_counts')
    tomorrow_count = fields.Integer(string="Tomorrow's Labels", compute='_compute_counts')
    accuracy_days = fields.Integer(related='company_id.shelf_accuracy_days', string='Period (Days)')
    accuracy = fields.Float(
        string='Recent Accuracy', compute='_compute_accuracy', digits='Shelf Accuracy',
        help='Share of labels found right by the shelf audits of the period set in the settings.')
    accuracy_checked = fields.Integer(string='Labels Checked', compute='_compute_accuracy')
    overcharge_count = fields.Integer(
        string='Till Overcharges', compute='_compute_accuracy',
        help='Sales charged above the shelf price, and price complaints, in the period.')

    @api.constrains('pos_config_ids', 'company_id', 'active')
    def _check_pos_configs(self):
        for shop in self:
            if shop.pos_config_ids.company_id - shop.company_id:
                raise ValidationError(self.env._(
                    'The points of sale of label shop %(shop)s must belong to its company.', shop=shop.name))
            others = self.search([('id', '!=', shop.id), ('pos_config_ids', 'in', shop.pos_config_ids.ids)])
            if shop.active and others:
                raise ValidationError(self.env._(
                    '%(configs)s already sell from label shop %(shop)s. A point of sale belongs to one '
                    'label shop.', configs=', '.join((shop.pos_config_ids & others.pos_config_ids).mapped('name')),
                    shop=others[0].name))

    @api.constrains('opening_time')
    def _check_opening_time(self):
        if any(not 0 <= shop.opening_time < 24 for shop in self):
            raise ValidationError(self.env._('The opening time must be between 00:00 and 23:59.'))

    @api.onchange('pos_config_ids')
    def _onchange_pos_config_ids(self):
        if not self.pricelist_id and self.pos_config_ids:
            self.pricelist_id = self.pos_config_ids[0].pricelist_id

    @api.model_create_multi
    def create(self, vals_list):
        shops = super().create(vals_list)
        shops._refresh_labels()
        return shops

    def write(self, vals):
        res = super().write(vals)
        if SHOP_LABEL_FIELDS & set(vals):
            self._refresh_labels()
        return res

    def _compute_counts(self):
        Label = self.env['shelf.label']
        groups = Label._read_group(
            [('shop_id', 'in', self.ids)], ['shop_id', 'state'], ['__count'])
        counts = {(shop.id, state): count for shop, state, count in groups}
        tomorrow = dict(Label._read_group(
            [('shop_id', 'in', self.ids), ('next_date', '!=', False), ('advance_date', '=', False)],
            ['shop_id'], ['__count']))
        for shop in self:
            shop.to_print_count = counts.get((shop.id, 'to_print'), 0)
            shop.remove_count = counts.get((shop.id, 'remove'), 0)
            shop.label_count = sum(counts.get((shop.id, state), 0) for state in ('ok', 'to_print', 'remove'))
            shop.tomorrow_count = tomorrow.get(shop, 0)

    @api.depends('accuracy_days')
    def _compute_accuracy(self):
        now = fields.Datetime.now()
        lines, events = {}, {}
        for days, shops in self.grouped(lambda shop: shop.company_id._get_shelf_setting('shelf_accuracy_days')).items():
            since = now - timedelta(days=days)
            lines.update(
                ((shop, result), count) for shop, result, count in self.env['shelf.audit.line']._read_group(
                    [('shop_id', 'in', shops.ids), ('checked_date', '>=', since),
                     ('result', 'in', self.env['shelf.audit.line']._get_checked_results())],
                    ['shop_id', 'result'], ['__count']))
            events.update(self.env['shelf.price.event']._read_group(
                [('shop_id', 'in', shops.ids), ('date', '>=', since),
                 ('event_type', 'in', ('overcharge', 'honored', 'complaint'))],
                ['shop_id'], ['__count']))
        for shop in self:
            correct = lines.get((shop, 'correct'), 0)
            checked = sum(count for (line_shop, _result), count in lines.items() if line_shop == shop)
            shop.accuracy_checked = checked
            shop.accuracy = self.env['shelf.audit']._get_accuracy(correct, checked)
            shop.overcharge_count = events.get(shop, 0)

    # -------------------------------------------------------------------------
    # Dates
    # -------------------------------------------------------------------------

    def _get_tz(self):
        self.ensure_one()
        return pytz.timezone(self.company_id.partner_id.tz or self.env.user.tz or 'UTC')

    def _local_date(self, at):
        """Local date of the UTC datetime ``at`` (promotions are dated in days)."""
        return pytz.utc.localize(at).astimezone(self._get_tz()).date()

    def _next_opening(self, now):
        """UTC datetime of tomorrow's opening (local date + opening time)."""
        tz = self._get_tz()
        day = self._local_date(now) + timedelta(days=1)
        local = tz.localize(datetime.combine(day, time.min) + timedelta(hours=self.opening_time))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    # -------------------------------------------------------------------------
    # Products and their label values
    # -------------------------------------------------------------------------

    def _get_product_domain(self):
        """Products that get a label in this shop."""
        self.ensure_one()
        domain = Domain([
            ('active', '=', True),
            ('sale_ok', '=', True),
            ('available_in_pos', '=', True),
            ('type', '=', 'consu'),
            ('company_id', 'in', [False, self.company_id.id]),
        ])
        if self.categ_ids:
            domain &= Domain('categ_id', 'child_of', self.categ_ids.ids)
        return domain

    def _get_tier_quantities(self, products, at):
        """Minimum quantities of the pricelist rules giving a quantity price, per product."""
        if not self.company_id.shelf_max_tiers:
            return {}
        items = self.pricelist_id._get_applicable_rules(products, None, at).filtered(
            lambda item: float_compare(
                item.min_quantity, 1.0, precision_digits=self.env['shelf.unit.price']._get_quantity_digits()) > 0)
        if not items:
            return {}
        result = {}
        for product in products:
            quantities = sorted({
                item.min_quantity for item in items if item._is_applicable_for(product, item.min_quantity)})
            if quantities:
                result[product.id] = quantities
        return result


    @staticmethod
    def _is_unconditional_rule(rule, reward):
        """A promotion rule that every sale of one unit of the product meets."""
        if rule.minimum_amount or rule.minimum_qty > 1 or rule.mode != 'auto':  # one unit, no code
            return False
        if rule.reward_point_mode in ('order', 'unit'):
            return rule.reward_point_amount >= reward.required_points
        return False

    def _get_promotions(self, products, at):
        """Automatic POS promotions of the products at ``at``: {product id: (percent, tag)}.

        A promotion every single unit gets (no minimum, a percentage, no cap)
        lowers the shelf price. Any other automatic promotion (buy X get Y,
        minimum spend, fixed amount, cheapest product) only puts its name on
        the label: the price depends on the basket. Works when Point of Sale
        loyalty is installed, and does nothing otherwise.
        """
        if 'loyalty.program' not in self.env or 'pos_ok' not in self.env['loyalty.program']._fields:
            return {}
        Program = self.env['loyalty.program']
        day = self._local_date(at)
        programs = Program.sudo().search([
            ('pos_ok', '=', True),
            ('program_type', 'in', ('promotion', 'buy_x_get_y')),
            ('trigger', '=', 'auto'),
            ('company_id', 'in', [False, self.company_id.id]),
            ('currency_id', '=', self.pricelist_id.currency_id.id),
            '|', ('date_from', '=', False), ('date_from', '<=', day),
            '|', ('date_to', '=', False), ('date_to', '>=', day),
        ])
        result = {}
        for program in programs:
            if program.pos_config_ids and not program.pos_config_ids & self.pos_config_ids:
                continue
            if program.pricelist_ids and self.pricelist_id not in program.pricelist_ids:
                continue
            rules = program.rule_ids
            if not rules:
                continue
            triggers = self.env['product.product']
            for rule in rules:
                triggers |= products.filtered_domain(rule._get_valid_product_domain())
            if not triggers:
                continue
            for reward in program.reward_ids:
                simple = (
                    program.program_type == 'promotion'
                    and reward.reward_type == 'discount'
                    and reward.discount_mode == 'percent'
                    and not reward.discount_max_amount
                    and reward.discount_applicability in ('order', 'specific')
                    and all(self._is_unconditional_rule(rule, reward) for rule in rules)
                )
                if simple:
                    targets = triggers
                    if reward.discount_applicability == 'specific':
                        targets = triggers.filtered_domain(reward._get_discount_product_domain())
                    for product in targets:
                        percent, tag = result.get(product.id, (0.0, ''))
                        result[product.id] = (max(percent, min(reward.discount, 100.0)), tag)
                else:
                    text = program.name or ''
                    for product in triggers:
                        percent, tag = result.get(product.id, (0.0, ''))
                        result[product.id] = (percent, tag or text)
        return result

    def _get_unit_price(self, product, price):
        """Unit price (per kg, per 100 g...) and what it is shown as, or (0, '')."""
        template = product.product_tmpl_id
        return self.env['shelf.unit.price']._get_unit_price(
            self.company_id, template.shelf_net_qty, template.shelf_net_uom_id, price)

    def _compute_shelf_values(self, products, at):
        """What the label of each product must show at ``at``: {product id: values}.

        Prices are rounded to the currency, with or without taxes as the
        company shows them; ``price_incl`` (with taxes) is compared to the MRP.
        """
        self.ensure_one()
        company = self.company_id
        pricelist = self.pricelist_id
        currency = pricelist.currency_id
        tax_included = company.shelf_price_tax_included
        products = products.with_company(company).with_context(lang=self.lang, display_default_code=False)
        base = pricelist._get_products_price(products, 1.0, currency=currency, date=at)
        tier_quantities = self._get_tier_quantities(products, at)
        tier_prices = {}
        for quantity in sorted({qty for qtys in tier_quantities.values() for qty in qtys}):
            tier_products = products.filtered(lambda p: quantity in tier_quantities.get(p.id, ()))
            for product_id, price in pricelist._get_products_price(
                    tier_products, quantity, currency=currency, date=at).items():
                tier_prices[product_id, quantity] = price
        promotions = self._get_promotions(products, at)
        values = {}
        for product in products:
            taxes = product.taxes_id._filter_taxes_by_company(company)
            if self.fiscal_position_id:
                taxes = self.fiscal_position_id.map_tax(taxes)

            def shown(raw, incl=tax_included, product=product, taxes=taxes):
                if taxes:
                    res = taxes.compute_all(raw, currency, 1.0, product=product)
                    raw = res['total_included'] if incl else res['total_excluded']
                return currency.round(raw)

            raw = base[product.id]
            percent, tag = promotions.get(product.id, (0.0, ''))
            promo_raw = raw * (1.0 - percent / 100.0)
            regular = shown(raw)
            price = shown(promo_raw) if percent else regular
            tiers, last = [], regular
            for quantity in tier_quantities.get(product.id, ()):
                if len(tiers) >= company.shelf_max_tiers:
                    break
                tier_price = shown(tier_prices[product.id, quantity])
                if currency.compare_amounts(tier_price, last) < 0:
                    tiers.append('%g:%s' % (quantity, currency.round(tier_price)))
                    last = tier_price
            unit_price, unit_label = self._get_unit_price(product, price)
            values[product.id] = {
                'name': product.display_name or '',
                'barcode': product.barcode or '',
                'price': price,
                'regular_price': regular,
                'promo_pct': percent,
                'promo_tag': tag,
                'tiers': ';'.join(tiers),
                'unit_price': unit_price,
                'unit_label': unit_label,
                'mrp': currency.round(product.shelf_mrp) if product.shelf_mrp else 0.0,
                'price_incl': shown(promo_raw, incl=True),
            }
        return values

    # -------------------------------------------------------------------------
    # Label check
    # -------------------------------------------------------------------------

    def _refresh_labels(self, products=None):
        """Create, update and flag the labels of these shops.

        ``products``: only these products (a product was changed); all products otherwise.
        """
        now = fields.Datetime.now()
        Label = self.env['shelf.label'].sudo().with_context(active_test=False)
        for shop in self.sudo().filtered('active'):
            domain = shop._get_product_domain()
            if products is not None:
                in_scope = products.filtered_domain(domain)
                labels = Label.search([('shop_id', '=', shop.id), ('product_id', 'in', products.ids)])
            else:
                in_scope = self.env['product.product'].sudo().search(domain)
                labels = Label.search([('shop_id', '=', shop.id)])
            labelled = set(labels.product_id.ids)
            new_vals = [{'shop_id': shop.id, 'product_id': product.id}
                        for product in in_scope if product.id not in labelled]
            if new_vals:
                labels |= Label.create(new_vals)
            scope_ids = set(in_scope.ids)
            kept = labels.filtered(lambda label: label.product_id.id in scope_ids)
            (labels - kept)._set_removed()
            opening = shop._next_opening(now)
            for ids in split_every(self.env.cr.IN_MAX, kept.ids):
                batch = Label.browse(ids)
                batch._update_from_values(
                    shop._compute_shelf_values(batch.product_id, now),
                    shop._compute_shelf_values(batch.product_id, opening),
                    now, opening)

    @api.model
    def _schedule_label_check(self, pricelists, dates=None):
        """Run the label check soon (and at ``dates``) for shops using these pricelists."""
        if not pricelists or not self.sudo().search_count([('pricelist_id', 'in', pricelists.ids)], limit=1):
            return
        # A rule ending at ``date`` still applies at ``date``: check right after it.
        self._trigger_label_check([None] + [date + timedelta(seconds=1) for date in dates or ()])

    @api.model
    def _trigger_label_check(self, dates):
        """Run the scheduled label check at each of ``dates`` (None: as soon as possible)."""
        cron = self.env.ref('pos_shelf_price_guard.ir_cron_check_shelf_labels', raise_if_not_found=False)
        for date in dates if cron else ():
            cron.sudo()._trigger(date)

    @api.model
    def _cron_check_labels(self):
        self.search([])._refresh_labels()

    def action_check_now(self):
        self._refresh_labels()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': self.env._('Labels checked. %(count)s label(s) to print.',
                                      count=sum(self.mapped('to_print_count'))),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_mark_all_on_shelf(self):
        """Start: the shelves already show today's prices; nothing is printed."""
        self._refresh_labels()
        self.label_ids.filtered(lambda label: label.state == 'to_print')._mark_printed()
        return True

    def _action_labels(self, name, domain, context=None):
        action = self.env['ir.actions.act_window']._for_xml_id('pos_shelf_price_guard.action_shelf_label')
        action.update({
            'name': name,
            'domain': [('shop_id', 'in', self.ids)] + domain,
            'context': dict({'default_shop_id': self[:1].id}, **(context or {})),
        })
        return action

    def action_open_labels(self):
        return self._action_labels(self.env._('Labels'), [])

    def action_open_to_print(self):
        return self._action_labels(self.env._('Labels to Print'), [('state', '=', 'to_print')])

    def action_open_to_remove(self):
        return self._action_labels(self.env._('Labels to Remove'), [('state', '=', 'remove')])

    def action_open_tomorrow(self):
        return self._action_labels(
            self.env._("Tomorrow's Labels"), [('next_date', '!=', False), ('advance_date', '=', False)])

    def action_start_audit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'shelf.audit',
            'view_mode': 'form',
            'context': {'default_shop_id': self.id},
        }
