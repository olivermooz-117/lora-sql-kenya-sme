CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, county TEXT);
CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, unit_price REAL, stock_quantity INTEGER);
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT, total_amount REAL);
CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER, quantity INTEGER, unit_price REAL);
