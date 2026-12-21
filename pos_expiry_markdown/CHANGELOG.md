# Changelog

All notable changes to this module are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow Odoo's `<odoo series>.<major>.<minor>.<patch>` scheme.

## [20.0.1.0.0] - 2026-12-14

### Added
- Expiry markdown rules (`pos.expiry.markdown.rule`) on products, categories or all tracked
  products, optionally limited to some POS, counted from the expiration or best-before date.
  Tiers (`pos.expiry.markdown.tier`): days left → discount or block. The most specific rule
  wins (product, deepest category, global), then the sequence.
- POS: automatic markdown when a lot is chosen, changed or read from a GS1 barcode; lots in a
  *Block Sale* tier refused with a message; markdown shown on the order line and on receipts printed from the POS
  or the backend. Lots and rules are
  preloaded and cached for offline use, refreshed hourly; lots received since are fetched on
  demand. Serial lines take the smallest markdown of their lots (a lot without date counts
  as no markdown, on the POS and the server alike); a higher manual discount is
  kept; a markdown changed by hand becomes a manual discount.
- Server check of every synced line in the company's timezone, at the order date: correct,
  above the rule, blocked lot sold, not applied, lot or rule not found; lot, rule, tier, days
  left, allowed markdown and markdown amount stored. Refunds copy the original line.
- *Expiry Markdowns* report (pivot, graph, list): markdown value and revenue per product,
  rule, check, POS, cashier or day; refunds count negative. Both amounts are frozen when the
  line is checked, so installing the module does not recompute past POS lines.
- Lots created by the sale itself (a lot name typed or scanned at the POS) are not judged
  by the default date Odoo gives them: the check reports them as not found.
- *Near-Expiry Stock* (`pos.expiry.markdown.item`): lots in a tier per internal location,
  refreshed nightly and on demand, with printable shelf labels and a to-print / printed state
  that resets when a lot moves to the next tier. Blocked lots get no label; printing only
  blocked lots is refused.
- Per-POS setting to turn the markdown off.
- Multi-company record rules and access rights for POS users and administrators.

### Fixed
- Settings: the *Markdown Rules* link uses the Odoo 20 arrow icon (`east`); the Odoo 19 name
  showed as "--" (2026-12-20).
