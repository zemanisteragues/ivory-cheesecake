"""One-off: recompute sales_forecast directly from the live DB actuals.

The original dump had future-month forecasts decay to 0 (each month only
referenced actuals). This reproduces model.py's chaining logic (3-month moving
average x 1.03 growth, future months chaining on prior forecasts) by reading
actuals from the database and UPDATE-ing the forecast rows. Uses the mysql CLI
so no Python driver is needed.

Usage: MYSQL_PWD=pass python3 ivory/scripts/fix_forecast.py
"""

from __future__ import annotations

import os
import subprocess
from datetime import date


def _add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def q(sql: str) -> list[list[str]]:
    cmd = ["mysql", f"-h{os.environ.get('DB_HOST', '127.0.0.1')}",
           f"-P{os.environ.get('DB_PORT', '3306')}",
           f"-u{os.environ.get('DB_USER', 'root')}", "--protocol=TCP", "-N", "-B",
           "-e", sql, os.environ.get("DB_NAME", "ivory")]
    res = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy())
    if res.returncode != 0:
        raise RuntimeError(res.stderr)
    out = res.stdout.rstrip("\n")
    return [ln.split("\t") for ln in out.split("\n")] if out else []


def main() -> int:
    prices = {pid: float(p) for pid, p in q("SELECT product_id, selling_price FROM products")}
    actual: dict[tuple[date, str], float] = {}
    for ym, pid, units in q(
        "SELECT DATE_FORMAT(o.order_date,'%Y-%m-01'), oi.product_id, SUM(oi.quantity) "
        "FROM order_items oi JOIN orders o ON o.order_id = oi.order_id "
        "WHERE o.status IN ('completed','refunded') GROUP BY 1, 2"
    ):
        y, m, _ = ym.split("-")
        actual[(date(int(y), int(m), 1), pid)] = float(units)

    max_ym = q("SELECT DATE_FORMAT(MAX(order_date),'%Y-%m-01') FROM orders")[0][0]
    y, m, _ = max_ym.split("-")
    end_month = date(int(y), int(m), 1)
    periods = [_add_months(end_month, -k) for k in range(11, -1, -1)]
    periods += [_add_months(end_month, k) for k in range(1, 7)]

    known = dict(actual)
    updates = []
    for period in periods:
        for pid in prices:
            prev = [known.get((_add_months(period, -k), pid), 0) for k in (1, 2, 3)]
            base = sum(prev) / 3.0 if any(prev) else 0.0
            units = int(round(base * 1.03))
            known.setdefault((period, pid), units)
            revenue = round(units * prices[pid], 2)
            updates.append(
                f"UPDATE sales_forecast SET forecast_units={units}, "
                f"forecast_revenue={revenue} WHERE period_month='{period.isoformat()}' "
                f"AND product_id='{pid}';"
            )

    script = "SET autocommit=0;\nSTART TRANSACTION;\n" + "\n".join(updates) + "\nCOMMIT;\n"
    cmd = ["mysql", f"-h{os.environ.get('DB_HOST', '127.0.0.1')}",
           f"-P{os.environ.get('DB_PORT', '3306')}",
           f"-u{os.environ.get('DB_USER', 'root')}", "--protocol=TCP",
           os.environ.get("DB_NAME", "ivory")]
    res = subprocess.run(cmd, input=script, capture_output=True, text=True, env=os.environ.copy())
    if res.returncode != 0:
        raise RuntimeError(res.stderr)
    print(f"updated {len(updates)} forecast rows across {len(periods)} months")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
