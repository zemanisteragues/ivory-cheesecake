"""Unit tests for the Ivory dataset generator (stdlib ``unittest`` only)."""

from __future__ import annotations

import os
import unittest
from datetime import date

from ivory.scripts.generate_dump import _sql_value, emit_sql
from ivory.scripts.model import build_dataset, validate
from ivory.scripts.schema import tables_ddl, views_ddl
from ivory.scripts.source_data import read_source

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
XLSX = os.path.join(REPO_ROOT, "Ivory Project (2).xlsx")


class TestSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = read_source(XLSX)

    def test_source_counts(self):
        self.assertEqual(len(self.src.products), 13)
        self.assertEqual(len(self.src.ingredients), 23)
        self.assertEqual(len(self.src.recipe), 132)
        self.assertEqual(len(self.src.orders), 63)
        self.assertEqual(len(self.src.customers), 55)

    def test_orders_map_to_real_products(self):
        product_ids = {p["product_id"] for p in self.src.products}
        for o in self.src.orders:
            self.assertIn(o["product_id"], product_ids)

    def test_recipe_references_exist(self):
        product_ids = {p["product_id"] for p in self.src.products}
        ingredient_ids = {i["ingredient_id"] for i in self.src.ingredients}
        for r in self.src.recipe:
            self.assertIn(r["product_id"], product_ids)
            self.assertIn(r["ingredient_id"], ingredient_ids)

    def test_excel_date_conversion(self):
        first = next(o for o in self.src.orders if o["order_id"] == "ORD0001")
        self.assertEqual(first["order_date"], date(2026, 3, 5))

    def test_flavor_derivation(self):
        p1 = self.src.product_by_id()["P001"]
        self.assertEqual(p1["flavor"], "Lotus Biscoff")
        self.assertEqual(p1["size_g"], 500)


class TestDDL(unittest.TestCase):
    def test_tables_present(self):
        ddl = tables_ddl()
        for t in (
            "channels", "payment_methods", "dim_date", "campaigns", "customers",
            "products", "ingredients", "recipe", "orders", "order_items", "reviews",
            "suppliers", "delivery_partners", "coupons", "expenses",
            "ingredient_purchases", "returns", "sales_forecast",
        ):
            self.assertIn(f"CREATE TABLE {t} (", ddl)
        self.assertIn("FOREIGN KEY", ddl)
        self.assertIn("AS (pack_price / pack_size) STORED", ddl)
        self.assertIn("AS (quantity * unit_price) STORED", ddl)
        self.assertIn("AS (quantity_packs * pack_price) STORED", ddl)

    def test_views_present(self):
        ddl = views_ddl()
        for v in (
            "v_product_cost", "v_order_item_profit", "v_order_profit",
            "v_customer_rfm", "v_monthly_sales", "v_channel_performance",
            "v_product_performance", "v_campaign_performance",
            "v_ingredient_consumption", "v_customer_ltv", "v_rfm_segments",
            "v_customer_repeat", "v_cohort_retention", "v_product_affinity",
            "v_sales_by_dow", "v_sales_by_hour", "v_discount_effectiveness",
            "v_pnl_monthly", "v_forecast_accuracy", "v_procurement_spend",
            "v_delivery_performance", "v_returns_analysis",
        ):
            self.assertIn(f"CREATE OR REPLACE VIEW {v} AS", ddl)


SIZE = dict(n_customers=1000, n_orders=5000)


class TestDataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = read_source(XLSX)
        cls.ds = build_dataset(cls.src, seed=42, **SIZE)

    def test_shape(self):
        self.assertGreaterEqual(len(self.ds.customers), 1000)
        self.assertGreaterEqual(len(self.ds.orders), 5000)
        self.assertGreaterEqual(len(self.ds.order_items), len(self.ds.orders))

    def test_new_entities_present(self):
        self.assertEqual(len(self.ds.suppliers), 6)
        self.assertEqual(len(self.ds.delivery_partners), 8)
        self.assertGreater(len(self.ds.coupons), 0)
        self.assertGreater(len(self.ds.expenses), 0)
        self.assertGreater(len(self.ds.ingredient_purchases), 0)
        self.assertGreater(len(self.ds.sales_forecast), 0)
        # returns exist for refunded orders
        refunded = [o for o in self.ds.orders if o["status"] == "refunded"]
        self.assertEqual(len(self.ds.returns), len(refunded))

    def test_forecast_has_future_periods(self):
        future = [f for f in self.ds.sales_forecast if f["period_month"] > date(2026, 6, 1)]
        self.assertGreater(len(future), 0)

    def test_segment_tiers_assigned(self):
        tiers = {c["segment_tier"] for c in self.ds.customers}
        self.assertTrue(tiers.issubset({"new", "regular", "vip"}))

    def test_real_orders_preserved(self):
        actual = [o for o in self.ds.orders if o["data_type"] == "actual"]
        self.assertEqual(len(actual), 63)

    def test_dates_within_range(self):
        lo, hi = date(2023, 7, 1), date(2026, 6, 30)
        for o in self.ds.orders:
            self.assertTrue(lo <= o["order_date"] <= hi)

    def test_validate_passes(self):
        validate(self.ds)  # should not raise

    def test_deterministic(self):
        ds2 = build_dataset(self.src, seed=42, **SIZE)
        self.assertEqual(
            [o["order_id"] for o in self.ds.orders][:50],
            [o["order_id"] for o in ds2.orders][:50],
        )
        self.assertEqual(len(self.ds.orders), len(ds2.orders))

    def test_validate_catches_orphan(self):
        ds2 = build_dataset(self.src, seed=7, **SIZE)
        ds2.orders[0]["customer_id"] = "C9999999"
        with self.assertRaises(AssertionError):
            validate(ds2)

    def test_financial_consistency(self):
        subtotal = {}
        for it in self.ds.order_items:
            subtotal[it["order_id"]] = round(
                subtotal.get(it["order_id"], 0.0) + it["quantity"] * it["unit_price"], 2
            )
        for o in self.ds.orders:
            self.assertAlmostEqual(o["subtotal"], subtotal[o["order_id"]], places=2)
            self.assertAlmostEqual(
                o["total_amount"],
                round(o["subtotal"] - o["discount_amount"] + o["delivery_fee"], 2),
                places=2,
            )


class TestEmit(unittest.TestCase):
    def test_sql_value_escaping(self):
        self.assertEqual(_sql_value(None), "NULL")
        self.assertEqual(_sql_value(5), "5")
        self.assertEqual(_sql_value(849.0), "849")
        self.assertEqual(_sql_value(0.3), "0.3")
        self.assertEqual(_sql_value("O'Brien"), "'O\\'Brien'")
        self.assertEqual(_sql_value(date(2026, 3, 5)), "'2026-03-05'")

    def test_emit_contains_all_tables(self):
        src = read_source(XLSX)
        ds = build_dataset(src, seed=1, n_customers=120, n_orders=600)
        sql = emit_sql(ds)
        for t in (
            "channels", "customers", "products", "orders", "order_items",
            "reviews", "suppliers", "delivery_partners", "coupons", "expenses",
            "ingredient_purchases", "returns", "sales_forecast",
        ):
            self.assertIn(f"INSERT INTO `{t}`", sql)
        # generated columns must NOT be inserted
        self.assertNotIn("`unit_cost`", sql)
        self.assertNotIn("`line_total`", sql)
        self.assertNotIn("`total_cost`", sql)


if __name__ == "__main__":
    unittest.main()
