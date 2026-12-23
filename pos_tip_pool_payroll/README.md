# POS Tip Pool - Payroll (Odoo 18)

Pays the signed-off shares of POS Tip Pool through Odoo Payroll.

- Technical name: `pos_tip_pool_payroll`
- Depends on: `pos_tip_pool`, `hr_payroll` (Enterprise). Installs itself when both are installed.
- License: LGPL-3 · Author: AllyRoot Tech · Free

## What it does

- Sharing rules get *Pay Out With: Payslip Inputs* and the input to use
  (*Tips*, code `TIPS`, created by the module).
- *Pay Out* on a signed-off pool adds one input per person to their **draft or waiting**
  payslip whose period covers the last day of the pool (in the user's timezone).
  People without such a payslip are listed in the chatter and the pool stays
  *Signed Off*: *Pay Out* again once their payslips exist. The pool is *Paid Out*
  when everyone with a share has an input.
- *Reopen* removes the inputs from payslips that are still draft or waiting, and is refused
  when one of them is done.
- The pool shows its payslips (Payroll users) and the payslip of each person.

## Salary structure

An input changes the pay only if a salary rule of the structure uses its code,
for example a rule with Python code `result = inputs['TIPS'].amount if 'TIPS' in inputs else 0`.

## Tests

```
odoo-bin -d <test_db> -i pos_tip_pool,hr_payroll --test-tags /pos_tip_pool_payroll --stop-after-init
```
