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

import base64
import html
import io
import json
import re
import struct
import tarfile
import zipfile
import zlib
from urllib.parse import quote

from PIL import Image

from odoo.tests import HttpCase, new_test_user
from odoo.tools import file_open

PREVIEW_URL = "/chatter_attachment_preview/preview/%s"
ZIP_ENTRY_URL = "/chatter_attachment_preview/zip_entry/%s"
TAR_ENTRY_URL = "/chatter_attachment_preview/tar_entry/%s"
PDF_URL = "/chatter_attachment_preview/pdf/%s"


# --------------------------------------------------------------------------
# Sample file builders
# --------------------------------------------------------------------------

def make_png(size=(4, 3), color=(200, 30, 30)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def make_pdf():
    """Smallest well-formed one-page PDF."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


def make_zip(entries, compression=zipfile.ZIP_DEFLATED):
    """entries: iterable of (name, bytes); a name ending with '/' is a folder."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in entries:
            if name.endswith("/"):
                zf.writestr(zipfile.ZipInfo(name, date_time=(2024, 5, 17, 0, 0, 0)), b"")
            else:
                zf.writestr(zipfile.ZipInfo(name, date_time=(2024, 5, 17, 0, 0, 0)), data, compression)
    return buf.getvalue()


def make_tar(entries, mode="w"):
    """entries: iterable of (name, bytes or None for a directory)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as tf:
        for name, data in entries:
            info = tarfile.TarInfo(name)
            info.mtime = 1715904000  # 2024-05-17
            if data is None:
                info.type = tarfile.DIRTYPE
                tf.addfile(info)
            else:
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def make_docx(text="Hello DOCX"):
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>'
    )
    return make_zip([
        ("[Content_Types].xml", content_types.encode()),
        ("_rels/.rels", rels.encode()),
        ("word/document.xml", document.encode()),
    ])


def make_odt(text="Hello ODT"):
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
        'manifest:version="1.2">'
        '<manifest:file-entry manifest:full-path="/" manifest:media-type='
        '"application/vnd.oasis.opendocument.text"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
        '</manifest:manifest>'
    )
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">'
        f'<office:body><office:text><text:p>{text}</text:p></office:text></office:body>'
        '</office:document-content>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # ODF requires `mimetype` to be the first, uncompressed entry.
        zf.writestr("mimetype", "application/vnd.oasis.opendocument.text", zipfile.ZIP_STORED)
        zf.writestr("META-INF/manifest.xml", manifest, zipfile.ZIP_DEFLATED)
        zf.writestr("content.xml", content, zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def make_xlsx(rows, sheet_title="Data"):
    import openpyxl  # noqa: PLC0415
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def load_xls_fixture():
    with file_open("chatter_attachment_preview/tests/data/sample.xls", "rb") as f:
        return f.read()


def make_image(fmt, size=(4, 3), color=(30, 120, 200)):
    """Encode a small image with one of the PIL encoders Odoo keeps loaded
    (PNG, JPEG, GIF, BMP, ICO)."""
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    return buf.getvalue()


def _png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def make_undecodable_png():
    """A PNG whose header parses (signature + IHDR + IEND) but which has no
    image data at all: it passes the server-side check, yet browsers fail
    to decode it and fire the <img> `error` event."""
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 3, 8, 2, 0, 0, 0))
        + _png_chunk(b"IEND", b"")
    )


# A genuine 1x1 lossless WEBP (PIL's WEBP plugin is not loaded under Odoo).
WEBP_BYTES = base64.b64decode("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==")
# Little-endian TIFF header followed by zeros: browsers cannot render TIFF.
TIFF_BYTES = b"II*\x00\x08\x00\x00\x00" + b"\x00" * 64
# What Odoo 19 core labels as image/x-tga.
RANDOM_BYTES = bytes(range(256)) * 4
SVG_BYTES = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="4" height="3"><rect width="4" height="3"/></svg>'


# Minimal but genuine file signatures, enough for mimetype sniffing.
MP3_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x0f" + b"\x00" * 64
MP4_BYTES = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 64


class PreviewHttpCase(HttpCase):
    """Shared fixtures and helpers for the preview controller tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_employee = new_test_user(
            cls.env, login="cap_employee", password="cap_employee",
            groups="base.group_user", name="CAP Employee",
        )
        cls.user_other = new_test_user(
            cls.env, login="cap_other", password="cap_other",
            groups="base.group_user", name="CAP Other Employee",
        )
        cls.user_portal = new_test_user(
            cls.env, login="cap_portal", password="cap_portal",
            groups="base.group_portal", name="CAP Portal",
        )
        cls.partner = cls.env["res.partner"].create({"name": "CAP Preview Partner"})

    # -- helpers -----------------------------------------------------------

    def attach(self, name, raw, mimetype=None, **extra):
        vals = {
            "name": name,
            "raw": raw,
            "res_model": "res.partner",
            "res_id": self.partner.id,
            **extra,
        }
        if mimetype:
            vals["mimetype"] = mimetype
        return self.env["ir.attachment"].create(vals)

    def get(self, url, expected_status=200, **kwargs):
        kwargs.setdefault("timeout", 90)
        response = self.url_open(url, **kwargs)
        self.assertEqual(
            response.status_code, expected_status,
            f"GET {url} returned {response.status_code}, expected {expected_status}",
        )
        return response

    def preview(self, attachment, access_token=None, expected_status=200):
        url = PREVIEW_URL % attachment.id
        if access_token:
            url += f"?access_token={quote(access_token)}"
        return self.get(url, expected_status=expected_status)

    def entry_url(self, base, attachment, path, access_token=None):
        url = base % attachment.id + "?path=" + quote(path, safe="")
        if access_token:
            url += f"&access_token={quote(access_token)}"
        return url

    @staticmethod
    def embedded_json(body, element_id):
        """Return the JSON payload embedded by the template in <script id=...>."""
        match = re.search(
            r'<script type="application/json" id="%s">(.*?)</script>' % re.escape(element_id),
            body, re.S,
        )
        assert match, f"no embedded JSON #{element_id} in the page"
        return json.loads(match.group(1))

    @staticmethod
    def archive_rows(body):
        """Parse the archive listing into [(basename, is_dir, depth), ...]."""
        rows = []
        for cls, padding, inner in re.findall(
            r'<div class="(o_cap_zip_entry[^"]*)"\s+style="padding-left: (\d+)px">(.*?)</div>',
            body, re.S,
        ):
            name = re.search(r'class="o_cap_zip_name"[^>]*>(.*?)</', inner, re.S).group(1)
            rows.append((html.unescape(name.strip()), "o_cap_zip_dir" in cls, (int(padding) - 16) // 20))
        return rows

    @staticmethod
    def text_of(body):
        return html.unescape(re.sub(r"<[^>]+>", " ", body))

    def assertPreviewType(self, response, expected):
        """Each preview_type renders a distinctive top-level marker."""
        markers = {
            "image": 'id="o-cap-img"',
            "video": 'video class="o_cap_view"',
            "audio": 'audio class="o_cap_view"',
            "pdf": "/web/static/lib/pdfjs/web/viewer.html?file=",
            "office": "/chatter_attachment_preview/pdf/",
            "spreadsheet": 'class="o_cap_sheet"',
            "text": 'id="o-cap-text-src"',
            "zip": 'class="o_cap_zip_wrap"',
            "markdown": 'id="o-cap-md-src"',
            "notice": 'class="o_cap_notice"',
        }
        body = response.text
        self.assertIn(markers[expected], body, f"expected a {expected!r} preview")
        for other, marker in markers.items():
            if other != expected and not (expected == "spreadsheet" and other == "notice"):
                self.assertNotIn(marker, body, f"unexpected {other!r} marker in a {expected!r} preview")
