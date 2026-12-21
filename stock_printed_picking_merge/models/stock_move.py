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

from collections import defaultdict

from odoo import models
from odoo.fields import Domain


def _without_printed_condition(domain):
    """Neutralise the ``printed = False`` condition of a picking search domain.

    The condition is replaced by an always-true one instead of being removed,
    so a list domain that other modules combine with prefix operators keeps
    its arity.
    """
    if isinstance(domain, Domain):
        return domain.map_conditions(
            lambda cond: Domain.TRUE if cond.field_expr == 'printed' else cond)
    return [
        ('printed', 'in', [True, False])
        if isinstance(leaf, (list, tuple)) and len(leaf) == 3 and leaf[0] == 'printed'
        else leaf
        for leaf in domain
    ]


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _search_picking_for_assignation_domain(self):
        domain = super()._search_picking_for_assignation_domain()
        company = self.company_id or self.env.company
        if company.picking_merge_printed:
            domain = _without_printed_condition(domain)
        return domain

    def _assign_picking(self):
        res = super()._assign_picking()
        added = defaultdict(lambda: self.env['stock.move'])
        for move in self:
            picking = move.picking_id
            if picking.printed and picking.company_id.picking_merge_printed:
                added[picking] |= move
        for picking, moves in added.items():
            picking._note_lines_added_after_print(moves)
        return res
