Customer Reply Cover: Salesperson Out of Office
===============================================

.. store-summary

When the salesperson is out of office, on vacation or on time off, a customer reply on a quotation or sales order goes to a colleague as an activity. Customer reply notification with a Customer Replied banner, Customer Replied and Salesperson Away filters, and a note on the order of an absent salesperson when nobody covers. Email and portal replies.

Odoo App Store: https://apps.odoo.com/apps/modules/18.0/sale_absent_reply_watch

.. store-summary-end


A customer replies on a quotation while the salesperson is on holiday. The
message goes to the salesperson only. Unless a colleague happens to open that
order, the customer waits, and the deal may be lost.

What it does
------------

- Adds "Away From" and "Away Until" dates to each user (My Profile), and,
  if Time Off is installed, uses approved time off too. Odoo 18 has no
  out-of-office dates of its own.
- When a customer replies (email, portal or chatter) on a quotation or sales
  order of an away salesperson, a colleague gets a "Customer Reply" activity
  with the message: the salesperson's "Sales Cover", otherwise the sales
  team leader. Colleagues who are away themselves, or cannot open the order,
  are skipped. Several replies give one open activity, not several.
- Every order shows "Customer Replied" until someone answers the customer
  (a reply sent from the chatter clears it at once, or "Mark as Handled"). Internal notes
  do not count as an answer.
- Banner on the order when its salesperson is away, a "Replied" column, and
  "Customer Replied" and "Salesperson Away" filters.

Configuration
-------------

Each salesperson sets "Away From", "Away Until" (optional: leave it empty
when the return date is unknown) and "Sales Cover" in My Profile. The cover
needs access to all sales documents. Without one, the sales team leader
covers.

Support: info@allyroottech.com
