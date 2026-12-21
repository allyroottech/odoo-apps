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

from textwrap import shorten

from markupsafe import Markup

from odoo import api, fields, models
from odoo.tools import format_datetime, html2plaintext


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    customer_reply_pending = fields.Boolean(
        string="Customer Replied",
        copy=False, readonly=True, index=True,
        help="The customer wrote on this order and nobody has answered yet.",
    )
    customer_reply_date = fields.Datetime(string="Customer Reply On", copy=False, readonly=True)
    salesperson_away = fields.Boolean(
        compute='_compute_salesperson_away',
        search='_search_salesperson_away')
    sales_cover_user_id = fields.Many2one(
        'res.users', string="Sales Cover", compute='_compute_salesperson_away')
    reply_watch_pending_text = fields.Char(compute='_compute_reply_watch_texts')
    reply_watch_away_text = fields.Char(compute='_compute_reply_watch_texts')

    @api.depends('customer_reply_pending', 'customer_reply_date', 'salesperson_away', 'sales_cover_user_id')
    def _compute_reply_watch_texts(self):
        for order in self:
            order.reply_watch_pending_text = order.customer_reply_pending and self.env._(
                "The customer replied on %(date)s and is waiting for an answer.",
                date=format_datetime(self.env, order.customer_reply_date, dt_format='short'),
            )
            if not order.salesperson_away:
                order.reply_watch_away_text = False
            elif order.sales_cover_user_id:
                order.reply_watch_away_text = self.env._(
                    "%(salesperson)s is away. Customer replies go to %(cover)s.",
                    salesperson=order.user_id.name, cover=order.sales_cover_user_id.name)
            else:
                order.reply_watch_away_text = self.env._(
                    "%(salesperson)s is away and nobody is set to cover customer replies.",
                    salesperson=order.user_id.name)

    @api.depends('user_id', 'team_id')
    def _compute_salesperson_away(self):
        for order in self:
            away = bool(order.user_id) and order.user_id._sale_is_away()
            order.salesperson_away = away
            order.sales_cover_user_id = order._get_sales_cover_user() if away else False

    def _search_salesperson_away(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        users = self.env['res.users'].search([('share', '=', False)])
        away = users.filtered(lambda user: user._sale_is_away())
        positive = (operator == '=') == value
        return [('user_id', 'in' if positive else 'not in', away.ids)]

    def _get_sales_cover_user(self):
        """Colleague covering for the away salesperson: their own Sales Cover,
        else the team leader. Never the salesperson, someone who is away, or
        someone who cannot open this order (e.g. "own documents only")."""
        self.ensure_one()
        salesperson = self.user_id
        for candidate in (salesperson.sale_cover_user_id, self.team_id.user_id):
            if (candidate and candidate != salesperson and candidate.active
                    and not candidate.share and not candidate._sale_is_away()
                    and self.with_user(candidate).has_access('read')):
                return candidate
        return self.env['res.users']

    # ------------------------------------------------------------------ chatter
    @api.model
    def _is_customer_message(self, message):
        if message.message_type not in ('email', 'comment'):
            return False
        if message.is_internal or message.subtype_id.internal:
            return False
        author_users = message.author_id.user_ids
        return not author_users.filtered(lambda user: not user.share)

    @api.model
    def _is_answer_to_customer(self, message):
        if message.message_type not in ('comment', 'email', 'email_outgoing'):
            return False
        if message.is_internal or message.subtype_id.internal:
            return False
        return bool(message.author_id.user_ids.filtered(lambda user: not user.share))

    def _message_post_after_hook(self, message, msg_vals):
        res = super()._message_post_after_hook(message, msg_vals)
        self._handle_reply_watch(message)
        return res

    def _handle_reply_watch(self, message):
        for order in self:
            if order._is_customer_message(message):
                order.sudo().write({
                    'customer_reply_pending': True,
                    'customer_reply_date': message.date or fields.Datetime.now(),
                })
                if order.user_id and order.user_id._sale_is_away():
                    order._schedule_cover_activity(message)
            elif order.customer_reply_pending and order._is_answer_to_customer(message):
                order.sudo().customer_reply_pending = False

    def _schedule_cover_activity(self, message):
        self.ensure_one()
        cover = self._get_sales_cover_user()
        if not cover:
            self.sudo().message_post(
                body=self.env._(
                    "%(customer)s replied while %(salesperson)s is away, and no colleague "
                    "is set to cover. Set a Sales Cover in %(salesperson)s's preferences "
                    "or a leader on the sales team.",
                    customer=message.author_id.display_name or message.email_from or self.env._("The customer"),
                    salesperson=self.user_id.name),
                subtype_xmlid='mail.mt_note',
            )
            return
        activity_type = self.env.ref('sale_absent_reply_watch.mail_activity_type_customer_reply')
        if self.sudo().activity_ids.filtered(
                lambda act: act.activity_type_id == activity_type and act.user_id == cover):
            return
        excerpt = shorten(html2plaintext(message.body or ''), 300, placeholder='...') or message.subject or ''
        self.sudo().activity_schedule(
            activity_type_id=activity_type.id,
            user_id=cover.id,
            summary=self.env._("Customer replied while %(salesperson)s is away", salesperson=self.user_id.name),
            note=Markup('<p>%s</p><blockquote>%s</blockquote>') % (
                self.env._("From %(customer)s:", customer=message.author_id.display_name or message.email_from or ''),
                excerpt,
            ),
        )

    def action_mark_reply_handled(self):
        self.sudo().customer_reply_pending = False
        return True
