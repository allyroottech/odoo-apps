# -*- coding: utf-8 -*-

from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged('post_install', '-at_install')
class TestTenderMismatchUi(TestPointOfSaleHttpCommon):

    def _cash_method(self):
        """Get the cash payment method of the main point of sale.

        :return: the first cash payment method of the point of sale
        :rtype: pos.payment.method
        """
        return self.main_pos_config.payment_method_ids.filtered(lambda pm: pm.is_cash_count)[:1]

    def _diff_lines(self, session):
        """Get the lines booked for a closing difference of a session.

        :param pos.session session: session to check
        :return: statement lines whose label mentions a difference
        :rtype: account.bank.statement.line
        """
        return session.statement_line_ids.filtered(
            lambda l: 'difference' in (l.payment_ref or '').lower()
        )

    def test_ui_detect_and_fix(self):
        """A manager sees the suggestion at closing, fixes it and closes without a difference."""
        self.bank_payment_method.tm_require_count = True
        self.main_pos_config.with_user(self.pos_admin).open_ui()
        session = self.main_pos_config.current_session_id
        self.start_pos_tour('pos_tender_mismatch_detect_and_fix', login='pos_admin')

        self.assertEqual(session.state, 'closed')
        order = session.order_ids
        self.assertEqual(len(order), 1)
        self.assertEqual(order.payment_ids.payment_method_id, self.bank_payment_method)
        log = self.env['pos.tender.correction'].search([('session_id', '=', session.id)])
        self.assertEqual(len(log), 1)
        self.assertEqual(log.old_payment_method_id, self._cash_method())
        self.assertEqual(log.corrected_by_id, self.pos_admin)
        self.assertFalse(self._diff_lines(session))

    def test_ui_no_rights(self):
        """A cashier without correction rights sees the suggestion but cannot fix it."""
        self.bank_payment_method.tm_require_count = True
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        self.start_pos_tour('pos_tender_mismatch_no_rights', login='pos_user')

        self.assertEqual(session.state, 'opened')
        self.assertEqual(session.order_ids.payment_ids.payment_method_id, self._cash_method())
        self.assertFalse(self.env['pos.tender.correction'].search([('session_id', '=', session.id)]))

    def test_ui_clean_close(self):
        """Without a mismatch, closing works as standard once the bank total is typed."""
        self.bank_payment_method.tm_require_count = True
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        self.start_pos_tour('pos_tender_mismatch_clean_close', login='pos_user')

        self.assertEqual(session.state, 'closed')
        self.assertFalse(self._diff_lines(session))
        self.assertFalse(self.env['pos.tender.correction'].search([('session_id', '=', session.id)]))

    def test_ui_disabled_method(self):
        """With the option disabled, the bank total is pre-filled as in standard Odoo."""
        self.bank_payment_method.tm_require_count = False
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        self.start_pos_tour('pos_tender_mismatch_disabled_method', login='pos_user')

        self.assertEqual(session.state, 'closed')
