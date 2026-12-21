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

from lxml import etree

from odoo.tests import Form, common, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval


@tagged('post_install', '-at_install')
class TestPartnerDuplicateWarning(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Deterministic phone parsing regardless of the database's own
        # default company configuration.
        us = cls.env['res.country'].search([('code', '=', 'US')], limit=1)
        cls.env.company.country_id = us.id

    def test_exact_email_match_is_case_and_whitespace_insensitive(self):
        p1 = self.env['res.partner'].create({'name': 'Email A', 'email': 'dup@example.com'})
        p2 = self.env['res.partner'].create({'name': 'Email B', 'email': ' DUP@Example.com '})
        self.assertEqual(p2.same_email_partner_id, p1)
        self.assertFalse(p2.similar_email_partner_id)

    def test_exact_phone_match_across_formats(self):
        p1 = self.env['res.partner'].create({'name': 'Phone A', 'phone': '+1 212-456-7890'})
        p2 = self.env['res.partner'].create({'name': 'Phone B', 'phone': '212 456 7890'})
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_typo_domain_is_flagged_as_similar_not_exact(self):
        p1 = self.env['res.partner'].create({'name': 'Typo A', 'email': 'typo@gmial.com'})
        p2 = self.env['res.partner'].create({'name': 'Typo B', 'email': 'typo@gmail.com'})
        self.assertEqual(p2.similar_email_partner_id, p1)
        self.assertFalse(p2.same_email_partner_id)

    def test_unrelated_domain_is_not_flagged(self):
        self.env['res.partner'].create({'name': 'Typo A', 'email': 'typo@gmial.com'})
        p3 = self.env['res.partner'].create({'name': 'Unrelated', 'email': 'typo@yahoo.com'})
        self.assertFalse(p3.similar_email_partner_id)
        self.assertFalse(p3.same_email_partner_id)

    def test_unique_contact_is_not_flagged(self):
        p = self.env['res.partner'].create({
            'name': 'Unique', 'email': 'unique@example.com', 'phone': '+1 212-000-0001'})
        self.assertFalse(p.same_email_partner_id)
        self.assertFalse(p.similar_email_partner_id)
        self.assertFalse(p.same_phone_partner_id)

    def test_children_of_same_company_sharing_mailbox_not_flagged(self):
        company = self.env['res.partner'].create({'name': 'Company', 'is_company': True})
        self.env['res.partner'].create({
            'name': 'Contact A', 'parent_id': company.id, 'email': 'info@company.com'})
        child_b = self.env['res.partner'].create({
            'name': 'Contact B', 'parent_id': company.id, 'email': 'info@company.com'})
        self.assertFalse(child_b.same_email_partner_id)

    def test_percent_in_local_part_does_not_over_match(self):
        # A literal '%' in the local-part must not act as a SQL LIKE wildcard.
        self.env['res.partner'].create({'name': 'Percent A', 'email': 'we%ird@example.com'})
        p2 = self.env['res.partner'].create({'name': 'Percent B', 'email': 'weXXXird@example.com'})
        self.assertFalse(p2.similar_email_partner_id)
        self.assertFalse(p2.same_email_partner_id)

    def test_blank_email_and_phone_do_not_false_match(self):
        p1 = self.env['res.partner'].create({'name': 'Blank A'})
        p2 = self.env['res.partner'].create({'name': 'Blank B'})
        self.assertFalse(p1.same_email_partner_id)
        self.assertFalse(p2.same_email_partner_id)
        self.assertFalse(p1.same_phone_partner_id)
        self.assertFalse(p2.same_phone_partner_id)

    def test_malformed_email_does_not_raise(self):
        p = self.env['res.partner'].create({
            'name': 'Malformed', 'email': 'not-an-email, still-not@x, @broken'})
        self.assertFalse(p.same_email_partner_id)
        self.assertFalse(p.similar_email_partner_id)

    def test_import_of_duplicate_row_is_not_blocked_and_gets_flagged(self):
        self.env['res.partner'].create({'name': 'Existing', 'email': 'importdup@example.com'})
        result = self.env['res.partner'].load(['name', 'email'], [['Imported', 'importdup@example.com']])
        self.assertTrue(result['ids'])
        self.assertFalse(result['messages'])
        imported = self.env['res.partner'].browse(result['ids'][0])
        self.assertTrue(imported.same_email_partner_id)


@tagged('post_install', '-at_install')
class TestPartnerDuplicateWarningEdgeCases(common.TransactionCase):
    """Extended edge-case coverage (ported from the 20.0 suite)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.us = cls.env.ref('base.us')
        cls.be = cls.env.ref('base.be')
        cls.env.company.country_id = cls.us.id
        cls.Partner = cls.env['res.partner']

    def _create(self, **vals):
        # Flush after each create so pending stored computes run now, as
        # they would at the end of a real UI/RPC request. Without it, two
        # creates in a row are computed together and flag each other.
        vals.setdefault('name', 'Partner')
        partner = self.Partner.create(vals)
        self.env.flush_all()
        return partner

    # ------------------------------------------------------------------
    # Email
    # ------------------------------------------------------------------
    def test_email_with_display_name_matches_plain_email(self):
        p1 = self._create(email='john@example.com')
        p2 = self._create(email='"John Doe" <John@Example.com>')
        self.assertEqual(p2.same_email_partner_id, p1)
        p3 = self._create(email='John Doe <john@example.com>')
        self.assertIn(p3.same_email_partner_id, p1 | p2)

    def test_multiple_emails_in_field_are_not_checked(self):
        # email_normalize(strict=True) refuses a field holding several
        # addresses: no match, no crash (documented current behaviour).
        self._create(email='multi1@example.com')
        p2 = self._create(email='multi1@example.com, multi2@example.com')
        self.assertFalse(p2.same_email_partner_id)
        self.assertFalse(p2.similar_email_partner_id)

    def test_known_limitation_stored_side_not_normalized(self):
        # The lookup normalizes the *new* email but compares it with the raw
        # stored `email` (=ilike). An existing partner stored with a display
        # name, padding or several addresses is therefore not found.
        # Pinned here so any behaviour change is deliberate.
        self._create(email='John <stored1@example.com>')
        self._create(email='  stored2@example.com  ')
        self._create(email='stored3@example.com, other@example.com')
        for email in ('stored1@example.com', 'stored2@example.com', 'stored3@example.com'):
            self.assertFalse(self._create(email=email).same_email_partner_id, email)

    def test_empty_and_false_email(self):
        self._create(email='')
        self._create(email=False)
        for email in ('', False, '   '):
            p = self._create(email=email)
            self.assertFalse(p.same_email_partner_id)
            self.assertFalse(p.similar_email_partner_id)

    def test_same_domain_different_username_not_flagged(self):
        self._create(email='alice@example.com')
        p = self._create(email='bob@example.com')
        self.assertFalse(p.same_email_partner_id)
        self.assertFalse(p.similar_email_partner_id)

    def test_similar_domain_with_different_username_not_flagged(self):
        self._create(email='alice@gmial.com')
        p = self._create(email='bob@gmail.com')
        self.assertFalse(p.similar_email_partner_id)

    def test_similar_domain_case_insensitive(self):
        p1 = self._create(email='Case.User@GMIAL.com')
        p2 = self._create(email='case.user@gmail.com')
        self.assertEqual(p2.similar_email_partner_id, p1)

    def test_similar_domain_variants(self):
        p1 = self._create(email='dom@example.com')
        for email in ('dom@exmaple.com', 'dom@example.co', 'dom@exampel.com'):
            p = self._create(email=email)
            self.assertEqual(p.similar_email_partner_id, p1, email)
            p.unlink()
        far = self._create(email='dom@totally-other.org')
        self.assertFalse(far.similar_email_partner_id)

    def test_exact_match_wins_over_similar(self):
        self._create(email='both@gmial.com')
        exact = self._create(email='both@gmail.com')
        p = self._create(email='both@gmail.com')
        self.assertEqual(p.same_email_partner_id, exact)
        self.assertFalse(p.similar_email_partner_id)

    def test_underscore_in_local_part_does_not_over_match(self):
        self._create(email='a_b@example.com')
        p = self._create(email='aXb@example.com')
        self.assertFalse(p.same_email_partner_id)
        self.assertFalse(p.similar_email_partner_id)
        # and the reverse: '_' in the searched value is not a wildcard
        self._create(email='cXd@exmaple.com')
        p = self._create(email='c_d@example.com')
        self.assertFalse(p.similar_email_partner_id)
        self.assertFalse(p.same_email_partner_id)

    def test_percent_in_local_part_still_matches_literally(self):
        p1 = self._create(email='we%ird@gmial.com')
        p2 = self._create(email='we%ird@gmail.com')
        self.assertEqual(p2.similar_email_partner_id, p1)
        p3 = self._create(email='un_der@gmial.com')
        p4 = self._create(email='un_der@gmail.com')
        self.assertEqual(p4.similar_email_partner_id, p3)

    def test_percent_in_searched_value_does_not_over_match(self):
        self._create(email='abcd@exmaple.com')
        p = self._create(email='a%d@example.com')
        self.assertFalse(p.similar_email_partner_id)

    # ------------------------------------------------------------------
    # Phone
    # ------------------------------------------------------------------
    def test_phone_formats_with_company_country(self):
        p1 = self._create(phone='+1 212-456-7890')
        for phone in ('212 456 7890', '212-456-7890', '(212) 456.7890',
                      '2124567890', '+12124567890', '001 212 456 7890'):
            p = self._create(phone=phone)
            self.assertEqual(p.duplicate_phone_sanitized, '+12124567890', phone)
            self.assertEqual(p.same_phone_partner_id, p1, phone)
            p.unlink()

    def test_phone_national_format_without_country_is_not_matched(self):
        self.env.company.country_id = False
        self._create(phone='+1 212-456-7890')
        p = self._create(phone='212 456 7890')
        self.assertFalse(p.duplicate_phone_sanitized)
        self.assertFalse(p.same_phone_partner_id)

    def test_phone_international_format_without_country(self):
        self.env.company.country_id = False
        p1 = self._create(phone='+1 212-456-7890')
        p2 = self._create(phone='+1 (212) 456 7890')
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_phone_partner_country_overrides_company_country(self):
        p1 = self._create(phone='+32 470 12 34 56')
        p2 = self._create(phone='0470/12.34.56', country_id=self.be.id)
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_different_phone_not_flagged(self):
        self._create(phone='+1 212-456-7890')
        self.assertFalse(self._create(phone='+1 212-456-7891').same_phone_partner_id)

    def test_invalid_phone_not_flagged(self):
        self._create(phone='abc')
        p = self._create(phone='abc')
        self.assertFalse(p.duplicate_phone_sanitized)
        self.assertFalse(p.same_phone_partner_id)

    def test_mobile_matches_other_contact_phone(self):
        # Odoo 18 contacts have Phone and Mobile: any of them can match.
        p1 = self._create(phone='+1 212-456-7890')
        p2 = self._create(mobile='(212) 456 7890')
        self.assertEqual(p2.duplicate_mobile_sanitized, '+12124567890')
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_phone_matches_other_contact_mobile(self):
        p1 = self._create(phone='+1 212-555-0000', mobile='+1 212-456-7890')
        p2 = self._create(phone='212 456 7890')
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_mobile_matches_mobile(self):
        p1 = self._create(mobile='+32 470 12 34 56')
        p2 = self._create(mobile='0470/12.34.56', country_id=self.be.id)
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_changing_mobile_updates_flag(self):
        p1 = self._create(mobile='+1 212-456-7890')
        p2 = self._create(mobile='+1 212-456-7891')
        self.assertFalse(p2.same_phone_partner_id)
        p2.mobile = '+1 212 456 7890'
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_email_and_phone_flags_together(self):
        p1 = self._create(email='combo@example.com', phone='+1 212-555-0101')
        p2 = self._create(email='combo@example.com', phone='+1 212-555-0101')
        self.assertEqual(p2.same_email_partner_id, p1)
        self.assertEqual(p2.same_phone_partner_id, p1)
        p3 = self._create(email='other-combo@example.com', phone='+1 212-555-0202')
        p4 = self._create(email='combo@example.com', phone='+1 212-555-0202')
        self.assertIn(p4.same_email_partner_id, p1 | p2)
        self.assertEqual(p4.same_phone_partner_id, p3)

    # ------------------------------------------------------------------
    # Structure: self, children, archived, multi-company, lifecycle
    # ------------------------------------------------------------------
    def test_self_is_never_matched(self):
        p = self._create(email='self@example.com', phone='+1 212-555-0303')
        p.write({'email': 'SELF@example.com', 'phone': '212 555 0303'})
        self.assertFalse(p.same_email_partner_id)
        self.assertFalse(p.same_phone_partner_id)
        self.assertFalse(p.similar_email_partner_id)

    def test_company_vs_its_own_child_not_flagged(self):
        company = self._create(name='Co', is_company=True, email='hq@co.com', phone='+1 212-555-0404')
        child = self._create(name='Emp', parent_id=company.id, email='hq@co.com', phone='+1 212-555-0404')
        self.assertFalse(child.same_email_partner_id)
        company.write({'email': 'HQ@co.com'})  # trigger recompute on the parent
        self.assertFalse(company.same_email_partner_id)
        self.assertFalse(company.same_phone_partner_id)

    def test_child_is_skipped_but_standalone_matches_child(self):
        company = self._create(name='Co2', is_company=True)
        child = self._create(name='Emp2', parent_id=company.id, email='emp2@co2.com')
        self.assertFalse(child.same_email_partner_id)
        standalone = self._create(email='emp2@co2.com')
        self.assertEqual(standalone.same_email_partner_id, child)

    def test_setting_parent_clears_flags(self):
        p1 = self._create(email='move@example.com')
        p2 = self._create(email='move@example.com')
        self.assertEqual(p2.same_email_partner_id, p1)
        company = self._create(name='Co3', is_company=True)
        p2.write({'parent_id': company.id, 'email': 'move@example.com '})
        self.assertFalse(p2.same_email_partner_id)

    def test_archived_partner_is_still_matched(self):
        p1 = self._create(email='arch@example.com', phone='+1 212-555-0505')
        p1.action_archive()
        p2 = self._create(email='arch@example.com', phone='+1 212-555-0505')
        self.assertEqual(p2.same_email_partner_id, p1)
        self.assertEqual(p2.same_phone_partner_id, p1)

    def test_multi_company_partner_is_matched_and_readable(self):
        company_b = self.env['res.company'].create({'name': 'PDW Company B'})
        pb = self._create(email='mc@example.com', company_id=company_b.id)
        pa = self._create(email='mc@example.com', company_id=self.env.company.id)
        # Search is sudo + active_test=False and not company-restricted
        # (documented behaviour).
        self.assertEqual(pa.same_email_partner_id, pb)
        user = new_test_user(self.env, login='pdw_mc_user', groups='base.group_user',
                             company_id=self.env.company.id, company_ids=self.env.company.ids)
        data = pa.with_user(user).web_read(
            {'same_email_partner_id': {'fields': {'display_name': {}}}})
        self.assertEqual(data[0]['same_email_partner_id']['id'], pb.id)

    def test_flags_follow_email_changes(self):
        p1 = self._create(email='chg@example.com')
        p2 = self._create(email='unrelated@example.com')
        self.assertFalse(p2.same_email_partner_id)
        p2.email = 'chg@example.com'
        self.assertEqual(p2.same_email_partner_id, p1)
        p2.email = False
        self.assertFalse(p2.same_email_partner_id)

    def test_known_limitation_first_record_not_flagged_and_stale(self):
        # Stored compute depends only on the record's own email/phone: the
        # first partner is not flagged, and editing the original does not
        # refresh the duplicate (documented current behaviour).
        p1 = self._create(email='stale@example.com')
        p2 = self._create(email='stale@example.com')
        self.assertFalse(p1.same_email_partner_id)
        p1.email = 'changed@example.com'
        self.assertEqual(p2.same_email_partner_id, p1)

    def test_deleting_original_clears_link(self):
        p1 = self._create(email='del@example.com')
        p2 = self._create(email='del@example.com')
        p1.unlink()
        self.assertFalse(p2.same_email_partner_id)

    # ------------------------------------------------------------------
    # Batch / import / performance
    # ------------------------------------------------------------------
    def test_unflushed_consecutive_creates_flag_each_other(self):
        p1 = self.Partner.create({'name': 'U1', 'email': 'unflushed@example.com'})
        p2 = self.Partner.create({'name': 'U2', 'email': 'unflushed@example.com'})
        self.assertEqual(p1.same_email_partner_id, p2)
        self.assertEqual(p2.same_email_partner_id, p1)

    def test_batch_create_flags_each_other(self):
        p1, p2 = self.Partner.create([
            {'name': 'B1', 'email': 'batch@example.com'},
            {'name': 'B2', 'email': 'batch@example.com'},
        ])
        self.assertEqual(p1.same_email_partner_id, p2)
        self.assertEqual(p2.same_email_partner_id, p1)

    def test_import_many_rows(self):
        rows = [[f'Imp {i}', f'imp{i % 10}@example.com', f'+1 212 555 {i % 10:04d}'] for i in range(50)]
        result = self.Partner.load(['name', 'email', 'phone'], rows)
        self.assertFalse(result['messages'])
        imported = self.Partner.browse(result['ids'])
        self.assertEqual(len(imported), 50)
        self.assertTrue(all(imported.mapped('same_email_partner_id')))
        self.assertTrue(all(p.same_phone_partner_id for p in imported))

    def _recompute_query_count(self, count, tag):
        partners = self.Partner.create([
            {'name': f'Perf {tag}{i}', 'email': f'perf{tag}{i}@perf{tag}{i}.com',
             'phone': f'+1 212 {tag} {i:04d}'}
            for i in range(count)
        ])
        self.env.flush_all()
        self.env.invalidate_all()
        for fname in ('same_email_partner_id', 'same_phone_partner_id', 'similar_email_partner_id'):
            self.env.add_to_compute(self.Partner._fields[fname], partners)
        before = self.cr.sql_log_count
        self.env.flush_all()
        return self.cr.sql_log_count - before

    def test_query_count_scales_linearly(self):
        """Compute cost is bounded per record (at most 3 searches: exact
        email, similar email, phone), never quadratic."""
        q10 = self._recompute_query_count(10, 555)
        q100 = self._recompute_query_count(100, 556)
        # Measured on 19.0: ~6 queries/record (62 for 10, 602 for 100) (each search also resolves the
        # `child_of` exclusion). Linear: 10x records -> ~10x queries.
        self.assertLessEqual(q100, 7 * 100 + 20, q100)
        self.assertLessEqual(q100, 11 * q10 + 20, (q10, q100))

    # ------------------------------------------------------------------
    # Views / filter / onchange
    # ------------------------------------------------------------------
    def test_potential_duplicates_filter_domain(self):
        p1 = self._create(email='flt@example.com')
        p2 = self._create(email='flt@example.com')
        p3 = self._create(phone='+1 212-555-0606')
        p4 = self._create(phone='212 555 0606')
        p5 = self._create(email='flt2@gmial.com')
        p6 = self._create(email='flt2@gmail.com')
        unique = self._create(email='flt-unique@example.com')
        arch = self.Partner.get_views([(False, 'search')])['views']['search']['arch']
        node = etree.fromstring(arch).xpath("//filter[@name='potential_duplicates']")
        self.assertEqual(len(node), 1)
        domain = safe_eval(node[0].get('domain'))
        found = self.Partner.search(domain + [('id', 'in', (p1 | p2 | p3 | p4 | p5 | p6 | unique).ids)])
        self.assertEqual(found, p2 | p4 | p6)

    def test_form_view_contains_banners(self):
        arch = self.Partner.get_views([(False, 'form')])['views']['form']['arch']
        tree = etree.fromstring(arch)
        dup = tree.xpath("//div[@name='warning_duplicate_contact']")
        similar = tree.xpath("//div[@name='warning_similar_email_contact']")
        self.assertEqual(len(dup), 1)
        self.assertEqual(len(similar), 1)
        # banners sit right after core's VAT and Company Registry warnings
        # (two separate banners in Odoo 18: warning_tax, warning_company)
        warning_company = dup[0].getprevious()
        self.assertEqual(warning_company.get('name'), 'warning_company')
        self.assertTrue(warning_company.xpath(".//field[@name='same_company_registry_partner_id']"))
        self.assertEqual(warning_company.getprevious().get('name'), 'warning_tax')
        self.assertEqual(similar[0].getprevious(), dup[0])
        for fname in ('same_email_partner_id', 'same_phone_partner_id', 'similar_email_partner_id'):
            nodes = tree.xpath(f"//div[@name='warning_duplicate_contact' or @name='warning_similar_email_contact']"
                               f"//field[@name='{fname}']")
            self.assertTrue(nodes, fname)
            for node in nodes:
                # 19.0 display_name context key is `show_vat` (renamed
                # `show_identifier` in 20.0).
                ctx = safe_eval(node.get('context'))
                self.assertEqual(ctx, {'show_address': False, 'show_vat': False}, fname)

    def test_onchange_form_new_record(self):
        p1 = self._create(email='form@example.com', phone='+1 212-555-0707')
        with Form(self.Partner) as form:
            form.name = 'Form Dup'
            form.email = 'Form@Example.com'
            self.assertEqual(form.same_email_partner_id, p1)
            form.phone = '212 555 0707'
            self.assertEqual(form.same_phone_partner_id, p1)
            form.email = 'form@exmaple.com'
            self.assertFalse(form.same_email_partner_id)
            self.assertEqual(form.similar_email_partner_id, p1)

    def test_onchange_form_existing_record_excludes_itself(self):
        p = self._create(email='formself@example.com')
        with Form(p) as form:
            form.email = 'FORMSELF@example.com'
            self.assertFalse(form.same_email_partner_id)

    # ------------------------------------------------------------------
    # Access rights
    # ------------------------------------------------------------------
    def test_internal_user_can_create_and_read(self):
        user = new_test_user(self.env, login='pdw_internal', groups='base.group_user,base.group_partner_manager')
        p1 = self._create(email='acl@example.com')
        p2 = self.Partner.with_user(user).create({'name': 'ACL', 'email': 'acl@example.com'})
        self.assertEqual(p2.same_email_partner_id.id, p1.id)
        self.assertEqual(
            self.Partner.with_user(user).search([('same_email_partner_id', '=', p1.id)]), p2)

    def test_internal_user_without_partner_manager(self):
        user = new_test_user(self.env, login='pdw_basic', groups='base.group_user')
        p1 = self._create(email='basic@example.com')
        p2 = self._create(email='basic@example.com')
        rec = p2.with_user(user)
        self.assertEqual(rec.same_email_partner_id.id, p1.id)
        rec.read(['same_email_partner_id', 'same_phone_partner_id', 'similar_email_partner_id'])

    def test_portal_user_signup_like_flow(self):
        self._create(email='portal@example.com')
        portal = new_test_user(self.env, login='pdw_portal', groups='base.group_portal',
                               email='portal@example.com')
        partner = portal.partner_id
        self.assertTrue(partner.same_email_partner_id)
        data = partner.with_user(portal).read(['same_email_partner_id'])
        self.assertTrue(data[0]['same_email_partner_id'])
