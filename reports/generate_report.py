"""Generate a self-contained executive HTML report from the Ivory database.

Queries the MySQL database through the ``mysql`` CLI (no Python DB driver
required) and renders a single, offline, print-to-PDF-ready HTML file with KPI
cards, inline-SVG charts and summary tables — aimed at a CEO/CFO audience.

Usage:
    MYSQL_PWD=yourpass python3 -m ivory.reports.generate_report \
        --host 127.0.0.1 --port 3306 --user root --database ivory

Output: ivory/reports/ivory_executive_report.html
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import subprocess

from ivory.reports import charts


# ---------------------------------------------------------------------------
# Database access via the mysql CLI
# ---------------------------------------------------------------------------
def run_query(sql: str, conn: dict) -> list[dict]:
    cmd = [
        "mysql", f"-h{conn['host']}", f"-P{conn['port']}", f"-u{conn['user']}",
        "--protocol=TCP", "-B", "-e", sql, conn["database"],
    ]
    env = os.environ.copy()
    if conn.get("password") is not None:
        env["MYSQL_PWD"] = conn["password"]
    res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if res.returncode != 0:
        raise RuntimeError(f"query failed:\n{sql}\n{res.stderr}")
    out = res.stdout.rstrip("\n")
    if not out:
        return []
    lines = out.split("\n")
    header = lines[0].split("\t")
    return [dict(zip(header, ln.split("\t"))) for ln in lines[1:]]


def num(v):
    if v is None or v == "NULL" or v == "":
        return None
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except ValueError:
        return v


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def money_short(v) -> str:
    v = float(v or 0)
    sign = "-" if v < 0 else ""
    v = abs(v)
    if v >= 1e7:
        return f"{sign}\u20b9{v / 1e7:.2f} Cr"
    if v >= 1e5:
        return f"{sign}\u20b9{v / 1e5:.2f} L"
    return f"{sign}\u20b9{v:,.0f}"


def money_full(v) -> str:
    return f"\u20b9{float(v or 0):,.0f}"


def esc(s) -> str:
    return html.escape(str(s))


# ---------------------------------------------------------------------------
# Data collection
# ---------------------------------------------------------------------------
def collect(conn: dict) -> dict:
    d: dict = {}
    pnl_tot = run_query(
        "SELECT ROUND(SUM(revenue),2) revenue, ROUND(SUM(cogs),2) cogs, "
        "ROUND(SUM(gross_profit),2) gross_profit, ROUND(SUM(operating_expenses),2) opex, "
        "ROUND(SUM(net_profit),2) net_profit FROM v_pnl_monthly", conn)[0]
    orders = run_query(
        "SELECT COUNT(*) c, ROUND(AVG(total_amount),2) aov FROM orders "
        "WHERE status IN ('completed','refunded')", conn)[0]
    active = run_query(
        "SELECT COUNT(DISTINCT customer_id) c FROM orders "
        "WHERE status IN ('completed','refunded')", conn)[0]
    repeat = run_query(
        "SELECT repeat_rate_pct, avg_orders_per_customer FROM v_customer_repeat", conn)[0]
    rets = run_query(
        "SELECT COUNT(*) c, ROUND(SUM(refund_amount),2) amt FROM returns", conn)[0]
    period = run_query("SELECT MIN(order_date) mn, MAX(order_date) mx FROM orders", conn)[0]
    total_cust = run_query("SELECT COUNT(*) c FROM customers", conn)[0]

    revenue = float(pnl_tot["revenue"] or 0)
    d["kpi"] = {
        "revenue": revenue,
        "net_profit": float(pnl_tot["net_profit"] or 0),
        "gross_profit": float(pnl_tot["gross_profit"] or 0),
        "cogs": float(pnl_tot["cogs"] or 0),
        "opex": float(pnl_tot["opex"] or 0),
        "gross_margin": (float(pnl_tot["gross_profit"] or 0) / revenue * 100) if revenue else 0,
        "net_margin": (float(pnl_tot["net_profit"] or 0) / revenue * 100) if revenue else 0,
        "orders": int(float(orders["c"])),
        "aov": float(orders["aov"] or 0),
        "active_customers": int(float(active["c"])),
        "total_customers": int(float(total_cust["c"])),
        "repeat_rate": float(repeat["repeat_rate_pct"] or 0),
        "returns": int(float(rets["c"] or 0)),
        "refund_amount": float(rets["amt"] or 0),
    }
    d["period"] = (period["mn"], period["mx"])

    d["monthly"] = run_query(
        "SELECT month, revenue, cogs, gross_profit, operating_expenses, net_profit "
        "FROM v_pnl_monthly ORDER BY month", conn)
    d["top_products"] = run_query(
        "SELECT product_name, profit, revenue FROM v_product_performance "
        "ORDER BY profit DESC LIMIT 8", conn)
    d["channels"] = run_query(
        "SELECT channel_name, revenue FROM v_channel_performance ORDER BY revenue DESC", conn)
    d["segments"] = run_query(
        "SELECT segment, COUNT(*) customers FROM v_rfm_segments GROUP BY segment "
        "ORDER BY customers DESC", conn)
    d["dow"] = run_query(
        "SELECT day_name, revenue FROM v_sales_by_dow ORDER BY day_of_week", conn)
    d["returns_reason"] = run_query(
        "SELECT reason, returns, total_refunded FROM v_returns_analysis ORDER BY returns DESC", conn)
    d["forecast"] = run_query(
        "SELECT DATE_FORMAT(period_month,'%Y-%m-01') m, ROUND(SUM(forecast_revenue),2) rev "
        "FROM sales_forecast GROUP BY m ORDER BY m", conn)
    return d


# ---------------------------------------------------------------------------
# HTML assembly
# ---------------------------------------------------------------------------
def kpi_card(label: str, value: str, sub: str = "", tone: str = "") -> str:
    return (f'<div class="kpi {tone}"><div class="kpi-label">{esc(label)}</div>'
            f'<div class="kpi-value">{esc(value)}</div>'
            f'<div class="kpi-sub">{esc(sub)}</div></div>')


def section(title: str, body: str, subtitle: str = "") -> str:
    sub = f'<p class="section-sub">{esc(subtitle)}</p>' if subtitle else ""
    return f'<section class="card"><h2>{esc(title)}</h2>{sub}{body}</section>'


def build_html(d: dict) -> str:
    k = d["kpi"]
    gen = dt.datetime.now().strftime("%d %b %Y, %H:%M")
    p0, p1 = d["period"]

    # KPI cards
    cards = "".join([
        kpi_card("Total Revenue", money_short(k["revenue"]), "settled orders"),
        kpi_card("Net Profit", money_short(k["net_profit"]),
                 f"{k['net_margin']:.1f}% net margin", "good"),
        kpi_card("Gross Margin", f"{k['gross_margin']:.1f}%",
                 f"COGS {money_short(k['cogs'])}"),
        kpi_card("Operating Expenses", money_short(k["opex"]), "rent, salaries, marketing"),
        kpi_card("Orders", f"{k['orders']:,}", f"AOV {money_full(k['aov'])}"),
        kpi_card("Active Customers", f"{k['active_customers']:,}",
                 f"of {k['total_customers']:,} total"),
        kpi_card("Repeat Rate", f"{k['repeat_rate']:.0f}%", "customers with 2+ orders"),
        kpi_card("Returns", f"{k['returns']:,}", money_short(k['refund_amount']) + " refunded", "bad"),
    ])

    # Revenue & profit trend
    months = [r["month"][:7] for r in d["monthly"]]
    rev_series = [float(r["revenue"] or 0) for r in d["monthly"]]
    prof_series = [float(r["net_profit"] or 0) for r in d["monthly"]]
    trend = charts.line_chart(
        [("Revenue", rev_series), ("Net Profit", prof_series)],
        months, fmt=money_short)

    # P&L table (last 12 months)
    last12 = d["monthly"][-12:]
    pnl_rows = "".join(
        f"<tr><td>{esc(r['month'][:7])}</td><td class='r'>{money_full(r['revenue'])}</td>"
        f"<td class='r'>{money_full(r['cogs'])}</td>"
        f"<td class='r'>{money_full(r['gross_profit'])}</td>"
        f"<td class='r'>{money_full(r['operating_expenses'])}</td>"
        f"<td class='r strong'>{money_full(r['net_profit'])}</td></tr>"
        for r in last12)
    pnl_table = (
        "<table><thead><tr><th>Month</th><th class='r'>Revenue</th><th class='r'>COGS</th>"
        "<th class='r'>Gross Profit</th><th class='r'>Op. Expenses</th>"
        "<th class='r'>Net Profit</th></tr></thead><tbody>" + pnl_rows + "</tbody></table>")

    # Top products
    top = charts.hbar_chart(
        [(r["product_name"], float(r["profit"] or 0)) for r in d["top_products"]],
        fmt=money_short)

    # Channels donut
    chan = charts.donut_chart(
        [(r["channel_name"], float(r["revenue"] or 0)) for r in d["channels"]],
        fmt=money_short)

    # RFM segments
    seg = charts.vbar_chart(
        [(r["segment"], int(float(r["customers"]))) for r in d["segments"]],
        fmt=lambda v: f"{v:,.0f}", color=None)

    # Day of week
    dow = charts.vbar_chart(
        [(r["day_name"][:3], float(r["revenue"] or 0)) for r in d["dow"]],
        fmt=money_short, color=charts.GOLD)

    # Forecast vs actual (align on forecast month range)
    actual_by_month = {r["month"]: float(r["revenue"] or 0) for r in d["monthly"]}
    fc_months = [r["m"] for r in d["forecast"]]
    fc_labels = [m[:7] for m in fc_months]
    fc_series = [float(r["rev"] or 0) for r in d["forecast"]]
    act_series = [actual_by_month.get(m) for m in fc_months]
    forecast_chart = charts.line_chart(
        [("Actual", act_series), ("Forecast", fc_series)],
        fc_labels, fmt=money_short)

    # Returns table
    ret_rows = "".join(
        f"<tr><td>{esc(r['reason'].replace('_',' ').title())}</td>"
        f"<td class='r'>{int(float(r['returns'])):,}</td>"
        f"<td class='r'>{money_full(r['total_refunded'])}</td></tr>"
        for r in d["returns_reason"])
    ret_table = ("<table><thead><tr><th>Reason</th><th class='r'>Returns</th>"
                 "<th class='r'>Refunded</th></tr></thead><tbody>" + ret_rows + "</tbody></table>")

    body = "\n".join([
        f'<div class="kpi-grid">{cards}</div>',
        section("Revenue & Net Profit Trend", f'<div class="chart">{trend}</div>',
                "Monthly settled revenue vs. net profit across the reporting period"),
        section("Profit & Loss (last 12 months)", pnl_table,
                "Revenue less cost of goods sold and operating expenses"),
        '<div class="two-col">'
        + section("Top Products by Profit", f'<div class="chart">{top}</div>')
        + section("Revenue by Channel", f'<div class="chart">{chan}</div>')
        + "</div>",
        '<div class="two-col">'
        + section("Customer Segments (RFM)", f'<div class="chart">{seg}</div>',
                  "Champions, Loyal, At-Risk and more")
        + section("Revenue by Day of Week", f'<div class="chart">{dow}</div>')
        + "</div>",
        section("Sales Forecast vs. Actual", f'<div class="chart">{forecast_chart}</div>',
                "6-month forward projection (moving-average x growth) with historical backtest"),
        section("Returns & Refunds by Reason", ret_table),
    ])

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ivory — Executive Business Report</title>
<style>
  :root {{ --ink:#2B2118; --gold:#C8A24B; --green:#2E7D62; --red:#C0503F;
           --muted:#8A7F72; --line:#E7E0D5; --bg:#FBF8F2; --card:#FFFFFF; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink);
          font-family:'Segoe UI',Helvetica,Arial,sans-serif; line-height:1.5; }}
  .wrap {{ max-width:1000px; margin:0 auto; padding:32px 24px 64px; }}
  header.top {{ display:flex; justify-content:space-between; align-items:flex-end;
                border-bottom:3px solid var(--gold); padding-bottom:18px; margin-bottom:26px; }}
  header.top h1 {{ margin:0; font-size:30px; letter-spacing:.3px; }}
  header.top .brand {{ color:var(--gold); font-weight:700; letter-spacing:2px;
                       text-transform:uppercase; font-size:13px; }}
  header.top .meta {{ text-align:right; color:var(--muted); font-size:13px; }}
  .kpi-grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:26px; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px;
          padding:16px 16px 14px; box-shadow:0 1px 2px rgba(0,0,0,.03); }}
  .kpi-label {{ font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.5px; }}
  .kpi-value {{ font-size:24px; font-weight:700; margin-top:4px; }}
  .kpi-sub {{ font-size:12px; color:var(--muted); margin-top:2px; }}
  .kpi.good .kpi-value {{ color:var(--green); }}
  .kpi.bad .kpi-value {{ color:var(--red); }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:14px;
           padding:22px 24px; margin-bottom:22px; box-shadow:0 1px 2px rgba(0,0,0,.03); }}
  .card h2 {{ margin:0 0 2px; font-size:18px; }}
  .section-sub {{ margin:0 0 14px; color:var(--muted); font-size:13px; }}
  .chart svg {{ width:100%; height:auto; }}
  .two-col {{ display:grid; grid-template-columns:1fr 1fr; gap:22px; }}
  .two-col .card {{ margin-bottom:0; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid var(--line); text-align:left; }}
  th {{ color:var(--muted); font-weight:600; text-transform:uppercase; font-size:11px; letter-spacing:.4px; }}
  td.r, th.r {{ text-align:right; font-variant-numeric:tabular-nums; }}
  td.strong {{ font-weight:700; color:var(--green); }}
  footer {{ color:var(--muted); font-size:12px; text-align:center; margin-top:30px; }}
  @media (max-width:820px) {{ .kpi-grid {{ grid-template-columns:repeat(2,1fr); }}
                              .two-col {{ grid-template-columns:1fr; }} }}
  @media print {{ body {{ background:#fff; }} .card, .kpi {{ box-shadow:none; }}
                  .two-col {{ break-inside:avoid; }} .card {{ break-inside:avoid; }} }}
</style></head>
<body><div class="wrap">
  <header class="top">
    <div><div class="brand">Ivory Cheesecakes &middot; Udaipur</div>
      <h1>Executive Business Report</h1></div>
    <div class="meta">Generated {esc(gen)}<br>Period: {esc(p0)} &rarr; {esc(p1)}</div>
  </header>
  {body}
  <footer>Confidential &middot; Ivory Analytics Database &middot; figures cover settled orders
    (completed &amp; refunded). Generated from live MySQL data.</footer>
</div></body></html>"""


def main(argv: list[str] | None = None) -> int:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap = argparse.ArgumentParser(description="Generate the Ivory executive HTML report.")
    ap.add_argument("--host", default=os.environ.get("MYSQL_HOST", "127.0.0.1"))
    ap.add_argument("--port", default=os.environ.get("MYSQL_PORT", "3306"))
    ap.add_argument("--user", default=os.environ.get("MYSQL_USER", "root"))
    ap.add_argument("--database", default=os.environ.get("MYSQL_DB", "ivory"))
    ap.add_argument("--password", default=os.environ.get("MYSQL_PWD"))
    ap.add_argument("--out", default=os.path.join(root, "ivory", "reports",
                                                  "ivory_executive_report.html"))
    args = ap.parse_args(argv)

    conn = {"host": args.host, "port": str(args.port), "user": args.user,
            "database": args.database, "password": args.password}
    data = collect(conn)
    html_out = build_html(data)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(html_out)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
