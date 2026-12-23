# Changelog

All notable changes to this module are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow Odoo's `<odoo series>.<major>.<minor>.<patch>` scheme.

## [18.0.1.0.0] - 2026-12-21

### Added
- Label shops (`shelf.label.shop`): points of sale, pricelist, fiscal position, product
  categories, label language and opening time of one sales floor; a POS belongs to one shop.
- Shelf labels (`shelf.label`): what each label shows and what it must show, with the price
  with or without taxes, POS promotions (unconditional percentage = price, other automatic
  promotions = tag), quantity prices (number set per company), unit price in units of
  measure set in *Unit Prices on Labels* (`shelf.unit.price`: per kg, 100 g, lb...), MRP,
  name and barcode. Labels to print with the reason, tomorrow's labels (prices at the
  next opening, printed ahead, listed with the new price and what changes), labels to remove,
  shelf position and facings.
- Label check on product, tax, MRP and pricelist changes, at dated rule start and end,
  hourly and on demand.
- Settings: quantity prices on labels, accuracy period, shelf price refresh per POS;
  decimal accuracy *Shelf Accuracy*. Fields added to companies and POS are not required,
  so records created while modules load (before this one) never fail.
- Label printing: A4 sheet 3 x 8 or 60 x 40 mm roll, sorted by shelf, one copy per facing;
  label size and labels per page computed from the paper format of each report. Labels print
  in Odoo's report page (UTF-8 text, report styles) edge to edge: a full sheet fits one page,
  one roll label per page, no blank page at the end.
- POS: warning on lines whose shelf label shows less, *Shelf Price* dialog to charge the
  shelf price or settle a price complaint with a configurable bonus, rights per POS; MRP
  warning or cap (at add time and before payment). Data cached for offline use, reloaded at
  the interval of the POS.
- Server check of synced orders: sold above shelf price, shelf price charged, complaint,
  charged at MRP, sold above MRP (`shelf.price.event`), with report; *Shelf Prices* button
  on the order for managers, with the number of events and only when there are some. The
  number is computed as superuser and never stored: the POS reads every field of an order
  as the cashier (who cannot see the events) and writes back the stored ones.
- Shelf audits (`shelf.audit`): scan as you go, random sample or one aisle; phone camera or
  scanner screen that goes back to the audit when finished; till price shown once a line is
  checked; accuracy score against a company target; wrong labels sent to print; PDF report.
- Multi-company record rules and access rights for POS users and administrators.
