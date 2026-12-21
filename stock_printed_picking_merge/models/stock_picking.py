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

from markupsafe import Markup

from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    lines_added_after_print = fields.Boolean(
        string="Changed After Printing",
        copy=False,
        readonly=True,
        help="Lines were added after this transfer was printed. Print it "
             "again so the paper copy is complete.",
    )

    def write(self, vals):
        if vals.get('printed'):
            vals = dict(vals, lines_added_after_print=False)
        return super().write(vals)

    def _note_lines_added_after_print(self, moves):
        self.ensure_one()
        items = Markup('').join(
            Markup('<li>%s: %s %s</li>') % (
                move.product_id.display_name,
                move.product_uom_qty,
                move.product_uom.name,
            )
            for move in moves
        )
        self.lines_added_after_print = True
        self.sudo().message_post(
            body=Markup('%s<ul>%s</ul>%s') % (
                self.env._("Lines added after this transfer was printed:"),
                items,
                self.env._("Print the transfer again so the paper copy is complete."),
            ),
            subtype_xmlid='mail.mt_note',
        )
