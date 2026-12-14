Printed Delivery Merge
======================

Odoo never adds new moves to a transfer that was already printed. If a line
is added to a confirmed sales order, or a quantity is raised, after the
delivery slip was printed, Odoo creates a second delivery for the same
order. The warehouse ships twice, or the second delivery is found days later.

What it does
------------

- New moves join the open transfer of the same order, route and partner,
  printed or not. Done and cancelled transfers are never changed.
- The transfer gets a "Changed After Printing" flag and a warning, and a
  note lists the added lines, so the paper copy is printed again.
- Printing the transfer again clears the flag.
- "Changed After Printing" filter and a "Reprint" column on transfers.
- Works for every step of multi-step routes (pick, pack, ship).

Configuration
-------------

Inventory > Configuration > Settings > Operations: "Add New Lines to Printed
Transfers" (per company, on after install). Off is the Odoo standard.

Support: dev@allyroottech.com
