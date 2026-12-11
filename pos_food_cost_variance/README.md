# POS Food Cost Variance Explainer (Odoo 20)

Actual vs Theoretical (AvT) food cost for Point of Sale kitchens. It measures how
much of each ingredient went missing, and the **Variance Explainer** works out
*why*: which recipe line is over-portioned, and how much leaks every day
regardless of sales.

- Technical name: `pos_food_cost_variance`
- Depends on: `pos_mrp` (so `point_of_sale`, `pos_stock`, `mrp`, `stock`)
- Python libraries: `numpy` (>= 1.26.4), `scipy` (>= 1.11.4), see *Installation*
- Optional: Point of Sale HR (`pos_hr`) is supported when installed, not required
- License: LGPL-3 · Author: AllyRoot Tech

---

## 1. The problem

A restaurant sells dishes. Each dish is a **kit bill of materials** (BoM type
*Kit*), so Odoo deducts its ingredients when the dish is sold. A physical count
then shows less stock than Odoo expects. Standard Odoo can only post the
difference as an inventory adjustment. It does not tell you:

- how much each ingredient was over-used compared with what the sales should have used;
- whether the loss comes from **portioning** (a cook putting 180 g of beef in a
  150 g burger) or from **leakage** (theft, spoilage, spills: a fixed amount every
  day, sold or not);
- which recipe to correct, and by how much.

## 2. What the module does

| Feature | Where |
|---|---|
| Kitchens: a stock location and the POS that consume from it | *Point of Sale → Food Cost → Kitchens* |
| Counts at any time (even with a session open), applied to stock | *Food Cost → Counts* |
| Variance per ingredient between two counts | *Food Cost → Variance* |
| ★ Variance Explainer: portioning drift per recipe line and leakage per day | *Food Cost → Variance Explainer / Portioning Drift* |
| ★ Count-error detection (a wrong count, not a real loss) | *Variance* (status *Count error?*) |
| ★ Blind, risk-based spot counts when closing the POS | POS closing popup |
| Waste logged from the POS, with reasons and an optional value limit | POS *Actions → Log Waste*, *Food Cost → POS Waste* |
| Alerts on critical variance (activity for the kitchen responsible) | Chatter / activities |

### 2.1 Theoretical usage

For every paid POS order line of the kitchen's POS, the module explodes the sold
product through its kit BoM **exactly like Odoo does when it posts the sale to
stock** (`stock.move._action_explode` / `mrp.bom.explode`):

- same BoM lookup (`_bom_find`, kit type, company, operation type of nested kits);
- nested kits, batch BoM quantities, units of measure;
- lines that apply only to some variant values, and lines tied to *no variant*
  attribute values (for example an *Extra cheese* option chosen on the order line);
- refunds (negative quantities) reduce usage.

Two differences, both on purpose: quantities are **not rounded up** (Odoo rounds
each move up to the unit of measure; usage over hundreds of sales must stay
exact), and products sold *as is* (not kits) count as their own usage
(*Direct sales*).

Orders with a later shipping date, and non-goods products, are ignored, as in Odoo.

### 2.2 Counts at any time

A count may be taken at any moment, even while a session is open and its sales
are not posted to stock yet (*Inventory update: at closing*). At validation:

1. the **pending usage** of each counted ingredient (POS orders of the kitchen
   not yet posted to stock) is computed;
2. stock is set to `counted + pending` with a standard inventory adjustment,
   so when the session closes and posts its sales, stock ends exactly at the
   counted quantity. Nothing is deducted twice.

The count stores the snapshots it was validated with: system quantity, pending
usage and unit cost. The *Expected* and *Difference* columns are hidden until
the count is validated (counts are blind).

Only storable products that are not tracked by lot or serial number can be counted.

### 2.3 Variance interval

Each validated count line closes an **interval** with the previous count of the
same ingredient in the same kitchen:

```
actual usage      = opening + received − sent − waste − closing
unexplained       = actual usage − theoretical usage − direct sales
unexplained %     = unexplained / (theoretical + direct sales)
```

*Received* and *sent* are done stock moves crossing the kitchen boundary
(purchases, transfers…). POS moves are excluded because they are already
accounted for by theoretical usage, and inventory adjustments are excluded because
they are the counts themselves. Scraps from the kitchen count as *waste*.

Status: **OK**, **Warning** (above *Warning Threshold*), **Critical** (above
*Critical Threshold*, or a loss with no theoretical usage at all), or
**Count error?** (see 2.5). Critical intervals schedule an activity for the
kitchen responsible.

The dish-level usage of each interval is kept (*Dish Usage*), so the explainer
still works after a recipe has changed.

Intervals of the last 7 days are recomputed every day (orders synchronized late
by an offline POS), and on demand (*Recompute*).

### 2.4 ★ Variance Explainer

Per ingredient and kitchen, over the intervals of the last *Analysis Window* days:

```
y_k = a · T_k + Σ_j r_j · x_jk + e_k
```

- `y_k`: ingredient really used by the recipes in interval *k*
  (actual usage − waste − direct sales);
- `T_k`: length of the interval in days, so `a` is the **leakage per day**;
- `x_jk`: how many times recipe line *j* was triggered (dishes sold through
  that line), so `r_j` is the **real quantity used per dish**. *Portioning drift*
  is `r_j − recipe quantity`;
- `e_k`: noise.

The noise model has two parts. Process noise grows with the interval length,
and count error appears in two neighbouring intervals with opposite signs
(an over-count makes one interval look short and the next look long).
Covariance: `σp² · diag(T) + σc² · tridiag(−1, 2, −1)`.

Estimation:

- **REML** for the two variances (L-BFGS-B, several starting points), then
  **generalized least squares** through Cholesky/QR on scaled columns
  (numerically stable on badly conditioned data);
- **Kenward–Roger** small-sample correction of the covariance of the
  estimates, and **Satterthwaite** degrees of freedom, so the confidence
  intervals keep their coverage with only a dozen counts;
- **Gross count errors** are detected with a mean-shift outlier test on every
  count, the first and the latest included (Bonferroni, α = 0.001). A rejected
  count is left out and reported on the result: the two intervals around it
  are merged, or, for the first or latest count, its interval is dropped. The
  latest count is usually the one just entered (e.g. a closing spot count), so
  a typo there never pulls the estimates;
- recipe lines that always sell together **cannot be separated** from each
  other. This is detected (SVD null space) and reported as *Cannot be
  separated*, never as a made-up split.

Each value comes with a confidence interval (90 / 95 / 99 %) and a grade:

| Grade | Meaning |
|---|---|
| Reliable | Half-width of the interval ≤ *Reliable Precision* % of the recipe quantity (of the daily usage for leakage) |
| Indicative | Estimated but not precise enough yet; more counts will tighten it |
| Insufficient data | Fewer than *Minimum Degrees of Freedom* intervals beyond the number of estimated values |
| Cannot be separated | See above |

Validation on simulated data: exact recovery without noise, 94–98 % coverage
of the 95 % intervals from 12 to 80 intervals, all planted gross count errors
detected, no false rejection at α = 0.001.

**Apply to recipe.** A *Reliable* and significant drift on a direct line of a
kit (not inside a nested kit) whose recipe has not changed since the analysis
can be written into the BoM line with one click, rounded to *Product Unit*
precision. The BoM chatter records the old and new quantity. **Revert** restores
the old quantity as long as nobody changed the line in between. Nothing is ever
changed automatically.

The explainer runs every week (scheduled action) and on demand
(*Kitchens → Run Explainer*). Only the latest run is active; older runs are
archived.

### 2.5 ★ Count-error detection

Two consecutive intervals of an ingredient with opposite variances that cancel
out (residual ≤ 25 % of the larger one), at least one of them flagged, point to
a wrong count in between rather than a loss. Both intervals are marked
**Count error?** and the critical alert is closed.

### 2.6 ★ Blind spot counts at closing

When a POS of a kitchen closes, the closing popup asks the cashier to count a
few ingredients (*Spot Count Items*, 0 disables it):

- chosen by weighted random sampling (Efraimidis–Spirakis), seeded per session.
  The weight combines the recent variance per day, the usage value per day, and
  the time since the ingredient was last counted, so risky ingredients come up
  more often but every ingredient can come up;
- drawn **once per session** and stored as a draft count (*origin: POS closing*),
  so the list does not change when the popup reopens, and the server accepts
  exactly the requested ingredients, all of them, nothing else;
- **blind**: the closing popup never shows what Odoo expects (but see
  *Known limits*: Odoo's own product information popup shows on-hand stock);
- applied to stock before the session is posted (pending usage added back),
  exactly like a backend count;
- optional by default, or mandatory (*Spot Count Required*). A skip cancels the
  drawn count and is logged on the kitchen and on the count, with who skipped.
  Employees with restricted POS access cannot skip;
- a required spot count is enforced **by the server** for every closing path
  (POS closing screen and back office *Close Session & Post Entries* both go
  through `close_session_from_ui`). Only a food cost administrator can close
  without it, and that is logged on the kitchen. Sessions with nothing to count
  (no stocked ingredient used recently) are never blocked.

### 2.7 Waste from the POS

*Actions → Log Waste*: a dish or an ingredient, a quantity, reasons (scrap
reason tags) and a note. Each entry posts **standard Odoo scrap moves**
(`stock.move` with *Scrap*, posted with `_action_scrap`) from the kitchen
location. Odoo 20 does not scrap kits, so a dish is exploded with Odoo's own
`mrp.bom.explode` (the call a sale uses: same quantities, nested kits included)
into one scrap move per ingredient, linked to its recipe line. Every move is
linked to the waste entry (`stock.move.food_waste_id`). The waste value is
computed from the scrap moves.

Server-side rules:

- only products the popup offers are accepted (kits available in the POS,
  their ingredients, and storable products available in the POS, of the
  kitchen's company, not tracked by lot or serial number);
- *Max Waste Value per Entry* (kitchen, 0 = no limit): a cashier cannot log one
  entry worth more. POS managers are not limited;
- employees with restricted POS access cannot log waste;
- who logged it is decided by the server: the user, and with Point of Sale HR
  the employee logged in the session (see 4.2).

## 3. Installation and configuration

### 3.1 Python libraries

The Variance Explainer needs `numpy` and `scipy`, which are not part of Odoo.
Odoo refuses to install the module until both are available.

| Hosting | What to do |
|---|---|
| Odoo.sh, this repository as a submodule or branch | Nothing: its `requirements.txt` lists both and Odoo.sh installs them on each build |
| Odoo.sh, module copied into your own repository | Add `numpy>=1.26.4` and `scipy>=1.11.4` to the `requirements.txt` in the folder that contains your modules (Odoo.sh reads it there, not inside a module folder), then push |
| On-premise | `pip install "numpy>=1.26.4" "scipy>=1.11.4"` in the Python environment that runs Odoo, then restart Odoo |
| Odoo Online (SaaS) | Not possible: Odoo Online does not install third-party modules |

### 3.2 Configuration

1. Create kit BoMs for the dishes (*Manufacturing → Bills of Materials*, type *Kit*).
2. *Point of Sale → Food Cost → Kitchens*: create a kitchen on the stock
   location the POS consume from (the source location of their operation type).
   The linked POS are found automatically. Kitchen locations may not overlap.
   Once counts are applied, the location and company of a kitchen are locked
   (new counts would be compared with other stock): to move a kitchen, archive
   it and create a new one. An archived kitchen leaves the POS and the
   scheduled explainer; its history stays.
3. Set the thresholds, the spot count size, and the explainer settings.
4. Grant *Food Cost Variance / User* (counts, reports) or *Administrator*
   (kitchens, explainer). To apply counts, an administrator also needs to be an
   inventory user (*Inventory / User*, Odoo's `stock.quant._is_inventory_user`).
   To apply recipe corrections, they also need *Manufacturing / Administrator*.
   Point of Sale rights grant nothing here. At installation, the administrator
   users get *Administrator*.
5. Optionally set *Max Waste Value per Entry* and *Spot Count Required*.

## 4. Security

### 4.1 Groups and rights

Rights follow Odoo's own: anything that changes stock or recipes needs the
Inventory / Manufacturing right Odoo itself requires for it.

| User | Can | Cannot |
|---|---|---|
| Food Cost Variance / User | Read kitchens, variance, explainer results (recipe lines included, without MRP rights) and waste; prepare and cancel counts | Apply counts, configure kitchens, run the explainer, change recipes |
| Food Cost Variance / Administrator | All of the above, configure kitchens, run the explainer, recompute | Apply counts without being an inventory user; change recipes without *Manufacturing / Administrator* |
| … + Inventory / User | Apply counts (an inventory adjustment, which Odoo reserves to inventory users) | |
| … + Manufacturing / Administrator | Apply / revert recipe corrections. The BoM line is written with the user's own rights (access rules apply) | |
| Point of Sale / User (cashier) | Only through the POS, on an open session they can read: log waste (within the kitchen limit), submit the spot count, skip it when optional | Read expected quantities or any food cost menu |
| Point of Sale / Administrator | Same as a cashier, plus waste without value limit | Anything food cost related without a food cost group (no implied rights) |
| Employee with restricted POS access (Point of Sale HR) | Submit the spot count | Log waste, skip the spot count |
| Self-order / kiosk / portal | Nothing (POS services require *Point of Sale / User*) | |

- Records are restricted to the user's companies (`ir.access` restrictions on
  every model; dish usage lines follow their interval).
- Intervals, explainer results and waste are system records: nobody creates
  them by hand. Applied counts cannot be deleted; their lines are frozen.
- The POS services (`food_*` on `pos.session`) check the POS group, read access
  to the session (access rules apply) and its state, then act as superuser
  where needed. The scrap or adjustment is still a standard Odoo operation, and
  is recorded with the user (and employee).
- Like Odoo's own POS services, any POS user who can read an open session
  can act on it. The module does not restrict this further.

### 4.2 Who acts at the POS

The server decides it; nothing sent by the browser is trusted for identity or
rights (`pos.session._food_get_actor`):

| Setup | Actor | Role |
|---|---|---|
| Without Point of Sale HR | the logged-in user | *manager* if in the POS's manager group (Odoo's rule), else *cashier* |
| With Point of Sale HR installed, employee login enabled and an employee logged in | `pos.session.employee_id`, set by Point of Sale HR at login | *manager*: POS manager user or manager access; *cashier*: cashier access; *restricted*: supervised, restrictive or no access level (same order as Point of Sale HR) |

The employee's name is stored on waste (`employee_name`) and on counts
(`counted_by_name`), including skipped spot counts. Point of Sale HR is not a
dependency: its session employee and access levels are only read when it is
installed, so shops without it are unaffected.

## 5. Compatibility and design rules

- One core method of `pos.session` is **extended**: `close_session_from_ui`
  (calls `super`; first checks the required spot count, raising before
  anything is posted, and changes nothing when the POS has no kitchen with a
  required spot count). Everything else is new models, new `food_*` methods on
  `pos.session`, non-stored computed fields on `pos.config`, and one link field
  on `stock.move` (`food_waste_id`, not copied).
- Stock is only changed through standard Odoo operations: inventory
  adjustments (`stock.quant._apply_inventory`), scrap moves (`_action_scrap`),
  and BoM line quantities on explicit request.
- Read-only computation (`pos.food.engine`) never writes.
- POS frontend: `ClosePosPopup` (`setup`, `canConfirm`, `closeSession`, each
  calling `super`) and `ControlButtons` (new method) are patched, and templates
  are extended with XPath. Unsynced orders are pushed before the spot count, so
  their usage is known.
- Count validation locks the kitchen row, so two counts cannot be applied at the
  same time. One closing spot count per session is guaranteed by a unique index.
- **Base features reused**: scrap moves and scrap reason tags, inventory
  adjustments and Odoo's inventory-user rule, kit BoM lookup (`_bom_find`,
  `_skip_bom_line`) and explosion (`mrp.bom.explode` for waste), mail
  activities and chatter, sequences, scheduled actions, Point of Sale HR's
  session employee and access levels, POS popups patched instead of replaced.
- **Built on purpose instead of reused**:
  - *Recipe explosion for usage* mirrors `mrp.bom.explode` without rounding.
    Odoo rounds each move up, which biases usage over hundreds of sales. A test
    compares it with Odoo's own explosion.
  - *Counts* (`pos.food.count`) instead of the stock quant counting view. They
    store snapshots (system quantity, pending POS usage, cost), add back
    pending usage, create intervals and stay blind. The stock change itself is
    Odoo's inventory adjustment.
  - *Waste records* (`pos.food.waste`) group the per-ingredient scrap moves of
    one dish and add the kitchen, session, employee and value.

## 6. Known limits

- Products tracked by lot or serial number cannot be counted or logged as
  waste from the POS (use *Inventory*).
- Spot counts are blind in the closing popup only. Odoo's product information
  popup in the POS shows on-hand stock to cashiers, so a cashier who looks
  there first can see Odoo's quantity. The module does not change that core
  popup.
- With Point of Sale HR, the employee is the one Point of Sale HR recorded on
  the session at login. It is as reliable as Point of Sale HR's own employee
  tracking.
- Spot-count sampling does not use or update Odoo's inventory count planning
  (location count frequency, *Request a Count*).
- Pending usage is exact. The stock posted at closing is rounded up per move by
  Odoo, so stock after closing can differ from the count by at most one unit
  of measure rounding per move.
- Orders still on an offline POS when a count is validated are not known yet.
  They are picked up by the daily recompute, and the spot count at closing
  pushes them first.
- Costs use the product cost (`standard_price`) at the time of the count.
- Results assume a roughly stable error pattern inside the analysis window. A
  sudden change (new cook, new supplier) shows up as a poorer fit; shorten the
  window after such changes.
- Heavy-tailed leakage (rare, large losses) slightly lowers interval coverage
  (about 91 % instead of 95 % in simulation).
- Odoo 20 itself (not this module): a user with only *Point of Sale / User* and
  no *Inventory* group cannot sell a kit whose stock is posted, because `mrp`
  copies `stock.move.scrap_reason_tag_ids` when exploding the kit and that user
  cannot read scrap reason tags. Give kitchen cashiers *Inventory / User* (as
  the module's tours do).

## 7. Technical entry points

| Path | Content |
|---|---|
| `tools/variance_estimator.py` | Pure numpy/scipy estimator (REML, GLS, Kenward–Roger, outliers, separability) |
| `models/pos_food_engine.py` | Recipe explosion, theoretical / pending usage, stock flows (read-only) |
| `models/pos_food_kitchen.py` | Kitchen settings and links to POS |
| `models/pos_food_count.py` | Counts, application to stock |
| `models/pos_food_interval.py` | Intervals, status, count-error detection, alerts, recompute |
| `models/pos_food_explanation.py` | Explainer runs, results, apply/revert to recipes |
| `models/pos_food_waste.py` | POS waste as standard scrap moves (dishes exploded per ingredient) |
| `models/stock_move.py` | `food_waste_id` link from scrap moves to the waste entry |
| `models/pos_session.py` | POS services (waste options, waste, spot count), actor and role, closing check |
| `static/src/app/` | POS waste popup, *Log Waste* button, closing popup spot count |
| `tests/` | Estimator, backend flows, access per user type, POS tours |

## 8. Tests

```
python odoo-bin -c <conf> -d <throwaway_db> -i pos_food_cost_variance --test-tags /pos_food_cost_variance --stop-after-init
```

The suite covers the estimator (recovery, coverage, outliers in the middle,
first and latest count, separability, invalid input), recipe explosion against
Odoo's own explosion, intervals in both inventory modes, refunds, late orders,
count errors, count rules and access, multi-company isolation, kitchen
location lock and archiving, two POS closing on one kitchen at the same moment,
POS services, the explainer end to end (simulated weeks of sales and counts,
including a typo in the latest closing spot count), the scheduled actions, and
POS tours for waste and spot counts (required, optional, skipped).

Access tests cover each user type: cashier, POS administrator, food cost user,
food cost administrator with and without Inventory / Manufacturing rights, and
internal non-POS users. They also cover waste outside the offered products,
the value limit, spot counts with extra or missing ingredients, and the
required spot count on closing. With Point of Sale HR
installed, employee roles are tested too (skipped otherwise).
