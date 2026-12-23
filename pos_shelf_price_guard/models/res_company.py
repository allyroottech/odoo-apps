# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError

MRP_MODES = [
    ('off', 'Off'),
    ('warn', 'Warn the Cashier'),
    ('cap', 'Charge the MRP'),
]
# Settings that change what labels show: saving them rebuilds the labels.
LABEL_SETTINGS = ('shelf_price_tax_included', 'shelf_max_tiers')


class ResCompany(models.Model):
    """Shelf price settings shared by every label shop of the company."""

    _inherit = 'res.company'

    # Not required: while modules load one by one, records of this model can be created before
    # this module is loaded; an empty value means the default.
    shelf_price_tax_included = fields.Boolean(
        string='Shelf Prices Include Taxes', default=True,
        help='Labels show prices with taxes (most countries). Untick where shelf prices are shown '
             'before sales tax, as in most of the United States.')
    shelf_max_tiers = fields.Integer(
        string='Quantity Prices on Labels', default=3,
        help='Most quantity prices ("3+: 1.50 each") a label shows. 0 = none.')
    shelf_mrp_mode = fields.Selection(
        MRP_MODES, string='Above the MRP', default='warn',
        help='What the POS does when a line costs more than the MRP of the product: '
             'nothing, a warning on the line, or the line is charged at the MRP.')
    shelf_accuracy_target = fields.Float(
        string='Accuracy Target (%)', default=98.0, digits='Shelf Accuracy',
        help='Share of checked labels that must be right for a shelf audit to pass.')
    shelf_accuracy_days = fields.Integer(
        string='Accuracy Period (Days)', default=30,
        help='Label shops show the accuracy and overcharges of this many last days. Empty: the default.')
    shelf_complaint_bonus_factor = fields.Float(
        string='Complaint Bonus (x Difference)', default=0.0,
        help='On a price complaint the customer pays the shelf price, less this many times the '
             'difference. 0 = no bonus.')
    shelf_complaint_bonus_min = fields.Monetary(
        string='Minimum Bonus', currency_field='currency_id', default=0.0)
    shelf_complaint_bonus_max = fields.Monetary(
        string='Maximum Bonus', currency_field='currency_id', default=0.0,
        help='0 = no maximum.')

    @api.constrains('shelf_accuracy_target', 'shelf_complaint_bonus_factor', 'shelf_complaint_bonus_min',
                    'shelf_complaint_bonus_max', 'shelf_max_tiers', 'shelf_accuracy_days')
    def _check_shelf_settings(self):
        for company in self:
            if company.shelf_max_tiers < 0:
                raise ValidationError(self.env._('The number of quantity prices on labels cannot be negative.'))
            if company.shelf_accuracy_days < 0:
                raise ValidationError(self.env._('The accuracy period cannot be negative.'))
            if not 0 <= company.shelf_accuracy_target <= 100:
                raise ValidationError(self.env._('The accuracy target must be between 0 and 100 %.'))
            if min(company.shelf_complaint_bonus_factor, company.shelf_complaint_bonus_min,
                   company.shelf_complaint_bonus_max) < 0:
                raise ValidationError(self.env._('Complaint bonus values cannot be negative.'))
            if company.shelf_complaint_bonus_max and \
                    company.shelf_complaint_bonus_min > company.shelf_complaint_bonus_max:
                raise ValidationError(self.env._('The minimum bonus cannot be above the maximum bonus.'))

    def _get_shelf_setting(self, name):
        """Value of a shelf setting; an unset value means the default of the field."""
        self.ensure_one()
        return self[name] or self._fields[name].default(self)

    def _get_shelf_complaint_bonus(self, difference):
        """Bonus given on a price complaint for an overcharge of ``difference`` per unit."""
        self.ensure_one()
        if difference <= 0 or not self.shelf_complaint_bonus_factor:
            return 0.0
        bonus = max(difference * self.shelf_complaint_bonus_factor, self.shelf_complaint_bonus_min)
        if self.shelf_complaint_bonus_max:
            bonus = min(bonus, self.shelf_complaint_bonus_max)
        return self.currency_id.round(bonus)

    def write(self, vals):
        # Saving the settings writes every field: rebuild the labels only on a real change.
        label_fields = [name for name in LABEL_SETTINGS if name in vals]
        before = {company: [company[name] for name in label_fields] for company in self} if label_fields else {}
        res = super().write(vals)
        changed = self.filtered(lambda company: company in before and before[company] != [
            company[name] for name in label_fields])
        if changed:
            self.env['shelf.label.shop'].sudo().search([('company_id', 'in', changed.ids)])._refresh_labels()
        return res
