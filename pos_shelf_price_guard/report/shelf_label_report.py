# -*- coding: utf-8 -*-

from odoo import api, fields, models

from odoo.addons.base.models.report_paperformat import PAPER_SIZES

# Labels per sheet of each report: (columns, rows). The label size follows from its paper format.
LABEL_GRIDS = {
    'pos_shelf_price_guard.report_shelf_label_a4': (3, 8),
    'pos_shelf_price_guard.report_shelf_label_roll': (1, 1),
}
# Height kept free on each sheet so that the last row never spills onto the next page (mm).
PAGE_SAFETY_MM = 1.0
# Inner margin of a label: (top and bottom, left and right), in mm.
LABEL_PADDING_MM = (1.5, 3.0)


class ReportShelfLabelA4(models.AbstractModel):
    """Values of printed shelf labels, in shelf order, one entry per copy."""

    _name = 'report.pos_shelf_price_guard.report_shelf_label_a4'
    _description = 'Shelf Labels (A4)'

    @api.model
    def _get_label_items(self, labels, data):
        data = data or {}
        tomorrow = data.get('mode') == 'tomorrow'
        items = []
        for label in labels.sorted(lambda l: (l.shelf or '', l.categ_id.complete_name or '',
                                              l.product_id.display_name or '')):
            if tomorrow:
                values, date = label.advance_values or label.next_values or {}, label.advance_date
            else:
                values, date = label._printed_values() if label.printed_date else label._current_values(), \
                    label.printed_date
            if not values:
                continue
            tiers = [{'qty': quantity, 'price': tier_price}
                     for quantity, tier_price in label._parse_tiers(values.get('tiers'))]
            price = values.get('price') or 0.0
            mrp = values.get('mrp') or 0.0
            company = label.company_id
            saving = mrp - price if mrp and company.shelf_price_tax_included and mrp > price else 0.0
            item = {
                'label': label,
                'name': values.get('name') or label.product_id.display_name,
                'barcode': values.get('barcode') or '',
                'price': price,
                'regular_price': values.get('regular_price') or price,
                'promo': bool(values.get('promo_pct')),
                'promo_tag': values.get('promo_tag') or '',
                'tiers': tiers,
                'unit_price': values.get('unit_price') or 0.0,
                'unit_label': values.get('unit_label') or '',
                'mrp': mrp,
                'saving': saving,
                'tax_included': company.shelf_price_tax_included,
                'currency': label.currency_id,
                'date': fields.Datetime.context_timestamp(label, date).date() if date else False,
                'shelf': label.shelf or '',
                'code': label.product_id.default_code or '',
            }
            copies = label.facings if data.get('use_facings', True) else 1
            items.extend([item] * max(copies, 1))
        return items

    @api.model
    def _get_layout(self):
        """Size of one label and labels per page, from the paper format of the report (mm)."""
        report_name = self._name.removeprefix('report.')
        paperformat = self.env['ir.actions.report']._get_report(report_name).get_paperformat()
        if paperformat.format == 'custom':
            width, height = paperformat.page_width, paperformat.page_height
        else:
            size = next(size for size in PAPER_SIZES if size['key'] == paperformat.format)
            width, height = size['width'], size['height']
        if paperformat.orientation == 'Landscape':
            width, height = height, width
        width -= paperformat.margin_left + paperformat.margin_right
        height -= paperformat.margin_top + paperformat.margin_bottom
        columns, rows = LABEL_GRIDS[report_name]
        label_height = (height - PAGE_SAFETY_MM) / rows
        padding_v, padding_h = LABEL_PADDING_MM
        return {
            'columns': columns,
            'per_page': columns * rows,
            'page_width': width,
            'label_width': width / columns,
            'label_height': label_height,
            'size': (width / columns, height / rows),
            'padding': '%.2fmm %.2fmm' % (padding_v, padding_h),
        }

    @api.model
    def _get_report_values(self, docids, data=None):
        labels = self.env['shelf.label'].browse(docids)
        items = self._get_label_items(labels, data)
        layout = self._get_layout()
        per_page = layout['per_page']
        return {
            'doc_ids': docids,
            'doc_model': 'shelf.label',
            'docs': labels,
            'items': items,
            'layout': layout,
            'pages': [items[i:i + per_page] for i in range(0, len(items), per_page)],
        }


class ReportShelfLabelRoll(models.AbstractModel):
    _name = 'report.pos_shelf_price_guard.report_shelf_label_roll'
    _inherit = 'report.pos_shelf_price_guard.report_shelf_label_a4'
    _description = 'Shelf Labels (Label Printer)'
