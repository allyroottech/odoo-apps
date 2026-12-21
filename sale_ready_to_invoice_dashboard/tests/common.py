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

import datetime

from dateutil.relativedelta import relativedelta
from lxml import etree

from odoo import fields
from odoo.fields import Command
from odoo.tests import Form
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools.safe_eval import safe_eval

PENDING_DOMAIN = [('invoice_status', '=', 'to invoice'), ('delivery_status', '=', 'full')]


class ReadyToInvoiceCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.partner = cls.env['res.partner'].create({'name': 'RTI Customer'})
        cls.product = cls._create_storable('RTI Storable', 'delivery')
        cls.product_ordered = cls._create_storable('RTI Storable (ordered)', 'order')
        cls.service = cls.env['product.product'].create({
            'name': 'RTI Service', 'type': 'service', 'invoice_policy': 'order', 'list_price': 50,
        })
        cls.salesman_1 = new_test_user(cls.env, 'rti_salesman_1', groups='sales_team.group_sale_salesman')
        cls.salesman_2 = new_test_user(cls.env, 'rti_salesman_2', groups='sales_team.group_sale_salesman')

    @classmethod
    def _create_storable(cls, name, invoice_policy):
        product = cls.env['product.product'].create({
            'name': name, 'type': 'consu', 'is_storable': True,
            'invoice_policy': invoice_policy, 'list_price': 100,
        })
        cls.env['stock.quant']._update_available_quantity(product, cls.warehouse.lot_stock_id, 1000)
        return product

    def _create_order(self, lines, user=None, confirm=True, **vals):
        """lines: list of (product, qty)."""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': (user or self.env.user).id,
            'order_line': [Command.create({'product_id': p.id, 'product_uom_qty': q}) for p, q in lines],
            **vals,
        })
        if confirm:
            order.action_confirm()
        return order

    def _validate(self, picking, quantity=None, backorder=None):
        """Validate ``picking``; ``quantity`` (per move) defaults to the full demand.
        ``backorder`` is 'create' / 'cancel' when a partial validation opens the wizard."""
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty if quantity is None else quantity
            move.picked = True
        res = picking.button_validate()
        if isinstance(res, dict) and res.get('res_model') == 'stock.backorder.confirmation':
            wizard = Form.from_action(self.env, res).save()
            if backorder == 'cancel':
                wizard.process_cancel_backorder()
            else:
                wizard.process()
        self.assertEqual(picking.state, 'done')
        return picking

    def _create_return(self, picking, quantity=None):
        """Return ``quantity`` (per move, default: everything) of ``picking``
        through the return wizard (v19 has no ``stock.picking._create_return()``;
        the wizard holds that logic)."""
        wizard = Form(self.env['stock.return.picking'].with_context(
            active_ids=picking.ids, active_id=picking.id, active_model='stock.picking')).save()
        for line in wizard.product_return_moves:
            line.quantity = line.move_id.quantity if quantity is None else quantity
        return wizard._create_return()

    def _set_done_date(self, picking, dt):
        picking.write({'date_done': dt})

    def _outgoing(self, order):
        return order.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))

    def _deliver_all(self, order, dt=None):
        pickings = self.env['stock.picking']
        # multi-step chains: validate whatever is ready until nothing is left
        for _i in range(5):
            todo = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
            if not todo:
                break
            for picking in todo.sorted('id'):
                if picking.state == 'assigned' or not picking.move_ids.move_orig_ids:
                    pickings |= self._validate(picking)
        if dt:
            self._set_done_date(pickings, dt)
        return pickings

    def _invoice(self, order, post=True):
        invoice = order._create_invoices()
        if post:
            invoice.action_post()
        return invoice

    def _pending(self, user=None, extra=()):
        SaleOrder = self.env['sale.order'].with_user(user) if user else self.env['sale.order']
        return SaleOrder.search(PENDING_DOMAIN + list(extra))

    # --- helpers to evaluate the UI definitions exactly as declared ---------

    def _action_domain(self, xmlid, user):
        action = self.env.ref(xmlid)
        return safe_eval(action.domain, {'uid': user.id, 'user': user})

    def _aging_filter_domain(self, user=None, today=None):
        """Evaluate the 'Delivered, Not Invoiced (7+ days)' filter domain the
        way the web client does (context_today = today in the user's tz)."""
        user = user or self.env.user
        arch = self.env['sale.order'].with_user(user).get_views(
            [(self.env.ref('sale.sale_order_view_search_inherit_sale').id, 'search')]
        )['views']['search']['arch']
        node = etree.fromstring(arch).xpath("//filter[@name='delivered_not_invoiced_aging']")
        self.assertEqual(len(node), 1, "aging filter missing from the search view")
        today = today or fields.Date.context_today(self.env['res.users'].with_user(user).with_context(tz=user.tz))
        return safe_eval(node[0].get('domain'), {
            'context_today': lambda: datetime.datetime.combine(today, datetime.time()),
            'relativedelta': relativedelta,
        })
