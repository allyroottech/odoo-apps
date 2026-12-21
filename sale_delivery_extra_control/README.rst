Delivery Extras Control: Stop Extra Sale Order Lines
====================================================

.. store-summary

Delivery extra product control: an extra product or unplanned product on a picking is held for review instead of being added to the sales order. Stop delivery adding sale order lines, with a warning, a to-do for the salesperson and an Add to Sales Order button. Delivery control per company.

Odoo App Store: https://apps.odoo.com/apps/modules/19.0/sale_delivery_extra_control

.. store-summary-end


When somebody in the warehouse adds a product to a delivery that is not on
the sales order (a forgotten accessory, a replacement part, a wrong scan) and
validates the delivery, Odoo creates a new line on the sales order for it,
silently. Nobody in sales is told. The order changes after it was agreed with
the customer, and the extra product is then invoiced or forgotten by chance.

What it does
------------

- Validating a delivery no longer changes the sales order.
- The delivery and the sales order show a warning, a note lists the
  products, and the salesperson gets a "Check delivered products not on the
  order" activity.
- The "Add to Sales Order" button on the delivery (sales users) adds the
  products as order lines on request, exactly as Odoo would have done, so
  they can be invoiced. Once nothing is left to review on any delivery of
  the order, the salesperson's activity is closed automatically.
- Filters: "Extras Not on Sales Order" on transfers and "Delivered Extras to
  Review" on sales orders.
- Returns of products that are not on the order are handled the same way.

More of a product that is already on the order is standard Odoo: the
delivered quantity of that line goes up. Purchase receipts are not changed.

Configuration
-------------

Sales > Configuration > Settings > Shipping: "Add Delivered Extras to Sales
Orders Automatically" (per company, off after install) brings back the Odoo
standard.

Support: info@allyroottech.com
