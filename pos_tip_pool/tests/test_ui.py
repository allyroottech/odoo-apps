# -*- coding: utf-8 -*-

from odoo.tests import HttpCase, tagged

from .common import TipPoolCommon


@tagged('post_install', '-at_install')
class TestTipPoolUi(TipPoolCommon, HttpCase):

    def test_pdf_reports(self):
        """Both PDFs render through the real PDF engine."""
        self.work(self.alice, 4)
        self.sell(self.alice, tip=30.0)
        self.close()
        pool = self.make_pool()
        pool.action_compute()
        pool.action_sign_off()
        Report = self.env['ir.actions.report']
        for ref, records in (('pos_tip_pool.action_report_tip_pool_sheet', pool),
                             ('pos_tip_pool.action_report_tip_statement', pool.member_ids)):
            pdf, kind = Report.with_context(force_report_rendering=True)._render_qweb_pdf(ref, records.ids)
            self.assertEqual(kind, 'pdf')
            self.assertTrue(pdf.startswith(b'%PDF'))

    def test_tour_pool(self):
        """A manager creates, computes, adjusts and signs off a pool of the day in the browser."""
        self.work(self.alice, 4)
        self.work(self.bob, 4)
        self.sell(self.alice, tip=30.0)
        self.close()
        admin = self.env.ref('base.user_admin')
        admin.write({
            'group_ids': [(4, self.env.ref('point_of_sale.group_pos_manager').id)], 'tz': 'UTC',
            'company_ids': [(4, self.company.id)], 'company_id': self.company.id,
        })
        self.start_tour('/odoo/action-pos_tip_pool.action_tip_pool', 'pos_tip_pool_tour', login='admin')
        pool = self.env['tip.pool'].search([], limit=1)
        self.assertEqual(pool.state, 'signed')
        self.assertEqual(self.shares(pool), {'Alice': 16.0, 'Bob': 14.0})
