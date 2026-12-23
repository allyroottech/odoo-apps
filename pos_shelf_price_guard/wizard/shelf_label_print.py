# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import UserError

REPORTS = {
    'a4': 'pos_shelf_price_guard.action_report_shelf_label_a4',
    'roll': 'pos_shelf_price_guard.action_report_shelf_label_roll',
}


class ShelfLabelPrint(models.TransientModel):
    """Print labels, and record that the shelves now show them."""

    _name = 'shelf.label.print'
    _description = 'Print Shelf Labels'

    label_ids = fields.Many2many('shelf.label', string='Labels')
    mode = fields.Selection(
        [('now', 'Prices in Force Now'), ('tomorrow', "Prices at Tomorrow's Opening")],
        default='now', required=True)
    layout = fields.Selection('_get_layouts', default=lambda self: next(iter(REPORTS)), required=True)
    use_facings = fields.Boolean(
        string='One Copy per Label on Shelf', default=True,
        help='Print as many copies as the product has labels on the shelves.')
    label_count = fields.Integer(compute='_compute_label_count')

    @api.model
    def _get_layouts(self):
        """Label layouts, described from the paper format of their report."""
        layouts = []
        for key, xmlid in REPORTS.items():
            report = self.env.ref(xmlid, raise_if_not_found=False)
            if not report:
                layouts.append((key, key))
                continue
            size = self.env['report.' + report.report_name]._get_layout()
            layouts.append((key, self.env._(
                '%(report)s: %(count)s per page, %(width)s x %(height)s mm', report=report.name,
                count=size['per_page'], width=round(size['size'][0]), height=round(size['size'][1]))))
        return layouts

    @api.depends('label_ids', 'use_facings', 'mode')
    def _compute_label_count(self):
        for wizard in self:
            labels = wizard._get_labels()
            wizard.label_count = sum(labels.mapped('facings')) if wizard.use_facings else len(labels)

    def _get_labels(self):
        labels = self.label_ids.filtered(lambda label: label.state != 'remove')
        if self.mode == 'tomorrow':
            labels = labels.filtered('next_date')
        return labels

    def action_print(self):
        self.ensure_one()
        labels = self._get_labels()
        if not labels:
            raise UserError(self.env._('There is no label to print.'))
        if self.mode == 'now':
            labels._refresh_till_price()
            labels = labels.filtered(lambda label: label.active and label.state != 'remove')
            labels._mark_printed()
        else:
            labels._mark_printed_in_advance()
            labels = labels.filtered('advance_date')
        if not labels:
            raise UserError(self.env._('There is no label to print.'))
        data = {'mode': self.mode, 'use_facings': self.use_facings}
        # Shelf labels do not use the company's document layout: no layout set-up first.
        return self.env.ref(REPORTS[self.layout]).report_action(labels, data=data, config=False)
