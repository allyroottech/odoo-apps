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

{
    "name": "Chatter Attachment Preview: PDF, Excel, Word, ZIP",
    "summary": "Preview PDF, Excel, Word and ZIP files in the chatter without downloading. "
               "Attachment preview with xlsx preview and CSV, docx preview, PowerPoint, ZIP and "
               "TAR archives, markdown preview, code, images, video and audio. File preview and "
               "document preview open over the record; Office files need LibreOffice on the "
               "server.",
    "description": """
Chatter Attachment Preview
===========================
Adds a Preview (eye) button to every chatter attachment so users can look at a file
without downloading it first. The file type is detected dynamically (magic bytes,
mimetype, content heuristics — never a hardcoded extension list), so new or unusual
formats fall back gracefully to a clean "Download" card instead of an error.

Office documents (.docx, .pptx, .odt, ...) and legacy/modern spreadsheets
(.xls, .xlsx) render through optional local software (LibreOffice, openpyxl, xlrd).
If that software isn't installed, the module still installs and runs fine — those
specific formats simply show a download notice until it is added.
""",
    "version": "18.0.1.1.2",
    "category": "Productivity",
    "author": "AllyRoot Tech",
    "support": "info@allyroottech.com",
    "license": "LGPL-3",
    "depends": ["mail", "web"],
    "data": [
        "views/attachment_preview_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "chatter_attachment_preview/static/src/attachment_preview/*",
            "chatter_attachment_preview/static/src/attachment_list/*",
        ],
        "web.assets_tests": [
            "chatter_attachment_preview/static/tests/tours/*",
        ],
        "web.assets_unit_tests": [
            "chatter_attachment_preview/static/tests/**/*.test.js",
        ],
    },
    "images": ["static/description/banner.gif"],
    "installable": True,
    "application": False,
}
