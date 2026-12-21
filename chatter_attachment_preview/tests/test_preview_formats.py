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

import shutil
import unittest
from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.chatter_attachment_preview.controllers.attachment_preview import (
    ChatterAttachmentPreviewController,
)

from .common import (
    MP3_BYTES,
    MP4_BYTES,
    PDF_URL,
    PreviewHttpCase,
    load_xls_fixture,
    make_docx,
    make_odt,
    make_pdf,
    make_png,
    make_tar,
    make_xlsx,
    make_zip,
)

HAS_SOFFICE = bool(shutil.which("libreoffice") or shutil.which("soffice"))


@tagged("post_install", "-at_install")
class TestPreviewFormats(PreviewHttpCase):
    """One test per supported format family, plus malformed inputs."""

    def setUp(self):
        super().setUp()
        self.authenticate("admin", "admin")

    # -- media ------------------------------------------------------------

    def test_image_png(self):
        att = self.attach("photo.png", make_png())
        self.assertEqual(att.mimetype, "image/png")
        res = self.preview(att)
        self.assertPreviewType(res, "image")
        self.assertIn(f"/web/image/{att.id}?filename=photo.png", res.text)
        self.assertEqual(res.headers.get("X-Frame-Options"), "SAMEORIGIN")
        # the image URL the iframe uses must itself be served
        img = self.get(f"/web/image/{att.id}?filename=photo.png")
        self.assertTrue(img.headers["Content-Type"].startswith("image/"))

    def test_video(self):
        att = self.attach("clip.mp4", MP4_BYTES, mimetype="video/mp4")
        res = self.preview(att)
        self.assertPreviewType(res, "video")
        self.assertIn(f"/web/content/{att.id}?filename=clip.mp4", res.text)

    def test_audio(self):
        att = self.attach("song.mp3", MP3_BYTES, mimetype="audio/mpeg")
        res = self.preview(att)
        self.assertPreviewType(res, "audio")
        self.assertIn(f"/web/content/{att.id}?filename=song.mp3", res.text)

    def test_pdf(self):
        att = self.attach("doc.pdf", make_pdf())
        self.assertEqual(att.mimetype, "application/pdf")
        res = self.preview(att)
        self.assertPreviewType(res, "pdf")
        self.assertIn("pagemode=none", res.text)
        # the encoded file URL handed to pdf.js is absolute and points at /web/content
        self.assertIn("%2Fweb%2Fcontent%2F" + str(att.id), res.text)
        # and pdf.js itself is still shipped by v20 at the path we use
        self.get("/web/static/lib/pdfjs/web/viewer.html")

    # -- spreadsheets -----------------------------------------------------

    def test_csv(self):
        att = self.attach("table.csv", "﻿Name,Qty\nAlpha,1\nBéta,2\n".encode(), mimetype="text/csv")
        res = self.preview(att)
        self.assertPreviewType(res, "spreadsheet")
        text = self.text_of(res.text)
        self.assertIn("Béta", text)
        self.assertIn("3 rows × 2 columns", text)
        self.assertNotIn("﻿", text, "UTF-8 BOM must be stripped")
        self.assertNotIn("Preview limited to first", text)

    def test_csv_truncated_rows_and_columns(self):
        rows = "\n".join(",".join(str(c) for c in range(80)) for _r in range(400))
        att = self.attach("big.csv", rows.encode(), mimetype="text/csv")
        text = self.text_of(self.preview(att).text)
        self.assertIn("300 rows × 60 columns", text)
        self.assertIn("Preview limited to first 300 rows and 60 columns", text)

    def test_xlsx(self):
        att = self.attach("book.xlsx", make_xlsx([["Name", "Qty"], ["Alpha", 1], [None, 2]], "Stock"))
        self.assertIn("spreadsheetml", att.mimetype)
        res = self.preview(att)
        self.assertPreviewType(res, "spreadsheet")
        text = self.text_of(res.text)
        self.assertIn("Showing Stock", text)
        self.assertIn("Alpha", text)
        self.assertIn("3 rows × 2 columns", text)

    def test_xlsx_empty_sheet(self):
        att = self.attach("empty.xlsx", make_xlsx([]))
        res = self.preview(att)
        self.assertIn("No data found in this spreadsheet", res.text)

    def test_xls(self):
        att = self.attach("legacy.xls", load_xls_fixture())
        self.assertIn("ms-excel", att.mimetype)
        res = self.preview(att)
        self.assertPreviewType(res, "spreadsheet")
        text = self.text_of(res.text)
        self.assertIn("Alpha", text)
        self.assertIn("Beta", text)

    def test_xlsx_without_openpyxl_shows_library_notice(self):
        att = self.attach("book.xlsx", make_xlsx([["a"]]))
        real_import = __import__

        def fake_import(name, *args, **kwargs):
            if name == "openpyxl":
                raise ImportError("No module named 'openpyxl'", name="openpyxl")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", fake_import), \
                self.assertLogs("odoo.addons.chatter_attachment_preview", "WARNING"):
            res = self.preview(att)
        self.assertPreviewType(res, "notice")
        self.assertIn("Preview requires an additional library", res.text)
        self.assertIn("openpyxl", res.text)

    def test_corrupted_xlsx_shows_notice(self):
        att = self.attach(
            "broken.xlsx", b"PK\x03\x04 this is not really a workbook",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        with self.assertLogs("odoo.addons.chatter_attachment_preview", "ERROR"):
            res = self.preview(att)
        self.assertPreviewType(res, "notice")
        self.assertIn("This file cannot be previewed", res.text)
        self.assertIn(f"/web/content/{att.id}?filename=broken.xlsx&amp;download=true", res.text)

    # -- text family ------------------------------------------------------

    def test_markdown(self):
        md = "# Title\n\nSome **bold** text <script>alert(1)</script> & more\n"
        att = self.attach("README.md", md.encode())
        res = self.preview(att)
        self.assertPreviewType(res, "markdown")
        self.assertEqual(self.embedded_json(res.text, "o-cap-md-src"), md)
        # raw HTML must never reach the page unescaped
        self.assertNotIn("<script>alert(1)</script>", res.text)
        self.assertIn("/chatter_attachment_preview/static/src/markdown/markdown_renderer.js", res.text)
        self.get("/chatter_attachment_preview/static/src/markdown/markdown_renderer.js")

    def test_markdown_by_mimetype_only(self):
        att = self.attach("notes", b"# hi\n", mimetype="text/markdown")
        self.assertPreviewType(self.preview(att), "markdown")

    def test_code_file(self):
        code = "def f(x):\n    return x < 2 and '</script>'\n"
        att = self.attach("script.py", code.encode())
        res = self.preview(att)
        self.assertPreviewType(res, "text")
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), code)
        self.assertNotIn("'</script>'", res.text.split('id="o-cap-text-src">', 1)[1].split("</script>", 1)[0])

    def test_plain_text_and_json(self):
        for name, data in (("notes.txt", b"plain text"), ("data.json", b'{"a": [1, 2]}')):
            with self.subTest(name=name):
                att = self.attach(name, data)
                res = self.preview(att)
                self.assertPreviewType(res, "text")
                self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), data.decode())

    def test_huge_text_truncated_at_2mb(self):
        cap = ChatterAttachmentPreviewController._TEXT_PREVIEW_MAX_BYTES
        att = self.attach("huge.log", b"x" * (cap + 10_000), mimetype="text/plain")
        text = self.embedded_json(self.preview(att).text, "o-cap-text-src")
        self.assertTrue(text.endswith("… (preview truncated at 2 MB)"))
        self.assertEqual(text.count("x"), cap)

    def test_huge_markdown_truncated_at_2mb(self):
        cap = ChatterAttachmentPreviewController._TEXT_PREVIEW_MAX_BYTES
        att = self.attach("huge.md", b"y" * (cap + 1))
        text = self.embedded_json(self.preview(att).text, "o-cap-md-src")
        self.assertTrue(text.endswith("… (preview truncated at 2 MB)"))
        self.assertEqual(text.count("y"), cap)

    def test_text_exactly_at_limit_not_truncated(self):
        cap = ChatterAttachmentPreviewController._TEXT_PREVIEW_MAX_BYTES
        att = self.attach("edge.txt", b"z" * cap, mimetype="text/plain")
        text = self.embedded_json(self.preview(att).text, "o-cap-text-src")
        self.assertNotIn("truncated", text)

    def test_unicode_filename_and_content(self):
        name = "résumé 日本語 #1?.txt"
        att = self.attach(name, "héllo — 世界".encode())
        res = self.preview(att)
        self.assertPreviewType(res, "text")
        self.assertIn("résumé 日本語 #1?.txt", self.text_of(res.text))
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), "héllo — 世界")
        # the content/download URLs the module builds are percent-encoded
        # and actually serve the file
        video = self.attach("vidéo 日本 #1?.mp4", MP4_BYTES, mimetype="video/mp4")
        encoded = "filename=vid%C3%A9o%20%E6%97%A5%E6%9C%AC%20%231%3F.mp4"
        self.assertIn(f"/web/content/{video.id}?{encoded}", self.preview(video).text)
        served = self.get(f"/web/content/{video.id}?{encoded}&download=true")
        self.assertEqual(served.content, MP4_BYTES)

    def test_non_utf8_binary_is_not_text(self):
        att = self.attach("blob.bin", bytes(range(256)) * 4, mimetype="application/x-cap-unknown")
        # unknown binary goes the Office-conversion route (which then shows
        # a notice when LibreOffice cannot convert it)
        self.assertPreviewType(self.preview(att), "office")

    # -- misleading / empty / broken --------------------------------------

    def test_misleading_extension_follows_stored_mimetype(self):
        """Odoo core (v19 and v20 alike) derives ir.attachment.mimetype from the
        file *name* first; the preview follows that stored mimetype, so a PNG
        named .pdf is handed to the PDF viewer (which then shows its own
        error) - never a server error."""
        att = self.attach("invoice.pdf", make_png())
        self.assertEqual(att.mimetype, "application/pdf")
        self.assertPreviewType(self.preview(att), "pdf")
        att = self.attach("notes.txt", make_pdf())
        self.assertEqual(att.mimetype, "text/plain")
        self.assertPreviewType(self.preview(att), "text")

    def test_unknown_extension_detected_by_content(self):
        """Without a usable extension, content sniffing decides."""
        cases = [
            ("scan.unknownext", make_png(), "image"),
            ("report.unknownext", make_pdf(), "pdf"),
            ("archive.unknownext", make_zip([("a.txt", b"a")]), "zip"),
            ("backup.unknownext", make_tar([("a.txt", b"a")], "w:gz"), "zip"),
            ("config.unknownext", b"key = value\n", "text"),
        ]
        for name, raw, expected in cases:
            with self.subTest(name=name):
                self.assertPreviewType(self.preview(self.attach(name, raw)), expected)

    def test_zip_named_as_docx_listed_as_archive(self):
        att = self.attach("fake.docx", make_zip([("a.txt", b"a")]))
        self.assertPreviewType(self.preview(att), "zip")

    def test_empty_file(self):
        att = self.attach("empty.txt", b"")
        # empty content is neither text nor an archive: it goes the generic
        # (LibreOffice) route, never a server error
        self.assertPreviewType(self.preview(att), "office")

    def test_corrupted_zip(self):
        att = self.attach("broken.zip", b"PK\x03\x04garbage-garbage", mimetype="application/zip")
        # not a readable archive; its bytes happen to be valid UTF-8 so the
        # content heuristic shows them as text
        self.assertPreviewType(self.preview(att), "text")
        att = self.attach("broken2.zip", b"PK\x03\x04\x00\xff\xfe", mimetype="application/zip")
        self.assertPreviewType(self.preview(att), "office")

    def test_corrupted_pdf_still_handed_to_viewer(self):
        att = self.attach("broken.pdf", b"%PDF-1.4\n garbage", mimetype="application/pdf")
        self.assertPreviewType(self.preview(att), "pdf")

    def test_unexpected_exception_is_turned_into_notice(self):
        att = self.attach("notes.txt", b"hello")
        with patch.object(ChatterAttachmentPreviewController, "_detect_preview", side_effect=RuntimeError("boom")), \
                self.assertLogs("odoo.addons.chatter_attachment_preview", "ERROR"):
            res = self.preview(att)
        self.assertPreviewType(res, "notice")
        self.assertIn("Something went wrong while generating the preview", res.text)

    # -- Office documents through LibreOffice -----------------------------

    def _assert_converted_pdf(self, att):
        res = self.preview(att)
        self.assertPreviewType(res, "office")
        self.assertIn(PDF_URL % att.id, res.text)
        pdf = self.get(PDF_URL % att.id, timeout=120)
        self.assertEqual(pdf.headers["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertIn("inline", pdf.headers["Content-Disposition"])
        self.assertIn(".pdf", pdf.headers["Content-Disposition"])

    @unittest.skipUnless(HAS_SOFFICE, "LibreOffice is not installed")
    def test_docx_converted_with_libreoffice(self):
        att = self.attach("letter.docx", make_docx())
        self.assertIn("wordprocessingml", att.mimetype)
        self._assert_converted_pdf(att)

    @unittest.skipUnless(HAS_SOFFICE, "LibreOffice is not installed")
    def test_odt_converted_with_libreoffice(self):
        att = self.attach("letter.odt", make_odt())
        self.assertIn("opendocument.text", att.mimetype)
        self._assert_converted_pdf(att)

    def test_office_without_libreoffice_shows_notice(self):
        att = self.attach("letter.docx", make_docx())
        with patch("shutil.which", return_value=None):
            res = self.get(PDF_URL % att.id)
        self.assertPreviewType(res, "notice")
        self.assertIn("Document converter is not installed", res.text)

    def test_office_conversion_failure_shows_notice(self):
        att = self.attach("letter.docx", make_docx())
        import subprocess  # noqa: PLC0415
        with patch("shutil.which", return_value="/usr/bin/soffice"), \
                patch("subprocess.run", side_effect=subprocess.TimeoutExpired("soffice", 45)):
            res = self.get(PDF_URL % att.id)
        self.assertPreviewType(res, "notice")
        self.assertIn("This file cannot be converted for preview", res.text)

    def test_office_conversion_without_output_shows_notice(self):
        att = self.attach("letter.docx", make_docx())
        with patch("shutil.which", return_value="/usr/bin/soffice"), \
                patch("subprocess.run", return_value=None):
            res = self.get(PDF_URL % att.id)
        self.assertPreviewType(res, "notice")
        self.assertIn("This file cannot be converted for preview", res.text)

    def test_url_attachment(self):
        att = self.env["ir.attachment"].create({
            "name": "Odoo website", "type": "url", "url": "https://www.odoo.com",
            "res_model": "res.partner", "res_id": self.partner.id,
        })
        # The UI never offers Preview for URL attachments; hitting the route
        # directly must still not crash.
        res = self.preview(att)
        self.assertNotIn("Traceback", res.text)
        self.assertPreviewType(res, "office")
