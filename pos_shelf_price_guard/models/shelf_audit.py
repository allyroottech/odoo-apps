# -*- coding: utf-8 -*-

import random

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

AUDIT_MODES = [
    ('free', 'Scan as You Go'),
    ('sample', 'Random Sample'),
    ('shelf', 'One Aisle or Shelf'),
]
RESULTS = [
    ('todo', 'To Check'),
    ('correct', 'Correct'),
    ('wrong', 'Wrong Price'),
    ('missing', 'No Label'),
]


class ShelfAudit(models.Model):
    """A walk along the shelves comparing each label with the till price."""

    _name = 'shelf.audit'
    _description = 'Shelf Audit'
    _order = 'date desc, id desc'

    name = fields.Char(required=True, readonly=True, copy=False, default='/')
    shop_id = fields.Many2one('shelf.label.shop', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='shop_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='shop_id.currency_id')
    user_id = fields.Many2one('res.users', string='Audited By', default=lambda self: self.env.user)
    date = fields.Datetime(string='Started On', default=fields.Datetime.now, readonly=True)
    date_done = fields.Datetime(string='Finished On', readonly=True)
    state = fields.Selection(
        [('in_progress', 'In Progress'), ('done', 'Done')], default='in_progress', required=True)
    mode = fields.Selection(AUDIT_MODES, default='free', required=True)
    sample_size = fields.Integer(
        default=30, help='Labels picked at random among the labels on the shelves.')
    shelf_filter = fields.Char(
        string='Shelf', help='Labels whose shelf starts with this text, for example "Aisle 3".')
    line_ids = fields.One2many('shelf.audit.line', 'audit_id', string='Labels Checked')
    todo_count = fields.Integer(string='To Check', compute='_compute_score', store=True)
    checked_count = fields.Integer(string='Checked', compute='_compute_score', store=True)
    correct_count = fields.Integer(string='Correct', compute='_compute_score', store=True)
    wrong_count = fields.Integer(string='Wrong Price', compute='_compute_score', store=True)
    missing_count = fields.Integer(string='No Label', compute='_compute_score', store=True)
    overcharge_count = fields.Integer(
        string='Shelf Below Till', compute='_compute_score', store=True,
        help='Labels showing less than the till charges: customers paying more than the shelf says.')
    accuracy = fields.Float(string='Accuracy (%)', compute='_compute_score', store=True, digits='Shelf Accuracy')
    target = fields.Float(
        string='Target (%)', digits='Shelf Accuracy',
        default=lambda self: self.env.company.shelf_accuracy_target)
    passed = fields.Boolean(compute='_compute_score', store=True)
    note = fields.Text()

    @api.constrains('sample_size', 'mode')
    def _check_sample_size(self):
        for audit in self:
            if audit.mode == 'sample' and audit.sample_size < 1:
                raise ValidationError(self.env._('A random sample needs at least one label.'))

    @api.model
    def _get_accuracy_digits(self):
        return self.env['decimal.precision'].precision_get('Shelf Accuracy')

    @api.model
    def _get_accuracy(self, correct, checked):
        """Share of the ``checked`` labels found ``correct``, in percent."""
        return 100.0 * correct / checked if checked else 0.0

    @api.depends('line_ids.result', 'line_ids.overcharge', 'target')
    def _compute_score(self):
        digits = self._get_accuracy_digits()
        for audit in self:
            results = audit.line_ids.mapped('result')
            audit.todo_count = results.count('todo')
            audit.correct_count = results.count('correct')
            audit.wrong_count = results.count('wrong')
            audit.missing_count = results.count('missing')
            audit.checked_count = len(results) - audit.todo_count
            audit.overcharge_count = len(audit.line_ids.filtered('overcharge'))
            audit.accuracy = self._get_accuracy(audit.correct_count, audit.checked_count)
            audit.passed = bool(audit.checked_count) and float_compare(
                audit.accuracy, audit.target, precision_digits=digits) >= 0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code('shelf.audit') or '/'
            if 'target' not in vals and vals.get('shop_id'):
                shop = self.env['shelf.label.shop'].browse(vals['shop_id'])
                vals['target'] = shop.company_id.shelf_accuracy_target
        audits = super().create(vals_list)
        audits._generate_lines()
        return audits

    def _get_audit_labels(self):
        self.ensure_one()
        return self.env['shelf.label'].search([
            ('shop_id', '=', self.shop_id.id), ('state', '!=', 'remove'), ('printed_date', '!=', False)])

    def _generate_lines(self):
        """Labels to check: a random sample or one aisle (none when scanning as you go)."""
        for audit in self.filtered(lambda a: a.mode != 'free' and not a.line_ids):
            labels = audit._get_audit_labels()
            if audit.mode == 'shelf':
                prefix = (audit.shelf_filter or '').strip().lower()
                if not prefix:
                    raise UserError(self.env._('Enter the shelf to audit.'))
                labels = labels.filtered(lambda label: (label.shelf or '').lower().startswith(prefix))
            else:
                ids = labels.ids
                labels = labels.browse(random.sample(ids, min(audit.sample_size, len(ids))))
            if not labels:
                raise UserError(self.env._('No label on the shelves matches this audit.'))
            audit.line_ids = [fields.Command.create({'label_id': label.id}) for label in labels.sorted(
                lambda label: (label.shelf or '', label.product_id.display_name or ''))]

    # -------------------------------------------------------------------------
    # Scanner (client action)
    # -------------------------------------------------------------------------

    def _check_in_progress(self):
        if any(audit.state != 'in_progress' for audit in self):
            raise UserError(self.env._('This audit is finished.'))

    def get_scanner_data(self):
        """Audit and its lines, as the scanner screen shows them."""
        self.ensure_one()
        self.check_access('read')
        return {
            'id': self.id,
            'name': self.name,
            'shop': self.shop_id.name,
            'state': self.state,
            'mode': self.mode,
            'currency_id': self.currency_id.id,
            'checked': self.checked_count,
            'todo': self.todo_count,
            'accuracy': self.accuracy,
            'target': self.target,
            'passed': self.passed,
            'accuracy_digits': self._get_accuracy_digits(),
            'result_labels': dict(self.env['shelf.audit.line']._fields['result']._description_selection(self.env)),
            'lines': [line._get_scanner_data() for line in self.line_ids],
        }

    def scan_barcode(self, barcode):
        """Line of the product with this barcode (created when scanning as you go)."""
        self.ensure_one()
        self._check_in_progress()
        barcode = (barcode or '').strip()
        if not barcode:
            return {'error': self.env._('Empty barcode.')}
        label = self.env['shelf.label'].search([
            ('shop_id', '=', self.shop_id.id), ('product_id.barcode', '=', barcode),
            ('state', '!=', 'remove')], limit=1)
        if not label:
            return {'error': self.env._('No label of this shop has the barcode %(barcode)s.', barcode=barcode)}
        label._refresh_till_price()
        line = self.line_ids.filtered(lambda l: l.label_id == label)[:1]
        if not line:
            if self.mode != 'free':
                return {'error': self.env._('%(product)s is not part of this audit.',
                                            product=label.product_id.display_name)}
            line = self.env['shelf.audit.line'].create({'audit_id': self.id, 'label_id': label.id})
        return {'line_id': line.id}

    def record_result(self, line_id, result, seen_price=None):
        """Store what the auditor saw on the shelf for one line."""
        self.ensure_one()
        self._check_in_progress()
        line = self.line_ids.filtered(lambda l: l.id == int(line_id))
        if not line:
            raise UserError(self.env._('This label is not part of the audit.'))
        line._record(result, seen_price)
        return self.get_scanner_data()

    def action_open_scanner(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'pos_shelf_price_guard.shelf_audit_scanner',
            'name': self.name,
            'params': {'audit_id': self.id},
            'context': {'active_id': self.id},
        }

    def action_done(self):
        """Finish: labels found wrong or missing go to the labels to print."""
        self._check_in_progress()
        for audit in self:
            if not audit.checked_count:
                raise UserError(self.env._('Check at least one label before finishing the audit.'))
            bad = audit.line_ids.filtered(lambda l: l.result in self.env['shelf.audit.line']._get_bad_results())
            bad.label_id.action_flag_to_print('audit')
            audit.write({'state': 'done', 'date_done': fields.Datetime.now()})
        return True

    def action_print_report(self):
        return self.env.ref('pos_shelf_price_guard.action_report_shelf_audit').report_action(self)


class ShelfAuditLine(models.Model):
    _name = 'shelf.audit.line'
    _description = 'Shelf Audit Line'
    _order = 'audit_id, sequence, id'

    audit_id = fields.Many2one('shelf.audit', required=True, index=True, ondelete='cascade')
    shop_id = fields.Many2one(related='audit_id.shop_id', store=True, index=True)
    company_id = fields.Many2one(related='audit_id.company_id', store=True)
    currency_id = fields.Many2one(related='audit_id.currency_id')
    sequence = fields.Integer(default=10)
    label_id = fields.Many2one('shelf.label', required=True, ondelete='cascade')
    product_id = fields.Many2one(related='label_id.product_id', store=True)
    shelf = fields.Char(related='label_id.shelf')
    result = fields.Selection(RESULTS, default='todo', required=True)
    expected_price = fields.Monetary(
        string='Till Price', readonly=True, help='Price the label had to show when it was checked.')
    seen_price = fields.Monetary(string='Price on Shelf', readonly=True)
    difference = fields.Monetary(
        compute='_compute_difference', store=True, help='Till price minus the price on the shelf.')
    overcharge = fields.Boolean(
        string='Shelf Below Till', compute='_compute_difference', store=True,
        help='The label shows less than the till charges.')
    checked_date = fields.Datetime(readonly=True)
    checked_by_id = fields.Many2one('res.users', readonly=True)

    @api.depends('result', 'expected_price', 'seen_price')
    def _compute_difference(self):
        for line in self:
            wrong = line.result == 'wrong'
            line.difference = line.expected_price - line.seen_price if wrong else 0.0
            line.overcharge = wrong and line.currency_id.compare_amounts(line.seen_price, line.expected_price) < 0

    @api.model
    def _get_checked_results(self):
        """Results of a checked label (every result but "to check")."""
        return tuple(value for value, _label in RESULTS if value != 'todo')

    @api.model
    def _get_bad_results(self):
        """Results that put the label back on the list to print."""
        return tuple(value for value in self._get_checked_results() if value != 'correct')

    def _get_scanner_data(self):
        self.ensure_one()
        label = self.label_id
        return {
            'id': self.id,
            'product': label.product_id.display_name,
            'barcode': label.product_id.barcode or '',
            'shelf': label.shelf or '',
            'till_price': label.current_price,
            'unit_label': label.current_unit_label or '',
            'result': self.result,
            'seen_price': self.seen_price if self.result == 'wrong' else None,
        }

    def _record(self, result, seen_price=None):
        self.ensure_one()
        if result not in dict(RESULTS):
            raise UserError(self.env._('Unknown audit result.'))
        self.label_id._refresh_till_price()
        expected = self.label_id.current_price
        vals = {
            'result': result,
            'expected_price': expected,
            'seen_price': 0.0,
            'checked_date': fields.Datetime.now() if result != 'todo' else False,
            'checked_by_id': self.env.uid if result != 'todo' else False,
        }
        if result == 'wrong':
            if seen_price is None or seen_price is False or float(seen_price) < 0:
                raise UserError(self.env._('Enter the price shown on the shelf.'))
            seen = self.currency_id.round(float(seen_price))
            vals['seen_price'] = seen
            if not self.currency_id.compare_amounts(seen, expected):
                vals['result'] = 'correct'
        self.write(vals)
        if vals['result'] != 'todo':
            self.label_id.sudo().write({
                'last_audit_date': vals['checked_date'], 'last_audit_result': vals['result']})
