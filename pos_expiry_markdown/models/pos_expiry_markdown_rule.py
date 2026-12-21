# -*- coding: utf-8 -*-

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

DATE_FIELDS = [
    ('expiration_date', 'Expiration Date'),
    ('use_date', 'Best Before Date'),
]


class PosExpiryMarkdownRule(models.Model):
    """Markdown tiers for lots close to their expiry (or best-before) date.

    A product uses the most specific rule of its company: a rule naming its
    product wins over a rule on its category, a deeper category wins over a
    parent category, and a rule without products and categories applies to
    every product. Equal matches are decided by sequence.
    """

    _name = 'pos.expiry.markdown.rule'
    _description = 'POS Expiry Markdown Rule'
    _order = 'sequence, id'
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company, index=True)
    product_tmpl_ids = fields.Many2many(
        'product.template', string='Products', check_company=True,
        domain="[('tracking', '!=', 'none')]",
        help='Products using this rule, whatever their category.')
    categ_ids = fields.Many2many(
        'product.category', string='Product Categories',
        help='Products of these categories and their sub-categories use this rule. '
             'Leave products and categories empty to apply the rule to every product.')
    pos_config_ids = fields.Many2many(
        'pos.config', string='Points of Sale', check_company=True,
        help='Points of sale applying this rule. Leave empty for all of them.')
    date_field = fields.Selection(
        DATE_FIELDS, string='Count Days From', required=True, default='expiration_date',
        help='Date of the lot the days left are counted from.')
    tier_ids = fields.One2many(
        'pos.expiry.markdown.tier', 'rule_id', string='Tiers', copy=True)
    tier_summary = fields.Char(compute='_compute_tier_summary', string='Markdown')

    @api.depends('tier_ids.days_left', 'tier_ids.action', 'tier_ids.discount')
    def _compute_tier_summary(self):
        """Tiers in one line, highest threshold first: "≤ 7 d: -20 % · ≤ 0 d: block"."""
        for rule in self:
            parts = []
            for tier in rule.tier_ids.sorted('days_left', reverse=True):
                outcome = _('block') if tier.action == 'block' else '-%g %%' % tier.discount
                parts.append(_('≤ %(days)s d: %(outcome)s', days=tier.days_left, outcome=outcome))
            rule.tier_summary = ' · '.join(parts)

    # -------------------------------------------------------------------------
    # Engine (shared by the POS, the order check and the near-expiry list)
    # -------------------------------------------------------------------------

    @api.model
    def _get_tz_name(self, company):
        """Timezone in which days are counted: the company's, so the POS, the
        order check and the near-expiry list always agree on "today"."""
        return company.partner_id.tz or 'UTC'

    @api.model
    def _to_local_date(self, value, tz_name):
        """Date of a UTC datetime in ``tz_name``."""
        if not value:
            return False
        return pytz.utc.localize(value).astimezone(pytz.timezone(tz_name)).date()

    @api.model
    def _get_rules(self, company, config=None):
        """Active rules with tiers of ``company``, optionally for one POS."""
        rules = self.sudo().search([('company_id', '=', company.id)]).filtered('tier_ids')
        if config:
            rules = rules.filtered(lambda r: not r.pos_config_ids or config in r.pos_config_ids)
        return rules

    def _get_match_specs(self):
        """Per rule, in sequence order: (rule, template ids, category paths).

        Read once so matching many products costs no ORM access per pair.
        """
        return [
            (rule, set(rule.product_tmpl_ids.ids),
             [(categ.parent_path, categ.parent_path.count('/'))
              for categ in rule.categ_ids if categ.parent_path])
            for rule in self
        ]

    @api.model
    def _match_score(self, product, tmpl_ids, categ_paths):
        """How specifically a rule targets ``product`` (higher wins), or None.

        ``tmpl_ids`` and ``categ_paths`` come from :meth:`_get_match_specs`:
        product (2, 0) > category (1, depth) > rule for every product (0, 0).
        """
        if product.product_tmpl_id.id in tmpl_ids:
            return (2, 0)
        product_path = product.categ_id.parent_path or ''
        depth = max((depth for path, depth in categ_paths if product_path.startswith(path)), default=None)
        if depth is not None:
            return (1, depth)
        if not tmpl_ids and not categ_paths:
            return (0, 0)
        return None

    @api.model
    def _get_rules_by_product(self, products, company, config=None):
        """Map product id to the rule it uses in ``company`` (and ``config``)."""
        specs = self._get_rules(company, config)._get_match_specs()
        result = {}
        if not specs:
            return result
        for product in products:
            best_rule, best_score = None, None
            for rule, tmpl_ids, categ_paths in specs:  # sequence order: first of equal matches wins
                score = self._match_score(product, tmpl_ids, categ_paths)
                if score is not None and (best_score is None or score > best_score):
                    best_rule, best_score = rule, score
            if best_rule:
                result[product.id] = best_rule
        return result

    def _get_tier(self, days_left):
        """Tier applying ``days_left`` days before the date (negative: after).

        The tier with the smallest threshold still >= ``days_left``: with tiers
        7 / 2 / 0, five days left use the 7 days tier and an expired lot the
        0 day tier. Empty recordset when no tier applies (fresh lot).
        """
        self.ensure_one()
        return min(
            (tier for tier in self.tier_ids if tier.days_left >= days_left),
            key=lambda tier: tier.days_left,
            default=self.env['pos.expiry.markdown.tier'],
        )

    def _get_lot_date(self, lot, tz_name):
        """Local date of the lot this rule counts days from."""
        self.ensure_one()
        return self._to_local_date(lot[self.date_field], tz_name)

    def _get_pos_data(self):
        """Rules as sent to the POS (tiers sorted by threshold)."""
        return {
            rule.id: {
                'id': rule.id,
                'name': rule.name,
                'date_field': rule.date_field,
                'tiers': [
                    {'id': tier.id, 'days_left': tier.days_left, 'action': tier.action,
                     'discount': tier.discount}
                    for tier in rule.tier_ids.sorted('days_left')
                ],
            }
            for rule in self
        }


class PosExpiryMarkdownTier(models.Model):
    """One step of a rule: at most ``days_left`` days left gives ``action``."""

    _name = 'pos.expiry.markdown.tier'
    _description = 'POS Expiry Markdown Tier'
    _order = 'rule_id, days_left desc'

    rule_id = fields.Many2one(
        'pos.expiry.markdown.rule', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='rule_id.company_id', store=True, index=True)
    days_left = fields.Integer(
        string='Days Left', required=True,
        help='Applies when at most this many days are left: 0 is the day of the date, '
             'a negative number a day after it.')
    action = fields.Selection(
        [('discount', 'Discount'), ('block', 'Block Sale')],
        required=True, default='discount')
    discount = fields.Float(string='Discount (%)', digits='Discount')

    _sql_constraints = [
        ('rule_days_unique', 'unique(rule_id, days_left)',
         'A rule cannot have two tiers for the same number of days left.'),
    ]

    @api.constrains('action', 'discount')
    def _check_discount(self):
        """A discount tier takes off more than 0 % and at most 100 %."""
        for tier in self:
            if tier.action == 'discount' and not 0 < tier.discount <= 100:
                raise ValidationError(_('A markdown discount must be above 0 % and at most 100 %.'))

    @api.onchange('action')
    def _onchange_action(self):
        """A blocking tier has no discount."""
        if self.action == 'block':
            self.discount = 0.0
