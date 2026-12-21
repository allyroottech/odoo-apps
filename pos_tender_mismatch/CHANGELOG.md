# Changelog

All notable changes to this module are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow Odoo's `<odoo series>.<major>.<minor>.<patch>` scheme.

## [20.0.1.0.0] - 2026-12-07

### Added
- *Require Counted Total at Closing* on payment methods (`tm_require_count`, opt-in, off by
  default): the closing popup leaves the count of such a manual card / UPI method empty, so the
  cashier types the real total of the card machine. Ignored for cash and for methods with an
  integrated payment provider. The count is also asked when the method has no sales, so a
  method whose only sale was mis-keyed can be counted.
- Mis-key detection on *Close Register*: when one method is off by the mirror amount of
  another, the payments that explain the difference are listed (single payments, then pairs,
  then triples), ranked fixable first, without terminal data first, most recent first.
  A *Customer Account* method is never suggested as the right method.
- Refunds recorded under the wrong method are detected and fixed the same way.
- One-click *Fix* that moves the payments to the right method before the session is closed;
  Odoo 20 creates the session receipts and cash statement lines only at closing, so they get
  the right figures and no difference is booked. Refused for a closed session, an order that
  is not *Paid*, an invoiced order, a payment from an integrated payment provider, a payment
  in a foreign currency, a change line, an order that gave change in that method, a
  *Customer Account* target and a method of another point of sale; such orders are listed to
  be fixed by hand.
- *Check again* in the popup, or close with the difference as usual.
- Audit: every correction is stored (`pos.tender.correction`) and posted in the chatter of
  the order and the session. *Point of Sale → Reporting → Tender Corrections* (list, pivot,
  graph, per cashier).
- Group *POS: Correct Payment Methods at Closing*, implied by *Point of Sale / Administrator*;
  other cashiers see the suggestion with "Manager needed" instead of *Fix*.
- Tests: detection in both directions, combinations, refunds, fix and clean close (also to a
  second bank method), differences booked without a fix, invoiced orders, foreign currency,
  change, refused targets, rights, closed session, and POS tours (detect and fix, no rights,
  clean close, feature off).
