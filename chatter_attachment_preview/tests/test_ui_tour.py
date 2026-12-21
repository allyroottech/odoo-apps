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

from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.web.tests.test_js import HOOTCommon, unit_test_error_checker

from .common import make_image, make_undecodable_png, make_zip


@tagged("post_install", "-at_install")
class TestPreviewTour(HttpCase):

    def test_preview_dialog_tour(self):
        partner = self.env["res.partner"].create({"name": "CAP Tour Partner"})
        attachment = self.env["ir.attachment"].create({
            "name": "cap_tour_notes.txt",
            "raw": b"Hello from the preview tour",
            "res_model": "res.partner",
            "res_id": partner.id,
        })
        readme = self.env["ir.attachment"].create({
            "name": "cap_tour_readme.md",
            "raw": b"# Tour Title\n\nSome **bold** text <script>window.capXss = 1</script>\n",
            "res_model": "res.partner",
            "res_id": partner.id,
        })
        partner.message_post(body="See attached", attachment_ids=(attachment | readme).ids)
        self.start_tour(f"/odoo/res.partner/{partner.id}", "chatter_attachment_preview_tour", login="admin")

    def test_preview_iframe_tour(self):
        """Escape inside the iframe (also after navigating in it), archive
        folder rows and markdown entries, and the <img> error fallback."""
        partner = self.env["res.partner"].create({"name": "CAP Iframe Partner"})
        # core's upload post-processing (auto-resize) cannot load the
        # undecodable PNG: disable it so the attachment can be created
        self.env["ir.config_parameter"].sudo().set_param("base.image_autoresize_max_px", "0")
        files = [
            ("cap_iframe_notes.txt", b"Escape me"),
            ("cap_iframe_bundle.zip", make_zip([
                ("docs/README.md", b"# Archive Readme\n\nSome **bold** <script>window.capXss = 1</script>\n"),
                ("docs/spec.txt", b"the spec"),
            ])),
            ("cap_iframe_undecodable.png", make_undecodable_png()),
            ("cap_iframe_photo.png", make_image("PNG", size=(40, 30))),
        ]
        attachments = self.env["ir.attachment"].create([{
            "name": name, "raw": raw, "res_model": "res.partner", "res_id": partner.id,
        } for name, raw in files])
        partner.message_post(body="Files", attachment_ids=attachments.ids)
        self.start_tour(f"/odoo/res.partner/{partner.id}", "chatter_attachment_preview_iframe_tour", login="admin")


@tagged("post_install", "-at_install")
class TestPreviewHoot(HttpCase):
    """Runs this module's hoot unit tests (static/tests/*.test.js) only.

    Not a subclass of web's ``HOOTCommon``: in v19 that class carries its
    own test methods, which would be re-run (and fail) from this module."""

    _generate_hash = HOOTCommon._generate_hash

    @no_retry
    def test_unit_desktop(self):
        module_filter = f"&id={self._generate_hash('@chatter_attachment_preview')}"
        self.browser_js(
            f"/web/tests?headless&loglevel=2&preset=desktop&timeout=15000{module_filter}",
            "", "", login="admin", timeout=900,
            success_signal="[HOOT] Test suite succeeded",
            error_checker=unit_test_error_checker,
        )
