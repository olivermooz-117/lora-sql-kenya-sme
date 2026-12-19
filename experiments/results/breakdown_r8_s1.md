# Breakdown: `r8_lr2e-4_n250_bbench2_s1`

## held_out

- examples: 82, distinct phrasings: 22
- strict exec: 62/82 (75.6%), lenient exec: 69/82 (84.1%)
- macro accuracy over phrasings (strict): 77.3%

| Family | Phrasing | n | strict | lenient |
|--------|----------|---|--------|---------|
| product_stock | Ni idadi gani ya vipande vya {e} vilivyobaki stoo? | 6 | 0/6 | 0/6 |
| product_price | Nipe bei ya {e}. | 6 | 0/6 | 6/6 |
| business_analytics | Return customers with at least one order. | 1 | 0/1 | 1/1 |
| business_analytics | Which customer placed the greatest number of orders? | 1 | 0/1 | 0/1 |
| order_details | Which items were included in order number {e}? | 6 | 0/6 | 0/6 |
| business_analytics | Calculate the total quantity sold. | 1 | 1/1 | 1/1 |
| business_analytics | Calculate total revenue from all orders. | 1 | 1/1 | 1/1 |
| business_analytics | Count all orders recorded in the database. | 1 | 1/1 | 1/1 |
| low_stock | Find products with remaining stock below {e}. | 6 | 6/6 | 6/6 |
| business_analytics | Find the mean value of an order. | 1 | 1/1 | 1/1 |
| business_analytics | Get all orders dated later than June 1, 2025. | 1 | 1/1 | 1/1 |
| business_analytics | Give me every product and its unit price. | 1 | 1/1 | 1/1 |
| customer_order_count | Give me the number of orders placed by customer {e}. | 6 | 6/6 | 6/6 |
| county_sales | How much have customers in {e} spent? | 6 | 6/6 | 6/6 |
| business_analytics | Identify the product with the largest stock quantity. | 1 | 1/1 | 1/1 |
| swahili_customer_count | Ni wateja wangapi kutoka {e}? | 6 | 6/6 | 6/6 |
| swahili_customer_list | Nipe orodha ya wateja kutoka {e}. | 6 | 6/6 | 6/6 |
| customer_list | Retrieve the customer list for {e}. | 6 | 6/6 | 6/6 |
| customer_records | Return complete customer records (ID, name, phone and county) for {e}. | 6 | 6/6 | 6/6 |
| business_analytics | Return the five highest-priced products. | 1 | 1/1 | 1/1 |
| customer_count | What is the customer count for {e}? | 6 | 6/6 | 6/6 |
| price_filter | Which products are priced below KSh {e}? | 6 | 6/6 | 6/6 |

## held_out_entity

- examples: 92, distinct phrasings: 24
- strict exec: 76/92 (82.6%), lenient exec: 77/92 (83.7%)
- macro accuracy over phrasings (strict): 87.5%

| Family | Phrasing | n | strict | lenient |
|--------|----------|---|--------|---------|
| product_stock | Ni idadi gani ya vipande vya {e} vilivyobaki stoo? | 2 | 0/2 | 0/2 |
| product_price | Nipe bei ya {e}. | 2 | 0/2 | 1/2 |
| order_details | Which items were included in order number {e}? | 12 | 0/12 | 0/12 |
| low_stock | Find products with remaining stock below {e}. | 4 | 4/4 | 4/4 |
| customer_order_count | Give me the number of orders placed by customer {e}. | 8 | 8/8 | 8/8 |
| customer_count | How many customers are from {e}? | 2 | 2/2 | 2/2 |
| customer_order_count | How many orders has customer {e} placed? | 8 | 8/8 | 8/8 |
| county_sales | How much have customers in {e} spent? | 2 | 2/2 | 2/2 |
| product_stock | How much stock do we have for {e}? | 2 | 2/2 | 2/2 |
| customer_list | List all customers in {e}. | 2 | 2/2 | 2/2 |
| price_filter | List products that cost less than {e} shillings. | 6 | 6/6 | 6/6 |
| swahili_customer_count | Ni wateja wangapi kutoka {e}? | 2 | 2/2 | 2/2 |
| swahili_customer_list | Nipe orodha ya wateja kutoka {e}. | 2 | 2/2 | 2/2 |
| swahili_customer_list | Orodhesha wateja wa {e}. | 2 | 2/2 | 2/2 |
| customer_list | Retrieve the customer list for {e}. | 2 | 2/2 | 2/2 |
| customer_records | Return complete customer records (ID, name, phone and county) for {e}. | 2 | 2/2 | 2/2 |
| customer_records | Show every customer record, including ID, name, phone and county, for  | 2 | 2/2 | 2/2 |
| order_details | Show order details for order number {e}. | 12 | 12/12 | 12/12 |
| county_sales | Total amount spent by customers from {e}. | 2 | 2/2 | 2/2 |
| swahili_customer_count | Wateja wangapi wako {e}? | 2 | 2/2 | 2/2 |
| customer_count | What is the customer count for {e}? | 2 | 2/2 | 2/2 |
| product_price | What is the price of {e}? | 2 | 2/2 | 2/2 |
| price_filter | Which products are priced below KSh {e}? | 6 | 6/6 | 6/6 |
| low_stock | Which products have fewer than {e} units in stock? | 4 | 4/4 | 4/4 |

## held_out_novel

- examples: 30, distinct phrasings: 30
- strict exec: 4/30 (13.3%), lenient exec: 4/30 (13.3%)
- macro accuracy over phrasings (strict): 13.3%

| Family | Phrasing | n | strict | lenient |
|--------|----------|---|--------|---------|
| novel | Calculate revenue from orders placed before July 2025. | 1 | 0/1 | 0/1 |
| novel | Classify products by stock level as low, medium or high and count each | 1 | 0/1 | 0/1 |
| novel | For each county, compare customer count with total order revenue. | 1 | 0/1 | 0/1 |
| novel | For every product, show the quantity sold, including products never so | 1 | 0/1 | 0/1 |
| novel | How many customers have made purchases in at least two different month | 1 | 0/1 | 0/1 |
| novel | How many customers have not made any purchases? | 1 | 0/1 | 0/1 |
| novel | How many different products have been sold? | 1 | 0/1 | 0/1 |
| novel | How many orders contain at least two different products? | 1 | 0/1 | 0/1 |
| novel | How many products are both low in stock and priced above the average p | 1 | 0/1 | 0/1 |
| novel | How many products have not been sold at all? | 1 | 0/1 | 0/1 |
| novel | List the three customers with the highest total order spend. | 1 | 0/1 | 0/1 |
| novel | Show monthly revenue from orders, from earliest to latest month. | 1 | 0/1 | 0/1 |
| novel | Show the five products that generated the most sales revenue. | 1 | 0/1 | 0/1 |
| novel | Show the number of orders and total revenue for each month. | 1 | 0/1 | 0/1 |
| novel | Show total sales revenue for each county. | 1 | 0/1 | 0/1 |
| novel | What is the average number of different products per order? | 1 | 0/1 | 0/1 |
| novel | What is the average total spend per customer who has placed an order? | 1 | 0/1 | 0/1 |
| novel | What is the total value of the stock currently held across all product | 1 | 0/1 | 0/1 |
| novel | Which counties have more than three customers? | 1 | 0/1 | 0/1 |
| novel | Which customers have never placed an order? | 1 | 0/1 | 0/1 |
| novel | Which customers have placed more than one order? | 1 | 0/1 | 0/1 |
| novel | Which customers have spent more than the average spend per customer? | 1 | 0/1 | 0/1 |
| novel | Which orders contain at least one line item with a quantity of four or | 1 | 0/1 | 0/1 |
| novel | Which orders have line-item values adding up to more than 500 shilling | 1 | 0/1 | 0/1 |
| novel | Which products have appeared in at least two different orders? | 1 | 0/1 | 0/1 |
| novel | Which products have never appeared in an order? | 1 | 0/1 | 0/1 |
