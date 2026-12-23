# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ProductPricelist(models.Model):
    _inherit = 'product.pricelist'

    def write(self, vals):
        res = super().write(vals)
        if {'currency_id', 'item_ids', 'active'} & set(vals):
            self.env['shelf.label.shop']._schedule_label_check(self)
        return res


class ProductPricelistItem(models.Model):
    """A pricelist rule changes shelf prices: check the labels of its pricelist.

    A rule can touch every product, so the check runs in the scheduled action,
    started at once and again when a dated rule starts and ends.
    """

    _inherit = 'product.pricelist.item'

    @api.model_create_multi
    def create(self, vals_list):
        items = super().create(vals_list)
        items._shelf_schedule_check()
        return items

    def write(self, vals):
        res = super().write(vals)
        self._shelf_schedule_check()
        return res

    def unlink(self):
        pricelists = self.pricelist_id
        res = super().unlink()
        self.env['shelf.label.shop']._schedule_label_check(pricelists)
        return res

    def _shelf_schedule_check(self):
        if not self:
            return
        dates = [date for date in self.mapped('date_start') + self.mapped('date_end')
                 if date and date > fields.Datetime.now()]
        self.env['shelf.label.shop']._schedule_label_check(self.pricelist_id, dates)
