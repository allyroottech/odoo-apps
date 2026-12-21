# Changelog

All notable changes to this module are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow Odoo's `<odoo series>.<major>.<minor>.<patch>` scheme.

## [18.0.1.0.0] - 2026-12-14

Port of 19.0.1.0.0 to Odoo 18, same features.

### Added
- *Require Counted Total at Closing* on payment methods (`tm_require_count`, opt-in, off by
  default): the closing popup leaves the count of such a manual card / UPI method empty, so the
  cashier types the real total of the card machine. Ignored for cash and for methods with an
  integrated payment terminal. The count is also asked when the method has no sales, so a
  method whose only sale was mis-keyed can be counted.
- Mis-key detection on *Close Register*: when one method is off by the mirror amount of
  another, the payments that explain the difference are listed (single payments, then pairs,
  then triples), ranked fixable first, without terminal data first, most recent first.
- Refunds recorded under the wrong method are detected and fixed the same way.
- One-click *Fix* that moves the payments to the right method before the session is posted,
  so the closing entry has the right figures and no loss or profit is booked. Refused for a
  closed session, an order that is not *Paid*, an invoiced order, a payment from an
  integrated terminal, a change line, an order that gave change in that method, a
  *Customer Account* target, a method of another point of sale, and a method that splits
  transactions per customer when the order has no customer (same rule as the payment
  screen); such orders are listed to be fixed by hand.
- *Check again* in the popup, or close with the difference as usual.
- Audit: every correction is stored (`pos.tender.correction`) and posted in the chatter of
  the order and the session. *Point of Sale → Reporting → Tender Corrections* (list, pivot,
  graph, per cashier).
- Group *POS: Correct Payment Methods at Closing*, implied by *Point of Sale / Administrator*;
  other cashiers see the suggestion with "Manager needed" instead of *Fix*.
- Tests: detection in both directions, combinations, refunds, fix and clean close, invoiced
  orders, change, refused targets, rights, closed session, and POS tours (detect and fix, no rights, clean close,
  feature off).
