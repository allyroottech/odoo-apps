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

from odoo.tests import tagged

from odoo.addons.chatter_attachment_preview.controllers.attachment_preview import (
    ChatterAttachmentPreviewController,
)

from .common import (
    RANDOM_BYTES,
    SVG_BYTES,
    TIFF_BYTES,
    WEBP_BYTES,
    ZIP_ENTRY_URL,
    PreviewHttpCase,
    make_image,
    make_undecodable_png,
    make_zip,
)

NOTICE_TITLE = "This file cannot be previewed"


@tagged("post_install", "-at_install")
class TestPreviewImageDetection(PreviewHttpCase):
    """The image renderer is only used for content a browser can display."""

    def setUp(self):
        super().setUp()
        self.authenticate("admin", "admin")

    def assertNoticeWithDownload(self, att):
        res = self.preview(att)
        self.assertPreviewType(res, "notice")
        self.assertIn(NOTICE_TITLE, res.text)
        self.assertIn(f"/web/content/{att.id}?", res.text)
        self.assertIn("download=true", res.text)
        return res

    def test_random_binary_is_not_an_image(self):
        """Odoo 19 labels these bytes image/x-tga (notice); Odoo 18 says
        application/octet-stream, so they take the unknown-binary route like
        any other binary file (Office conversion, notice if it fails)."""
        att = self.attach("unknown.bin", RANDOM_BYTES)
        self.assertEqual(att.mimetype, "application/octet-stream")
        self.assertPreviewType(self.preview(att), "office")
        # same file declared as an image: notice and download
        tga = self.attach("unknown.tga", RANDOM_BYTES, mimetype="image/x-tga")
        self.assertNoticeWithDownload(tga)

    def test_non_browser_image_formats_show_notice(self):
        for name, raw, mimetype in (
            ("logo.tga", RANDOM_BYTES, "image/x-tga"),
            ("scan.tif", TIFF_BYTES, "image/tiff"),
            ("photo.heic", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64, "image/heic"),
        ):
            with self.subTest(name=name):
                self.assertNoticeWithDownload(self.attach(name, raw, mimetype=mimetype))

    def test_real_browser_images_still_preview_as_images(self):
        for name, raw in (
            ("photo.png", make_image("PNG")),
            ("photo.jpg", make_image("JPEG")),
            ("anim.gif", make_image("GIF")),
            ("pic.webp", WEBP_BYTES),
            ("pic.bmp", make_image("BMP")),
            ("favicon.ico", make_image("ICO", size=(16, 16))),
        ):
            with self.subTest(name=name):
                att = self.attach(name, raw)
                self.assertTrue(att.mimetype.startswith("image/"), att.mimetype)
                res = self.preview(att)
                self.assertPreviewType(res, "image")
                self.assertIn(f"/web/image/{att.id}?", res.text)

    def test_image_detected_by_content_regardless_of_extension(self):
        # a JPEG named .png is still rendered by browsers (they sniff rasters)
        att = self.attach("really_a_jpeg.png", make_image("JPEG"))
        self.assertPreviewType(self.preview(att), "image")

    def test_svg(self):
        att = self.attach("logo.svg", SVG_BYTES, mimetype="image/svg+xml")
        self.assertPreviewType(self.preview(att), "image")
        # declared SVG but not SVG content: never an <img>
        att = self.attach("fake.svg", RANDOM_BYTES, mimetype="image/svg+xml")
        self.assertNoticeWithDownload(att)

    def test_empty_image_file(self):
        att = self.attach("empty.png", b"")
        self.assertEqual(att.mimetype, "image/png")
        self.assertNoticeWithDownload(att)

    def test_png_name_with_non_image_bytes(self):
        att = self.attach("fake.png", RANDOM_BYTES)
        self.assertEqual(att.mimetype, "image/png")
        self.assertNoticeWithDownload(att)

    def test_png_name_with_text_falls_through_to_text(self):
        att = self.attach("notes.png", b"BM is not a bitmap, just text\n")
        self.assertEqual(att.mimetype, "image/png")
        res = self.preview(att)
        self.assertPreviewType(res, "text")
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), "BM is not a bitmap, just text\n")

    def test_png_name_with_zip_bytes_falls_through_to_archive(self):
        att = self.attach("bundle.png", make_zip([("a.txt", b"a")]), mimetype="image/png")
        self.assertPreviewType(self.preview(att), "zip")

    def test_truncated_image_headers_are_rejected(self):
        """A bare signature is not enough: the header must parse."""
        for name, raw in (
            ("sig.png", b"\x89PNG\r\n\x1a\n"),
            ("sig.jpg", b"\xff\xd8\xff" + b"\x00" * 32),
            ("sig.gif", b"GIF89a\x00\xff\x00"),
            ("sig.bmp", b"BM" + b"\x00" * 32),
        ):
            with self.subTest(name=name):
                self.assertNoticeWithDownload(self.attach(name, raw))

    def test_image_page_has_client_side_fallback(self):
        """If the browser still fails to decode the image, the <img> is
        replaced by the download notice (see the tour for the behaviour)."""
        # core's upload post-processing (auto-resize) cannot load this PNG
        self.env["ir.config_parameter"].sudo().set_param("base.image_autoresize_max_px", "0")
        att = self.attach("odd.png", make_undecodable_png())
        res = self.preview(att)
        self.assertPreviewType(res, "image")
        self.assertIn('onerror="oCapImageFailed(this)"', res.text)
        self.assertIn('id="o-cap-img-fallback"', res.text)
        self.assertIn(f"/web/content/{att.id}?filename=odd.png&amp;download=true", res.text)

    def test_browser_image_format_helper(self):
        detect = ChatterAttachmentPreviewController._browser_image_format
        self.assertEqual(detect(make_image("PNG")), "png")
        self.assertEqual(detect(make_image("JPEG")), "jpeg")
        self.assertEqual(detect(make_image("GIF")), "gif")
        self.assertEqual(detect(WEBP_BYTES), "webp")
        self.assertEqual(detect(make_image("BMP")), "bmp")
        self.assertEqual(detect(make_image("ICO", size=(16, 16))), "ico")
        self.assertEqual(detect(SVG_BYTES, "image/svg+xml"), "svg")
        # SVG needs the SVG content type to render: not sniffed from content
        self.assertIsNone(detect(SVG_BYTES))
        for raw in (b"", None, RANDOM_BYTES, TIFF_BYTES, b"GIF89a", b"hello", make_undecodable_png()[:20]):
            with self.subTest(raw=raw[:8] if raw else raw):
                self.assertIsNone(detect(raw))

    # -- archive entries ---------------------------------------------------

    def test_archive_image_entries(self):
        png = make_image("PNG")
        att = self.attach("bundle.zip", make_zip([
            ("ok.png", png),
            ("fake.png", RANDOM_BYTES),
            ("text.png", b"just text"),
            ("logo.svg", SVG_BYTES),
        ]))
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "ok.png"))
        self.assertEqual(res.headers["Content-Type"], "image/png")
        self.assertEqual(res.content, png)
        # not displayable: notice instead of a broken image
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "fake.png"))
        self.assertPreviewType(res, "notice")
        self.assertIn("Cannot preview this file", res.text)
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "text.png"))
        self.assertPreviewType(res, "text")
        # an SVG from an archive is never served as a same-origin document
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "logo.svg"))
        self.assertNotIn("image/svg", res.headers["Content-Type"])
        self.assertPreviewType(res, "text")
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), SVG_BYTES.decode())
