# Changelog

All notable changes to this module are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow Odoo's `<odoo series>.<major>.<minor>.<patch>` scheme.

## [18.0.1.0.0] - 2026-12-21

Port of 19.0.1.0.0 to Odoo 18, same features, with one difference that follows
Odoo 18 itself: Point of Sale HR has only basic and advanced access, so a basic
employee acts as a cashier (Odoo 19's minimal access level does not exist).

### Added
- Kitchens (`pos.food.kitchen`): a stock location, the POS consuming from it, thresholds,
  spot count and Variance Explainer settings. Location and company are locked once counts
  are applied.
- Theoretical usage of POS sales, exploded through kit BoMs exactly like Odoo
  (nested kits, attribute lines, *no variant* options, units of measure, refunds).
- Counts at any time (`pos.food.count`), even during an open session: pending POS usage is
  added back so stock is never deducted twice; blind until validated.
- Variance intervals (`pos.food.interval`) per ingredient: opening, received, sent, waste,
  closing, actual, theoretical, direct sales, unexplained quantity / % / value, status,
  dish-level usage snapshots, alerts for critical variance, daily recompute of recent intervals.
- Count-error detection on consecutive intervals that cancel out.
- Variance Explainer (`pos.food.explanation`): REML / GLS regression with Kenward–Roger
  small-sample correction, Satterthwaite degrees of freedom, gross count-error rejection (every
  count, the first and the latest included) and
  separability check; portioning drift per recipe line, leakage per day, confidence intervals,
  grades; one-click apply / revert to the recipe; weekly scheduled run.
- POS: *Log Waste* (dishes or ingredients, reasons, note) posted as standard scraps
  (`pos.food.waste`). Only offered products are accepted, and an optional
  *Max Waste Value per Entry* applies to cashiers (not to POS managers).
- POS: blind, risk-weighted spot count in the closing popup, optional or required. The
  sample is drawn once per session and stored as a draft count. The server accepts exactly
  the requested ingredients and enforces a required spot count on every closing path; only
  food cost administrators can override it, and the override is logged.
- Who acts at the POS (user, or employee with Point of Sale HR) and their role are decided by
  the server, never taken from the browser.
- Security groups *Food Cost Variance / User* and *Administrator*, multi-company rules.
  Applying counts also requires *Inventory / User*, and recipe corrections also require
  *Manufacturing / Administrator*, matching Odoo's own rights. Point of Sale groups imply
  nothing.
- Point of Sale HR supported without depending on it: when installed with employee login, the
  employee logged in the session acts with its access level and its name is stored on waste
  and counts.
- Python libraries `numpy` (>= 1.26.4) and `scipy` (>= 1.11.4), listed in the repository's
  `requirements.txt` for Odoo.sh; installation per hosting type in the README.
- Tests: estimator, backend flows, access per user type, POS tours.
