# POS Tender Mismatch Detector (Odoo 20)

Standalone module. Depends only on `point_of_sale`.

## Problem
A cashier records a card / UPI payment as **Cash** (or the reverse). At closing the
cash drawer is short by X and the card machine is over by X. Odoo:

- pre-fills bank method counts with the expected amount, so the card overage is hidden;
- books the cash shortage as a cash correction (`_handle_cash_statement_entries`) and any bank difference as a correction move (`_handle_bank_payment_method_difference`);
- locks payments on the order form once the receipt is printed (`nb_print > 0`),
  so the mistake cannot easily be fixed.

## What the module does
1. **Counted totals for manual bank methods** – new field `tm_require_count` on
   `pos.payment.method` (**opt-in, default off**, so installing the module does not change
   standard closing; ignored for cash and integrated payment providers). Enable it on each card/UPI
   method that is not connected to an integrated payment provider.
   The closing popup leaves those counts empty, so the cashier must type the
   real card-machine / UPI total. The count input is also shown for such methods
   when they have no sales, so a method whose only sale was mis-keyed can be counted.
2. **Detection** – on *Close Register*, if there is a difference, `pos.session.tm_find_mismatches`
   looks for mirror differences between methods (diff[W] ≈ −diff[R]) and searches
   payments of W that sum to −diff[W] (singles, then pairs, then triples). Results are
   ranked: single payments first, fixable first, payments without terminal data first, most recent first.
3. **One-click fix** – `pos.session.tm_apply_fix` switches `payment_method_id` on the
   payments before the session is closed; in Odoo 20 the session receipts and cash statement lines
   are only generated at closing (`_validate_session_accounting`), so they are created with
   the right figures and no loss/profit entry is needed.
   Refused when: session closed, order not in *Paid* state, order invoiced, payment from an
   integrated payment provider (`transaction_id` / `payment_provider`), foreign-currency payment,
   change line, order gave change in that method, or target is a Customer Account method.
4. **Audit** – every correction creates a `pos.tender.correction` record and chatter messages
   on the order and the session. Menu: *Point of Sale → Reporting → Tender Corrections*
   (list / pivot / graph, grouped by cashier).

## Security
- Group **POS: Correct Payment Methods at Closing** (`group_tender_correction`),
  implied by *Point of Sale / Administrator*.
- POS users see suggestions but get "Manager needed" instead of the *Fix* button.

## Technical entry points
| Where | What |
|---|---|
| `models/pos_session.py` | `get_closing_control_data` (adds `tm_require_count`), `tm_find_mismatches`, `tm_apply_fix` |
| `models/pos_payment_method.py` | `tm_require_count`, loaded in POS |
| `models/pos_tender_correction.py` | audit log model |
| `static/src/app/closing_popup/` | `ClosePosPopup` patch (counts, detection on confirm, suggestion panel) |
| `tests/test_tender_mismatch.py` | detection both directions, combinations, fix + clean close, invoiced, rights, foreign currency, closed session |
| `tests/test_tender_mismatch_ui.py` | browser tours: detect + fix, no rights, clean close, feature disabled |

## Known limits (v1)
- Only exact mirror differences are detected (one mis-key pattern per pair of methods).
- Orders with change given in the wrong method, and invoiced orders, are listed but must be fixed manually.
- Sessions closed from the backend form don't go through the popup, so there's no detection there.
- Already-closed sessions are not corrected (a v2 could post a correcting journal entry instead).

## Run tests
```
python odoo-bin -c <conf> -d <test_db> -i pos_tender_mismatch --test-tags /pos_tender_mismatch --stop-after-init
```
