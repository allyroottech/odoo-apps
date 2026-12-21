# POS Near-Expiry Auto Markdown (Odoo 20)

Sell short-dated stock before it becomes waste. When a cashier scans or picks a
lot that is close to its expiry date, the Point of Sale applies the right
markdown on its own, refuses lots that may no longer be sold, and every sale is
checked again on the server so you can see markdowns that were wrong or missed.

- Technical name: `pos_expiry_markdown`
- Depends on: `pos_stock`, `product_expiry` (so `point_of_sale`, `stock`)
- License: LGPL-3 · Author: AllyRoot Tech

---

## 1. The problem

Groceries, pharmacies and bakeries mark short-dated items down by hand: a sticker
gun in the morning, a price the cashier has to remember, a discount typed at the
till. Standard Odoo knows the expiry date of every lot (`product_expiry`), but
the Point of Sale does not use it to price the sale. So:

- markdowns depend on the cashier: forgotten (lost sale, then waste) or too high
  (lost margin);
- expired lots can be sold;
- nobody knows how much was given away in markdowns, or whether the rules were followed.

## 2. What the module does

| Feature | Where |
|---|---|
| Markdown rules with tiers (days left → discount or block) | *Point of Sale → Configuration → Expiry Markdown Rules* |
| Automatic markdown when a lot is chosen at the POS | POS order line (lot popup, GS1 barcode) |
| Lots in a *Block Sale* tier refused, with a message | POS |
| Markdown shown on the order line and on the receipt | POS, receipt |
| Server check of every sold line (correct / above the rule / blocked lot sold / not applied) | *Point of Sale → Reporting → Expiry Markdowns* |
| Near-expiry stock list with price labels to print | *Point of Sale → Products → Near-Expiry Stock* |
| On/off per POS | POS settings, *Pricing* section |

## 3. Rules and tiers

A rule says which products it covers and how the discount grows as the date
gets closer. Each **tier** has a number of **days left** and an action:

| Days left ≤ | Action | Discount |
|---|---|---|
| 7 | Discount | 20 % |
| 2 | Discount | 50 % |
| 0 | Block | (lot may not be sold) |

The tier used is the one with the **smallest threshold that is still ≥ the days
left**. With the tiers above, 5 days left gives -20 %, 1 day -50 %, the expiry day
itself and any later day are blocked, 10 days left gives no markdown.

- **Days left** = the lot date minus today, counted in **calendar days in the
  company's timezone** (the timezone of the company's partner; UTC when none is
  set). The same count is used by the POS and by the server.
- **Count Days From**: the lot's *Expiration Date* (`expiration_date`) or its
  *Best Before Date* (`use_date`).
- **Products**: specific products, product categories (sub-categories included),
  or nothing for all lot / serial tracked products.
- **Points of Sale**: leave empty to apply everywhere, or restrict a rule to some POS.
- **Rule chosen for a product**: the most specific one wins: a rule naming the
  product, then a rule on its category (the deepest category first), then a rule
  without products or categories. On a tie, the rule with the lowest sequence
  (drag the handle) wins. A rule without tiers is ignored.
- A discount must be above 0 % and at most 100 %; two tiers of a rule cannot
  have the same number of days.

## 4. At the Point of Sale

When the POS opens, it loads the rules that concern its products and the expiry
date of every lot in stock at its source location, and keeps them in the
browser, so markdowns keep working **offline**. The data are reloaded every hour.

When a lot is set on a line (lot popup, lot changed on the line, GS1 barcode):

1. The POS looks up the lot date in the loaded data. A lot received since the
   POS was opened is asked to the server. Offline, the expiry date or best-before
   date read from a **GS1 barcode** (AI 17 / AI 15) is used.
2. The tier is chosen as in section 3.
3. **Discount**: the line gets the markdown, and the line and the receipt show
   *Near-expiry markdown (date …)*.
4. **Block**: the line is removed and the cashier sees *Lot cannot be sold*.

Details:

- **Serial numbers / several lots on one line**: a blocked lot blocks the line;
  otherwise the **smallest** markdown of the lots applies, so a line is never
  marked down more than its freshest item allows. A lot without date, or
  unknown, counts as a lot without markdown.
- **Manual discounts**: a higher discount already on the line (typed by the
  cashier or given by another program) is kept. If the cashier changes the
  markdown by hand, it becomes a normal manual discount.
- **Lot changed**: the markdown follows the new lot (and is removed if the new
  lot is fresh).
- **Refunds** are never marked down by the POS: the server copies the markdown of
  the original line instead (see section 5).
- Lots that are unknown, or products without a rule, get no markdown.

## 5. Server check of sales

Every synced order is checked again on the server with the lots actually sold,
the rules of the moment and the order date in the company's timezone (an order
made offline is checked at the date it was made, not at the date it was synced).

| Check | Meaning |
|---|---|
| **Correct** | The markdown is the one the rule gives. |
| **Above the Rule** | The markdown is higher than the rule allows. |
| **Blocked Lot Sold** | A lot in a *Block Sale* tier was sold. |
| **Not Applied** | The rule gave a markdown but the line has none (for example a manual discount replaced it). |
| **Lot or Rule Not Found** | A markdown was claimed but the lot or its rule is unknown. |

Each checked line keeps the lot, rule, tier, days left, allowed markdown, the
**markdown value** (`qty × unit price × markdown %`) and the **revenue** (subtotal
without tax). A refund line copies all of this from the line it refunds, with
negative value and revenue, so refunds net out (Odoo stores refund subtotals
without sign; the revenue takes the sign of the sale, as Odoo's own POS report does).
Syncing the same order again does not rewrite anything. Changing a rule later
does not change past checks.

The server decides exactly like the POS (same tier choice, same rule for lines
with several lots). One case can still differ: offline, the POS uses the date of
a GS1 barcode for a lot the server has never heard of. The server cannot check
that date, so such a markdown shows as *Above the Rule* (or *Lot or Rule Not
Found* when it is the only lot of the line) for a manager to review.

*Point of Sale → Reporting → Expiry Markdowns* shows the checked lines as a
pivot, graph or list: markdown value and revenue by product, category, rule, check, POS,
cashier or day.

## 6. Near-Expiry Stock and labels

*Point of Sale → Products → Near-Expiry Stock* lists every lot in an internal
location that falls in a tier today: product, lot, location, quantity, date,
days left, tier, list price and marked-down price.

- The list is refreshed every night (scheduled action *Expiry Markdown: refresh
  near-expiry stock*) and on demand with **Refresh**.
- A lot that enters a tier, or moves to the next tier, is set to **To Print**.
- **Print Labels** prints shelf labels for the selected discounted lots
  (product, lot, date, struck-out price, new price, discount) and marks them
  **Printed**. Blocked lots get no label: they are skipped, and printing a
  selection of blocked lots only is refused. **Reprint Later** sets them back to *To Print*.
- Filters: *Labels to Print*, *New in Tier Today*, *Marked Down*, *Blocked*, *Date Passed*; grouping by
  product, location, tier or rule.

## 7. Configuration

1. Install the module. Products must be tracked by lot or serial number and have
   *Expiration Date* enabled (`product_expiry`).
2. *Point of Sale → Configuration → Expiry Markdown Rules*: create rules and tiers.
3. Optional: per POS, *Settings → Pricing → Near-Expiry Markdown* (on by default)
   turns the automatic markdown off for that POS. The server check of its
   orders then expects no markdown.

## 8. Access rights

| | POS User | POS Administrator |
|---|---|---|
| Rules and tiers | read | full |
| Near-Expiry Stock | read, refresh, print labels | read, refresh, print labels, delete |
| *Expiry Markdowns* report (menu) | no | yes |

All records are multi-company: each company sees only its own rules, tiers and
near-expiry stock.

## 9. Technical notes

- Models: `pos.expiry.markdown.rule`, `pos.expiry.markdown.tier`,
  `pos.expiry.markdown.item`; new fields on `pos.order.line` and `pos.config`.
- The POS gets its data from `pos.config.get_expiry_markdown_data()` and
  `pos.config.get_expiry_markdown_lots()` (at most 100 lot names per call). They
  do not use the POS data loader, so they add nothing to the POS start-up time.
- The check runs in `pos.order._process_order`, after the order is saved. It
  reads all lots of a POS in one query and writes a line only when a value changes.
- Receipts: the line label is added to the receipt data by both the POS
  (`GeneratePrinterData.generateLineData`) and the server
  (`pos.order._order_receipt_generate_line_data`), so receipts printed or emailed
  from the POS and from the backend show the same text
  (template `point_of_sale.pos_orderline_receipt_information`).
- Fields of past lines are filled only for lines that are checked, so installing
  the module on a database with many POS orders does not recompute them.

## 10. Tests

```
odoo-bin -d <test_db> -i pos_expiry_markdown --test-tags /pos_expiry_markdown --stop-after-init
```

The tests cover tier boundaries, rule specificity, timezones, best-before dates,
POS data (lots, other companies, access, bounded lookups), the server check
(each outcome, serial numbers with and without dates, offline dates, refunds,
re-sync, rule changes, receipt printed from the backend), near-expiry stock
(refresh, tier changes, labels, blocked lots without label, cron, access,
multi-company)
and POS tours (markdown, blocked lot, lot change, backroom lot, receipt, manual
discounts, POS without markdown).
