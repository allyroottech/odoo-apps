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

from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase


class TotalDemandCase(TransactionCase):
    """Screw (component) is used:
    - in Bracket (manufactured, 4 screws per bracket),
    - in Shelf Kit (kit: 2 brackets + 6 screws),
    - in Table (manufactured: 8 screws).
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env['res.users'])
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.dozen = cls.env.ref('uom.product_uom_dozen')
        cls.partner = cls.env['res.partner'].create({'name': 'PTD Customer'})
        Product = cls.env['product.product']
        cls.screw = Product.create({'name': 'PTD Screw', 'is_storable': True, 'list_price': 1})
        cls.bracket = Product.create({'name': 'PTD Bracket', 'is_storable': True, 'list_price': 5})
        cls.kit = Product.create({'name': 'PTD Shelf Kit', 'is_storable': False, 'list_price': 50})
        cls.table = Product.create({'name': 'PTD Table', 'is_storable': True, 'list_price': 200})
        cls.bom_bracket = cls._bom(cls.bracket, 'normal', [(cls.screw, 4)])
        cls.bom_kit = cls._bom(cls.kit, 'phantom', [(cls.bracket, 2), (cls.screw, 6)])
        cls.bom_table = cls._bom(cls.table, 'normal', [(cls.screw, 8)])

    @classmethod
    def _bom(cls, product, bom_type, lines, qty=1.0, uom=None, variant=True, **extra):
        return cls.env['mrp.bom'].create({
            'product_tmpl_id': product.product_tmpl_id.id,
            'product_id': product.id if variant else False,
            'type': bom_type,
            'product_qty': qty,
            'product_uom_id': (uom or product.uom_id).id,
            'bom_line_ids': [
                (0, 0, {'product_id': comp.id, 'product_qty': comp_qty,
                        'product_uom_id': (comp_uom[0] if comp_uom else comp.uom_id).id})
                for comp, comp_qty, *comp_uom in lines
            ],
            **extra,
        })

    def _sell(self, product, qty, days_ago=10, uom=None, confirm=True, company=None, partner=None):
        env = self.env
        if company:
            env = self.env(context=dict(self.env.context, allowed_company_ids=[company.id]))
        order = env['sale.order'].create({
            'partner_id': (partner or self.partner).id,
            'company_id': (company or self.env.company).id,
            'order_line': [(0, 0, {
                'product_id': product.id, 'product_uom_qty': qty,
                'product_uom_id': (uom or product.uom_id).id,
            })],
        })
        if confirm:
            order.action_confirm()
        order.date_order = fields.Datetime.now() - timedelta(days=days_ago)
        order.flush_recordset()
        return order

    def _demand(self, product, days=365):
        return product._get_total_demand(self.today - timedelta(days=days), self.today)
