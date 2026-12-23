# POS Tip Pool (Odoo 18)

Share the tips of your tills between the people who earned them, by the hours
they worked and the job they did, and show each of them how their share was
worked out.

- Technical name: `pos_tip_pool`
- Depends on: `pos_hr`, `hr_attendance` (Community). With Odoo Payroll
  (Enterprise), `pos_tip_pool_payroll` installs itself and pays tips through payslips.
- License: LGPL-3 · Author: AllyRoot Tech · Free

---

## 1. The problem

Tips paid at the till belong to the staff. Most restaurants, bars and salons
share them in a spreadsheet: they copy the tips of each shift from the POS,
the hours from the clock-in system and the roles from memory, then argue about
the result. Standard Odoo records tips on POS orders but does not share them.

## 2. What the module does

| Feature | Where |
|---|---|
| Tip roles with points and the part of their own tips people keep | *Tips → Configuration → Tip Roles*, role on the employee form |
| Sharing rules: points of sale, split, team, roles left out, card fee, service charge, tip-outs, payout | *Tips → Configuration → Sharing Rules* |
| Tip pools per day, week or shift: compute, adjust, sign off, pay out | *Tips → Tip Pools*, also *Point of Sale → Orders → Tip Pools* |
| Distribution sheet with a signature column, statement per employee (PDF) | Pool form |
| My Tips: every employee sees their own signed-off shares | *Tips → My Tips* |
| Tips by employee, role, rule and week | *Tips → Reporting → Tips Analysis*, *Tip Shares* button on the employee |

## 3. Computing a pool

**Compute** on a pool:

1. **Tips** of the orders of the period on the rule's points of sale: the lines
   of each till's tip product (tips at payment and tips added after payment),
   only for sessions that are **closed**. Orders of open sessions are counted
   and shown, not used, until the pool is computed again. An order already in
   another pool (not cancelled) is left out, so no tip is paid twice.
2. **Card or cash**: a tip goes to cash for the part of the order paid in cash,
   to card for the rest (any other payment method).
3. **Service charge**: lines of the rule's service charge products, added to
   the tips, shared on their own (with their own split) or kept out.
4. **Tips added by hand** on the *Tips* tab: tip jar, card terminal totals,
   events; optionally with the employee who declared them.
5. **Card fee**: the rule's percentage of all card tips is taken off.
6. **People**: everyone with a tip role who has attendances in the period (or
   only the rule's team, when set), plus everyone who served orders with tips.
   Roles left out (for example Manager) get nothing; their tips stay in the pool.
7. **Hours** from Attendances; an attendance across the start or end of the
   period counts for the part inside it. A missing check-out is flagged.
8. **Shares**, in this order: the part of their own tips people keep (rule
   option, percentage on the role), the tip-outs to support roles (percentage
   of the tips after the card fee, or of the sales without tips and service
   charge; split between the people of the role by hours), then the rest by
   hours, role points, points x hours or equally. Tip-out receivers only share
   the rest when the tip-out says so.
9. Every amount is rounded to the currency, and the shares always add up to
   the pool exactly.

Tills in another currency are converted to the company currency at the end
date of the period.

## 4. Before sign-off

- **Hours**, role and points can be changed by hand; hand-typed values are kept
  when the pool is computed again. People can be added or taken out by hand;
  people taken out stay out.
- **Adjustments** move money between people: they must add up to zero and
  each needs a reason.
- Every change is written in the pool's chatter with the old and the new value.

**Sign Off** (Point of Sale managers) refuses a pool when adjustments do not
add up to zero, a reason is missing, a missing check-out has no typed hours, a
total is negative, or the shares do not add up to the tips. After sign-off the
pool, its tips and its people cannot be changed.

## 5. Payout

- **Journal entries**: one draft entry per person, tips payable account to the
  journal's account, with the employee's contact as partner.
- **Payslip inputs** (with `pos_tip_pool_payroll`): a *Tips* input on each
  employee's draft or waiting payslip covering the last day of the period. People without
  a draft or waiting payslip yet are listed; *Pay Out* again later adds the rest.
- **Reopen** (managers) deletes draft entries and inputs on draft or waiting payslips. It
  is refused once an entry is posted or a payslip validated.

## 6. Access rights

| | Employee | POS User | POS Administrator |
|---|---|---|---|
| My Tips (own signed-off shares, statement) | yes | yes | yes |
| Tip pools: create, compute, adjust | no | yes | yes |
| Sign off, reopen, pay out | no | no | yes |
| Sharing rules, tip roles | read roles | read | full |

The tip role of an employee is set on the employee form by HR officers (like
every employee field outside the public profile). Cashiers never load it, so
Point of Sale with employee login works as before.

All records are multi-company.

## 7. Known limits

- Tip laws (tip credits, minimum wage top-ups, tax forms) differ by country:
  the module does the sums and keeps the record; the rules are yours.
- Tips come from the tip product lines: a tip typed in a payment amount without
  a tip line is not seen.
- Payslip inputs only change the pay when the salary structure has a rule
  using the input code (`TIPS` by default).

## 8. Technical notes

- Models: `tip.role`, `tip.policy`, `tip.policy.tipout`, `tip.pool`,
  `tip.pool.source`, `tip.pool.member`; fields on `hr.employee` and `account.move`.
- Rounding: `models/tip_split.py` (largest remainder in the currency's smallest unit).
- Refund lines made from the back office keep a positive amount: the sign of a
  tip line is taken from its quantity and price.
- A refund is credited to the person who served the refunded order, not to the
  cashier who rang up the refund.
- A tip added after payment without a payment terminal (restaurant tip screen)
  stays out of the order total: its tip line may have no amount (its price is the
  tip) or the amount of the tip. Either way the tip counts and the sales are not
  lowered by it.
- The sharing rule of a pool is chosen among the rules of the user's companies;
  the pool takes its company from the rule.
- Lines edited in the pool form are shared once, after the whole form is saved.

## 9. Tests

```
odoo-bin -d <test_db> -i pos_tip_pool --test-tags /pos_tip_pool --stop-after-init
```

The tests cover the rounding, every split, card and cash tips and mixed
payments, the card fee, keep-own and both tip-out bases, tip-outs larger than
the tips, service charge modes, open sessions, orders in two pools, refunds,
tips added after payment, attendances across the period and missing
check-outs, hand-typed hours,
people added and taken out by hand, teams, foreign-currency tills, day and
week periods in a timezone, rule constraints, adjustments, the lock after
sign-off, payout entries and reopening, rights of POS users and employees
(My Tips), both PDFs, and a browser tour (compute, adjust, sign off).
