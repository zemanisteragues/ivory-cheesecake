# Ivory Analytics Database

A reusable, industry-standard **MySQL 8.0** dataset modelling the *Ivory*
cheesecake business (a D2C home bakery in Udaipur). It is built for
**data-analytics work** — performance measurement, sales/profit analysis,
CRM/cohort analysis and BI dashboards (Power BI, Metabase, etc.).

The real workbook (`Ivory Project (2).xlsx`) is the source of truth for the
product catalogue, ingredients, recipe (bill of materials) and 63 genuine
orders. Everything else is synthesised deterministically to give **3 years** of
realistic history (Jul 2023 – Jun 2026) plus a **6-month forward sales
forecast** (through Dec 2026).

**18 tables, 22 analytics views.**

| Table         | Rows   |
|---------------|--------|
| customers     | 4,000  |
| orders        | 30,000 (63 real, flagged `data_type='actual'`) |
| order_items   | ~38,700|
| reviews       | ~10,500|
| returns       | ~880   |
| expenses      | ~220   |
| ingredient_purchases | ~830 |
| sales_forecast | 234   |
| products / ingredients / recipe (BOM) | 13 / 23 / 132 |
| dim_date      | 1,280 (extends past orders for forecasting) |
| campaigns / coupons | 17 / 21 |
| channels / payment_methods | 5 / 3 |
| suppliers / delivery_partners | 6 / 8 |

## Quick start

```bash
# 1. (optional) regenerate the dump — fully deterministic
python3 -m ivory.scripts.generate_dump --seed 42

# 2. load into MySQL
mysql -uroot -p -e "CREATE DATABASE ivory CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
mysql -uroot -p ivory < ivory/sql/ivory_dump.sql

# or use the helper (creates the DB and runs sanity checks)
MYSQL_PWD=yourpass ./ivory/scripts/verify_load.sh 127.0.0.1 3306 root ivory
```

`ivory/sql/ivory_dump.sql` contains schema + data + views (self-contained,
idempotent). `ivory/sql/schema.sql` is schema-only.

### Regeneration options

```bash
python3 -m ivory.scripts.generate_dump --seed 42 --customers 1500 --orders 10000
python3 -m ivory.scripts.generate_dump --schema-only   # write schema.sql only
python3 -m unittest discover ivory/tests -v             # run the test suite
```

## Data model (ERD)

```mermaid
erDiagram
    channels ||--o{ customers : acquires
    channels ||--o{ orders : via
    channels ||--o{ campaigns : runs
    payment_methods ||--o{ orders : pays
    campaigns ||--o{ orders : attributed
    campaigns ||--o{ coupons : issues
    coupons ||--o{ orders : redeemed
    delivery_partners ||--o{ orders : delivers
    customers ||--o{ orders : places
    orders ||--o{ order_items : contains
    orders ||--o{ returns : refunded_by
    products ||--o{ order_items : sold_as
    products ||--o{ recipe : made_from
    products ||--o{ sales_forecast : forecast_for
    ingredients ||--o{ recipe : used_in
    ingredients ||--o{ ingredient_purchases : procured
    suppliers ||--o{ ingredient_purchases : supplies
    orders ||--o{ reviews : receives
    customers ||--o{ reviews : writes
    dim_date ||--o{ orders : dated
    dim_date ||--o{ expenses : dated
    dim_date ||--o{ ingredient_purchases : dated
```

The join through `products → recipe → ingredients` is the **bill of materials**:
it lets you compute the true ingredient cost of every cheesecake (and therefore
per-order profit) instead of relying on a hardcoded figure.

## Data dictionary

### customers
| Column | Type | Notes |
|---|---|---|
| customer_id (PK) | VARCHAR(10) | `C0001` |
| customer_name | VARCHAR(120) | |
| email, phone | VARCHAR | contact |
| city | VARCHAR(60) | Udaipur |
| locality, pincode | VARCHAR / CHAR(6) | geo granularity |
| acquisition_channel_id (FK) | CHAR(4) | → channels |
| gender | ENUM | male / female / other |
| signup_date | DATE | |
| birthday | DATE | |
| segment_tier | ENUM | new / regular / vip (from order count) |
| marketing_opt_in | BOOLEAN | |
| is_active | BOOLEAN | |

### products
| Column | Type | Notes |
|---|---|---|
| product_id (PK) | VARCHAR(10) | `P001` |
| product_name | VARCHAR(120) | e.g. "Lotus Biscoff Cheesecake 500" |
| flavor | VARCHAR(60) | e.g. "Lotus Biscoff" |
| size_g | SMALLINT | 500 / 700 / 1000 |
| selling_price | DECIMAL(10,2) | list price |
| listed_cost_price | DECIMAL(10,2) | sheet's cost, kept for reconciliation |

### ingredients
| Column | Type | Notes |
|---|---|---|
| ingredient_id (PK) | VARCHAR(10) | `ING001` |
| ingredient_name | VARCHAR(120) | |
| unit | ENUM('g','ml') | |
| pack_size, pack_price | DECIMAL(10,2) | purchase unit |
| unit_cost | DECIMAL(12,6) | **generated** = pack_price / pack_size |

### recipe (bill of materials)
| Column | Type | Notes |
|---|---|---|
| recipe_id (PK) | VARCHAR(10) | `R001` |
| product_id (FK) | VARCHAR(10) | → products |
| ingredient_id (FK) | VARCHAR(10) | → ingredients |
| quantity_used | DECIMAL(10,3) | per one cheesecake |

### orders
| Column | Type | Notes |
|---|---|---|
| order_id (PK) | VARCHAR(12) | `ORD00001` |
| customer_id (FK) | VARCHAR(10) | → customers |
| order_date (FK) | DATE | → dim_date |
| order_ts | DATETIME | includes hour-of-day |
| channel_id / payment_method_id / campaign_id (FK) | | lookups |
| coupon_id (FK) | VARCHAR(10) | → coupons (nullable) |
| delivery_partner_id (FK) | CHAR(4) | → delivery_partners (nullable) |
| source_device | ENUM | android / ios / web / other |
| status | ENUM | completed / cancelled / refunded / pending |
| fulfillment | ENUM | delivery / pickup |
| discount_amount, delivery_fee | DECIMAL(10,2) | |
| subtotal, total_amount | DECIMAL(10,2) | total = subtotal − discount + delivery_fee |
| data_type | ENUM | actual / synthetic |

### order_items
| Column | Type | Notes |
|---|---|---|
| order_item_id (PK) | VARCHAR(12) | `OI000001` |
| order_id (FK) | VARCHAR(12) | → orders |
| product_id (FK) | VARCHAR(10) | → products |
| quantity | SMALLINT | |
| unit_price | DECIMAL(10,2) | |
| line_total | DECIMAL(12,2) | **generated** = quantity × unit_price |
| item_rating | TINYINT | 1–5, nullable (set when order was reviewed) |

### reviews
| Column | Type | Notes |
|---|---|---|
| review_id (PK) | VARCHAR(12) | `REV00001` |
| order_id (FK), customer_id (FK) | | |
| rating | TINYINT | 1–5 (CHECK constraint) |
| review_text | VARCHAR(500) | |
| review_date | DATE | |

### campaigns / dim_date / channels / payment_methods
Lookup + calendar dimensions. `dim_date` carries `year, quarter, month,
month_name, day_of_week, day_name, week_of_year, is_weekend, is_festival,
festival_name` — use it as the Power BI date table.

### coupons
`coupon_id` (PK), `code` (unique), `discount_type` (percent/flat),
`discount_value`, `max_discount`, `valid_from`, `valid_to`, `campaign_id` (FK).

### suppliers / delivery_partners
`suppliers`: id, name, phone, city, `lead_time_days`.
`delivery_partners`: id, name, `vehicle_type` (bike/scooter/bicycle/car), phone,
`is_active`.

### expenses
`expense_id` (PK), `expense_date` (FK → dim_date), `category`
(rent/salaries/marketing/utilities/packaging/equipment/logistics/misc),
`amount`. Powers the monthly P&L.

### ingredient_purchases
`purchase_id` (PK), `purchase_date` (FK), `ingredient_id` (FK), `supplier_id`
(FK), `quantity_packs`, `pack_price`, `total_cost` (**generated**). Procurement
ledger for COGS / inventory analysis.

### returns
`return_id` (PK), `order_id` (FK), `return_date`, `reason`
(quality/late_delivery/wrong_item/changed_mind/damaged/other), `refund_amount`.
Generated for `refunded` orders.

### sales_forecast
`forecast_id` (PK), `period_month`, `product_id` (FK), `forecast_units`,
`forecast_revenue`, `method`. A 3-month moving-average × growth projection,
emitted for a 12-month backtest window **and** 6 future months — compare against
actuals via `v_forecast_accuracy`.

## Analytics views

| View | Purpose |
|---|---|
| `v_product_cost` | BOM-derived cost, gross profit and margin per product |
| `v_order_item_profit` | revenue / cost / profit per order line |
| `v_order_profit` | revenue / cost / net profit per order |
| `v_customer_rfm` | recency, frequency, monetary per customer |
| `v_monthly_sales` | orders, revenue, profit, AOV by month |
| `v_channel_performance` | performance by acquisition/order channel |
| `v_product_performance` | units, revenue, profit, margin by product |
| `v_campaign_performance` | revenue vs budget by campaign |
| `v_ingredient_consumption` | ingredient quantity used & spend |
| `v_customer_ltv` | lifetime revenue/profit, tenure, AOV per customer |
| `v_rfm_segments` | RFM quintile scores + named segments (Champions, Loyal, At Risk…) |
| `v_customer_repeat` | overall repeat-purchase rate summary |
| `v_cohort_retention` | active customers by signup cohort × months since |
| `v_product_affinity` | market-basket: products bought together |
| `v_sales_by_dow` | demand by day of week |
| `v_sales_by_hour` | demand by hour of day |
| `v_discount_effectiveness` | discounted vs full-price orders |
| `v_pnl_monthly` | revenue − COGS − expenses = net profit, by month |
| `v_forecast_accuracy` | forecast vs actual units/revenue + % error |
| `v_procurement_spend` | ingredient purchase spend by month |
| `v_delivery_performance` | deliveries, revenue, avg rating by partner |
| `v_returns_analysis` | returns & refunds by reason |

> **Revenue convention:** aggregate views count only *settled* money —
> `status IN ('completed','refunded')`. Cancelled/pending orders are excluded
> from revenue totals but remain in the tables for funnel/cancellation analysis.

## Sample queries

```sql
-- Monthly revenue & profit trend
SELECT year, month_name, orders, revenue, profit, avg_order_value
FROM v_monthly_sales ORDER BY year, month;

-- Top products by profit
SELECT product_name, units_sold, revenue, profit, margin_pct
FROM v_product_performance ORDER BY profit DESC LIMIT 10;

-- RFM segmentation (simple quartile-style buckets)
SELECT
  CASE WHEN recency_days <= 30 THEN 'Active'
       WHEN recency_days <= 90 THEN 'Cooling'
       ELSE 'At risk' END           AS recency_bucket,
  COUNT(*)                          AS customers,
  ROUND(AVG(monetary), 0)          AS avg_spend
FROM v_customer_rfm
GROUP BY recency_bucket ORDER BY avg_spend DESC;

-- Channel effectiveness
SELECT channel_name, orders, revenue, profit,
       ROUND(profit / NULLIF(revenue,0) * 100, 1) AS margin_pct
FROM v_channel_performance ORDER BY revenue DESC;

-- Ingredient spend (procurement planning)
SELECT ingredient_name, total_quantity_used, total_cost
FROM v_ingredient_consumption ORDER BY total_cost DESC LIMIT 10;

-- New-customer cohorts by signup month
SELECT DATE_FORMAT(signup_date, '%Y-%m') AS cohort, COUNT(*) AS new_customers
FROM customers GROUP BY cohort ORDER BY cohort;

-- Listed vs BOM-computed cost (data-quality check)
SELECT product_name, listed_cost_price, computed_cost_price,
       ROUND(computed_cost_price - listed_cost_price, 2) AS delta
FROM v_product_cost ORDER BY ABS(computed_cost_price - listed_cost_price) DESC;

-- Seasonality: revenue on festival days vs normal days
SELECT d.is_festival, COUNT(DISTINCT o.order_id) AS orders,
       ROUND(SUM(o.total_amount), 0) AS revenue
FROM orders o JOIN dim_date d ON d.date_key = o.order_date
WHERE o.status IN ('completed','refunded')
GROUP BY d.is_festival;

-- Named RFM segments (size of each)
SELECT segment, COUNT(*) AS customers, ROUND(AVG(monetary),0) AS avg_spend
FROM v_rfm_segments GROUP BY segment ORDER BY customers DESC;

-- Monthly Profit & Loss
SELECT month, revenue, cogs, gross_profit, operating_expenses, net_profit
FROM v_pnl_monthly ORDER BY month;

-- Forecast accuracy (historical backtest)
SELECT period_month, product_name, forecast_revenue, actual_revenue, abs_pct_error
FROM v_forecast_accuracy
WHERE actual_revenue > 0 ORDER BY period_month DESC, abs_pct_error DESC LIMIT 20;

-- Market basket: what sells with what
SELECT product_a_name, product_b_name, times_bought_together
FROM v_product_affinity ORDER BY times_bought_together DESC LIMIT 15;

-- Cohort retention triangle (pivot in Power BI)
SELECT cohort_month, months_since_signup, active_customers
FROM v_cohort_retention ORDER BY cohort_month, months_since_signup;

-- Day-of-week & hour-of-day demand
SELECT * FROM v_sales_by_dow;
SELECT * FROM v_sales_by_hour;

-- Return reasons
SELECT * FROM v_returns_analysis;
```

## Project layout

```
ivory/
├── README.md
├── sql/
│   ├── schema.sql        # DDL only (tables + views)
│   └── ivory_dump.sql    # schema + data + views (main artifact)
├── scripts/
│   ├── source_data.py    # extract real data from the xlsx
│   ├── schema.py         # MySQL DDL + analytics views
│   ├── model.py          # dataset generation + validation
│   ├── generate_dump.py  # CLI entrypoint
│   └── verify_load.sh    # load + sanity-check helper
└── tests/
    └── test_generator.py # unittest suite (stdlib only)
```

Design & plan docs: `docs/superpowers/specs/2026-07-16-ivory-analytics-db-design.md`
and `docs/superpowers/plans/2026-07-16-ivory-analytics-db.md`.
