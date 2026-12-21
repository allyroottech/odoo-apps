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

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import (
    PDF_URL,
    PREVIEW_URL,
    TAR_ENTRY_URL,
    ZIP_ENTRY_URL,
    PreviewHttpCase,
    make_docx,
    make_tar,
    make_zip,
)

SECRET = b"top secret content"


@tagged("post_install", "-at_install")
class TestPreviewAccess(PreviewHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Attachment = cls.env["ir.attachment"]
        # Attachment on a record internal users cannot read (cron jobs are
        # restricted to Settings administrators).
        cron = cls.env["ir.cron"].search([], limit=1)
        cls.restricted = Attachment.create({
            "name": "secret.txt", "raw": SECRET, "res_model": "ir.cron", "res_id": cron.id,
        })
        # Unlinked attachment: only its creator (admin) can read it.
        cls.private = Attachment.create({"name": "private.txt", "raw": SECRET})
        cls.restricted_zip = Attachment.create({
            "name": "secret.zip", "raw": make_zip([("s.txt", SECRET)]),
            "res_model": "ir.cron", "res_id": cron.id,
        })
        cls.restricted_tar = Attachment.create({
            "name": "secret.tar", "raw": make_tar([("s.txt", SECRET)]),
            "res_model": "ir.cron", "res_id": cron.id,
        })
        cls.restricted_docx = Attachment.create({
            "name": "secret.docx", "raw": make_docx(), "res_model": "ir.cron", "res_id": cron.id,
        })
        cls.readable = Attachment.create({
            "name": "partner.txt", "raw": b"partner notes",
            "res_model": "res.partner", "res_id": cls.partner.id,
        })

    def _all_routes(self, att, token=None):
        suffix = f"?access_token={token}" if token else ""
        sep = "&" if token else "?"
        urls = [PREVIEW_URL % att.id + suffix, PDF_URL % att.id + suffix]
        if att == self.restricted_zip:
            urls.append(ZIP_ENTRY_URL % att.id + suffix + sep + "path=s.txt")
        if att == self.restricted_tar:
            urls.append(TAR_ENTRY_URL % att.id + suffix + sep + "path=s.txt")
        return urls

    def assertDenied(self, att, token=None):
        for url in self._all_routes(att, token):
            with self.subTest(url=url):
                res = self.url_open(url, timeout=90)
                self.assertEqual(res.status_code, 404, f"{url} should be refused")
                self.assertNotIn(SECRET.decode(), res.text)

    def test_preconditions(self):
        with self.assertRaises(AccessError):
            self.restricted.with_user(self.user_employee).check_access("read")
        with self.assertRaises(AccessError):
            self.private.with_user(self.user_employee).check_access("read")
        self.readable.with_user(self.user_employee).check_access("read")

    def test_admin_can_preview(self):
        self.authenticate("admin", "admin")
        res = self.preview(self.restricted)
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), SECRET.decode())

    def test_employee_with_record_access(self):
        self.authenticate("cap_employee", "cap_employee")
        res = self.preview(self.readable)
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), "partner notes")

    def test_employee_without_record_access_is_refused(self):
        self.authenticate("cap_employee", "cap_employee")
        for att in (self.restricted, self.private, self.restricted_zip, self.restricted_tar, self.restricted_docx):
            self.assertDenied(att)

    def test_other_users_private_attachment_refused(self):
        own = self.env["ir.attachment"].with_user(self.user_other).create({"name": "mine.txt", "raw": SECRET})
        self.authenticate("cap_employee", "cap_employee")
        self.assertDenied(own)
        self.authenticate("cap_other", "cap_other")
        self.preview(own)

    def test_wrong_token_refused(self):
        self.restricted.generate_access_token()
        self.authenticate("cap_employee", "cap_employee")
        self.assertDenied(self.restricted, token="not-the-right-token")

    def test_portal_user_without_token_refused(self):
        self.authenticate("cap_portal", "cap_portal")
        for att in (self.restricted, self.private, self.readable):
            self.assertDenied(att)

    def test_portal_user_with_access_token(self):
        token = self.restricted.generate_access_token()[0]
        self.authenticate("cap_portal", "cap_portal")
        res = self.preview(self.restricted, access_token=token)
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), SECRET.decode())

    def test_public_user_with_raw_access_token(self):
        """`raw_access_token` is what the v20 chatter sends for portal/guest views."""
        token = self.restricted._get_raw_access_token()
        res = self.preview(self.restricted, access_token=token)
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), SECRET.decode())

    def test_token_propagated_to_inner_urls(self):
        token = self.restricted_zip.generate_access_token()[0]
        res = self.preview(self.restricted_zip, access_token=token)
        self.assertIn(f"?access_token={token}&amp;path=s.txt", res.text)
        entry = self.get(ZIP_ENTRY_URL % self.restricted_zip.id + f"?access_token={token}&path=s.txt")
        self.assertEqual(self.embedded_json(entry.text, "o-cap-text-src"), SECRET.decode())
        self.assertIn(f"preview/{self.restricted_zip.id}?access_token={token}", entry.text)
        tar_token = self.restricted_tar.generate_access_token()[0]
        tar_entry = self.get(TAR_ENTRY_URL % self.restricted_tar.id + f"?access_token={tar_token}&path=s.txt")
        self.assertEqual(self.embedded_json(tar_entry.text, "o-cap-text-src"), SECRET.decode())
        docx_token = self.restricted_docx.generate_access_token()[0]
        res = self.preview(self.restricted_docx, access_token=docx_token)
        self.assertIn(f"/pdf/{self.restricted_docx.id}?access_token={docx_token}", res.text)

    def test_anonymous_refused(self):
        for att in (self.restricted, self.private, self.readable, self.restricted_zip, self.restricted_tar):
            self.assertDenied(att)

    def test_anonymous_public_attachment(self):
        public = self.env["ir.attachment"].create({"name": "pub.txt", "raw": b"public!", "public": True})
        res = self.preview(public)
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), "public!")

    def test_guest_cookie(self):
        """Guests (mail.guest cookie) go through @add_guest_to_context: with a
        token they can preview, without one they are refused."""
        guest = self.env["mail.guest"].create({"name": "CAP Guest"})
        cookie = {guest._cookie_name: guest._format_auth_cookie()}
        token = self.restricted.generate_access_token()[0]
        res = self.url_open(PREVIEW_URL % self.restricted.id + f"?access_token={token}", cookies=cookie, timeout=90)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), SECRET.decode())
        res = self.url_open(PREVIEW_URL % self.restricted.id, cookies=cookie, timeout=90)
        self.assertEqual(res.status_code, 404)
        # an invalid guest cookie is ignored, not an error
        res = self.url_open(PREVIEW_URL % self.restricted.id + f"?access_token={token}",
                            cookies={guest._cookie_name: "999999|bogus"}, timeout=90)
        self.assertEqual(res.status_code, 200)

    def test_nonexistent_attachment(self):
        self.authenticate("admin", "admin")
        missing = self.env["ir.attachment"].search([], order="id desc", limit=1).id + 1000
        for url in (PREVIEW_URL, PDF_URL, ZIP_ENTRY_URL, TAR_ENTRY_URL):
            with self.subTest(url=url):
                self.get(url % missing + "?path=a", expected_status=404)

    def test_deleted_attachment(self):
        att = self.env["ir.attachment"].create({"name": "gone.txt", "raw": b"x"})
        att_id = att.id
        att.unlink()
        self.authenticate("admin", "admin")
        self.get(PREVIEW_URL % att_id, expected_status=404)

    def test_post_method_not_allowed(self):
        self.authenticate("admin", "admin")
        res = self.url_open(PREVIEW_URL % self.readable.id, data={"x": 1}, timeout=90)
        self.assertIn(res.status_code, (400, 405))
