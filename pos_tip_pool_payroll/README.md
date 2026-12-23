# POS Tip Pool - Payroll (Odoo 20)

Pays the signed-off shares of POS Tip Pool through Odoo Payroll.

- Technical name: `pos_tip_pool_payroll`
- Depends on: `pos_tip_pool`, `hr_payroll` (Enterprise). Installs itself when both are installed.
- License: LGPL-3 · Author: AllyRoot Tech · Free

## What it does

- Sharing rules get *Pay Out With: Payslip Inputs* and the **salary rule** that
  takes the tips as its input value (Odoo 20 payslip inputs belong to a salary rule).
- *Pay Out* on a signed-off pool adds one input per person to their **draft**
  payslip whose period covers the last day of the pool (in the user's timezone)
  and whose structure has that rule.
  People without such a payslip are listed in the chatter and the pool stays
  *Signed Off*: *Pay Out* again once their payslips exist. The pool is *Paid Out*
  when everyone with a share has an input.
- *Reopen* removes the inputs from payslips that are still drafts, and is refused
  when one of them is no longer a draft.
- The pool shows its payslips (Payroll users) and the payslip of each person.

## Salary structure

Create a salary rule *Tips* in your structure with *Based on: Input Value* and
*Amount Type: Input Value* and *Available on Payslip*, in the category that
adds it to the gross, and choose it on the sharing rule.

## Tests

```
odoo-bin -d <test_db> -i pos_tip_pool,hr_payroll --test-tags /pos_tip_pool_payroll --stop-after-init
```
