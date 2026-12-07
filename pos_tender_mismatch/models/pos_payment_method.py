# -*- coding: utf-8 -*-

from odoo import api, fields, models


class PosPaymentMethod(models.Model):
    _inherit = 'pos.payment.method'

    tm_require_count = fields.Boolean(
        string='Require Counted Total at Closing',
        default=False,
        help="At session closing, the cashier must type the real total of this method "
             "(e.g. the card machine batch total or the UPI app total) instead of getting "
             "the expected amount pre-filled. This is what makes payments recorded under "
             "the wrong method detectable. Ignored for cash and for integrated payment terminals.",
    )

    def _is_write_forbidden(self, fields):
        """Allow ``tm_require_count`` to be edited while POS sessions are open.

        Odoo locks the fields of a payment method used by an open session. This field
        only affects the closing popup, so it is left out of the checked fields.

        :param set fields: names of the fields being written
        :return: True if the write must be refused, False otherwise
        :rtype: bool
        """
        return super()._is_write_forbidden(fields - {'tm_require_count'})

    @api.model
    def _load_pos_data_fields(self, config):
        """Add ``tm_require_count`` to the payment method fields loaded in the POS.

        An empty list means that all fields are loaded, so it is returned unchanged.

        :param pos.config config: point of sale being loaded
        :return: names of the payment method fields to load
        :rtype: list
        """
        fields_list = super()._load_pos_data_fields(config)
        return [*fields_list, 'tm_require_count'] if fields_list else fields_list
