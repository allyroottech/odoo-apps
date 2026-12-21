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
from odoo.tools.sql import column_exists, create_column


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # Odoo 19 has this field on sales order lines; Odoo 18 does not. Stored so
    # lines can be grouped by product category.
    categ_id = fields.Many2one(
        related='product_id.categ_id', string="Product Category", store=True)

    def _auto_init(self):
        # Fill the new column with one SQL query instead of recomputing every
        # sales order line through the ORM on install.
        if not column_exists(self.env.cr, 'sale_order_line', 'categ_id'):
            create_column(self.env.cr, 'sale_order_line', 'categ_id', 'int4')
            self.env.cr.execute("""
                UPDATE sale_order_line sol
                   SET categ_id = pt.categ_id
                  FROM product_product pp
                  JOIN product_template pt ON pt.id = pp.product_tmpl_id
                 WHERE pp.id = sol.product_id
            """)
        return super()._auto_init()
