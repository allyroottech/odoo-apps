Customer Reply Cover
====================

A customer replies on a quotation while the salesperson is on holiday. The
message goes to the salesperson only. Unless a colleague happens to open that
order, the customer waits, and the deal may be lost.

What it does
------------

- Uses Odoo's own Out-of-office dates (My Preferences) and, if Time Off is
  installed, approved time off.
- When a customer replies (email, portal or chatter) on a quotation or sales
  order of an away salesperson, a colleague gets a "Customer Reply" activity
  with the message: the salesperson's "Sales Cover", otherwise the sales
  team leader. Colleagues who are away themselves, or cannot open the order,
  are skipped. Several replies give one open activity, not several.
- Every order shows "Customer Replied" until someone answers the customer
  (a reply sent from the chatter clears it at once, or "Mark as Handled"). Internal notes and
  automatic out-of-office replies do not count as an answer.
- Banner on the order when its salesperson is away, a "Replied" column, and
  "Customer Replied" and "Salesperson Away" filters.

Configuration
-------------

Each salesperson sets "Sales Cover" next to the Out-of-office dates in My
Preferences. The cover needs access to all sales documents. Without one, the
sales team leader covers.

Support: dev@allyroottech.com
