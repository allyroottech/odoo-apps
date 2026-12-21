# -*- coding: utf-8 -*-
################################################################################
#
#    AllyRoot Tech
#
#    Copyright (C) 2026-TODAY AllyRoot Tech (info@allyroottech.com).
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    sale_cover_user_id = fields.Many2one(
        'res.users', string="Sales Cover",
        domain="[('share', '=', False), ('id', '!=', id)]",
        help="Colleague who gets an activity when a customer replies on one of "
             "your quotations or sales orders while you are away. They need "
             "access to all sales documents. Empty: the leader of the order's "
             "sales team.",
    )

    # Odoo 18 has no out-of-office dates of its own (they arrive in 19).
    sale_away_from = fields.Datetime(
        string="Away From",
        help="From this moment, customer replies on your quotations and sales "
             "orders go to your sales cover.")
    sale_away_to = fields.Datetime(
        string="Away Until",
        help="Leave empty if you don't know when you are back: clear "
             "'Away From' when you return.")
    sale_is_away = fields.Boolean(
        string="Away", compute='_compute_sale_is_away',
        help="Inside the 'Away From' / 'Away Until' period.")

    _sql_constraints = [
        ('sale_away_dates_order',
         'CHECK(sale_away_to IS NULL OR sale_away_from IS NULL OR sale_away_to >= sale_away_from)',
         "'Away Until' must be after 'Away From'."),
    ]

    SALE_AWAY_SELF_FIELDS = ['sale_cover_user_id', 'sale_away_from', 'sale_away_to']

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + self.SALE_AWAY_SELF_FIELDS + ['sale_is_away']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + self.SALE_AWAY_SELF_FIELDS

    @api.depends('sale_away_from', 'sale_away_to')
    def _compute_sale_is_away(self):
        """Away once 'Away From' is in the past; 'Away Until' is optional."""
        now = self.env.cr.now()
        for user in self:
            user.sale_is_away = bool(
                user.sale_away_from and not user.share
                and user.sale_away_from <= now
                and (not user.sale_away_to or now <= user.sale_away_to))

    def _sale_is_away(self):
        """Away dates (user preferences) or, when Time Off is installed,
        on approved time off today."""
        self.ensure_one()
        if self.sale_is_away:
            return True
        Employee = self.env.get('hr.employee')
        if Employee is None or 'is_absent' not in Employee._fields:
            return False
        employees = self.sudo().employee_ids.filtered(
            lambda employee: employee.company_id in self.company_ids)
        # is_absent has no dependencies: a value read earlier in the same
        # transaction would be stale once time off is approved.
        employees.invalidate_recordset(['is_absent'])
        return any(employees.mapped('is_absent'))
