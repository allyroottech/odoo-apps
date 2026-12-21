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

from odoo import SUPERUSER_ID, api, fields, models

from .sale_order_line import FORCE, HOLD


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    sale_extra_pending = fields.Boolean(
        string="Extras Not on Sales Order",
        compute='_compute_sale_extra_pending',
        store=True,
        help="Products were delivered or returned on this transfer that are "
             "not on its sales order.",
    )

    @api.depends('state', 'sale_id', 'move_ids.state', 'move_ids.picked', 'move_ids.sale_line_id',
                 'sale_id.order_line.product_id')
    def _compute_sale_extra_pending(self):
        for picking in self:
            picking.sale_extra_pending = bool(picking._get_sale_extra_moves())

    def _get_sale_extra_moves(self):
        return self.move_ids.filtered(lambda move: move._is_sale_delivered_extra())

    def _action_done(self):
        if self.env.context.get(FORCE):
            return super()._action_done()
        res = super(StockPicking, self.with_context(**{HOLD: True}))._action_done()
        for picking in self:
            if picking.sale_id.company_id.sale_auto_add_delivered_extras:
                continue
            moves = picking._get_sale_extra_moves()
            if moves:
                picking._notify_sale_extras_held(moves)
        return res

    @staticmethod
    def _sale_extra_lines(moves):
        return Markup('').join(
            Markup('<li>%s: %s %s</li>') % (
                move.product_id.display_name,
                -move.quantity if move.location_id.usage == 'customer' else move.quantity,
                move.product_uom.name,
            )
            for move in moves
        )

    def _sale_extra_activity_summary(self):
        return self.env._("Check delivered products not on the order")

    def _notify_sale_extras_held(self, moves):
        self.ensure_one()
        order = self.sale_id
        items = self._sale_extra_lines(moves)
        intro = self.env._("Delivered on %(picking)s but not on the sales order:", picking=self.name)
        hint = self.env._(
            "The sales order was not changed. If these products should be invoiced, "
            "open the transfer and use \"Add to Sales Order\".")
        body = Markup('%s<ul>%s</ul>%s') % (intro, items, hint)
        picking = self._sale_extra_poster()
        order = order.with_env(picking.env)
        picking.message_post(body=body, subtype_xmlid='mail.mt_note')
        order.message_post(body=body, subtype_xmlid="mail.mt_note")
        if not order.user_id:
            return  # nobody to assign: the note on the order is enough
        order.activity_schedule(
            'mail.mail_activity_data_todo',
            user_id=order.user_id.id,
            summary=self._sale_extra_activity_summary(),
            note=body,
        )

    def _sale_extra_poster(self):
        """Records to post notes and activities with. Warehouse users often
        have no email address: Odoo 18 then refuses to post and cannot send
        the activity email, so OdooBot writes in their place."""
        if self.env.user.email:
            return self.sudo()
        return self.with_user(SUPERUSER_ID)

    def action_add_extras_to_sale_order(self):
        for picking in self:
            moves = picking._get_sale_extra_moves()
            if not moves:
                continue
            order = picking.sale_id
            next_sequence = max(order.order_line.mapped('sequence'), default=0)
            vals_list = []
            for move in moves:
                next_sequence += 1
                vals_list.append(move._sale_extra_line_vals(sequence=next_sequence))
            self.env['sale.order.line'].with_context(
                skip_procurement=True, **{FORCE: True}).create(vals_list)
            added = moves.filtered('sale_line_id')
            if added:
                body = Markup('%s<ul>%s</ul>') % (
                    self.env._("Added to the sales order from %(picking)s:", picking=picking.name),
                    self._sale_extra_lines(added),
                )
                poster = picking._sale_extra_poster()
                poster.sale_id.message_post(body=body, subtype_xmlid='mail.mt_note')
                poster.message_post(body=body, subtype_xmlid='mail.mt_note')
            if not order.sale_extra_pending:
                # Nothing left to review on any delivery: close the reminder.
                picking._sale_extra_poster().sale_id.activity_ids.filtered(
                    lambda act: act.summary == self._sale_extra_activity_summary()
                ).action_feedback(feedback=self.env._("Added to the sales order."))
        return True
