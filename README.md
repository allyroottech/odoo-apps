# AllyRoot Tech apps for Odoo 20

Odoo 20.0 apps by AllyRoot Tech, for Odoo Community and Enterprise. Each folder is one installable Odoo module. They are also on the Odoo App Store, where you can install them with one click.

| App | Technical name | Price | License |
|---|---|---|---|
| [Total Product Demand: Kit & BoM Component Sales](https://apps.odoo.com/apps/modules/20.0/product_total_demand) | `product_total_demand` | Free | LGPL-3 |
| [Partner Duplicate Warning: Same Email & Phone](https://apps.odoo.com/apps/modules/20.0/partner_duplicate_warning) | `partner_duplicate_warning` | Free | LGPL-3 |
| [Chatter Attachment Preview: PDF, Excel, Word, ZIP](https://apps.odoo.com/apps/modules/20.0/chatter_attachment_preview) | `chatter_attachment_preview` | Free | LGPL-3 |
| [Sale Order Line Bulk Operations: Mass Update](https://apps.odoo.com/apps/modules/20.0/sale_order_line_bulk_operations) | `sale_order_line_bulk_operations` | Free | LGPL-3 |
| [Ready to Invoice Dashboard: Delivered Not Invoiced](https://apps.odoo.com/apps/modules/20.0/sale_ready_to_invoice_dashboard) | `sale_ready_to_invoice_dashboard` | Free | LGPL-3 |
| [Customer Reply Cover: Salesperson Out of Office](https://apps.odoo.com/apps/modules/20.0/sale_absent_reply_watch) | `sale_absent_reply_watch` | Free | LGPL-3 |
| [Delivery Extras Control: Stop Extra Sale Order Lines](https://apps.odoo.com/apps/modules/20.0/sale_delivery_extra_control) | `sale_delivery_extra_control` | Free | LGPL-3 |
| [Printed Delivery Merge & Reprint Alert](https://apps.odoo.com/apps/modules/20.0/stock_printed_picking_merge) | `stock_printed_picking_merge` | Free | LGPL-3 |
| [POS Tender Mismatch Detector](https://apps.odoo.com/apps/modules/20.0/pos_tender_mismatch) | `pos_tender_mismatch` | Free | LGPL-3 |
| [POS Food Cost Variance Explainer](https://apps.odoo.com/apps/modules/20.0/pos_food_cost_variance) | `pos_food_cost_variance` | 35 USD | LGPL-3 |

## What each app does

### Total Product Demand: Kit & BoM Component Sales

Component demand and product demand report: the total sold quantity of each product, sold directly or as a kit component inside kits and multi level BoM (bill of materials). A product sales report that adds kit sales and BoM sales for any period, with BoM demand per line, a where used view of the sold kits and the sales orders behind each line.

**How do I see how many units of a component were sold inside kits in Odoo?** Open the product and click Total Demand. It adds what was sold on its own to what left inside kits and manufactured products with a bill of materials, at every level, for the period you choose.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/product_total_demand · Code: [`product_total_demand/`](product_total_demand/)

### Partner Duplicate Warning: Same Email & Phone

Duplicate contact warning on the contact form when the same email or phone already exists: duplicate partner, duplicate customer, duplicate email and duplicate phone check while typing, an email typo alert (gmial.com) and a Potential Duplicates filter. Never blocks saving.

**How do I stop duplicate contacts in Odoo?** The contact form warns as soon as the email or phone number already belongs to another contact, and the Potential Duplicates filter lists the ones you already have. Saving stays possible, so real duplicates are cleaned up with Odoo's Merge action.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/partner_duplicate_warning · Code: [`partner_duplicate_warning/`](partner_duplicate_warning/)

### Chatter Attachment Preview: PDF, Excel, Word, ZIP

Preview PDF, Excel, Word and ZIP files in the chatter without downloading. Attachment preview with xlsx preview and CSV, docx preview, PowerPoint, ZIP and TAR archives, markdown preview, code, images, video and audio. File preview and document preview open over the record; Office files need LibreOffice on the server.

**Can I preview a PDF or Excel attachment in Odoo without downloading it?** Yes. Click the eye button on the file in the chatter. PDFs open in Odoo's own viewer and Excel or CSV files as a table, in a dialog over the record. Excel needs openpyxl on the server.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/chatter_attachment_preview · Code: [`chatter_attachment_preview/`](chatter_attachment_preview/)

### Sale Order Line Bulk Operations: Mass Update

Bulk update sale order lines across many quotations. Mass update sale order lines: bulk edit order lines, mass edit price, bulk discount, bulk price update, quantity and description in one go. Preview every change, keep a history and undo, from a Sale Order Lines list of all orders.

**How do I change the price or discount on many sales order lines at once?** Open Sales > Orders > Sale Order Lines, select the lines from as many quotations as you need and click Bulk Update Lines. Preview shows every new value before anything is saved.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/sale_order_line_bulk_operations · Code: [`sale_order_line_bulk_operations/`](sale_order_line_bulk_operations/)

### Ready to Invoice Dashboard: Delivered Not Invoiced

Invoice dashboard of sales orders to invoice: delivered orders not invoiced yet, oldest first, with the days since delivery. Uninvoiced sales orders per salesperson, a Delivered, Not Invoiced filter on Sales Orders and the real last delivery date, so no pending invoice is forgotten.

**How do I find sales orders that are delivered but not invoiced in Odoo?** Open the Ready to Invoice app. It lists every order that is fully delivered and still has something to invoice, starting with orders delivered 7 or more days ago. The same filter is added to the Sales Orders list.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/sale_ready_to_invoice_dashboard · Code: [`sale_ready_to_invoice_dashboard/`](sale_ready_to_invoice_dashboard/)

### Customer Reply Cover: Salesperson Out of Office

When the salesperson is out of office, on vacation or on time off, a customer reply on a quotation or sales order goes to a colleague as an activity. Customer reply notification with a Customer Replied banner, Customer Replied and Salesperson Away filters, and a note on the order of an absent salesperson when nobody covers. Email and portal replies.

**Who sees a customer's reply when the salesperson is on leave?** The colleague the salesperson chose as Sales Cover gets an activity with the customer's message. Without one, the leader of the order's sales team gets it.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/sale_absent_reply_watch · Code: [`sale_absent_reply_watch/`](sale_absent_reply_watch/)

### Delivery Extras Control: Stop Extra Sale Order Lines

Delivery extra product control: an extra product or unplanned product on a picking is held for review instead of being added to the sales order. Stop delivery adding sale order lines, with a warning, a to-do for the salesperson and an Add to Sales Order button. Delivery control per company.

**How do I stop Odoo adding delivered products to the sales order?** With the app, a delivered product that is not on the order no longer becomes an order line. The delivery and the order show a warning, and Add to Sales Order adds it when someone decides to.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/sale_delivery_extra_control · Code: [`sale_delivery_extra_control/`](sale_delivery_extra_control/)

### Printed Delivery Merge & Reprint Alert

Merge delivery lines into the printed picking: a new line on a confirmed sale order is added to the existing delivery order instead of a second delivery. Reprint delivery alert with a Changed After Printing banner, a note of the added lines and a reprint picking filter. On or off per company.

**Can a new sales order line go into the delivery that was already printed?** Yes. A line added to a confirmed order joins its open delivery, even after the slip was printed, and the delivery is flagged to print again.

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/stock_printed_picking_merge · Code: [`stock_printed_picking_merge/`](stock_printed_picking_merge/)

### POS Tender Mismatch Detector

Detect payments recorded under the wrong method (cash vs card/UPI) at session closing and fix them in one click

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/pos_tender_mismatch · Code: [`pos_tender_mismatch/`](pos_tender_mismatch/)

### POS Food Cost Variance Explainer

Actual vs theoretical food cost for POS kitchens, with a statistical explainer that finds which recipe is over-portioned and how much leaks every day

Odoo App Store: https://apps.odoo.com/apps/modules/20.0/pos_food_cost_variance · Code: [`pos_food_cost_variance/`](pos_food_cost_variance/)

## Install

1. Copy the module folder into your Odoo 20.0 addons path (or add this repository to it).
2. Restart Odoo, update the Apps list and install the app.

Other Odoo versions are on the other branches of this repository (18.0, 19.0, 20.0).

## Support

Questions, bugs or a feature you need: info@allyroottech.com
