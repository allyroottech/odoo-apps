# -*- coding: utf-8 -*-

from itertools import combinations

from markupsafe import Markup

from odoo import _, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import formatLang

# Safety caps for the subset-sum search (keeps closing fast on busy sessions).
MAX_CANDIDATES = 200          # payments considered per payment method
MAX_TRIPLE_CANDIDATES = 60    # combinations of 3 only searched below this size
MAX_SUGGESTIONS = 5           # suggestions returned per mismatch


class PosSession(models.Model):
    _inherit = 'pos.session'

    # -------------------------------------------------------------------------
    # Closing popup data
    # -------------------------------------------------------------------------
    def get_closing_control_data(self):
        """Add the ``tm_require_count`` flag to each non-cash payment method.

        The closing popup uses this flag to leave the counted total empty for the
        methods that must be counted manually.

        :return: closing control data of the session, with ``tm_require_count`` set on
            every entry of ``non_cash_payment_methods``
        :rtype: dict
        """
        data = super().get_closing_control_data()
        non_cash = data.get('non_cash_payment_methods') or []
        for pm, method in zip(non_cash, self.env['pos.payment.method'].browse([pm['id'] for pm in non_cash])):
            pm['tm_require_count'] = self._tm_method_requires_count(method)
        return data

    def _tm_method_requires_count(self, method):
        """Check whether a payment method must be counted manually at closing.

        Only bank methods that have the option enabled and are not driven by an
        integrated payment provider qualify.

        :param pos.payment.method method: payment method to check
        :return: True if the cashier must type the counted total
        :rtype: bool
        """
        return method.type == 'bank' and method.tm_require_count and not method.payment_provider

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def _tm_user_can_fix(self):
        """Check whether the current user may correct payment methods.

        :return: True if the user belongs to the tender correction group
        :rtype: bool
        """
        return self.env.user.has_group('pos_tender_mismatch.group_tender_correction')

    def _tm_tolerance(self):
        """Compute the largest gap still considered a match.

        It is half the rounding of the currency, or the cash rounding of the point of
        sale when that is larger, so that rounded cash payments are still matched.

        :return: tolerance, in the session currency
        :rtype: float
        """
        self.ensure_one()
        tolerance = self.currency_id.rounding / 2
        config = self.config_id
        if config.cash_rounding and config.rounding_method:
            tolerance = max(tolerance, config.rounding_method.rounding)
        return tolerance

    def _tm_expected_amounts(self, data):
        """Get the expected amount of each payment method counted at closing.

        Uses the same figures as the closing popup: the default cash method and the
        other bank and cash methods.

        :param dict data: result of ``get_closing_control_data``
        :return: expected amount by payment method id
        :rtype: dict
        """
        expected = {}
        cash = data.get('default_cash_details') or {}
        if cash.get('id'):
            expected[cash['id']] = cash['amount']
        # Odoo 20 lets the cashier count bank methods and additional cash methods.
        for pm in data.get('non_cash_payment_methods') or []:
            if pm.get('type') in ('bank', 'cash'):
                expected[pm['id']] = pm['amount']
        return expected

    def _tm_check_fixable(self, payment, target=None):
        """Check whether the payment method of a payment can be safely changed.

        It cannot be changed when it is a change line, when its order is no longer
        paid or is invoiced, when it was confirmed by an integrated payment provider,
        when it was made in a foreign currency, when the target method is Customer
        Account, or when its order gave change in the same method.

        :param pos.payment payment: payment to check
        :param target: payment method the payment would be moved to, if known
        :type target: pos.payment.method or None
        :return: ``(True, '')`` if it can be changed, otherwise ``(False, reason)``
        :rtype: tuple
        """
        order = payment.pos_order_id
        if payment.is_change:
            return False, _("Change lines cannot be corrected.")
        if order.state != 'paid':
            return False, _("Order %s is no longer in the 'Paid' state.", order.name)
        if order.account_move:
            return False, _("Order %s is invoiced: correct it manually from the invoice.", order.name)
        if payment.transaction_id or payment.payment_method_id.payment_provider:
            return False, _("Payment was confirmed by an integrated payment provider.")
        if payment.foreign_currency_id and payment.foreign_currency_id != self.currency_id:
            return False, _("Payment was made in a foreign currency: correct it manually.")
        if target and target.type == 'pay_later':
            return False, _("Customer Account cannot be used as a correction target.")
        method = payment.payment_method_id
        if any(p.is_change and p.payment_method_id == method for p in order.payment_ids):
            return False, _("Order %s gave change in this method: correct it manually.", order.name)
        return True, ''

    def _tm_candidate_payments(self, method):
        """Get the payments of the session that may be recorded under the wrong method.

        Change lines are left out. Only the ``MAX_CANDIDATES`` most recent payments
        are kept.

        :param pos.payment.method method: payment method the payments are recorded under
        :return: candidate payments, most recent first
        :rtype: pos.payment
        """
        payments = self._get_closed_orders().payment_ids.filtered(
            lambda p: p.payment_method_id == method and not p.is_change
        )
        return payments.sorted(lambda p: p.payment_date or p.create_date, reverse=True)[:MAX_CANDIDATES]

    def _tm_match_groups(self, payments, target, tolerance):
        """Find groups of payments whose amounts add up to a target amount.

        Single payments are tried first, then pairs, then triples; each step only runs
        when the previous one found nothing. Triples are skipped when there are more
        than ``MAX_TRIPLE_CANDIDATES`` payments.

        :param pos.payment payments: candidate payments
        :param float target: amount the payments must add up to
        :param float tolerance: largest gap still considered a match
        :return: matching groups, each a tuple of ``pos.payment`` records
        :rtype: list
        """
        items = list(zip(payments.mapped('amount'), payments))
        singles = [(p,) for a, p in items if abs(a - target) <= tolerance]
        if singles:
            return singles
        groups = [(p, q) for (a, p), (b, q) in combinations(items, 2) if abs(a + b - target) <= tolerance]
        if groups or len(items) > MAX_TRIPLE_CANDIDATES:
            return groups
        return [
            (p, q, r) for (a, p), (b, q), (c, r) in combinations(items, 3)
            if abs(a + b + c - target) <= tolerance
        ]

    def _tm_group_sort_key(self, group, checks):
        """Build the key that ranks suggestions, best first.

        Groups with fewer payments come first, then fixable groups, then groups
        without card terminal data (card number or reference), then the most recent.

        :param tuple group: ``pos.payment`` records of one suggestion
        :param dict checks: result of ``_tm_check_fixable`` by payment id, for the
            payment method the payments would be moved to
        :return: sort key for ``sorted``
        :rtype: tuple
        """
        # sorted() ascending -> negate what should come first
        return (
            len(group),
            not all(checks[p.id][0] for p in group),
            any(p.card_no or p.payment_ref_no for p in group),
            -max((p.payment_date or p.create_date) for p in group).timestamp(),
        )

    def _tm_serialize_group(self, group, wrong_method, right_method, checks):
        """Convert a group of payments into a suggestion for the closing popup.

        :param tuple group: ``pos.payment`` records of the suggestion
        :param pos.payment.method wrong_method: method the payments are recorded under
        :param pos.payment.method right_method: method the payments were probably made with
        :param dict checks: result of ``_tm_check_fixable`` by payment id, for
            ``right_method``
        :return: suggestion with the details of each payment, the total, both payment
            methods and whether every payment can be fixed
        :rtype: dict
        """
        payments = []
        for p in group:
            order = p.pos_order_id
            ok, reason = checks[p.id]
            payments.append({
                'id': p.id,
                'order_id': order.id,
                'order_name': order.pos_reference or order.name,
                'amount': p.amount,
                'payment_date': p.payment_date and p.payment_date.isoformat(),
                'cashier': order.user_id.name or '',
                'fixable': ok,
                'reason': reason,
            })
        return {
            'payment_ids': [p.id for p in group],
            'payments': payments,
            'total': sum(p.amount for p in group),
            'from_method_id': wrong_method.id,
            'from_method_name': wrong_method.name,
            'to_method_id': right_method.id,
            'to_method_name': right_method.name,
            'fixable': all(p['fixable'] for p in payments),
        }

    # -------------------------------------------------------------------------
    # Public RPC: detection
    # -------------------------------------------------------------------------
    def tm_find_mismatches(self, counted):
        """Find payments probably recorded under the wrong payment method.

        A payment of amount P recorded under method W instead of method R makes W
        short by P and R over by P. For every pair of methods with such mirror
        differences, the payments of W that add up to P are suggested.

        :param dict counted: counted amount by payment method id, as typed by the
            cashier in the closing popup; invalid entries are ignored
        :return: dict with ``mismatches`` (method pairs with mirror differences),
            ``suggestions`` (ranked groups of payments) and ``can_fix`` (whether the
            current user may correct them)
        :rtype: dict
        :raises AccessError: if the current user is not a POS user
        """
        self.ensure_one()
        if not self.env.user.has_group('point_of_sale.group_pos_user'):
            raise AccessError(_("You don't have the access rights to check closing differences."))

        expected = self._tm_expected_amounts(self.get_closing_control_data())
        tolerance = self._tm_tolerance()

        diffs = {}
        for key, value in (counted or {}).items():
            try:
                method_id, amount = int(key), float(value)
            except (TypeError, ValueError):
                continue
            if method_id in expected:
                diffs[method_id] = amount - expected[method_id]

        by_id = dict(zip(diffs, self.env['pos.payment.method'].browse(list(diffs))))
        mismatches, suggestions = [], []

        # A payment of amount P recorded under W instead of R gives diff[W] = -P and
        # diff[R] = +P. So for every mirror pair, look in W for payments summing to -diff[W].
        for wrong_id, wrong_diff in diffs.items():
            if abs(wrong_diff) <= tolerance:
                continue
            wrong_method = by_id[wrong_id]
            groups = None  # same for every right method: searched once, on the first mirror
            for right_id, right_diff in diffs.items():
                if right_id == wrong_id or abs(wrong_diff + right_diff) > tolerance:
                    continue
                if groups is None:
                    groups = self._tm_match_groups(
                        self._tm_candidate_payments(wrong_method), -wrong_diff, tolerance
                    )
                if not groups:
                    continue
                right_method = by_id[right_id]
                mismatches.append({
                    'from_method_id': wrong_id,
                    'from_method_name': wrong_method.name,
                    'to_method_id': right_id,
                    'to_method_name': right_method.name,
                    'amount': -wrong_diff,
                })
                checks = {p.id: self._tm_check_fixable(p, right_method) for g in groups for p in g}
                suggestions.extend(
                    self._tm_serialize_group(g, wrong_method, right_method, checks)
                    for g in sorted(groups, key=lambda g: self._tm_group_sort_key(g, checks))[:MAX_SUGGESTIONS]
                )

        return {
            'mismatches': mismatches,
            'suggestions': suggestions,
            'can_fix': self._tm_user_can_fix(),
        }

    # -------------------------------------------------------------------------
    # Public RPC: correction
    # -------------------------------------------------------------------------
    def tm_apply_fix(self, payment_ids, target_method_id, reason=False):
        """Move payments to the payment method they were really made with.

        Only allowed before the session is closed, so that the session journal entry
        is created with the right figures and no difference entry is needed. Each
        change is logged in ``pos.tender.correction`` and posted in the chatter of the
        order and of the session.

        :param list payment_ids: ids of the ``pos.payment`` records to correct
        :param int target_method_id: id of the payment method to move them to
        :param reason: optional reason, saved in the log and the chatter
        :type reason: str or bool
        :return: refreshed closing control data, in the format of
            ``get_closing_control_data``
        :rtype: dict
        :raises AccessError: if the current user may not correct payment methods
        :raises UserError: if the session is closed, the target method is not
            available in this point of sale, or a payment cannot be corrected
        """
        self.ensure_one()
        if not self._tm_user_can_fix():
            raise AccessError(_("You are not allowed to correct payment methods."))
        if self.state not in ('opened', 'closing_control'):
            raise UserError(_("Payment methods can only be corrected before the session is closed."))

        target = self.env['pos.payment.method'].browse(target_method_id).exists()
        if not target or target not in self.config_id.payment_method_ids or target.type == 'pay_later':
            raise UserError(_("The target payment method is not available in this point of sale."))

        payment_ids = list(set(payment_ids or []))
        payments = self.env['pos.payment'].browse(payment_ids).exists()
        if not payments or len(payments) != len(payment_ids):
            raise UserError(_("Some payments could not be found."))

        for payment in payments:
            if payment.session_id != self:
                raise UserError(_("Payment %s does not belong to this session.", payment.display_name))
            if payment.payment_method_id == target:
                raise UserError(_("Payment %s is already recorded as %s.", payment.display_name, target.name))
            ok, why = self._tm_check_fixable(payment, target)
            if not ok:
                raise UserError(why)

        payments = payments.sudo()
        old_methods = [p.payment_method_id for p in payments]
        payments.write({'payment_method_id': target.id})
        self.env['pos.tender.correction'].sudo().create([{
            'session_id': self.id,
            'order_id': payment.pos_order_id.id,
            'payment_id': payment.id,
            'amount': payment.amount,
            'old_payment_method_id': old_method.id,
            'new_payment_method_id': target.id,
            'cashier_id': payment.pos_order_id.user_id.id,
            'corrected_by_id': self.env.uid,
            'reason': reason or False,
            'payment_date': payment.payment_date,
        } for payment, old_method in zip(payments, old_methods)])

        user_name = self.env.user.name
        template = Markup(_("Payment of %(amount)s corrected from <b>%(old)s</b> to <b>%(new)s</b> by %(user)s."))
        reason_html = Markup("<br/>") + _("Reason: %s", reason) if reason else ''
        for payment, old_method in zip(payments, old_methods):
            payment.pos_order_id.message_post(body=template % {
                'amount': self._tm_format_amount(payment.amount),
                'old': old_method.name,
                'new': target.name,
                'user': user_name,
            } + reason_html)

        self.message_post(body=Markup(_(
            "%(count)s payment(s) totalling %(amount)s corrected to <b>%(new)s</b> by %(user)s."
        )) % {
            'count': len(payments),
            'amount': self._tm_format_amount(sum(payments.mapped('amount'))),
            'new': target.name,
            'user': user_name,
        })
        return self.get_closing_control_data()

    def _tm_format_amount(self, amount):
        """Format an amount in the session currency.

        :param float amount: amount to format
        :return: formatted amount, with the currency symbol
        :rtype: str
        """
        return formatLang(self.env, amount, currency_obj=self.currency_id)
