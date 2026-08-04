"""CLI entrypoint: read the workbook, build the dataset, validate it and emit
the MySQL schema + full dump.

Usage:
    python3 -m ivory.scripts.generate_dump [--seed 42] [--out ivory/sql/ivory_dump.sql]
    python3 ivory/scripts/generate_dump.py --schema-only
"""

from __future__ import annotations

import argparse
import os
from datetime import date, datetime

from .model import Dataset, build_dataset, validate
from .schema import tables_ddl, views_ddl
from .source_data import read_source

_BATCH = 500

# Column order per table (generated columns are intentionally omitted).
# Tables are listed in FK-safe insertion order.
TABLE_SPECS: list[tuple[str, str, list[str]]] = [
    ("channels", "channels", ["channel_id", "channel_name"]),
    ("payment_methods", "payment_methods", ["payment_method_id", "method_name"]),
    ("dim_date", "dim_date", [
        "date_key", "year", "quarter", "month", "month_name", "day",
        "day_of_week", "day_name", "week_of_year", "is_weekend", "is_festival",
        "festival_name",
    ]),
    ("suppliers", "suppliers", [
        "supplier_id", "supplier_name", "phone", "city", "lead_time_days",
    ]),
    ("delivery_partners", "delivery_partners", [
        "partner_id", "partner_name", "vehicle_type", "phone", "is_active",
    ]),
    ("campaigns", "campaigns", [
        "campaign_id", "campaign_name", "channel_id", "start_date", "end_date",
        "budget", "objective",
    ]),
    ("coupons", "coupons", [
        "coupon_id", "code", "discount_type", "discount_value", "max_discount",
        "valid_from", "valid_to", "campaign_id",
    ]),
    ("customers", "customers", [
        "customer_id", "customer_name", "email", "phone", "city", "locality",
        "pincode", "acquisition_channel_id", "gender", "signup_date", "birthday",
        "segment_tier", "marketing_opt_in", "is_active",
    ]),
    ("products", "products", [
        "product_id", "product_name", "flavor", "size_g", "selling_price",
        "listed_cost_price",
    ]),
    ("ingredients", "ingredients", [
        "ingredient_id", "ingredient_name", "unit", "pack_size", "pack_price",
    ]),
    ("recipe", "recipe", ["recipe_id", "product_id", "ingredient_id", "quantity_used"]),
    ("orders", "orders", [
        "order_id", "customer_id", "order_date", "order_ts", "channel_id",
        "payment_method_id", "campaign_id", "coupon_id", "delivery_partner_id",
        "source_device", "status", "fulfillment", "discount_amount",
        "delivery_fee", "subtotal", "total_amount", "data_type", "notes",
    ]),
    ("order_items", "order_items", [
        "order_item_id", "order_id", "product_id", "quantity", "unit_price",
        "item_rating",
    ]),
    ("reviews", "reviews", [
        "review_id", "order_id", "customer_id", "rating", "review_text", "review_date",
    ]),
    ("expenses", "expenses", [
        "expense_id", "expense_date", "category", "amount", "notes",
    ]),
    ("ingredient_purchases", "ingredient_purchases", [
        "purchase_id", "purchase_date", "ingredient_id", "supplier_id",
        "quantity_packs", "pack_price",
    ]),
    ("returns", "returns", [
        "return_id", "order_id", "return_date", "reason", "refund_amount", "notes",
    ]),
    ("sales_forecast", "sales_forecast", [
        "forecast_id", "period_month", "product_id", "forecast_units",
        "forecast_revenue", "method",
    ]),
]

# dataset attribute name for each table (attr == table name here)
ATTR = {name: attr for name, attr, _ in TABLE_SPECS}


def _sql_value(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        s = f"{v:.4f}".rstrip("0").rstrip(".")
        return s if s else "0"
    if isinstance(v, datetime):
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(v, date):
        return "'" + v.strftime("%Y-%m-%d") + "'"
    # string
    s = str(v).replace("\\", "\\\\").replace("'", "\\'")
    return "'" + s + "'"


def _emit_table(table: str, columns: list[str], rows: list[dict]) -> str:
    if not rows:
        return f"-- (no rows for {table})\n"
    col_list = ", ".join(f"`{c}`" for c in columns)
    out = [f"-- {table}: {len(rows)} rows"]
    for i in range(0, len(rows), _BATCH):
        chunk = rows[i:i + _BATCH]
        values = ",\n".join(
            "(" + ", ".join(_sql_value(r.get(c)) for c in columns) + ")"
            for r in chunk
        )
        out.append(f"INSERT INTO `{table}` ({col_list}) VALUES\n{values};")
    return "\n".join(out) + "\n"


def emit_sql(ds: Dataset) -> str:
    parts = [
        "-- ---------------------------------------------------------------------------",
        "-- Data",
        "-- ---------------------------------------------------------------------------",
        "SET FOREIGN_KEY_CHECKS = 0;",
        "SET UNIQUE_CHECKS = 0;",
        "START TRANSACTION;",
        "",
    ]
    for table, attr, columns in TABLE_SPECS:
        rows = getattr(ds, ATTR[attr])
        parts.append(_emit_table(table, columns, rows))
    parts += [
        "COMMIT;",
        "SET UNIQUE_CHECKS = 1;",
        "SET FOREIGN_KEY_CHECKS = 1;",
        "",
    ]
    return "\n".join(parts)


def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv: list[str] | None = None) -> int:
    root = _repo_root()
    ap = argparse.ArgumentParser(description="Generate the Ivory MySQL dump.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--customers", type=int, default=4000)
    ap.add_argument("--orders", type=int, default=30000)
    ap.add_argument("--xlsx", default=os.path.join(root, "Ivory Project (2).xlsx"))
    ap.add_argument("--out", default=os.path.join(root, "ivory", "sql", "ivory_dump.sql"))
    ap.add_argument("--schema-out", default=os.path.join(root, "ivory", "sql", "schema.sql"))
    ap.add_argument("--database", default="ivory",
                    help="database name created/used by the dump (empty to skip)")
    ap.add_argument("--schema-only", action="store_true")
    args = ap.parse_args(argv)

    # Self-contained header so the dump loads with a single command:
    #   mysql -u root -p < ivory_dump.sql
    db_header = ""
    if args.database:
        db_header = (
            f"-- Ivory Analytics Database — full dump\n"
            f"-- Load with: mysql -u <user> -p < {os.path.basename(args.out)}\n"
            f"CREATE DATABASE IF NOT EXISTS `{args.database}` "
            f"CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;\n"
            f"USE `{args.database}`;\n\n"
        )

    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    schema_sql = tables_ddl() + "\n" + views_ddl()
    with open(args.schema_out, "w", encoding="utf-8") as fh:
        fh.write(schema_sql)
    print(f"wrote {args.schema_out}")

    if args.schema_only:
        return 0

    source = read_source(args.xlsx)
    ds = build_dataset(
        source, seed=args.seed, n_customers=args.customers, n_orders=args.orders
    )
    validate(ds)

    dump = (
        db_header
        + tables_ddl()
        + "\n"
        + emit_sql(ds)
        + "\n"
        + views_ddl()
    )
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(dump)

    counts = {t: len(getattr(ds, ATTR[a])) for t, a, _ in TABLE_SPECS}
    print(f"wrote {args.out}")
    print("row counts:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
