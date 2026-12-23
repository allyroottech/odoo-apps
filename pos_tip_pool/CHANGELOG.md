# Changelog

All notable changes to this module are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow Odoo's `<odoo series>.<major>.<minor>.<patch>` scheme.

## [20.0.1.0.0] - 2026-12-23

### Added
- Tip roles (`tip.role`) with points and the part of their own tips people keep; role on employees
  (HR officers), never loaded by cashiers' POS sessions.
- Sharing rules (`tip.policy`): points of sale (one active rule per till), split by hours, role
  points, points x hours or equal shares, team, roles left out of the pool, card fee, service
  charge products (added, shared on their own or kept out), tip-outs (`tip.policy.tipout`) as a
  percentage of the tips or of the sales, payout account and journal.
- Tip pools (`tip.pool`) per day, week (from the language's first day) or shift, in the user's
  timezone: tips of orders of closed sessions split card/cash by payment, tips added by hand,
  people from Attendances (clipped to the period) and from the orders, shares rounded to the
  currency that add up exactly; orders of open sessions and orders already in another pool are
  counted and left out; refunds credited to the server of the refunded order; tips added after
  payment (restaurant tip screen) counted, sales left without them; foreign-currency tills converted.
- Hours, roles and points editable per pool and kept on recompute; people added or taken out
  by hand; adjustments that net to zero with a reason; changes logged in the chatter.
- Sign-off by Point of Sale managers with checks, lock after sign-off, reopen, payout as draft
  journal entries per employee.
- Distribution sheet and tip statement (PDF), My Tips for employees, Tips Analysis, Tip Shares
  button on employees.
- Button icons with Odoo 20's icon names (Font Awesome is no longer part of Odoo 20).
- Points of sale on the tip sheet printed again (Odoo 20 no longer prints `t-esc`).
