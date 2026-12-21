# -*- coding: utf-8 -*-

from odoo import fields, models

MAX_LOT_LOOKUP = 100  # lot names looked up per call (a serial line holds one per unit)


class PosConfig(models.Model):
    """Per-POS switch and the data the POS needs to apply markdowns offline."""

    _inherit = 'pos.config'

    expiry_markdown_enabled = fields.Boolean(
        string='Near-Expiry Markdown', default=True,
        help='Apply the expiry markdown rules automatically to lots sold at this point of sale.')

    def _get_expiry_markdown_payload(self, lots, products=None):
        """Lots with a markdown rule at this POS, as the POS uses them.

        Lots are keyed by product id then lot name. Each lot carries the local
        date its rule counts days from; the POS picks the tier itself, so the
        data stays right when the session runs over several days.
        ``product_rules`` maps tracked POS products to their rule: the POS asks
        the server about an unknown lot only for these, and uses the date of a
        GS1 barcode for them when it is offline.
        """
        self.ensure_one()
        Rule = self.env['pos.expiry.markdown.rule']
        tz_name = Rule._get_tz_name(self.company_id)
        products = (products or self.env['product.product']) | lots.product_id
        rules_by_product = Rule._get_rules_by_product(products, self.company_id, self)
        used_rules = Rule.browse(list({rule.id for rule in rules_by_product.values()}))
        lot_data = {}
        for lot in lots:
            rule = rules_by_product.get(lot.product_id.id)
            date = rule and rule._get_lot_date(lot, tz_name)
            if not date:
                continue
            lot_data.setdefault(str(lot.product_id.id), {})[lot.name] = {
                'date': date.isoformat(),
                'rule_id': rule.id,
            }
        return {
            'enabled': True,
            'tz': tz_name,
            'rules': used_rules._get_pos_data(),
            'product_rules': {str(product_id): rule.id for product_id, rule in rules_by_product.items()},
            'lots': lot_data,
        }

    def get_expiry_markdown_data(self):
        """Every lot in stock at this POS whose product has a markdown rule.

        Fresh lots are included too: the POS then knows them without asking
        the server, and tiers follow the date while the session stays open.
        """
        self.ensure_one()
        self.check_access('read')
        if not self.expiry_markdown_enabled:
            return {'enabled': False}
        lots = self.env['stock.lot'].sudo()
        products = self.env['product.product'].sudo()
        if self.env['pos.expiry.markdown.rule']._get_rules(self.company_id, self):
            products = products.search([
                ('available_in_pos', '=', True),
                ('tracking', '!=', 'none'),
                ('company_id', 'in', [False, self.company_id.id]),
            ])
            source = self.picking_type_id.default_location_src_id
            groups = self.env['stock.quant'].sudo()._read_group(
                domain=[
                    ('company_id', 'in', [False, self.company_id.id]),
                    ('location_id', 'in', source.child_internal_location_ids.ids),
                    ('quantity', '>', 0),
                    ('lot_id', '!=', False),
                ],
                groupby=['lot_id'],
            )
            lots = lots.browse([lot.id for (lot,) in groups])
        return self._get_expiry_markdown_payload(lots, products)

    def get_expiry_markdown_lots(self, product_id, lot_names):
        """Markdown data of lots the POS did not load (received since it started)."""
        self.ensure_one()
        self.check_access('read')
        if not self.expiry_markdown_enabled:
            return {'enabled': False}
        lots = self.env['stock.lot'].sudo().search([
            ('product_id', '=', int(product_id)),
            ('name', 'in', [str(name) for name in lot_names[:MAX_LOT_LOOKUP]]),
            ('company_id', 'in', [False, self.company_id.id]),
        ])
        return self._get_expiry_markdown_payload(lots)
