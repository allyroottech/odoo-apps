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

from odoo import fields, models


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

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['sale_cover_user_id']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ['sale_cover_user_id']

    def _sale_is_away(self):
        """Out-of-office (user preferences) or, when Time Off is installed,
        on approved time off today."""
        self.ensure_one()
        if self.is_out_of_office:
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
