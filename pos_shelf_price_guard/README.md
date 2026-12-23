# POS Shelf Price Guard (Odoo 18)

Keep every shelf label equal to the till price. Odoo records what each label
shows, lists the labels to print when a price, promotion, quantity price, tax,
MRP, name or barcode changes, warns the cashier when the label of a product
shows less than the till charges, and lets staff audit the shelves with a phone.

- Technical name: `pos_shelf_price_guard`
- Depends on: `point_of_sale` (POS loyalty promotions are used when `pos_loyalty` is installed)
- License: LGPL-3 · Author: AllyRoot Tech

---

## 1. The problem

A price changes in Odoo, the till charges the new price at once, and the label
on the shelf still shows the old one until someone reprints it. Customers are
charged more than the shelf says, complain at the till, and in many countries
the shop must charge the shelf price by law (or, in India, never more than the
MRP printed on the pack). Standard Odoo prints product labels on demand but
does not know which labels are on the shelves or which ones are out of date.

## 2. What the module does

| Feature | Where |
|---|---|
| Label shops: tills, pricelist and product categories of one sales floor | *Point of Sale → Configuration → Label Shops* |
| One label per product and shop, with what it shows and what it must show | *Point of Sale → Shelf Labels* |
| Labels to print, with the reason (price up or down, promotion, quantity price, MRP, unit price, name, barcode, audit, complaint) | *Shelf Labels → Labels to Print* |
| Prices starting at the next opening, printed the evening before | *Shelf Labels → Tomorrow's Labels* |
| Labels of products no longer sold | *Shelf Labels → Labels to Remove* |
| A4 sheets (3 x 8) or 60 x 40 mm label printer, sorted by shelf, one copy per facing; the label size follows the paper format of each report | Print wizard |
| Till warning when the shelf label shows less, one tap to charge the shelf price | POS order line, *Shelf Price* button |
| Price complaints: the customer pays the price seen on the shelf, less an optional bonus | POS *Shelf Price* dialog |
| MRP: warning or automatic cap at the MRP; labels show the MRP and the saving | POS, labels |
| Shelf audits by phone camera or scanner (scan as you go, random sample, one aisle), accuracy score, PDF report | *Shelf Labels → Shelf Audits* |
| Sales above the shelf price, shelf prices charged, complaints, MRP events | *Point of Sale → Reporting → Shelf Price Events* |
| Accuracy over time | *Point of Sale → Reporting → Shelf Accuracy* |
| Settings | *Point of Sale → Configuration → Settings → Shelf Prices* |

## 3. Label shops

A label shop is one sales floor: the **points of sale** that sell from its
shelves, the **pricelist** printed on its labels, an optional **fiscal
position**, the **product categories** labelled (sub-categories included; none
= every product available in the POS), the **label language** and the
**opening time**. A point of sale belongs to one active label shop.

Labels are created for the products that are saleable, available in the POS,
of type goods and of the shop's company (or shared). Creating the shop, or
changing its tills, pricelist, categories, fiscal position, language or
opening time, builds its labels at once.

## 4. What a label shows

For each product the check computes, at the shop's pricelist and in the label
language:

- the **price**, with or without taxes (company setting *Shelf Prices Include
  Taxes*), after the fiscal position;
- an automatic **POS promotion**: a promotion every single unit gets (no
  minimum, a percentage, no cap) lowers the price and the regular price is
  printed crossed out; any other automatic promotion (buy X get Y, minimum
  spend, fixed amount) only prints its name on the label;
- the **quantity prices** from the pricelist (for example *3+: 1.60 each*), as
  many as the setting *Quantity Prices on Labels* allows (3 by default, 0 = none);
- the **unit price**, from the product's net content (a quantity and a unit of
  measure): in the first row of *Point of Sale → Configuration → Unit Prices on
  Labels* whose unit is of the same kind (weight, volume, length, units). By
  default per kg, litre, metre and unit; add a row for 100 g, 100 ml, lb or oz,
  for every company or one company (its rows come first). Odoo's units of
  measure do the conversion, so a product in oz can show its price per lb;
- the **MRP** when the product has one, and *You save* (MRP minus price) when
  shelf prices include taxes, as the MRP does;
- the name, barcode and shelf.

## 5. When a label must be printed again

Odoo compares what the label shows (recorded when it is printed) with what it
must show now. A difference puts the label in **To Print** with the reason.
Going back to the printed values puts it back **On Shelf**.

The check runs:

- at once when a product, its taxes, MRP or net content changes;
- at once and again when a dated pricelist rule starts and ends (scheduled
  action *Shelf Labels: check prices*);
- every hour (promotions starting or ending, other changes);
- on demand with **Check Prices Now** on the shop.

**Tomorrow's Labels**: the check also computes the prices at the next opening
(the next day at the shop's opening time, in the company timezone). Labels
printed with *Prices at Tomorrow's Opening* count as on the shelf from the
opening; until then the till is compared with today's labels. If the price
changes again before the opening, the label goes back to the list. The list
shows the new price and what changes (price up or down, promotion...).

**Labels to Remove**: a product that stops being sold in the shop (archived,
removed from the POS, moved to another category) has its printed label listed
for removal. *Done Removing* forgets it.

**Shelves Are Up to Date**: when starting, records every label as already on
the shelf without printing.

## 6. At the till

The POS loads, for its label shop, the price each printed label promises
(and the quantity prices), plus the MRPs. The data are kept in the browser for
offline use and reloaded at the interval set per POS (*Shelf Price Refresh*,
60 minutes by default).

- A line whose price (before discount, with or without taxes as the shelves
  show) is above the shelf price shows *Shelf label shows ...* in red. A tap
  opens the *Shelf Price* dialog (also from the *Shelf Price* button).
- **Charge the shelf price** sets the line to the shelf price and records it.
- **Price complaint**: the cashier types the price the customer saw. The
  customer pays it, less the company bonus (*x times the difference*, with a
  minimum and a maximum). The label goes on the list to print.
- Who may do this: every cashier, or only cashiers allowed to change prices
  (setting per POS, follows *Restrict price modification to managers*).
- A running promotion is applied by the till as usual: the shelf promises the
  price before promotion. If a printed promotion has ended (or got smaller),
  the shelf promises the promotional price printed.
- Lines sold at another pricelist than the shop's, refunds and combo lines are
  not compared.

**MRP** (setting *Above the MRP*): *Warn the Cashier* shows a red warning on
lines costing more than the MRP (taxes included, after discount) with one tap
to charge the MRP; *Charge the MRP* caps the line at once and again before
payment.

## 7. Server check of sales

Every synced order is checked on the server and logs **Shelf Price Events**
(managers open those of one order with the *Shelf Prices* button of the order, shown
with the number of events when the order has any):

| Event | Meaning |
|---|---|
| **Sold Above Shelf Price** | The line was charged more than the label on the shelf at the time of the sale. |
| **Shelf Price Charged** | The cashier charged the shelf price. *Matches Odoo Label* tells whether that price is the one Odoo printed. |
| **Price Complaint** | A complaint was settled (shelf price, bonus, amount given back). |
| **Charged at MRP** / **Sold Above MRP** | The MRP was applied, or not. |

A label printed after the sale is not used for that sale. Syncing the same
order again does not duplicate events.

## 8. Shelf audits

*Start a Shelf Audit* on a shop, choose *Scan as You Go*, *Random Sample* (n
labels) or *One Aisle or Shelf* (labels whose shelf starts with a text), then
**Scan Labels**: on a phone the camera reads the barcode, on a computer a
scanner types it. The screen shows the till price; the auditor answers *right*,
*another price* (typed) or *no label*. A typed price equal to the till price
counts as right. Lines not checked yet show no till price.

The accuracy is the share of checked labels that are right; the audit passes
at the company target (98 % by default). The number of decimals of the
accuracy is the decimal accuracy *Shelf Accuracy* (one by default). Label
shops show the accuracy of the last *Accuracy Period* days (30 by default).
**Finish** puts wrong and missing
labels on the list to print and goes back to the audit. **Print Report** gives a PDF with the score and
the wrong labels, for the manager or an inspector.

## 9. Access rights

| | POS User | POS Administrator |
|---|---|---|
| Label shops | read | full |
| Labels | read, print, set shelf and facings | full |
| Shelf audits | create, scan, finish | full |
| Shelf Price Events, Shelf Accuracy (menus) | no | yes |
| Settings | no | yes |

All records are multi-company.

## 10. Known limits

- Promotions are read when the check runs (hourly or *Check Prices Now*); the
  module does not depend on `pos_loyalty`.
- Quantity prices of a pricelist rule based on another pricelist are not
  followed into that pricelist.
- With fixed-amount taxes, charging the shelf price is exact to the cent but
  the price before tax is approximated.
- Customers with another pricelist than the shop's are not compared with the
  shelf.

## 11. Technical notes

- Models: `shelf.label.shop`, `shelf.label`, `shelf.audit`, `shelf.audit.line`,
  `shelf.price.event`, wizard `shelf.label.print`; fields on `res.company`,
  `product.template`, `pos.config`, `pos.order`, `pos.order.line`.
- The POS reads `pos.config.get_shelf_price_data()` (not the POS data loader).
- The check of synced orders runs in `pos.order._process_order`.
- Labels are computed in batches of 500 products and written only when a value changes.
- Label reports use `web.basic_layout`; `static/src/report/shelf_label_report.scss`
  (in `web.report_assets_common`) removes the side padding of the report body so labels
  are sized to the paper.

## 12. Tests

```
odoo-bin -d <test_db> -i pos_shelf_price_guard,pos_loyalty --test-tags /pos_shelf_price_guard --stop-after-init
```

The tests cover label creation and scope, taxes included or not, unit prices,
every reprint reason, dated and quantity pricelist rules, tomorrow's labels
(printed ahead, changed again), removed and archived products, the reports (a full A4
sheet on one page, one roll label per page),
shops and settings constraints, two shops, access rights, the POS data, the
server check (above shelf, shelf price charged, not matching, complaint with
bonus, quantity prices, other pricelist, label printed after the sale, refund,
MRP, re-sync, prices without taxes), POS promotions on labels and at the till,
audits (each mode, scoring, report, price changed, cashier), and tours at the
POS (shelf price, complaint, restricted cashier, MRP cap and warning) and in
the back office (audit scanner, labels to print).
