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

import io
import struct
import zipfile

from odoo.tests import tagged

from odoo.addons.chatter_attachment_preview.controllers.attachment_preview import (
    ChatterAttachmentPreviewController,
)

from .common import (
    TAR_ENTRY_URL,
    ZIP_ENTRY_URL,
    PreviewHttpCase,
    make_png,
    make_tar,
    make_zip,
)

ENTRY_CAP = ChatterAttachmentPreviewController._ENTRY_PREVIEW_MAX_BYTES


@tagged("post_install", "-at_install")
class TestPreviewArchives(PreviewHttpCase):

    def setUp(self):
        super().setUp()
        self.authenticate("admin", "admin")

    # -- ZIP --------------------------------------------------------------

    def test_zip_listing(self):
        att = self.attach("bundle.zip", make_zip([
            ("docs/", b""),
            ("docs/readme.txt", b"hello zip"),
            ("img.png", make_png()),
        ]))
        res = self.preview(att)
        self.assertPreviewType(res, "zip")
        text = self.text_of(res.text)
        self.assertIn("2 file(s), 1 folder(s)", text)
        self.assertIn("readme.txt", text)
        self.assertIn("2024-05-17", text)
        self.assertIn(ZIP_ENTRY_URL % att.id + "?path=docs%2Freadme.txt", res.text)
        self.assertNotIn("Showing first", text)

    def test_zip_text_entry(self):
        att = self.attach("bundle.zip", make_zip([("docs/readme.txt", b"hello zip")]))
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "docs/readme.txt"))
        self.assertPreviewType(res, "text")
        self.assertEqual(self.embedded_json(res.text, "o-cap-text-src"), "hello zip")
        self.assertIn(f"/chatter_attachment_preview/preview/{att.id}", res.text)  # back link

    def test_zip_image_entry_served_raw(self):
        png = make_png()
        att = self.attach("bundle.zip", make_zip([("img.png", png)]))
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "img.png"))
        self.assertEqual(res.headers["Content-Type"], "image/png")
        self.assertEqual(res.content, png)

    def test_zip_binary_entry_notice(self):
        att = self.attach("bundle.zip", make_zip([("blob.bin", bytes(range(256)))]))
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "blob.bin"))
        self.assertPreviewType(res, "notice")
        self.assertIn("Cannot preview this file", res.text)

    def test_zip_missing_entry_404(self):
        att = self.attach("bundle.zip", make_zip([("a.txt", b"a")]))
        self.get(self.entry_url(ZIP_ENTRY_URL, att, "nope.txt"), expected_status=404)

    def test_zip_entry_on_non_zip_404(self):
        att = self.attach("notes.txt", b"plain")
        self.get(self.entry_url(ZIP_ENTRY_URL, att, "a.txt"), expected_status=404)

    def test_zip_more_than_1000_entries(self):
        att = self.attach("many.zip", make_zip(
            [(f"f{i:04d}.txt", b"x") for i in range(1005)], compression=zipfile.ZIP_STORED,
        ))
        res = self.preview(att)
        text = self.text_of(res.text)
        self.assertIn("Showing first 1000 entries", text)
        self.assertIn("1000 file(s)", text)
        self.assertIn("f0999.txt", text)
        self.assertNotIn("f1000.txt", text)

    def test_zip_entry_larger_than_20mb(self):
        att = self.attach("bomb.zip", make_zip([("big.txt", b"0" * (ENTRY_CAP + 1))]))
        self.assertLess(att.file_size, 1024 * 1024, "zeros compress well")
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "big.txt"))
        self.assertPreviewType(res, "notice")
        self.assertIn("File too large to preview", res.text)

    def test_zip_entry_exactly_20mb_is_previewed(self):
        att = self.attach("edge.zip", make_zip([("edge.txt", b"0" * ENTRY_CAP)]))
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "edge.txt"))
        self.assertPreviewType(res, "text")
        self.assertTrue(self.embedded_json(res.text, "o-cap-text-src").endswith("(preview truncated at 2 MB)"))

    def test_zip_bomb_under_reporting_its_size(self):
        """A crafted archive declaring a tiny size for a huge entry must not be
        read past its declared size nor crash the server."""
        data = bytearray(make_zip([("bomb.txt", b"0" * (ENTRY_CAP + 1))]))
        # Patch the uncompressed size (offset 24) in the central directory header.
        cd = data.rfind(b"PK\x01\x02")
        struct.pack_into("<I", data, cd + 24, 10)
        lh = data.find(b"PK\x03\x04")
        struct.pack_into("<I", data, lh + 22, 10)
        att = self.attach("bomb.zip", bytes(data), mimetype="application/zip")
        res = self.url_open(self.entry_url(ZIP_ENTRY_URL, att, "bomb.txt"), timeout=90)
        self.assertIn(res.status_code, (200, 404))
        self.assertLess(len(res.content), 3 * 1024 * 1024)

    def test_zip_path_traversal_names(self):
        evil = ["../../evil.txt", "/etc/abs.txt", "..\\win.txt"]
        att = self.attach("evil.zip", make_zip([(n, f"inside:{n}".encode()) for n in evil]))
        res = self.preview(att)
        self.assertPreviewType(res, "zip")
        for name in evil:
            with self.subTest(name=name):
                entry = self.get(self.entry_url(ZIP_ENTRY_URL, att, name))
                # served from the archive bytes, never from the filesystem
                self.assertEqual(self.embedded_json(entry.text, "o-cap-text-src"), f"inside:{name}")
        # a traversal path that is not in the archive is simply not found
        self.get(self.entry_url(ZIP_ENTRY_URL, att, "../../../../etc/passwd"), expected_status=404)

    def test_nested_zip(self):
        inner = make_zip([("deep.txt", b"deep")])
        att = self.attach("outer.zip", make_zip([("inner.zip", inner)]))
        self.assertIn("inner.zip", self.text_of(self.preview(att).text))
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "inner.zip"))
        self.assertPreviewType(res, "notice")
        self.assertIn("application/zip", res.text)

    def test_zip_unicode_entry_names(self):
        name = "données/文件 #1.txt"
        att = self.attach("ünï.zip", make_zip([(name, "contenu ✓".encode())]))
        res = self.preview(att)
        self.assertIn("文件 #1.txt", self.text_of(res.text))
        entry = self.get(self.entry_url(ZIP_ENTRY_URL, att, name))
        self.assertEqual(self.embedded_json(entry.text, "o-cap-text-src"), "contenu ✓")

    def test_ooxml_and_odf_are_not_listed_as_zip(self):
        from .common import make_docx, make_odt  # noqa: PLC0415
        for name, raw in (("a.docx", make_docx()), ("a.odt", make_odt())):
            with self.subTest(name=name):
                att = self.attach(name, raw)
                self.assertPreviewType(self.preview(att), "office")

    # -- TAR family -------------------------------------------------------

    def test_tar_variants(self):
        entries = [("dir", None), ("dir/a.txt", b"alpha"), ("img.png", make_png())]
        for mode, name in (("w", "a.tar"), ("w:gz", "a.tar.gz"), ("w:bz2", "a.tar.bz2"), ("w:xz", "a.tar.xz")):
            with self.subTest(mode=mode):
                att = self.attach(name, make_tar(entries, mode))
                res = self.preview(att)
                self.assertPreviewType(res, "zip")
                text = self.text_of(res.text)
                self.assertIn("2 file(s), 1 folder(s)", text)
                self.assertIn("2024-05-17", text)
                entry = self.get(self.entry_url(TAR_ENTRY_URL, att, "dir/a.txt"))
                self.assertEqual(self.embedded_json(entry.text, "o-cap-text-src"), "alpha")
                img = self.get(self.entry_url(TAR_ENTRY_URL, att, "img.png"))
                self.assertEqual(img.headers["Content-Type"], "image/png")

    def test_tar_missing_entry_404(self):
        att = self.attach("a.tar", make_tar([("a.txt", b"a")]))
        self.get(self.entry_url(TAR_ENTRY_URL, att, "zzz.txt"), expected_status=404)

    def test_tar_directory_entry(self):
        att = self.attach("a.tar", make_tar([("dir", None), ("dir/a.txt", b"a")]))
        res = self.get(self.entry_url(TAR_ENTRY_URL, att, "dir"))
        # a directory has no content: rendered as an empty text, never an error
        self.assertPreviewType(res, "text")

    def test_tar_more_than_1000_entries(self):
        att = self.attach("many.tar.gz", make_tar([(f"f{i:04d}.txt", b"x") for i in range(1003)], "w:gz"))
        text = self.text_of(self.preview(att).text)
        self.assertIn("Showing first 1000 entries", text)
        self.assertNotIn("f1000.txt", text)

    def test_tar_entry_larger_than_20mb(self):
        att = self.attach("big.tar.gz", make_tar([("big.txt", b"0" * (ENTRY_CAP + 1))], "w:gz"))
        res = self.get(self.entry_url(TAR_ENTRY_URL, att, "big.txt"))
        self.assertPreviewType(res, "notice")
        self.assertIn("File too large to preview", res.text)

    def test_tar_path_traversal_and_nested(self):
        inner = make_tar([("x.txt", b"x")])
        att = self.attach("evil.tar", make_tar([("../../evil.txt", b"tar-inside"), ("inner.tar", inner)]))
        entry = self.get(self.entry_url(TAR_ENTRY_URL, att, "../../evil.txt"))
        self.assertEqual(self.embedded_json(entry.text, "o-cap-text-src"), "tar-inside")
        nested = self.get(self.entry_url(TAR_ENTRY_URL, att, "inner.tar"))
        self.assertPreviewType(nested, "notice")
        self.get(self.entry_url(TAR_ENTRY_URL, att, "../../../etc/passwd"), expected_status=404)

    def test_tar_unicode_names(self):
        att = self.attach("ü.tar", make_tar([("répertoire/日本.txt", "ok ✓".encode())]))
        self.assertIn("日本.txt", self.text_of(self.preview(att).text))
        entry = self.get(self.entry_url(TAR_ENTRY_URL, att, "répertoire/日本.txt"))
        self.assertEqual(self.embedded_json(entry.text, "o-cap-text-src"), "ok ✓")

    def test_corrupted_tar_gz(self):
        data = make_tar([("a.txt", b"a" * 1000)], "w:gz")
        att = self.attach("broken.tar.gz", data[:40], mimetype="application/gzip")
        # a truncated gzip stream raises EOFError (not TarError) inside
        # tarfile: it is caught by the generic handler and logged
        with self.assertLogs("odoo.addons.chatter_attachment_preview", "ERROR"):
            res = self.preview(att)
        self.assertPreviewType(res, "notice")
        self.assertIn("This file cannot be previewed", res.text)

    def test_raw_bytes_helper_handles_binary_value(self):
        """v20 stores binaries as BinaryValue proxies: the helper must give bytes."""
        att = self.attach("a.txt", b"abc")
        self.assertNotIsInstance(att.raw, bytes)
        raw = ChatterAttachmentPreviewController._raw_bytes(att)
        self.assertIsInstance(raw, bytes)
        self.assertEqual(raw, b"abc")
        self.assertEqual(ChatterAttachmentPreviewController._raw_bytes(self.attach("e.txt", b"")), b"")
        self.assertEqual(io.BytesIO(raw).read(), b"abc")

    # -- folder rows ------------------------------------------------------

    def test_zip_without_dir_entries_shows_folders(self):
        """`writestr('docs/spec.txt')` creates no `docs/` entry: the folder
        row is synthesized so users see which folder each file is in."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("docs/spec.txt", "spec")
            zf.writestr("readme.txt", "top")
            zf.writestr("docs/api.txt", "api")
        att = self.attach("bundle.zip", buf.getvalue())
        res = self.preview(att)
        self.assertPreviewType(res, "zip")
        self.assertEqual(self.archive_rows(res.text), [
            ("docs", True, 0),
            ("api.txt", False, 1),
            ("spec.txt", False, 1),
            ("readme.txt", False, 0),
        ])
        self.assertIn("3 file(s), 1 folder(s)", self.text_of(res.text))
        # the synthesized folder is not a link, the files still are
        self.assertIn(ZIP_ENTRY_URL % att.id + "?path=docs%2Fspec.txt", res.text)
        self.assertNotIn("?path=docs%2F&", res.text)
        self.assertNotIn('?path=docs%2F"', res.text)

    def test_nested_folders_correct_depth_and_order(self):
        rows = [
            ("a", True, 0), ("b", True, 1), ("c", True, 2), ("file.txt", False, 3),
            ("d.txt", False, 2), ("z.txt", False, 0),
        ]
        zip_att = self.attach("deep.zip", make_zip([
            ("z.txt", b"z"), ("a/b/c/file.txt", b"f"), ("a/b/d.txt", b"d"),
        ]))
        tar_att = self.attach("deep.tar", make_tar([
            ("z.txt", b"z"), ("a/b/c/file.txt", b"f"), ("a/b/d.txt", b"d"),
        ]))
        for att in (zip_att, tar_att):
            with self.subTest(name=att.name):
                res = self.preview(att)
                self.assertEqual(self.archive_rows(res.text), rows)
                self.assertIn("3 file(s), 3 folder(s)", self.text_of(res.text))

    def test_explicit_dirs_not_duplicated(self):
        zip_att = self.attach("explicit.zip", make_zip([
            ("docs/", b""), ("docs/a.txt", b"a"), ("docs/sub/b.txt", b"b"),
        ]))
        # tar listing the folder *after* its content, as some tools do
        tar_att = self.attach("explicit.tar", make_tar([
            ("docs/a.txt", b"a"), ("docs/sub/b.txt", b"b"), ("docs", None), ("docs/sub", None),
        ]))
        expected = [("docs", True, 0), ("a.txt", False, 1), ("sub", True, 1), ("b.txt", False, 2)]
        for att in (zip_att, tar_att):
            with self.subTest(name=att.name):
                res = self.preview(att)
                self.assertEqual(self.archive_rows(res.text), expected)
                self.assertIn("2 file(s), 2 folder(s)", self.text_of(res.text))
        # the explicit tar folder keeps its date
        self.assertIn("2024-05-17", self.text_of(self.preview(tar_att).text))

    def test_archive_with_only_folders(self):
        zip_att = self.attach("dirs.zip", make_zip([("x/", b""), ("x/y/z/", b"")]))
        tar_att = self.attach("dirs.tar", make_tar([("x/y/z", None)]))
        for att in (zip_att, tar_att):
            with self.subTest(name=att.name):
                res = self.preview(att)
                self.assertPreviewType(res, "zip")
                self.assertEqual(self.archive_rows(res.text), [
                    ("x", True, 0), ("y", True, 1), ("z", True, 2),
                ])
                self.assertIn("0 file(s), 3 folder(s)", self.text_of(res.text))

    def test_unicode_folder_names(self):
        entries = [("données/文件/rapport é.txt", "ok".encode())]
        for att in (self.attach("u.zip", make_zip(entries)), self.attach("u.tar.gz", make_tar(entries, "w:gz"))):
            with self.subTest(name=att.name):
                res = self.preview(att)
                self.assertEqual(self.archive_rows(res.text), [
                    ("données", True, 0), ("文件", True, 1), ("rapport é.txt", False, 2),
                ])
                self.assertIn("1 file(s), 2 folder(s)", self.text_of(res.text))

    def test_synthesized_folders_count_towards_the_cap(self):
        """600 files each in their own folder = 1200 rows: capped at 1000
        rows, and the file/folder counts describe exactly what is shown."""
        entries = [(f"d{i:04d}/f.txt", b"x") for i in range(600)]
        for att in (
            self.attach("many.zip", make_zip(entries, compression=zipfile.ZIP_STORED)),
            self.attach("many.tar", make_tar(entries)),
        ):
            with self.subTest(name=att.name):
                res = self.preview(att)
                rows = self.archive_rows(res.text)
                self.assertEqual(len(rows), 1000)
                text = self.text_of(res.text)
                self.assertIn("Showing first 1000 entries", text)
                self.assertIn("500 file(s), 500 folder(s)", text)
                # every listed file has its folder right above it
                for i in range(0, 1000, 2):
                    self.assertEqual(rows[i], (f"d{i // 2:04d}", True, 0))
                    self.assertEqual(rows[i + 1], ("f.txt", False, 1))

    def test_flat_archive_count_unchanged(self):
        att = self.attach("flat.zip", make_zip([("a.txt", b"a"), ("b.txt", b"b")]))
        text = self.text_of(self.preview(att).text)
        self.assertIn("2 file(s)", text)
        self.assertNotIn("folder(s)", text)

    # -- markdown entries -------------------------------------------------

    def _assert_markdown_entry(self, res, att, md):
        self.assertPreviewType(res, "markdown")
        self.assertEqual(self.embedded_json(res.text, "o-cap-md-src"), md)
        # raw HTML is never in the page unescaped (same JSON embedding and
        # same client renderer as top-level markdown attachments)
        self.assertNotIn("<script>window.capXss", res.text)
        self.assertIn("/chatter_attachment_preview/static/src/markdown/markdown_renderer.js", res.text)
        # the "← Back" link to the archive listing is kept
        self.assertIn(
            f'<a class="o_cap_md_back" href="/chatter_attachment_preview/preview/{att.id}">← Back</a>',
            res.text,
        )

    def test_markdown_entry_in_zip_and_tar(self):
        md = "# Archive Readme\n\nSome **bold** <script>window.capXss = 1</script>\n"
        for name in ("docs/README.md", "NOTES.markdown", "Upper.MD"):
            entries = [(name, md.encode())]
            zip_att = self.attach("md.zip", make_zip(entries))
            tar_att = self.attach("md.tar.gz", make_tar(entries, "w:gz"))
            with self.subTest(name=name, kind="zip"):
                res = self.get(self.entry_url(ZIP_ENTRY_URL, zip_att, name))
                self._assert_markdown_entry(res, zip_att, md)
            with self.subTest(name=name, kind="tar"):
                res = self.get(self.entry_url(TAR_ENTRY_URL, tar_att, name))
                self._assert_markdown_entry(res, tar_att, md)

    def test_markdown_entry_keeps_access_token_in_back_link(self):
        att = self.attach("md.zip", make_zip([("README.md", b"# hi\n")]))
        token = att.generate_access_token()[0]
        self.authenticate("cap_portal", "cap_portal")
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "README.md", access_token=token))
        self.assertPreviewType(res, "markdown")
        self.assertIn(
            f'<a class="o_cap_md_back" href="/chatter_attachment_preview/preview/{att.id}?access_token={token}">',
            res.text,
        )

    def test_non_markdown_text_entry_still_uses_code_viewer(self):
        att = self.attach("t.zip", make_zip([("notes.txt", b"# not markdown")]))
        res = self.get(self.entry_url(ZIP_ENTRY_URL, att, "notes.txt"))
        self.assertPreviewType(res, "text")
        self.assertIn('class="o_cap_text_back"', res.text)

    def test_top_level_markdown_has_no_back_link(self):
        att = self.attach("README.md", b"# hi\n")
        res = self.preview(att)
        self.assertPreviewType(res, "markdown")
        self.assertNotIn("o_cap_md_back\"", res.text.split("</style>", 1)[1])
