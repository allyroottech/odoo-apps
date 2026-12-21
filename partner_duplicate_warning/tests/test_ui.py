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

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestPartnerDuplicateWarningUi(HttpCase):

    def setUp(self):
        super().setUp()
        self.env.company.country_id = self.env.ref('base.us')
        self.original = self.env['res.partner'].create({
            'name': 'PDW Original', 'email': 'pdw.tour@example.com', 'phone': '+1 212-555-0909'})
        # Separate flush = separate save, so only the second one is flagged.
        self.env.flush_all()
        self.duplicate = self.env['res.partner'].create({
            'name': 'PDW Duplicate', 'email': 'PDW.Tour@example.com', 'phone': '212 555 0909'})
        self.typo_target = self.env['res.partner'].create({
            'name': 'PDW Typo Target', 'email': 'pdw.typo@example.com'})

    def test_banner_on_existing_duplicate(self):
        self.start_tour(f'/odoo/res.partner/{self.duplicate.id}',
                        'partner_duplicate_warning_banner', login='admin')

    def test_banner_live_on_new_contact(self):
        self.start_tour('/odoo/res.partner/new',
                        'partner_duplicate_warning_new_contact', login='admin')
