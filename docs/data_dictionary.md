# BusinessIQ Data Dictionary

| Column | Database type | Description |
|---|---|---|
| row_id | INTEGER | Unique source record identifier and primary key |
| order_id | TEXT | Order identifier; may repeat because an order can contain multiple items |
| order_date | TEXT | ISO-formatted order date (`YYYY-MM-DD`) |
| ship_date | TEXT | ISO-formatted ship date (`YYYY-MM-DD`) |
| ship_mode | TEXT | Shipping service class |
| customer_segment | TEXT | Customer segment: Consumer, Corporate, or Home Office when present |
| country | TEXT | Customer country |
| city | TEXT | Customer city |
| state | TEXT | Customer state |
| postal_code | TEXT | Postal code stored as text to preserve leading or formatting characters |
| region | TEXT | Sales region |
| product_id | TEXT | Unique product identifier |
| category | TEXT | Product category |
| sub_category | TEXT | Product sub-category |
| product_name | TEXT | Product name |
| sales | REAL | Sales value for the order item |
| quantity | INTEGER | Units sold in the order item |
| discount | REAL | Discount fraction for the order item |
| profit | REAL | Profit value for the order item |

## Cleaning decisions

- The source CSV is decoded as UTF-8-SIG first, then CP1252, then Latin-1.
- Dates are parsed with the source format `%m/%d/%Y` and invalid date records are excluded.
- Numeric fields are converted to numeric types; invalid numeric records are excluded.
- The source `Row ID` is used as the unique database primary key.
- Repeated `Order ID` values are preserved because they represent separate order items.
- Order-level metrics count `DISTINCT order_id`; item-level metrics sum the sales, quantity, discount, or profit fields.
- Customer names and customer IDs are deliberately excluded from the agent-facing `sales` table.
