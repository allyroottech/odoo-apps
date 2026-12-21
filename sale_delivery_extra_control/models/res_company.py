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


class ResCompany(models.Model):
    _inherit = 'res.company'

    sale_auto_add_delivered_extras = fields.Boolean(
        string="Add Delivered Extras to Sales Orders Automatically",
        default=False,
        help="Odoo standard: a product that was delivered (or returned) on a "
             "delivery of a sales order but is not on that order gets a new "
             "order line as soon as the delivery is validated. Leave this off "
             "to keep the sales order unchanged and add such products only "
             "after review, from the delivery.",
    )
