# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .tip_split import SPLIT_METHODS

SERVICE_MODES = [
    ('pool', 'Add to the Tips'),
    ('separate', 'Share on Its Own'),
    ('exclude', 'Keep out of the Pool'),
]
TIPOUT_BASES = [
    ('tips', 'Tips'),
    ('sales', 'Sales'),
]


class TipPolicy(models.Model):
    """How the tips of a set of tills are shared."""

    _name = 'tip.policy'
    _description = 'Tip Sharing Rule'
    _inherit = ['mail.thread']
    _order = 'sequence, name, id'

    name = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company, tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    pos_config_ids = fields.Many2many(
        'pos.config', string="Points of Sale", domain="[('company_id', '=', company_id)]", tracking=True,
        help="Tips of the orders of these points of sale go into the pools of this rule.")
    split_method = fields.Selection(
        SPLIT_METHODS, string="Share By", required=True, default='points_hours', tracking=True)
    employee_ids = fields.Many2many(
        'hr.employee', string="Team", domain="[('company_id', '=', company_id)]",
        help="Leave empty to include every employee with a tip role who worked in the period. "
             "Employees who served on these points of sale always take part.")
    excluded_role_ids = fields.Many2many(
        'tip.role', 'tip_policy_excluded_role_rel', 'policy_id', 'role_id', string="Roles Not in the Pool",
        help="People in these roles (for example managers) get no share. Tips from their orders still "
             "go into the pool.")
    use_keep_own = fields.Boolean(
        string="Staff Keep Part of Their Own Tips", tracking=True,
        help="Each person keeps the part of the tips from their own orders set on their role; "
             "the rest goes into the pool.")
    card_fee_percent = fields.Float(
        string="Card Fee (%)", digits='Tip Percentage', tracking=True,
        help="Taken off card tips before they are shared, to cover what the bank charges on them.")
    service_product_ids = fields.Many2many(
        'product.product', 'tip_policy_service_product_rel', 'policy_id', 'product_id',
        string="Service Charge Products",
        help="Order lines of these products are service charge, shared as set below.")
    service_mode = fields.Selection(
        SERVICE_MODES, string="Service Charge", required=True, default='pool', tracking=True)
    service_split_method = fields.Selection(
        SPLIT_METHODS, string="Share Service Charge By", required=True, default='hours')
    tipout_ids = fields.One2many('tip.policy.tipout', 'policy_id', string="Tip-Outs", copy=True)
    payout_mode = fields.Selection(
        [('journal', 'Journal Entries')], string="Pay Out With", required=True, default='journal',
        tracking=True)
    payable_account_id = fields.Many2one(
        'account.account', string="Tips Payable Account", tracking=True,
        check_company=True, domain="[('deprecated', '=', False)]",
        help="Account that holds the tips until they are paid out: the account of the tip "
             "product of your points of sale.")
    payout_journal_id = fields.Many2one(
        'account.journal', string="Pay From Journal", check_company=True, tracking=True,
        domain="[('type', 'in', ('cash', 'bank'))]")
    pool_ids = fields.One2many('tip.pool', 'policy_id', string="Pools")
    pool_count = fields.Integer(compute='_compute_pool_count')

    @api.depends('pool_ids')
    def _compute_pool_count(self):
        counts = dict(self.env['tip.pool']._read_group(
            [('policy_id', 'in', self.ids)], ['policy_id'], ['__count']))
        for policy in self:
            policy.pool_count = counts.get(policy, 0)

    @api.constrains('card_fee_percent')
    def _check_card_fee(self):
        for policy in self:
            if not 0 <= policy.card_fee_percent <= 100:
                raise ValidationError(self.env._("The card fee must be between 0 and 100%."))

    @api.constrains('pos_config_ids', 'active', 'company_id')
    def _check_pos_configs(self):
        for policy in self.filtered('active'):
            if policy.pos_config_ids.filtered(lambda config: config.company_id != policy.company_id):
                raise ValidationError(self.env._(
                    "Rule %(rule)s: every point of sale must belong to its company.", rule=policy.name))
            others = self.search([
                ('id', '!=', policy.id),
                ('pos_config_ids', 'in', policy.pos_config_ids.ids),
            ])
            if others:
                shared = policy.pos_config_ids & others.pos_config_ids
                raise ValidationError(self.env._(
                    "%(configs)s already belong to the sharing rule %(rule)s. A point of sale can be in one "
                    "active rule only, or its tips would be shared twice.",
                    configs=", ".join(shared.mapped('name')), rule=", ".join(others.mapped('name'))))

    @api.onchange('pos_config_ids')
    def _onchange_pos_config_ids(self):
        if not self.payable_account_id:
            tip_products = self.pos_config_ids.tip_product_id
            accounts = tip_products.property_account_income_id | tip_products.categ_id.property_account_income_categ_id
            self.payable_account_id = accounts[:1]

    def action_view_pools(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pos_tip_pool.action_tip_pool')
        action['domain'] = [('policy_id', '=', self.id)]
        action['context'] = {'default_policy_id': self.id}
        return action


class TipPolicyTipout(models.Model):
    """A share paid to a support role before the pool is split."""

    _name = 'tip.policy.tipout'
    _description = 'Tip-Out'
    _order = 'sequence, id'

    policy_id = fields.Many2one('tip.policy', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    role_id = fields.Many2one('tip.role', string="Paid To", required=True, ondelete='restrict')
    percent = fields.Float(string="Percentage", digits='Tip Percentage', required=True)
    base = fields.Selection(
        TIPOUT_BASES, string="Of", required=True, default='tips',
        help="Tips: a percentage of the tips after the card fee. Sales: a percentage of the sales "
             "of the orders in the pool, tips and service charge left out.")
    also_in_pool = fields.Boolean(
        string="Also Share the Pool",
        help="People in this role also get a share of what is left in the pool.")

    @api.constrains('percent', 'role_id', 'policy_id')
    def _check_tipout(self):
        for tipout in self:
            if not 0 < tipout.percent <= 100:
                raise ValidationError(self.env._(
                    "The tip-out to %(role)s must be more than 0 and at most 100%%.", role=tipout.role_id.name))
            if len(tipout.policy_id.tipout_ids.filtered(lambda t: t.role_id == tipout.role_id)) > 1:
                raise ValidationError(self.env._(
                    "Role %(role)s has two tip-outs in the same rule.", role=tipout.role_id.name))
            if tipout.role_id in tipout.policy_id.excluded_role_ids:
                raise ValidationError(self.env._(
                    "Role %(role)s is not in the pool and cannot get a tip-out.", role=tipout.role_id.name))
