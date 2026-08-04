"""MySQL 8.0 schema for the Ivory analytics database.

Two builders:
- ``tables_ddl()`` returns the normalized operational core (tables + indexes).
- ``views_ddl()`` returns the BI-ready analytics layer (views).

Primary keys are the human-readable business codes (see the design spec).
Money is ``DECIMAL(10,2)``; small fixed sets are ``ENUM``; ingredient unit cost
and order-line totals are generated columns so they can never drift.
"""

from __future__ import annotations

_HEADER = """-- Ivory Analytics Database — schema
-- Target: MySQL 8.0+ / InnoDB / utf8mb4
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS sales_forecast;
DROP TABLE IF EXISTS returns;
DROP TABLE IF EXISTS ingredient_purchases;
DROP TABLE IF EXISTS expenses;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS coupons;
DROP TABLE IF EXISTS delivery_partners;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS recipe;
DROP TABLE IF EXISTS ingredients;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS campaigns;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS payment_methods;
DROP TABLE IF EXISTS channels;
SET FOREIGN_KEY_CHECKS = 1;
"""

_TABLES = """
-- ---------------------------------------------------------------------------
-- Lookup / dimension tables
-- ---------------------------------------------------------------------------
CREATE TABLE channels (
    channel_id   CHAR(4)      NOT NULL,
    channel_name VARCHAR(50)  NOT NULL,
    PRIMARY KEY (channel_id),
    UNIQUE KEY uq_channels_name (channel_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE payment_methods (
    payment_method_id CHAR(4)     NOT NULL,
    method_name       VARCHAR(50) NOT NULL,
    PRIMARY KEY (payment_method_id),
    UNIQUE KEY uq_payment_name (method_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE dim_date (
    date_key     DATE        NOT NULL,
    `year`       SMALLINT    NOT NULL,
    `quarter`    TINYINT     NOT NULL,
    `month`      TINYINT     NOT NULL,
    month_name   VARCHAR(10) NOT NULL,
    `day`        TINYINT     NOT NULL,
    day_of_week  TINYINT     NOT NULL,
    day_name     VARCHAR(10) NOT NULL,
    week_of_year TINYINT     NOT NULL,
    is_weekend   BOOLEAN     NOT NULL DEFAULT 0,
    is_festival  BOOLEAN     NOT NULL DEFAULT 0,
    festival_name VARCHAR(40) NULL,
    PRIMARY KEY (date_key),
    KEY idx_dim_date_ym (`year`, `month`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE campaigns (
    campaign_id   CHAR(6)       NOT NULL,
    campaign_name VARCHAR(120)  NOT NULL,
    channel_id    CHAR(4)       NULL,
    start_date    DATE          NOT NULL,
    end_date      DATE          NOT NULL,
    budget        DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    objective     VARCHAR(120)  NULL,
    PRIMARY KEY (campaign_id),
    KEY idx_campaigns_channel (channel_id),
    CONSTRAINT fk_campaigns_channel FOREIGN KEY (channel_id)
        REFERENCES channels (channel_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- Core entities
-- ---------------------------------------------------------------------------
CREATE TABLE customers (
    customer_id            VARCHAR(10)  NOT NULL,
    customer_name          VARCHAR(120) NOT NULL,
    email                  VARCHAR(160) NULL,
    phone                  VARCHAR(20)  NULL,
    city                   VARCHAR(60)  NOT NULL DEFAULT 'Udaipur',
    locality               VARCHAR(80)  NULL,
    pincode                CHAR(6)      NULL,
    acquisition_channel_id CHAR(4)      NULL,
    gender                 ENUM('male','female','other') NULL,
    signup_date            DATE         NOT NULL,
    birthday               DATE         NULL,
    segment_tier           ENUM('new','regular','vip') NOT NULL DEFAULT 'new',
    marketing_opt_in       BOOLEAN      NOT NULL DEFAULT 1,
    is_active              BOOLEAN      NOT NULL DEFAULT 1,
    created_at             TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (customer_id),
    KEY idx_customers_channel (acquisition_channel_id),
    KEY idx_customers_signup (signup_date),
    KEY idx_customers_tier (segment_tier),
    CONSTRAINT fk_customers_channel FOREIGN KEY (acquisition_channel_id)
        REFERENCES channels (channel_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE products (
    product_id        VARCHAR(10)   NOT NULL,
    product_name      VARCHAR(120)  NOT NULL,
    flavor            VARCHAR(60)   NOT NULL,
    size_g            SMALLINT      NOT NULL,
    selling_price     DECIMAL(10,2) NOT NULL,
    listed_cost_price DECIMAL(10,2) NULL,
    created_at        TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id),
    KEY idx_products_flavor (flavor)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE ingredients (
    ingredient_id   VARCHAR(10)    NOT NULL,
    ingredient_name VARCHAR(120)   NOT NULL,
    unit            ENUM('g','ml') NOT NULL,
    pack_size       DECIMAL(10,2)  NOT NULL,
    pack_price      DECIMAL(10,2)  NOT NULL,
    unit_cost       DECIMAL(12,6)  AS (pack_price / pack_size) STORED,
    PRIMARY KEY (ingredient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE recipe (
    recipe_id     VARCHAR(10)   NOT NULL,
    product_id    VARCHAR(10)   NOT NULL,
    ingredient_id VARCHAR(10)   NOT NULL,
    quantity_used DECIMAL(10,3) NOT NULL,
    PRIMARY KEY (recipe_id),
    UNIQUE KEY uq_recipe_product_ingredient (product_id, ingredient_id),
    KEY idx_recipe_ingredient (ingredient_id),
    CONSTRAINT fk_recipe_product FOREIGN KEY (product_id)
        REFERENCES products (product_id) ON DELETE CASCADE,
    CONSTRAINT fk_recipe_ingredient FOREIGN KEY (ingredient_id)
        REFERENCES ingredients (ingredient_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE suppliers (
    supplier_id     CHAR(5)      NOT NULL,
    supplier_name   VARCHAR(120) NOT NULL,
    phone           VARCHAR(20)  NULL,
    city            VARCHAR(60)  NOT NULL DEFAULT 'Udaipur',
    lead_time_days  TINYINT      NOT NULL DEFAULT 2,
    PRIMARY KEY (supplier_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE delivery_partners (
    partner_id   CHAR(4)      NOT NULL,
    partner_name VARCHAR(120) NOT NULL,
    vehicle_type ENUM('bike','scooter','bicycle','car') NOT NULL DEFAULT 'bike',
    phone        VARCHAR(20)  NULL,
    is_active    BOOLEAN      NOT NULL DEFAULT 1,
    PRIMARY KEY (partner_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE coupons (
    coupon_id     VARCHAR(10)    NOT NULL,
    code          VARCHAR(30)    NOT NULL,
    discount_type ENUM('percent','flat') NOT NULL,
    discount_value DECIMAL(10,2) NOT NULL,
    max_discount  DECIMAL(10,2)  NULL,
    valid_from    DATE           NOT NULL,
    valid_to      DATE           NOT NULL,
    campaign_id   CHAR(6)        NULL,
    PRIMARY KEY (coupon_id),
    UNIQUE KEY uq_coupons_code (code),
    KEY idx_coupons_campaign (campaign_id),
    CONSTRAINT fk_coupons_campaign FOREIGN KEY (campaign_id)
        REFERENCES campaigns (campaign_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE orders (
    order_id          VARCHAR(12)   NOT NULL,
    customer_id       VARCHAR(10)   NOT NULL,
    order_date        DATE          NOT NULL,
    order_ts          DATETIME      NOT NULL,
    channel_id        CHAR(4)       NOT NULL,
    payment_method_id CHAR(4)       NOT NULL,
    campaign_id       CHAR(6)       NULL,
    coupon_id         VARCHAR(10)   NULL,
    delivery_partner_id CHAR(4)     NULL,
    source_device     ENUM('android','ios','web','other') NULL,
    status            ENUM('completed','cancelled','refunded','pending')
                          NOT NULL DEFAULT 'completed',
    fulfillment       ENUM('delivery','pickup') NOT NULL DEFAULT 'delivery',
    discount_amount   DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    delivery_fee      DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    subtotal          DECIMAL(10,2) NOT NULL,
    total_amount      DECIMAL(10,2) NOT NULL,
    data_type         ENUM('actual','synthetic') NOT NULL DEFAULT 'synthetic',
    notes             VARCHAR(255)  NULL,
    created_at        TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (order_id),
    KEY idx_orders_customer (customer_id),
    KEY idx_orders_date (order_date),
    KEY idx_orders_ts (order_ts),
    KEY idx_orders_channel (channel_id),
    KEY idx_orders_payment (payment_method_id),
    KEY idx_orders_campaign (campaign_id),
    KEY idx_orders_coupon (coupon_id),
    KEY idx_orders_partner (delivery_partner_id),
    KEY idx_orders_status (status),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id)
        REFERENCES customers (customer_id) ON DELETE RESTRICT,
    CONSTRAINT fk_orders_date FOREIGN KEY (order_date)
        REFERENCES dim_date (date_key) ON DELETE RESTRICT,
    CONSTRAINT fk_orders_channel FOREIGN KEY (channel_id)
        REFERENCES channels (channel_id) ON DELETE RESTRICT,
    CONSTRAINT fk_orders_payment FOREIGN KEY (payment_method_id)
        REFERENCES payment_methods (payment_method_id) ON DELETE RESTRICT,
    CONSTRAINT fk_orders_campaign FOREIGN KEY (campaign_id)
        REFERENCES campaigns (campaign_id) ON DELETE SET NULL,
    CONSTRAINT fk_orders_coupon FOREIGN KEY (coupon_id)
        REFERENCES coupons (coupon_id) ON DELETE SET NULL,
    CONSTRAINT fk_orders_partner FOREIGN KEY (delivery_partner_id)
        REFERENCES delivery_partners (partner_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE order_items (
    order_item_id VARCHAR(12)   NOT NULL,
    order_id      VARCHAR(12)   NOT NULL,
    product_id    VARCHAR(10)   NOT NULL,
    quantity      SMALLINT      NOT NULL,
    unit_price    DECIMAL(10,2) NOT NULL,
    line_total    DECIMAL(12,2) AS (quantity * unit_price) STORED,
    item_rating   TINYINT       NULL,
    PRIMARY KEY (order_item_id),
    KEY idx_items_order (order_id),
    KEY idx_items_product (product_id),
    CONSTRAINT chk_items_rating CHECK (item_rating IS NULL OR item_rating BETWEEN 1 AND 5),
    CONSTRAINT fk_items_order FOREIGN KEY (order_id)
        REFERENCES orders (order_id) ON DELETE CASCADE,
    CONSTRAINT fk_items_product FOREIGN KEY (product_id)
        REFERENCES products (product_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE reviews (
    review_id   VARCHAR(12)  NOT NULL,
    order_id    VARCHAR(12)  NOT NULL,
    customer_id VARCHAR(10)  NOT NULL,
    rating      TINYINT      NOT NULL,
    review_text VARCHAR(500) NULL,
    review_date DATE         NOT NULL,
    PRIMARY KEY (review_id),
    KEY idx_reviews_order (order_id),
    KEY idx_reviews_customer (customer_id),
    CONSTRAINT chk_reviews_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT fk_reviews_order FOREIGN KEY (order_id)
        REFERENCES orders (order_id) ON DELETE CASCADE,
    CONSTRAINT fk_reviews_customer FOREIGN KEY (customer_id)
        REFERENCES customers (customer_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- Operational / financial extensions
-- ---------------------------------------------------------------------------
CREATE TABLE expenses (
    expense_id   VARCHAR(12)   NOT NULL,
    expense_date DATE          NOT NULL,
    category     ENUM('rent','salaries','marketing','utilities','packaging',
                      'equipment','logistics','misc') NOT NULL,
    amount       DECIMAL(10,2) NOT NULL,
    notes        VARCHAR(255)  NULL,
    PRIMARY KEY (expense_id),
    KEY idx_expenses_date (expense_date),
    KEY idx_expenses_category (category),
    CONSTRAINT fk_expenses_date FOREIGN KEY (expense_date)
        REFERENCES dim_date (date_key) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE ingredient_purchases (
    purchase_id    VARCHAR(12)   NOT NULL,
    purchase_date  DATE          NOT NULL,
    ingredient_id  VARCHAR(10)   NOT NULL,
    supplier_id    CHAR(5)       NOT NULL,
    quantity_packs INT           NOT NULL,
    pack_price     DECIMAL(10,2) NOT NULL,
    total_cost     DECIMAL(12,2) AS (quantity_packs * pack_price) STORED,
    PRIMARY KEY (purchase_id),
    KEY idx_purchases_date (purchase_date),
    KEY idx_purchases_ingredient (ingredient_id),
    KEY idx_purchases_supplier (supplier_id),
    CONSTRAINT fk_purchases_date FOREIGN KEY (purchase_date)
        REFERENCES dim_date (date_key) ON DELETE RESTRICT,
    CONSTRAINT fk_purchases_ingredient FOREIGN KEY (ingredient_id)
        REFERENCES ingredients (ingredient_id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchases_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers (supplier_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE returns (
    return_id     VARCHAR(12)   NOT NULL,
    order_id      VARCHAR(12)   NOT NULL,
    return_date   DATE          NOT NULL,
    reason        ENUM('quality','late_delivery','wrong_item','changed_mind',
                       'damaged','other') NOT NULL,
    refund_amount DECIMAL(10,2) NOT NULL,
    notes         VARCHAR(255)  NULL,
    PRIMARY KEY (return_id),
    KEY idx_returns_order (order_id),
    KEY idx_returns_reason (reason),
    CONSTRAINT fk_returns_order FOREIGN KEY (order_id)
        REFERENCES orders (order_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE sales_forecast (
    forecast_id      VARCHAR(14)   NOT NULL,
    period_month     DATE          NOT NULL,
    product_id       VARCHAR(10)   NOT NULL,
    forecast_units   INT           NOT NULL,
    forecast_revenue DECIMAL(12,2) NOT NULL,
    method           VARCHAR(40)   NOT NULL DEFAULT 'moving_avg_growth',
    PRIMARY KEY (forecast_id),
    UNIQUE KEY uq_forecast_period_product (period_month, product_id),
    KEY idx_forecast_product (product_id),
    CONSTRAINT fk_forecast_product FOREIGN KEY (product_id)
        REFERENCES products (product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
"""

_VIEWS = """
-- ---------------------------------------------------------------------------
-- Analytics views (BI-ready layer)
-- Revenue aggregates count only settled money: status IN ('completed','refunded')
-- ---------------------------------------------------------------------------

-- True cost per product, derived from the bill of materials.
CREATE OR REPLACE VIEW v_product_cost AS
SELECT
    p.product_id,
    p.product_name,
    p.flavor,
    p.size_g,
    p.selling_price,
    p.listed_cost_price,
    ROUND(SUM(r.quantity_used * i.unit_cost), 2)                     AS computed_cost_price,
    ROUND(p.selling_price - SUM(r.quantity_used * i.unit_cost), 2)   AS gross_profit,
    ROUND((p.selling_price - SUM(r.quantity_used * i.unit_cost))
          / NULLIF(p.selling_price, 0) * 100, 2)                     AS margin_pct
FROM products p
JOIN recipe r      ON r.product_id = p.product_id
JOIN ingredients i ON i.ingredient_id = r.ingredient_id
GROUP BY p.product_id, p.product_name, p.flavor, p.size_g,
         p.selling_price, p.listed_cost_price;

-- Profit per order line.
CREATE OR REPLACE VIEW v_order_item_profit AS
SELECT
    oi.order_item_id,
    oi.order_id,
    o.order_date,
    oi.product_id,
    p.flavor,
    oi.quantity,
    oi.unit_price,
    oi.line_total                                        AS revenue,
    ROUND(pc.computed_cost_price * oi.quantity, 2)       AS cost,
    ROUND(oi.line_total - pc.computed_cost_price * oi.quantity, 2) AS profit
FROM order_items oi
JOIN orders o         ON o.order_id = oi.order_id
JOIN products p       ON p.product_id = oi.product_id
JOIN v_product_cost pc ON pc.product_id = oi.product_id;

-- Profit per order (all statuses; filter downstream as needed).
CREATE OR REPLACE VIEW v_order_profit AS
SELECT
    o.order_id,
    o.order_date,
    o.customer_id,
    o.channel_id,
    o.campaign_id,
    o.status,
    o.total_amount,
    o.discount_amount,
    o.delivery_fee,
    ROUND(SUM(oip.revenue), 2)                                   AS gross_revenue,
    ROUND(SUM(oip.cost), 2)                                      AS total_cost,
    ROUND(SUM(oip.revenue) - o.discount_amount - SUM(oip.cost), 2) AS net_profit,
    COUNT(oip.order_item_id)                                     AS item_count
FROM orders o
JOIN v_order_item_profit oip ON oip.order_id = o.order_id
GROUP BY o.order_id, o.order_date, o.customer_id, o.channel_id, o.campaign_id,
         o.status, o.total_amount, o.discount_amount, o.delivery_fee;

-- Recency / Frequency / Monetary per customer (settled orders only).
CREATE OR REPLACE VIEW v_customer_rfm AS
SELECT
    c.customer_id,
    c.customer_name,
    c.city,
    c.acquisition_channel_id,
    MIN(o.order_date)                                            AS first_order_date,
    MAX(o.order_date)                                            AS last_order_date,
    DATEDIFF((SELECT MAX(order_date) FROM orders), MAX(o.order_date)) AS recency_days,
    COUNT(DISTINCT o.order_id)                                   AS frequency,
    ROUND(SUM(o.total_amount), 2)                                AS monetary,
    ROUND(AVG(o.total_amount), 2)                                AS avg_order_value
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
WHERE o.status IN ('completed', 'refunded')
GROUP BY c.customer_id, c.customer_name, c.city, c.acquisition_channel_id;

-- Monthly sales trend.
CREATE OR REPLACE VIEW v_monthly_sales AS
SELECT
    d.`year`,
    d.`month`,
    d.month_name,
    COUNT(DISTINCT op.order_id)      AS orders,
    ROUND(SUM(op.total_amount), 2)   AS revenue,
    ROUND(SUM(op.net_profit), 2)     AS profit,
    ROUND(AVG(op.total_amount), 2)   AS avg_order_value
FROM v_order_profit op
JOIN dim_date d ON d.date_key = op.order_date
WHERE op.status IN ('completed', 'refunded')
GROUP BY d.`year`, d.`month`, d.month_name
ORDER BY d.`year`, d.`month`;

-- Channel performance.
CREATE OR REPLACE VIEW v_channel_performance AS
SELECT
    ch.channel_id,
    ch.channel_name,
    COUNT(DISTINCT op.order_id)    AS orders,
    ROUND(SUM(op.total_amount), 2) AS revenue,
    ROUND(SUM(op.net_profit), 2)   AS profit,
    ROUND(AVG(op.total_amount), 2) AS avg_order_value
FROM channels ch
LEFT JOIN v_order_profit op
       ON op.channel_id = ch.channel_id
      AND op.status IN ('completed', 'refunded')
GROUP BY ch.channel_id, ch.channel_name;

-- Product / flavour performance.
CREATE OR REPLACE VIEW v_product_performance AS
SELECT
    p.product_id,
    p.product_name,
    p.flavor,
    p.size_g,
    SUM(oip.quantity)                                    AS units_sold,
    ROUND(SUM(oip.revenue), 2)                           AS revenue,
    ROUND(SUM(oip.profit), 2)                            AS profit,
    ROUND(SUM(oip.profit) / NULLIF(SUM(oip.revenue), 0) * 100, 2) AS margin_pct
FROM v_order_item_profit oip
JOIN products p ON p.product_id = oip.product_id
JOIN orders o   ON o.order_id = oip.order_id
WHERE o.status IN ('completed', 'refunded')
GROUP BY p.product_id, p.product_name, p.flavor, p.size_g;

-- Campaign performance (LEFT JOIN keeps zero-order campaigns visible).
CREATE OR REPLACE VIEW v_campaign_performance AS
SELECT
    cm.campaign_id,
    cm.campaign_name,
    cm.budget,
    COUNT(DISTINCT op.order_id)                          AS orders,
    ROUND(COALESCE(SUM(op.total_amount), 0), 2)          AS revenue,
    ROUND(COALESCE(SUM(op.net_profit), 0), 2)            AS profit,
    ROUND(COALESCE(SUM(op.total_amount), 0) - cm.budget, 2) AS revenue_minus_budget
FROM campaigns cm
LEFT JOIN v_order_profit op
       ON op.campaign_id = cm.campaign_id
      AND op.status IN ('completed', 'refunded')
GROUP BY cm.campaign_id, cm.campaign_name, cm.budget;

-- Ingredient consumption & spend (settled orders only).
CREATE OR REPLACE VIEW v_ingredient_consumption AS
SELECT
    i.ingredient_id,
    i.ingredient_name,
    i.unit,
    ROUND(SUM(oi.quantity * r.quantity_used), 3)                 AS total_quantity_used,
    ROUND(SUM(oi.quantity * r.quantity_used * i.unit_cost), 2)   AS total_cost
FROM order_items oi
JOIN orders o      ON o.order_id = oi.order_id
JOIN recipe r      ON r.product_id = oi.product_id
JOIN ingredients i ON i.ingredient_id = r.ingredient_id
WHERE o.status IN ('completed', 'refunded')
GROUP BY i.ingredient_id, i.ingredient_name, i.unit;

-- ===========================================================================
-- Advanced analytics views
-- ===========================================================================

-- Customer lifetime value (historical).
CREATE OR REPLACE VIEW v_customer_ltv AS
SELECT
    op.customer_id,
    c.customer_name,
    c.segment_tier,
    c.acquisition_channel_id,
    MIN(op.order_date)                          AS first_order_date,
    MAX(op.order_date)                          AS last_order_date,
    DATEDIFF(MAX(op.order_date), MIN(op.order_date)) AS tenure_days,
    COUNT(DISTINCT op.order_id)                 AS orders,
    ROUND(SUM(op.total_amount), 2)              AS lifetime_revenue,
    ROUND(SUM(op.net_profit), 2)               AS lifetime_profit,
    ROUND(AVG(op.total_amount), 2)             AS avg_order_value
FROM v_order_profit op
JOIN customers c ON c.customer_id = op.customer_id
WHERE op.status IN ('completed', 'refunded')
GROUP BY op.customer_id, c.customer_name, c.segment_tier, c.acquisition_channel_id;

-- RFM scoring + named segments (quintile scores via window functions).
CREATE OR REPLACE VIEW v_rfm_segments AS
SELECT
    customer_id,
    customer_name,
    recency_days,
    frequency,
    monetary,
    r_score,
    f_score,
    m_score,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 THEN 'Champions'
        WHEN f_score >= 4                  THEN 'Loyal'
        WHEN r_score >= 4 AND f_score <= 2 THEN 'New / Promising'
        WHEN r_score = 3                   THEN 'Needs Attention'
        WHEN r_score <= 2 AND f_score >= 3 THEN 'At Risk'
        WHEN r_score <= 2 AND f_score <= 2 THEN 'Hibernating'
        ELSE 'Others'
    END AS segment
FROM (
    SELECT
        r.customer_id,
        r.customer_name,
        r.recency_days,
        r.frequency,
        r.monetary,
        6 - NTILE(5) OVER (ORDER BY r.recency_days)     AS r_score,
        NTILE(5) OVER (ORDER BY r.frequency)            AS f_score,
        NTILE(5) OVER (ORDER BY r.monetary)             AS m_score
    FROM v_customer_rfm r
) t;

-- Overall repeat-purchase summary.
CREATE OR REPLACE VIEW v_customer_repeat AS
SELECT
    COUNT(*)                                                       AS total_customers,
    SUM(CASE WHEN frequency >= 2 THEN 1 ELSE 0 END)               AS repeat_customers,
    ROUND(SUM(CASE WHEN frequency >= 2 THEN 1 ELSE 0 END)
          / COUNT(*) * 100, 2)                                    AS repeat_rate_pct,
    ROUND(AVG(frequency), 2)                                      AS avg_orders_per_customer
FROM v_customer_rfm;

-- Cohort retention: active customers by signup-month cohort and month offset.
CREATE OR REPLACE VIEW v_cohort_retention AS
SELECT
    DATE_FORMAT(c.signup_date, '%Y-%m-01') AS cohort_month,
    TIMESTAMPDIFF(MONTH,
        DATE_FORMAT(c.signup_date, '%Y-%m-01'),
        DATE_FORMAT(o.order_date, '%Y-%m-01'))                    AS months_since_signup,
    COUNT(DISTINCT o.customer_id)                                 AS active_customers
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
             AND o.status IN ('completed', 'refunded')
GROUP BY cohort_month, months_since_signup;

-- Market-basket: products bought together in the same order.
CREATE OR REPLACE VIEW v_product_affinity AS
SELECT
    a.product_id                 AS product_a,
    pa.product_name              AS product_a_name,
    b.product_id                 AS product_b,
    pb.product_name              AS product_b_name,
    COUNT(*)                     AS times_bought_together
FROM order_items a
JOIN order_items b ON a.order_id = b.order_id AND a.product_id < b.product_id
JOIN products pa   ON pa.product_id = a.product_id
JOIN products pb   ON pb.product_id = b.product_id
GROUP BY a.product_id, pa.product_name, b.product_id, pb.product_name;

-- Demand by day of week.
CREATE OR REPLACE VIEW v_sales_by_dow AS
SELECT
    d.day_of_week,
    d.day_name,
    COUNT(DISTINCT o.order_id)      AS orders,
    ROUND(SUM(o.total_amount), 2)   AS revenue,
    ROUND(AVG(o.total_amount), 2)   AS avg_order_value
FROM orders o
JOIN dim_date d ON d.date_key = o.order_date
WHERE o.status IN ('completed', 'refunded')
GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week;

-- Demand by hour of day.
CREATE OR REPLACE VIEW v_sales_by_hour AS
SELECT
    HOUR(o.order_ts)                AS hour_of_day,
    COUNT(*)                        AS orders,
    ROUND(SUM(o.total_amount), 2)   AS revenue,
    ROUND(AVG(o.total_amount), 2)   AS avg_order_value
FROM orders o
WHERE o.status IN ('completed', 'refunded')
GROUP BY HOUR(o.order_ts)
ORDER BY hour_of_day;

-- Discount effectiveness: discounted vs full-price orders.
CREATE OR REPLACE VIEW v_discount_effectiveness AS
SELECT
    CASE WHEN discount_amount > 0 THEN 'discounted' ELSE 'full_price' END AS price_group,
    COUNT(*)                        AS orders,
    ROUND(AVG(total_amount), 2)     AS avg_order_value,
    ROUND(SUM(total_amount), 2)     AS revenue,
    ROUND(AVG(discount_amount), 2)  AS avg_discount
FROM orders
WHERE status IN ('completed', 'refunded')
GROUP BY price_group;

-- Monthly profit & loss (revenue - COGS - operating expenses).
CREATE OR REPLACE VIEW v_pnl_monthly AS
SELECT
    m.ym                                                   AS month,
    m.revenue,
    m.cogs,
    ROUND(m.revenue - m.cogs, 2)                           AS gross_profit,
    COALESCE(e.expenses, 0)                                AS operating_expenses,
    ROUND(m.revenue - m.cogs - COALESCE(e.expenses, 0), 2) AS net_profit
FROM (
    SELECT
        DATE_FORMAT(op.order_date, '%Y-%m-01') AS ym,
        ROUND(SUM(op.total_amount), 2)         AS revenue,
        ROUND(SUM(op.total_cost), 2)           AS cogs
    FROM v_order_profit op
    WHERE op.status IN ('completed', 'refunded')
    GROUP BY ym
) m
LEFT JOIN (
    SELECT DATE_FORMAT(expense_date, '%Y-%m-01') AS ym,
           ROUND(SUM(amount), 2)                 AS expenses
    FROM expenses
    GROUP BY ym
) e ON e.ym = m.ym
ORDER BY m.ym;

-- Forecast vs actual accuracy by month and product.
CREATE OR REPLACE VIEW v_forecast_accuracy AS
SELECT
    f.period_month,
    f.product_id,
    p.product_name,
    f.forecast_units,
    f.forecast_revenue,
    COALESCE(a.actual_units, 0)                              AS actual_units,
    COALESCE(a.actual_revenue, 0)                            AS actual_revenue,
    ROUND(f.forecast_revenue - COALESCE(a.actual_revenue, 0), 2) AS revenue_error,
    ROUND(ABS(f.forecast_revenue - COALESCE(a.actual_revenue, 0))
          / NULLIF(a.actual_revenue, 0) * 100, 2)           AS abs_pct_error
FROM sales_forecast f
JOIN products p ON p.product_id = f.product_id
LEFT JOIN (
    SELECT
        DATE_FORMAT(o.order_date, '%Y-%m-01') AS ym,
        oi.product_id,
        SUM(oi.quantity)          AS actual_units,
        ROUND(SUM(oi.line_total), 2) AS actual_revenue
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    WHERE o.status IN ('completed', 'refunded')
    GROUP BY ym, oi.product_id
) a ON a.ym = DATE_FORMAT(f.period_month, '%Y-%m-01')
   AND a.product_id = f.product_id;

-- Procurement spend by month and ingredient.
CREATE OR REPLACE VIEW v_procurement_spend AS
SELECT
    DATE_FORMAT(ip.purchase_date, '%Y-%m-01') AS month,
    i.ingredient_id,
    i.ingredient_name,
    SUM(ip.quantity_packs)        AS packs_purchased,
    ROUND(SUM(ip.total_cost), 2)  AS spend
FROM ingredient_purchases ip
JOIN ingredients i ON i.ingredient_id = ip.ingredient_id
GROUP BY month, i.ingredient_id, i.ingredient_name
ORDER BY month;

-- Delivery partner performance.
CREATE OR REPLACE VIEW v_delivery_performance AS
SELECT
    dp.partner_id,
    dp.partner_name,
    dp.vehicle_type,
    COUNT(DISTINCT o.order_id)      AS deliveries,
    ROUND(SUM(o.total_amount), 2)   AS revenue,
    ROUND(AVG(rv.rating), 2)        AS avg_review_rating
FROM delivery_partners dp
LEFT JOIN orders o  ON o.delivery_partner_id = dp.partner_id
                   AND o.status IN ('completed', 'refunded')
LEFT JOIN reviews rv ON rv.order_id = o.order_id
GROUP BY dp.partner_id, dp.partner_name, dp.vehicle_type;

-- Returns / refund reason analysis.
CREATE OR REPLACE VIEW v_returns_analysis AS
SELECT
    reason,
    COUNT(*)                       AS returns,
    ROUND(SUM(refund_amount), 2)   AS total_refunded,
    ROUND(AVG(refund_amount), 2)   AS avg_refund
FROM returns
GROUP BY reason
ORDER BY returns DESC;
"""


def tables_ddl() -> str:
    return _HEADER + _TABLES


def views_ddl() -> str:
    return _VIEWS
