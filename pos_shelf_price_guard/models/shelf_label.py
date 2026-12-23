# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

STATES = [
    ('ok', 'On Shelf'),
    ('to_print', 'To Print'),
    ('remove', 'To Remove'),
]
REASONS = [
    ('new', 'New Label'),
    ('price_up', 'Price Up'),
    ('price_down', 'Price Down'),
    ('promo_start', 'Promotion Starts'),
    ('promo_end', 'Promotion Ends'),
    ('qty_price', 'Quantity Price'),
    ('mrp', 'MRP Changed'),
    ('unit_price', 'Unit Price'),
    ('name', 'Name Changed'),
    ('barcode', 'Barcode Changed'),
    ('audit', 'Wrong on the Shelf'),
    ('complaint', 'Price Complaint'),
    ('removed', 'No Longer Sold'),
]
# What a printed label shows. Amounts are compared rounded to the currency.
MONEY_KEYS = ('price', 'regular_price', 'unit_price', 'mrp')
TEXT_KEYS = ('name', 'barcode', 'promo_tag', 'tiers', 'unit_label')
PERCENT_KEYS = ('promo_pct',)
PAPER_KEYS = MONEY_KEYS + TEXT_KEYS + PERCENT_KEYS


class ShelfLabel(models.Model):
    """The label of one product in one shop: what it shows, and what it must show."""

    _name = 'shelf.label'
    _description = 'Shelf Label'
    _order = 'shop_id, shelf, product_id, id'
    _rec_name = 'product_id'

    shop_id = fields.Many2one('shelf.label.shop', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='shop_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='shop_id.currency_id')
    product_id = fields.Many2one('product.product', required=True, index=True, ondelete='cascade')
    product_tmpl_id = fields.Many2one(related='product_id.product_tmpl_id')
    categ_id = fields.Many2one(related='product_id.categ_id', store=True, string='Product Category')
    active = fields.Boolean(default=True)
    shelf = fields.Char(
        string='Shelf', help='Where the label hangs (for example "Aisle 3 / B2"). Labels are '
                             'printed and audited in this order.')
    facings = fields.Integer(
        string='Labels on Shelf', default=1,
        help='How many labels of this product are on the shelves: copies printed each time.')
    state = fields.Selection(STATES, default='to_print', required=True, index=True)
    reason = fields.Selection(REASONS, default='new')
    force_print = fields.Boolean(
        help='Found wrong on the shelf or by a customer: stays to print until printed.')
    stale_since = fields.Datetime(string='To Print Since', readonly=True)
    # What the label on the shelf shows (set when printed)
    printed_date = fields.Datetime(string='Printed On', readonly=True)
    printed_by_id = fields.Many2one('res.users', string='Printed By', readonly=True)
    printed_name = fields.Char(readonly=True)
    printed_barcode = fields.Char(readonly=True)
    printed_price = fields.Monetary(string='Shelf Price', readonly=True)
    printed_regular_price = fields.Monetary(readonly=True)
    printed_promo_pct = fields.Float(readonly=True, digits='Discount')
    printed_promo_tag = fields.Char(readonly=True)
    printed_tiers = fields.Char(readonly=True)
    printed_unit_price = fields.Monetary(readonly=True)
    printed_unit_label = fields.Char(readonly=True)
    printed_mrp = fields.Monetary(readonly=True)
    # What the label must show now (set by the check)
    current_name = fields.Char(string='Name', readonly=True)
    current_barcode = fields.Char(string='Barcode', readonly=True)
    current_price = fields.Monetary(string='Till Price', readonly=True)
    current_regular_price = fields.Monetary(string='Regular Price', readonly=True)
    current_promo_pct = fields.Float(string='Promotion (%)', readonly=True, digits='Discount')
    current_promo_tag = fields.Char(string='Promotion', readonly=True)
    current_tiers = fields.Char(string='Quantity Prices', readonly=True)
    current_unit_price = fields.Monetary(string='Unit Price', readonly=True)
    current_unit_label = fields.Char(string='Unit', readonly=True)
    current_mrp = fields.Monetary(string='MRP', readonly=True)
    current_price_incl = fields.Monetary(string='Till Price (Tax Incl.)', readonly=True)
    checked_date = fields.Datetime(string='Checked On', readonly=True)
    difference = fields.Monetary(
        string='Change', compute='_compute_difference', store=True,
        help='Till price minus the price on the shelf.')
    above_mrp = fields.Boolean(
        string='Above MRP', compute='_compute_difference', store=True,
        help='The till price, taxes included, is higher than the MRP.')
    # Tomorrow's opening
    next_date = fields.Datetime(string='Changes On', readonly=True)
    next_values = fields.Json(readonly=True)
    next_price = fields.Monetary(string='New Price', readonly=True)
    next_reason = fields.Selection(REASONS, string='Next Change', readonly=True)
    advance_date = fields.Datetime(string='Printed for', readonly=True)
    advance_values = fields.Json(readonly=True)
    # Shelf audits
    last_audit_date = fields.Datetime(readonly=True)
    last_audit_result = fields.Selection(
        [('correct', 'Correct'), ('wrong', 'Wrong Price'), ('missing', 'No Label')], readonly=True)

    _shop_product_uniq = models.Constraint(
        'UNIQUE(shop_id, product_id)', 'A product has one label per label shop.')
    _facings_positive = models.Constraint(
        'CHECK(facings >= 1)', 'A product has at least one label on the shelves.')

    @api.depends('current_price', 'printed_price', 'printed_date', 'current_price_incl', 'current_mrp')
    def _compute_difference(self):
        for label in self:
            label.difference = label.current_price - label.printed_price if label.printed_date else 0.0
            label.above_mrp = bool(label.current_mrp) and label.currency_id.compare_amounts(
                label.current_price_incl, label.current_mrp) > 0

    # -------------------------------------------------------------------------
    # Values
    # -------------------------------------------------------------------------

    def _get_values(self, prefix):
        """Label values stored in the ``printed_`` or ``current_`` fields."""
        self.ensure_one()
        return {key: self[prefix + key] or (0.0 if key in MONEY_KEYS + PERCENT_KEYS else '')
                for key in PAPER_KEYS}

    def _printed_values(self):
        return self._get_values('printed_')

    def _current_values(self):
        return self._get_values('current_')

    @api.model
    def _compare_percent(self, first, second):
        return float_compare(first or 0.0, second or 0.0,
                             precision_digits=self.env['decimal.precision'].precision_get('Discount'))

    @api.model
    def _parse_tiers(self, tiers):
        """Quantity prices stored as ``"qty:price;qty:price"``: [(qty, price)]."""
        return [(float(quantity), float(price)) for quantity, _sep, price in (
            part.partition(':') for part in (tiers or '').split(';') if ':' in part)]

    def _same_paper(self, first, second):
        """Whether two sets of label values print the same label."""
        currency = self.currency_id
        for key in MONEY_KEYS:
            if currency.compare_amounts(first.get(key) or 0.0, second.get(key) or 0.0):
                return False
        if any(self._compare_percent(first.get(key), second.get(key)) for key in PERCENT_KEYS):
            return False
        return all((first.get(key) or '') == (second.get(key) or '') for key in TEXT_KEYS)

    def _change_reason(self, old, new):
        """Why a label showing ``old`` must be reprinted to show ``new`` (False: no change)."""
        compare = self.currency_id.compare_amounts
        promo = self._compare_percent(new['promo_pct'], old['promo_pct'])
        if compare(new['price'], old['price']):
            if promo:
                return 'promo_start' if promo > 0 else 'promo_end'
            return 'price_up' if compare(new['price'], old['price']) > 0 else 'price_down'
        if compare(new['regular_price'], old['regular_price']):
            return 'price_up' if compare(new['regular_price'], old['regular_price']) > 0 else 'price_down'
        if promo or new['promo_tag'] != old['promo_tag']:
            return 'promo_start' if (new['promo_pct'] or new['promo_tag']) else 'promo_end'
        if new['tiers'] != old['tiers']:
            return 'qty_price'
        if compare(new['mrp'], old['mrp']):
            return 'mrp'
        if compare(new['unit_price'], old['unit_price']) or new['unit_label'] != old['unit_label']:
            return 'unit_price'
        if new['name'] != old['name']:
            return 'name'
        if new['barcode'] != old['barcode']:
            return 'barcode'
        return False

    def _update_from_values(self, current, upcoming, now, opening):
        """Store what each label must show now and at the next opening, and flag changes."""
        for label in self:
            cur = current[label.product_id.id]
            nxt = upcoming[label.product_id.id]
            vals = {'current_' + key: cur[key] or False for key in PAPER_KEYS + ('price_incl',)}
            if not label.active:
                vals.update(active=True)
            printed = label._printed_values() if label.printed_date else None
            # Labels printed the evening before now hang on the shelf.
            if label.advance_date and label.advance_date <= now:
                if label._same_paper(label.advance_values or {}, cur):
                    vals.update(label._get_printed_vals(label.advance_values, label.advance_date))
                    printed = dict(label.advance_values)
                vals.update(advance_date=False, advance_values=False)
            if printed is None:
                state, reason = 'to_print', 'new'
            elif label.force_print and label.state == 'to_print':
                state, reason = 'to_print', label.reason
            else:
                reason = label._change_reason(printed, cur)
                state = 'to_print' if reason else 'ok'
            vals.update(state=state, reason=reason or False)
            if state == 'to_print' and (label.state != 'to_print' or not label.stale_since):
                vals['stale_since'] = now
            elif state == 'ok':
                vals['stale_since'] = False
            if label._same_paper(cur, nxt):
                vals.update(next_date=False, next_values=False, next_price=0.0, next_reason=False)
            else:
                vals.update(next_date=opening, next_values=nxt, next_price=nxt['price'],
                            next_reason=label._change_reason(cur, nxt))
            changed = {key: value for key, value in vals.items() if label._value_changed(key, value)}
            if changed:
                changed['checked_date'] = now
                label.write(changed)

    def _value_changed(self, key, value):
        old = self[key]
        field = self._fields[key]
        if field.type == 'many2one':
            return old.id != (value.id if isinstance(value, models.BaseModel) else value or False)
        if field.type == 'monetary':
            return bool(self.currency_id.compare_amounts(old or 0.0, value or 0.0))
        if field.type == 'float':
            digits = field.get_digits(self.env)
            if digits:
                return bool(float_compare(old or 0.0, value or 0.0, precision_digits=digits[1]))
            return (old or 0.0) != (value or 0.0)
        return (old or False) != (value or False)

    @api.model
    def _get_printed_vals(self, values, date):
        vals = {'printed_' + key: values.get(key) or False for key in PAPER_KEYS}
        vals.update(printed_date=date, printed_by_id=self.env.uid)
        return vals

    def _set_removed(self):
        """Products no longer sold here: take printed labels off, forget the others."""
        on_shelf = self.filtered(lambda label: label.active and label.printed_date)
        on_shelf.filtered(lambda label: label.state != 'remove').write({
            'state': 'remove', 'reason': 'removed', 'force_print': False,
            'next_date': False, 'next_values': False, 'advance_date': False, 'advance_values': False,
        })
        (self.filtered('active') - on_shelf).write({'active': False})

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def _mark_printed(self):
        """The labels now show their current values (printed today)."""
        now = fields.Datetime.now()
        for label in self.filtered(lambda label: label.state != 'remove' and label.checked_date):
            vals = label._get_printed_vals(label._current_values(), now)
            vals.update(state='ok', reason=False, force_print=False, stale_since=False)
            label.write(vals)

    def _mark_printed_in_advance(self):
        """Labels printed the evening before: they hang on the shelf at the next opening."""
        labels = self.filtered(lambda label: label.next_date and label.state != 'remove')
        for label in labels:
            label.write({'advance_date': label.next_date, 'advance_values': label.next_values})
        self.env['shelf.label.shop']._trigger_label_check(set(labels.mapped('advance_date')))

    def action_mark_on_shelf(self):
        """Labels printed elsewhere, or already right on the shelf."""
        self._mark_printed()
        return True

    def action_done_removing(self):
        labels = self.filtered(lambda label: label.state == 'remove')
        labels.write({key: False for key in self._get_printed_vals({}, False)} | {
            'active': False, 'state': 'to_print', 'reason': 'new', 'stale_since': False})
        return True

    def _action_print_wizard(self, name, mode):
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'shelf.label.print',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_label_ids': self.ids, 'default_mode': mode},
        }

    def action_print(self):
        labels = self.filtered(lambda label: label.state != 'remove')
        if not labels:
            raise UserError(self.env._('Select labels to print (labels to remove are not printed).'))
        return labels._action_print_wizard(self.env._('Print Labels'), 'now')

    def action_print_tomorrow(self):
        labels = self.filtered(lambda label: label.next_date and label.state != 'remove')
        if not labels:
            raise UserError(self.env._('None of these labels changes at the next opening.'))
        return labels._action_print_wizard(self.env._("Print Tomorrow's Labels"), 'tomorrow')

    def action_flag_to_print(self, reason):
        """A wrong label found on the shelf or by a customer: print it again."""
        labels = self.filtered(lambda label: label.state != 'remove')
        labels.write({'state': 'to_print', 'reason': reason, 'force_print': True})
        labels.filtered(lambda label: not label.stale_since).write({'stale_since': fields.Datetime.now()})

    def _refresh_till_price(self):
        """Check these labels against the prices in force right now."""
        for shop in self.shop_id:
            shop.sudo()._refresh_labels(products=self.filtered(
                lambda label: label.shop_id == shop).product_id.sudo().with_context(active_test=False))

    # -------------------------------------------------------------------------
    # What the POS compares the till price to
    # -------------------------------------------------------------------------

    def _get_shelf_promise(self, at):
        """Prices the shelf promises at ``at``: (price for one unit, [(quantity, price)]) or None.

        The till applies running promotions on its own and the POS compares the
        regular price of a line. So a promotion printed on the label and still
        running promises the regular price; one that ended (or got smaller)
        promises the regular price that the promotion running now brings down
        to the printed promotional price.
        """
        self.ensure_one()
        if self.advance_date and self.advance_date <= at:
            values = self.advance_values or {}
        elif self.printed_date and self.state != 'remove':
            values = self._printed_values()
        else:
            return None
        regular = values.get('regular_price') or 0.0
        promo_pct = values.get('promo_pct') or 0.0
        price = regular
        running_pct = self.current_promo_pct
        if promo_pct and self._compare_percent(running_pct, promo_pct) < 0 and \
                self._compare_percent(running_pct, 100.0) < 0:
            price = values.get('price') or regular
            if running_pct:
                price = self.currency_id.round(price / (1.0 - running_pct / 100.0))
        return price, self._parse_tiers(values.get('tiers'))
