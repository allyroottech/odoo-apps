Total Product Demand: Kit & BoM Component Sales
===============================================

.. store-summary

Component demand and product demand report: the total sold quantity of each product, sold directly or as a kit component inside kits and multi level BoM (bill of materials). A product sales report that adds kit sales and BoM sales for any period, with BoM demand per line, a where used view of the sold kits and the sales orders behind each line.

Odoo App Store: https://apps.odoo.com/apps/modules/18.0/product_total_demand

.. store-summary-end


A part that is sold inside kits or manufactured products never shows up in
its own sales figures. Purchasing and planning look at a screw that "sold 10"
while hundreds left the warehouse inside other products.

What it does
------------

- "Total Demand" button on every product: quantity sold in the last 12
  months on confirmed sales orders, on its own plus inside kits and products
  with a bill of materials, in the product's unit.
- Click it for the breakdown: each sold product, the bill of materials, the
  level, the quantity per unit and the resulting demand. Choose the last 30
  days, 90 days, 12 months or any dates, then click Recompute. Each line
  opens the sales behind it.
- Multi-level: a part inside a sub-assembly inside a kit is counted.
- Uses the bill of materials Odoo really uses for each product, BoM
  quantities, units of measure and variant-specific lines. Archived bills of
  materials are ignored.
- Counts the companies selected in the company switcher.

Access
------

Sales users and Manufacturing users see the totals for all orders (quantities
only; amounts and customers stay hidden). Opening the sales behind a line
needs sales rights.

Support: info@allyroottech.com
