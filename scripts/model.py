"""Build a realistic analytical dataset around the real Ivory source data.

The generator is fully deterministic for a given ``seed`` so the emitted dump
can be reproduced byte-for-byte. It preserves the 63 genuine orders (flagged
``actual``) and synthesises ~24 months of history around them (flagged
``synthetic``) with plausible seasonality, repeat-purchase behaviour, channel /
payment mix, discounts, campaigns and reviews.
"""

from __future__ import annotations

import calendar
import random
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .source_data import SourceData

# ---------------------------------------------------------------------------
# Reference / lookup data
# ---------------------------------------------------------------------------
CHANNELS = [
    ("CH01", "Friends and Family"),
    ("CH02", "Referral"),
    ("CH03", "Whatsapp"),
    ("CH04", "Instagram"),
    ("CH05", "Website"),
]
CHANNEL_BY_NAME = {name: cid for cid, name in CHANNELS}

PAYMENT_METHODS = [
    ("PM01", "Cash"),
    ("PM02", "UPI"),
    ("PM03", "Card"),
]
PAYMENT_BY_NAME = {name: pid for pid, name in PAYMENT_METHODS}

# Weighted acquisition / order channel mix (synthetic orders).
CHANNEL_WEIGHTS = {"CH01": 18, "CH02": 22, "CH03": 25, "CH04": 30, "CH05": 5}
PAYMENT_WEIGHTS = {"PM01": 35, "PM02": 55, "PM03": 10}
DEVICE_WEIGHTS = {"android": 55, "ios": 25, "web": 18, "other": 2}
GENDER_WEIGHTS = {"female": 58, "male": 40, "other": 2}

SUPPLIERS = [
    ("SUP01", "Udaipur Dairy Traders", "Udaipur", 1),
    ("SUP02", "Rajasthan Bake Supplies", "Udaipur", 2),
    ("SUP03", "Metro Cash & Carry", "Udaipur", 3),
    ("SUP04", "FreshFarm Fruits", "Udaipur", 1),
    ("SUP05", "Global Ingredients Co.", "Jaipur", 4),
    ("SUP06", "Sweet Essentials Wholesale", "Udaipur", 2),
]

DELIVERY_PARTNERS = [
    ("DP01", "Ravi Kumar", "bike"),
    ("DP02", "Suresh Meena", "scooter"),
    ("DP03", "Amit Sharma", "bike"),
    ("DP04", "Pooja Verma", "scooter"),
    ("DP05", "Deepak Singh", "bicycle"),
    ("DP06", "Karan Rathore", "bike"),
    ("DP07", "Neha Joshi", "car"),
    ("DP08", "Mahesh Gehlot", "bike"),
]

RETURN_REASONS = ["quality", "late_delivery", "wrong_item", "changed_mind", "damaged", "other"]
RETURN_REASON_WEIGHTS = [30, 22, 15, 18, 12, 3]

LOCALITIES = [
    ("Hiran Magri", "313002"), ("Bhupalpura", "313001"), ("Fatehpura", "313001"),
    ("Ashok Nagar", "313001"), ("Sukhadia Circle", "313001"), ("Shobhagpura", "313004"),
    ("Bedla", "313011"), ("Savina", "313002"), ("Panchwati", "313001"),
    ("Ambamata", "313001"), ("Sardarpura", "313001"), ("Pratap Nagar", "313003"),
    ("Madri", "313003"), ("Sector 14", "313002"), ("Dhode Ki Magri", "313002"),
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Reyansh", "Krishna", "Ishaan",
    "Kabir", "Ansh", "Dhruv", "Kartik", "Rohan", "Rudra", "Yash", "Aryan", "Dev",
    "Karan", "Manav", "Nikhil", "Pranav", "Rahul", "Sahil", "Tanmay", "Varun",
    "Ananya", "Diya", "Aadhya", "Saanvi", "Aarohi", "Anika", "Navya", "Riya",
    "Kavya", "Sara", "Ishita", "Meera", "Prisha", "Myra", "Aisha", "Tara",
    "Nisha", "Palak", "Shreya", "Neha", "Pooja", "Sneha", "Divya", "Juhi",
    "Manisha", "Latika", "Barkha", "Mahi", "Khushi", "Prachi", "Mona", "Laxmi",
]
LAST_NAMES = [
    "Jain", "Sharma", "Singh", "Gupta", "Patel", "Agrawal", "Chawla", "Mehta",
    "Joshi", "Soni", "Rathore", "Kothari", "Paliwal", "Bordia", "Chaudhary",
    "Desai", "Arora", "Sarkar", "Biswas", "Matta", "Kotwal", "Vanawat", "Maan",
    "Khandol", "Bhakshani", "Siddhu", "Kharadi", "Pandey", "Shah", "Choudhary",
]

REVIEW_TEXT = {
    5: [
        "Absolutely delicious, best cheesecake in Udaipur!",
        "Perfect texture and flavour. Will order again.",
        "Loved it, my whole family finished it in minutes.",
        "Fresh, creamy and beautifully packed.",
    ],
    4: [
        "Really good, slightly sweet for my taste.",
        "Tasty and fresh, delivery was on time.",
        "Great cheesecake, would recommend.",
    ],
    3: [
        "Decent, but expected a richer flavour.",
        "It was okay, nothing extraordinary.",
    ],
    2: ["A bit dry this time, hope it improves.",
        "Not as fresh as last order."],
    1: ["Disappointed with the quality this time.",
        "Arrived melted, not happy."],
}

# Festival calendar (major demand spikes) within the data window.
FESTIVALS = {
    date(2023, 8, 30): "Raksha Bandhan",
    date(2023, 10, 24): "Dussehra",
    date(2023, 11, 12): "Diwali",
    date(2023, 12, 25): "Christmas",
    date(2023, 12, 31): "New Year's Eve",
    date(2024, 1, 1): "New Year",
    date(2024, 2, 14): "Valentine's Day",
    date(2024, 3, 25): "Holi",
    date(2024, 8, 19): "Raksha Bandhan",
    date(2024, 10, 12): "Dussehra",
    date(2024, 11, 1): "Diwali",
    date(2024, 12, 25): "Christmas",
    date(2024, 12, 31): "New Year's Eve",
    date(2025, 1, 1): "New Year",
    date(2025, 2, 14): "Valentine's Day",
    date(2025, 3, 14): "Holi",
    date(2025, 8, 9): "Raksha Bandhan",
    date(2025, 10, 2): "Dussehra",
    date(2025, 10, 21): "Diwali",
    date(2025, 12, 25): "Christmas",
    date(2025, 12, 31): "New Year's Eve",
    date(2026, 1, 1): "New Year",
    date(2026, 2, 14): "Valentine's Day",
    date(2026, 3, 4): "Holi",
}

MONTH_SEASONALITY = {
    1: 1.05, 2: 1.40, 3: 1.05, 4: 1.15, 5: 1.20, 6: 1.20,
    7: 1.15, 8: 1.05, 9: 1.00, 10: 1.30, 11: 1.35, 12: 1.55,
}


@dataclass
class Dataset:
    channels: list[dict] = field(default_factory=list)
    payment_methods: list[dict] = field(default_factory=list)
    dim_date: list[dict] = field(default_factory=list)
    campaigns: list[dict] = field(default_factory=list)
    suppliers: list[dict] = field(default_factory=list)
    delivery_partners: list[dict] = field(default_factory=list)
    coupons: list[dict] = field(default_factory=list)
    customers: list[dict] = field(default_factory=list)
    products: list[dict] = field(default_factory=list)
    ingredients: list[dict] = field(default_factory=list)
    recipe: list[dict] = field(default_factory=list)
    orders: list[dict] = field(default_factory=list)
    order_items: list[dict] = field(default_factory=list)
    reviews: list[dict] = field(default_factory=list)
    expenses: list[dict] = field(default_factory=list)
    ingredient_purchases: list[dict] = field(default_factory=list)
    returns: list[dict] = field(default_factory=list)
    sales_forecast: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _daterange(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def _product_costs(source: SourceData) -> dict[str, float]:
    """Cost per product from the bill of materials (mirrors v_product_cost)."""
    unit_cost = {
        i["ingredient_id"]: i["pack_price"] / i["pack_size"]
        for i in source.ingredients
    }
    costs: dict[str, float] = {}
    for r in source.recipe:
        costs[r["product_id"]] = costs.get(r["product_id"], 0.0) + (
            r["quantity_used"] * unit_cost[r["ingredient_id"]]
        )
    return {pid: round(c, 2) for pid, c in costs.items()}


def _build_dim_date(start: date, end: date) -> list[dict]:
    rows = []
    for d in _daterange(start, end):
        fest = FESTIVALS.get(d)
        rows.append(
            {
                "date_key": d,
                "year": d.year,
                "quarter": (d.month - 1) // 3 + 1,
                "month": d.month,
                "month_name": calendar.month_name[d.month],
                "day": d.day,
                "day_of_week": d.isoweekday(),
                "day_name": calendar.day_name[d.weekday()],
                "week_of_year": int(d.strftime("%V")),
                "is_weekend": 1 if d.isoweekday() >= 6 else 0,
                "is_festival": 1 if fest else 0,
                "festival_name": fest,
            }
        )
    return rows


def _build_campaigns(start: date, end: date) -> list[dict]:
    """One themed campaign per notable window across the span."""
    specs = [
        ("Launch Buzz 2023", "CH04", date(2023, 7, 1), date(2023, 8, 15), 8000, "Brand awareness"),
        ("Diwali Sweetness 2023", "CH04", date(2023, 11, 1), date(2023, 11, 16), 12000, "Festive sales push"),
        ("New Year Cheer 2023", "CH03", date(2023, 12, 20), date(2024, 1, 2), 10000, "Year-end gifting"),
        ("Valentine Special 2024", "CH04", date(2024, 2, 8), date(2024, 2, 15), 9000, "Couple bundles"),
        ("Summer Mango Fest 2024", "CH04", date(2024, 4, 15), date(2024, 7, 15), 16000, "Seasonal mango"),
        ("Diwali Sweetness 2024", "CH04", date(2024, 10, 20), date(2024, 11, 5), 15000, "Festive sales push"),
        ("New Year Cheer 2024", "CH03", date(2024, 12, 20), date(2025, 1, 2), 12000, "Year-end gifting"),
        ("Valentine Special 2025", "CH04", date(2025, 2, 8), date(2025, 2, 15), 10000, "Couple bundles"),
        ("Holi Colours 2025", "CH04", date(2025, 3, 8), date(2025, 3, 15), 8000, "Spring flavours"),
        ("Summer Mango Fest 2025", "CH04", date(2025, 4, 15), date(2025, 7, 15), 20000, "Seasonal mango"),
        ("Referral Boost 2025", "CH02", date(2025, 8, 1), date(2025, 9, 30), 9000, "Referral rewards"),
        ("Diwali Sweetness 2025", "CH04", date(2025, 10, 12), date(2025, 10, 26), 18000, "Festive sales push"),
        ("New Year Cheer 2025", "CH03", date(2025, 12, 20), date(2026, 1, 2), 14000, "Year-end gifting"),
        ("Valentine Special 2026", "CH04", date(2026, 2, 8), date(2026, 2, 15), 12000, "Couple bundles"),
        ("Summer Mango Fest 2026", "CH04", date(2026, 4, 15), date(2026, 6, 30), 22000, "Seasonal mango"),
        ("Instagram Reels Push 2026", "CH04", date(2026, 3, 1), date(2026, 4, 30), 11000, "Social reach"),
        ("Website Launch 2025", "CH05", date(2025, 6, 1), date(2025, 7, 31), 16000, "Online ordering"),
    ]
    out = []
    for idx, (name, ch, s, e, budget, obj) in enumerate(specs, start=1):
        s = max(s, start)
        e = min(e, end)
        out.append(
            {
                "campaign_id": f"CMP{idx:03d}",
                "campaign_name": name,
                "channel_id": ch,
                "start_date": s,
                "end_date": e,
                "budget": float(budget),
                "objective": obj,
            }
        )
    return out


def _make_email(name: str, seq: int) -> str:
    base = name.lower().replace(" ", ".")
    return f"{base}{seq}@example.com"


def _make_phone(rng: random.Random) -> str:
    return "+91 " + str(rng.randint(70000, 99999)) + str(rng.randint(10000, 99999))


def _add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def _build_coupons(campaigns: list[dict], rng: random.Random) -> list[dict]:
    """A coupon per campaign plus a few standalone codes."""
    out = []
    for idx, cm in enumerate(campaigns, start=1):
        pct = rng.choice([5, 10, 10, 15, 20])
        out.append(
            {
                "coupon_id": f"CPN{idx:03d}",
                "code": f"{cm['campaign_name'].split()[0].upper()}{pct}-{idx:03d}",
                "discount_type": "percent",
                "discount_value": float(pct),
                "max_discount": float(rng.choice([100, 150, 200, 250])),
                "valid_from": cm["start_date"],
                "valid_to": cm["end_date"],
                "campaign_id": cm["campaign_id"],
            }
        )
    standalone = [
        ("WELCOME10", "percent", 10, 150),
        ("FLAT100", "flat", 100, None),
        ("SWEET15", "percent", 15, 200),
        ("FIRSTBITE", "flat", 75, None),
    ]
    base = len(out)
    for j, (code, dtype, val, maxd) in enumerate(standalone, start=1):
        out.append(
            {
                "coupon_id": f"CPN{base + j:03d}",
                "code": code,
                "discount_type": dtype,
                "discount_value": float(val),
                "max_discount": float(maxd) if maxd else None,
                "valid_from": campaigns[0]["start_date"],
                "valid_to": campaigns[-1]["end_date"],
                "campaign_id": None,
            }
        )
    return out


# ---------------------------------------------------------------------------
# Main builder
# ---------------------------------------------------------------------------
def build_dataset(
    source: SourceData,
    seed: int = 42,
    n_customers: int = 4000,
    n_orders: int = 30000,
    start: date = date(2023, 7, 1),
    end: date = date(2026, 6, 30),
    forecast_months: int = 6,
) -> Dataset:
    rng = random.Random(seed)
    ds = Dataset()

    # dim_date is extended past the order window to cover the forecast horizon.
    forecast_end = _add_months(date(end.year, end.month, 1), forecast_months + 1) - timedelta(days=1)

    ds.channels = [{"channel_id": c, "channel_name": n} for c, n in CHANNELS]
    ds.payment_methods = [
        {"payment_method_id": p, "method_name": n} for p, n in PAYMENT_METHODS
    ]
    ds.suppliers = [
        {"supplier_id": s, "supplier_name": nm, "phone": _make_phone(rng),
         "city": city, "lead_time_days": lt}
        for s, nm, city, lt in SUPPLIERS
    ]
    ds.delivery_partners = [
        {"partner_id": p, "partner_name": nm, "vehicle_type": v,
         "phone": _make_phone(rng), "is_active": 1 if rng.random() > 0.1 else 0}
        for p, nm, v in DELIVERY_PARTNERS
    ]
    ds.products = [dict(p) for p in source.products]
    ds.ingredients = [dict(i) for i in source.ingredients]
    ds.recipe = [dict(r) for r in source.recipe]
    ds.dim_date = _build_dim_date(start, forecast_end)
    ds.campaigns = _build_campaigns(start, end)
    ds.coupons = _build_coupons(ds.campaigns, rng)

    product_ids = [p["product_id"] for p in source.products]
    price_by_pid = {p["product_id"]: p["selling_price"] for p in source.products}
    flavor_by_pid = {p["product_id"]: p["flavor"] for p in source.products}
    costs = _product_costs(source)

    # Base product popularity (500 g outsells 1000 g; some flavours favoured).
    base_prod_weight = {}
    for p in source.products:
        w = 10.0
        if p["size_g"] <= 500:
            w *= 1.6
        if p["flavor"] in ("Lotus Biscoff", "New York-style"):
            w *= 1.3
        if p["flavor"] == "Tiramisu":
            w *= 1.1
        base_prod_weight[p["product_id"]] = w

    # --- Customers ---------------------------------------------------------
    real_names = [c["customer_name"] for c in source.customers]
    remap_customer: dict[str, str] = {}
    used_names: set[str] = set()

    def gen_name() -> str:
        for _ in range(50):
            nm = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            if nm not in used_names:
                return nm
        return nm  # accept a duplicate name (unique id still guarantees identity)

    # signup weighting: later months more likely (business grows) but early
    # months non-zero so the ramp has founding customers.
    months = []
    m = date(start.year, start.month, 1)
    while m <= end:
        months.append(m)
        m = date(m.year + (m.month // 12), (m.month % 12) + 1, 1)
    signup_month_weights = [1.0 + 0.12 * i for i in range(len(months))]

    for i in range(1, n_customers + 1):
        cid = f"C{i:04d}"
        if i <= len(source.customers):
            name = real_names[i - 1]
            remap_customer[source.customers[i - 1]["customer_id"]] = cid
        else:
            name = gen_name()
        used_names.add(name)
        sm = rng.choices(months, weights=signup_month_weights, k=1)[0]
        last_day = calendar.monthrange(sm.year, sm.month)[1]
        signup = date(sm.year, sm.month, rng.randint(1, last_day))
        signup = min(max(signup, start), end)
        locality, pincode = rng.choice(LOCALITIES)
        birthday = date(rng.randint(1975, 2005), rng.randint(1, 12), rng.randint(1, 28))
        ds.customers.append(
            {
                "customer_id": cid,
                "customer_name": name,
                "email": _make_email(name, i),
                "phone": _make_phone(rng),
                "city": "Udaipur",
                "locality": locality,
                "pincode": pincode,
                "acquisition_channel_id": rng.choices(
                    list(CHANNEL_WEIGHTS), weights=list(CHANNEL_WEIGHTS.values())
                )[0],
                "gender": rng.choices(
                    list(GENDER_WEIGHTS), weights=list(GENDER_WEIGHTS.values())
                )[0],
                "signup_date": signup,
                "birthday": birthday,
                "segment_tier": "new",  # finalised after orders are generated
                "marketing_opt_in": 1 if rng.random() > 0.25 else 0,
                "is_active": 1 if rng.random() > 0.12 else 0,
            }
        )

    # Per-customer purchase affinity (power law -> a few heavy repeat buyers).
    affinity = {}
    for c in ds.customers:
        a = min(rng.paretovariate(1.4), 12.0)
        affinity[c["customer_id"]] = a
    # sort customers by signup for eligibility lookups
    cust_sorted = sorted(ds.customers, key=lambda c: c["signup_date"])
    signup_sorted = [c["signup_date"] for c in cust_sorted]
    aff_sorted = [affinity[c["customer_id"]] for c in cust_sorted]

    # --- Order-date weighting (growth * seasonality * weekend * festival) ---
    # Orders live only within [start, end]; dim_date extends further for forecasts.
    all_days = [row["date_key"] for row in ds.dim_date if start <= row["date_key"] <= end]
    day_weights = []
    for d in all_days:
        month_idx = (d.year - start.year) * 12 + (d.month - start.month)
        growth = 1.0 + 0.025 * month_idx
        w = MONTH_SEASONALITY[d.month] * growth
        if d.isoweekday() >= 6:
            w *= 1.3
        if d in FESTIVALS:
            w *= 1.9
        day_weights.append(w)

    campaign_index = [
        (c["start_date"], c["end_date"], c["campaign_id"], c["channel_id"])
        for c in ds.campaigns
    ]
    coupon_index = [
        (c["valid_from"], c["valid_to"], c) for c in ds.coupons
    ]
    active_partners = [p["partner_id"] for p in ds.delivery_partners if p["is_active"]]

    def pick_coupon(d: date):
        eligible = [c for (vf, vt, c) in coupon_index if vf <= d <= vt]
        return rng.choice(eligible) if eligible else None

    def coupon_discount(coupon: dict, subtotal: float) -> float:
        if coupon["discount_type"] == "percent":
            disc = subtotal * coupon["discount_value"] / 100.0
            if coupon["max_discount"]:
                disc = min(disc, coupon["max_discount"])
        else:
            disc = coupon["discount_value"]
        return round(min(disc, subtotal), 2)

    # --- Synthetic orders --------------------------------------------------
    synthetic_target = max(0, n_orders - len(source.orders))
    # Real orders keep their original numbers (ORD00001..ORD00063); synthetic
    # orders are numbered after them to guarantee unique ids.
    order_seq = len(source.orders)
    item_seq = 0

    def next_order_id() -> str:
        nonlocal order_seq
        order_seq += 1
        return f"ORD{order_seq:05d}"

    def pick_customer_for(d: date) -> str:
        # eligible = customers who had signed up on/before d
        hi = bisect_right(signup_sorted, d)
        if hi <= 0:
            hi = 1  # fall back to earliest customer
        idx = rng.choices(range(hi), weights=aff_sorted[:hi], k=1)[0]
        return cust_sorted[idx]["customer_id"]

    def pick_products(d: date, k: int) -> list[str]:
        weights = []
        for pid in product_ids:
            w = base_prod_weight[pid]
            if flavor_by_pid[pid] == "Mango" and d.month in (4, 5, 6, 7):
                w *= 3.0
            weights.append(w)
        chosen = []
        for _ in range(k):
            chosen.append(rng.choices(product_ids, weights=weights)[0])
        return chosen

    def order_datetime(d: date) -> datetime:
        hour = rng.choices(
            range(9, 23),
            weights=[3, 4, 6, 7, 6, 5, 5, 6, 8, 10, 9, 7, 5, 3],
        )[0]
        return datetime(d.year, d.month, d.day, hour, rng.randint(0, 59), rng.randint(0, 59))

    def campaign_for(d: date, channel_id: str) -> str | None:
        if rng.random() > 0.30:
            return None
        candidates = [
            cid for (s, e, cid, ch) in campaign_index
            if s <= d <= e and (ch == channel_id or rng.random() < 0.3)
        ]
        return rng.choice(candidates) if candidates else None

    def build_items(order_id: str, product_choices: list[str]):
        nonlocal item_seq
        # collapse duplicate products into quantities
        counts: dict[str, int] = {}
        for pid in product_choices:
            extra = 1 if rng.random() < 0.15 else 0  # occasional 2 of same cake
            counts[pid] = counts.get(pid, 0) + 1 + extra
        items = []
        subtotal = 0.0
        for pid, qty in counts.items():
            item_seq += 1
            unit_price = price_by_pid[pid]
            items.append(
                {
                    "order_item_id": f"OI{item_seq:06d}",
                    "order_id": order_id,
                    "product_id": pid,
                    "quantity": qty,
                    "unit_price": unit_price,
                    "item_rating": None,
                }
            )
            subtotal += unit_price * qty
        return items, round(subtotal, 2)

    status_choices = ["completed", "refunded", "cancelled", "pending"]
    status_weights = [88, 3, 6, 3]

    for _ in range(synthetic_target):
        d = rng.choices(all_days, weights=day_weights, k=1)[0]
        customer_id = pick_customer_for(d)
        channel_id = rng.choices(list(CHANNEL_WEIGHTS), weights=list(CHANNEL_WEIGHTS.values()))[0]
        payment_id = rng.choices(list(PAYMENT_WEIGHTS), weights=list(PAYMENT_WEIGHTS.values()))[0]
        n_lines = rng.choices([1, 2, 3], weights=[74, 20, 6])[0]
        oid = next_order_id()
        items, subtotal = build_items(oid, pick_products(d, n_lines))

        discount = 0.0
        coupon_id = None
        if rng.random() < 0.22:
            coupon = pick_coupon(d)
            if coupon is not None:
                coupon_id = coupon["coupon_id"]
                discount = coupon_discount(coupon, subtotal)
        fulfillment = rng.choices(["delivery", "pickup"], weights=[70, 30])[0]
        delivery_fee = float(rng.choice([0, 0, 40, 50, 60])) if fulfillment == "delivery" else 0.0
        partner_id = (
            rng.choice(active_partners) if (fulfillment == "delivery" and active_partners) else None
        )
        total = round(subtotal - discount + delivery_fee, 2)
        status = rng.choices(status_choices, weights=status_weights)[0]

        ds.orders.append(
            {
                "order_id": oid,
                "customer_id": customer_id,
                "order_date": d,
                "order_ts": order_datetime(d),
                "channel_id": channel_id,
                "payment_method_id": payment_id,
                "campaign_id": campaign_for(d, channel_id),
                "coupon_id": coupon_id,
                "delivery_partner_id": partner_id,
                "source_device": rng.choices(
                    list(DEVICE_WEIGHTS), weights=list(DEVICE_WEIGHTS.values())
                )[0],
                "status": status,
                "fulfillment": fulfillment,
                "discount_amount": discount,
                "delivery_fee": delivery_fee,
                "subtotal": subtotal,
                "total_amount": total,
                "data_type": "synthetic",
                "notes": None,
            }
        )
        ds.order_items.extend(items)

    # --- Real orders (preserved verbatim, flagged actual) ------------------
    for src_order in source.orders:
        num = int(src_order["order_id"].replace("ORD", ""))
        oid = f"ORD{num:05d}"
        d = src_order["order_date"]
        pid = src_order["product_id"]
        item_seq += 1
        unit_price = src_order["unit_price"]
        ds.order_items.append(
            {
                "order_item_id": f"OI{item_seq:06d}",
                "order_id": oid,
                "product_id": pid,
                "quantity": 1,
                "unit_price": unit_price,
                "item_rating": None,
            }
        )
        real_fulfillment = rng.choices(["delivery", "pickup"], weights=[70, 30])[0]
        ds.orders.append(
            {
                "order_id": oid,
                "customer_id": remap_customer[src_order["customer_id"]],
                "order_date": d,
                "order_ts": order_datetime(d),
                "channel_id": CHANNEL_BY_NAME[src_order["channel"]],
                "payment_method_id": PAYMENT_BY_NAME[src_order["payment_method"]],
                "campaign_id": None,
                "coupon_id": None,
                "delivery_partner_id": (
                    rng.choice(active_partners)
                    if (real_fulfillment == "delivery" and active_partners) else None
                ),
                "source_device": None,
                "status": "completed",
                "fulfillment": real_fulfillment,
                "discount_amount": 0.0,
                "delivery_fee": 0.0,
                "subtotal": unit_price,
                "total_amount": unit_price,
                "data_type": "actual",
                "notes": "Genuine order from source workbook",
            }
        )

    # --- Reviews -----------------------------------------------------------
    review_seq = 0
    for o in ds.orders:
        if o["status"] != "completed" or rng.random() > 0.40:
            continue
        review_seq += 1
        rating = rng.choices([5, 4, 3, 2, 1], weights=[50, 28, 12, 6, 4])[0]
        rdate = o["order_date"] + timedelta(days=rng.randint(1, 7))
        if rdate > end:
            rdate = end
        ds.reviews.append(
            {
                "review_id": f"REV{review_seq:05d}",
                "order_id": o["order_id"],
                "customer_id": o["customer_id"],
                "rating": rating,
                "review_text": rng.choice(REVIEW_TEXT[rating]),
                "review_date": rdate,
            }
        )

    # --- Per-item ratings (aligned with order reviews) ---------------------
    review_rating_by_order = {rv["order_id"]: rv["rating"] for rv in ds.reviews}
    for it in ds.order_items:
        base = review_rating_by_order.get(it["order_id"])
        if base is not None and rng.random() < 0.85:
            jitter = rng.choice([-1, 0, 0, 0, 1])
            it["item_rating"] = min(5, max(1, base + jitter))

    # --- Finalise customer segment tiers from completed order counts -------
    completed_counts: dict[str, int] = {}
    for o in ds.orders:
        if o["status"] in ("completed", "refunded"):
            completed_counts[o["customer_id"]] = completed_counts.get(o["customer_id"], 0) + 1
    for c in ds.customers:
        n = completed_counts.get(c["customer_id"], 0)
        c["segment_tier"] = "vip" if n >= 10 else "regular" if n >= 3 else "new"

    # --- Returns (for refunded orders) -------------------------------------
    return_seq = 0
    for o in ds.orders:
        if o["status"] != "refunded":
            continue
        return_seq += 1
        rdate = o["order_date"] + timedelta(days=rng.randint(1, 10))
        if rdate > end:
            rdate = end
        reason = rng.choices(RETURN_REASONS, weights=RETURN_REASON_WEIGHTS)[0]
        # partial or full refund
        refund = o["total_amount"] if rng.random() < 0.7 else round(o["total_amount"] * rng.choice([0.5, 0.75]), 2)
        ds.returns.append(
            {
                "return_id": f"RET{return_seq:05d}",
                "order_id": o["order_id"],
                "return_date": rdate,
                "reason": reason,
                "refund_amount": refund,
                "notes": None,
            }
        )

    # --- Operating expenses (monthly recurring + variable) -----------------
    ds.expenses = _build_expenses(ds, start, end, rng)

    # --- Ingredient procurement (monthly, covering consumption) ------------
    ds.ingredient_purchases = _build_purchases(ds, source, start, end, rng)

    # --- Sales forecast (moving-average + growth, per product per month) ---
    ds.sales_forecast = _build_forecast(ds, end, forecast_months)

    return ds


def _month_starts(start: date, end: date) -> list[date]:
    out = []
    m = date(start.year, start.month, 1)
    while m <= end:
        out.append(m)
        m = _add_months(m, 1)
    return out


def _build_expenses(ds: Dataset, start: date, end: date, rng: random.Random) -> list[dict]:
    """Monthly rent/salaries/utilities plus marketing and order-scaled costs."""
    orders_by_month: dict[date, int] = {}
    for o in ds.orders:
        if o["status"] in ("completed", "refunded"):
            key = date(o["order_date"].year, o["order_date"].month, 1)
            orders_by_month[key] = orders_by_month.get(key, 0) + 1

    out: list[dict] = []
    seq = 0

    def add(d: date, category: str, amount: float, note: str):
        nonlocal seq
        seq += 1
        out.append({
            "expense_id": f"EXP{seq:06d}",
            "expense_date": d,
            "category": category,
            "amount": round(amount, 2),
            "notes": note,
        })

    for i, m in enumerate(_month_starts(start, end)):
        growth = 1.0 + 0.02 * i
        n_orders = orders_by_month.get(m, 0)
        add(date(m.year, m.month, 1), "rent", 25000, "Monthly kitchen rent")
        add(date(m.year, m.month, 1), "salaries", 60000 * growth, "Staff salaries")
        add(date(m.year, m.month, 5), "utilities", rng.uniform(6000, 12000), "Electricity, gas, water")
        add(date(m.year, m.month, 10), "marketing", rng.uniform(8000, 25000), "Ads & promotions")
        add(date(m.year, m.month, 15), "packaging", max(0, n_orders) * rng.uniform(18, 28), "Boxes & packaging")
        add(date(m.year, m.month, 20), "logistics", max(0, n_orders) * rng.uniform(8, 15), "Delivery logistics")
        if i % 6 == 0:
            add(date(m.year, m.month, 25), "equipment", rng.uniform(5000, 20000), "Equipment upkeep")
    return out


def _build_purchases(ds: Dataset, source: SourceData, start: date, end: date,
                     rng: random.Random) -> list[dict]:
    """Approximate monthly procurement to cover each ingredient's consumption."""
    unit_cost = {i["ingredient_id"]: i["pack_price"] / i["pack_size"] for i in source.ingredients}
    pack_size = {i["ingredient_id"]: i["pack_size"] for i in source.ingredients}
    pack_price = {i["ingredient_id"]: i["pack_price"] for i in source.ingredients}
    recipe_by_product: dict[str, list[tuple[str, float]]] = {}
    for r in source.recipe:
        recipe_by_product.setdefault(r["product_id"], []).append(
            (r["ingredient_id"], r["quantity_used"])
        )

    # monthly grams consumed per ingredient (from completed/refunded orders)
    consumed: dict[tuple[date, str], float] = {}
    item_by_order = {}
    for it in ds.order_items:
        item_by_order.setdefault(it["order_id"], []).append(it)
    status_by_order = {o["order_id"]: (o["status"], o["order_date"]) for o in ds.orders}
    for oid, items in item_by_order.items():
        status, odate = status_by_order[oid]
        if status not in ("completed", "refunded"):
            continue
        m = date(odate.year, odate.month, 1)
        for it in items:
            for iid, qty in recipe_by_product.get(it["product_id"], []):
                consumed[(m, iid)] = consumed.get((m, iid), 0.0) + qty * it["quantity"]

    supplier_ids = [s["supplier_id"] for s in ds.suppliers]
    out: list[dict] = []
    seq = 0
    for (m, iid), grams in sorted(consumed.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        packs = max(1, int(-(-grams // pack_size[iid])))  # ceil division, +buffer via ceil
        packs = int(packs * rng.uniform(1.05, 1.2)) + 1  # safety stock
        price = round(pack_price[iid] * rng.uniform(0.95, 1.08), 2)  # price variation
        seq += 1
        out.append({
            "purchase_id": f"PUR{seq:06d}",
            "purchase_date": date(m.year, m.month, rng.randint(1, 5)),
            "ingredient_id": iid,
            "supplier_id": rng.choice(supplier_ids),
            "quantity_packs": packs,
            "pack_price": price,
        })
    return out


def _build_forecast(ds: Dataset, end: date, horizon: int) -> list[dict]:
    """Per-product monthly forecast: 3-month moving average x growth factor.

    Emitted for a backtest window (last 12 months, for accuracy checks) plus the
    forward horizon months after ``end``.
    """
    price_by_pid = {p["product_id"]: p["selling_price"] for p in ds.products}
    # actual monthly units per product
    actual: dict[tuple[date, str], int] = {}
    status_by_order = {o["order_id"]: (o["status"], o["order_date"]) for o in ds.orders}
    for it in ds.order_items:
        status, odate = status_by_order[it["order_id"]]
        if status not in ("completed", "refunded"):
            continue
        m = date(odate.year, odate.month, 1)
        actual[(m, it["product_id"])] = actual.get((m, it["product_id"]), 0) + it["quantity"]

    end_month = date(end.year, end.month, 1)
    # months to forecast: last 12 (backtest) + horizon future
    periods = [_add_months(end_month, -k) for k in range(11, -1, -1)]
    periods += [_add_months(end_month, k) for k in range(1, horizon + 1)]

    # Known units per (month, product): seeded with actuals, then extended with
    # each forecast so future months chain on prior forecasts (not decay to 0).
    known: dict[tuple[date, str], float] = dict(actual)

    out: list[dict] = []
    seq = 0
    for period in periods:
        for p in ds.products:
            pid = p["product_id"]
            prev = [known.get((_add_months(period, -k), pid), 0) for k in (1, 2, 3)]
            base = sum(prev) / 3.0 if any(prev) else 0.0
            units = int(round(base * 1.03))  # 3% growth assumption
            known.setdefault((period, pid), units)  # chain future months
            seq += 1
            out.append({
                "forecast_id": f"FC{seq:08d}",
                "period_month": period,
                "product_id": pid,
                "forecast_units": units,
                "forecast_revenue": round(units * price_by_pid[pid], 2),
                "method": "moving_avg_3m_growth",
            })
    return out


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate(ds: Dataset) -> None:
    """Raise ``AssertionError`` on any referential or financial inconsistency."""
    customer_ids = {c["customer_id"] for c in ds.customers}
    product_ids = {p["product_id"] for p in ds.products}
    ingredient_ids = {i["ingredient_id"] for i in ds.ingredients}
    channel_ids = {c["channel_id"] for c in ds.channels}
    payment_ids = {p["payment_method_id"] for p in ds.payment_methods}
    campaign_ids = {c["campaign_id"] for c in ds.campaigns}
    coupon_ids = {c["coupon_id"] for c in ds.coupons}
    partner_ids = {p["partner_id"] for p in ds.delivery_partners}
    supplier_ids = {s["supplier_id"] for s in ds.suppliers}
    order_ids = {o["order_id"] for o in ds.orders}
    date_keys = {d["date_key"] for d in ds.dim_date}

    # unique primary keys
    assert len(order_ids) == len(ds.orders), "duplicate order_id"
    assert len({i["order_item_id"] for i in ds.order_items}) == len(ds.order_items), "dup order_item_id"
    assert len(customer_ids) == len(ds.customers), "duplicate customer_id"
    assert len({r["review_id"] for r in ds.reviews}) == len(ds.reviews), "dup review_id"

    # recipe FKs
    for r in ds.recipe:
        assert r["product_id"] in product_ids, f"recipe orphan product {r['product_id']}"
        assert r["ingredient_id"] in ingredient_ids, f"recipe orphan ingredient {r['ingredient_id']}"

    # order FKs
    for o in ds.orders:
        assert o["customer_id"] in customer_ids, f"order orphan customer {o['order_id']}"
        assert o["channel_id"] in channel_ids, f"order orphan channel {o['order_id']}"
        assert o["payment_method_id"] in payment_ids, f"order orphan payment {o['order_id']}"
        assert o["order_date"] in date_keys, f"order date missing in dim_date {o['order_id']}"
        if o["campaign_id"] is not None:
            assert o["campaign_id"] in campaign_ids, f"order orphan campaign {o['order_id']}"
        if o["coupon_id"] is not None:
            assert o["coupon_id"] in coupon_ids, f"order orphan coupon {o['order_id']}"
        if o["delivery_partner_id"] is not None:
            assert o["delivery_partner_id"] in partner_ids, f"order orphan partner {o['order_id']}"

    # order_item FKs + financial consistency
    subtotal_by_order: dict[str, float] = {}
    for it in ds.order_items:
        assert it["order_id"] in order_ids, f"item orphan order {it['order_item_id']}"
        assert it["product_id"] in product_ids, f"item orphan product {it['order_item_id']}"
        subtotal_by_order[it["order_id"]] = round(
            subtotal_by_order.get(it["order_id"], 0.0)
            + it["quantity"] * it["unit_price"],
            2,
        )
    for o in ds.orders:
        assert o["order_id"] in subtotal_by_order, f"order without items {o['order_id']}"
        assert abs(o["subtotal"] - subtotal_by_order[o["order_id"]]) < 0.01, (
            f"subtotal mismatch {o['order_id']}"
        )
        expected_total = round(o["subtotal"] - o["discount_amount"] + o["delivery_fee"], 2)
        assert abs(o["total_amount"] - expected_total) < 0.01, f"total mismatch {o['order_id']}"

    # review FKs
    for rv in ds.reviews:
        assert rv["order_id"] in order_ids, f"review orphan order {rv['review_id']}"
        assert rv["customer_id"] in customer_ids, f"review orphan customer {rv['review_id']}"
        assert 1 <= rv["rating"] <= 5, f"bad rating {rv['review_id']}"

    # coupon FKs
    for c in ds.coupons:
        if c["campaign_id"] is not None:
            assert c["campaign_id"] in campaign_ids, f"coupon orphan campaign {c['coupon_id']}"

    # returns FKs
    assert len({r["return_id"] for r in ds.returns}) == len(ds.returns), "dup return_id"
    for r in ds.returns:
        assert r["order_id"] in order_ids, f"return orphan order {r['return_id']}"

    # expenses FKs
    for e in ds.expenses:
        assert e["expense_date"] in date_keys, f"expense date missing in dim_date {e['expense_id']}"

    # purchase FKs
    for p in ds.ingredient_purchases:
        assert p["ingredient_id"] in ingredient_ids, f"purchase orphan ingredient {p['purchase_id']}"
        assert p["supplier_id"] in supplier_ids, f"purchase orphan supplier {p['purchase_id']}"
        assert p["purchase_date"] in date_keys, f"purchase date missing in dim_date {p['purchase_id']}"

    # forecast FKs
    assert len({f["forecast_id"] for f in ds.sales_forecast}) == len(ds.sales_forecast), "dup forecast_id"
    for f in ds.sales_forecast:
        assert f["product_id"] in product_ids, f"forecast orphan product {f['forecast_id']}"

    # real orders preserved
    actual = [o for o in ds.orders if o["data_type"] == "actual"]
    assert len(actual) == 63, f"expected 63 actual orders, got {len(actual)}"
