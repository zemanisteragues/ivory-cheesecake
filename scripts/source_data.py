"""Extract the real reference data from ``Ivory Project (2).xlsx``.

The workbook is the source of truth for the product catalogue, ingredient
catalogue, the recipe (bill of materials) and the 63 genuine customer orders.
Everything here is parsed straight from the OOXML parts using the standard
library so the project has zero third-party dependencies.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from xml.etree import ElementTree as ET

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

# Excel's 1900 date system counts days from 1899-12-30 (the offset absorbs the
# well-known 1900-is-a-leap-year bug for all dates we care about).
_EXCEL_EPOCH = date(1899, 12, 30)


@dataclass
class SourceData:
    products: list[dict] = field(default_factory=list)
    ingredients: list[dict] = field(default_factory=list)
    recipe: list[dict] = field(default_factory=list)
    orders: list[dict] = field(default_factory=list)
    customers: list[dict] = field(default_factory=list)

    def product_by_id(self) -> dict[str, dict]:
        return {p["product_id"]: p for p in self.products}


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group()
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def _read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    out: list[str] = []
    if "xl/sharedStrings.xml" not in zf.namelist():
        return out
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    for si in root.findall(_MAIN + "si"):
        out.append("".join(t.text or "" for t in si.iter(_MAIN + "t")))
    return out


def _read_sheets(zf: zipfile.ZipFile) -> dict[str, list[list[str]]]:
    shared = _read_shared_strings(zf)
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rid_to_target = {r.get("Id"): "xl/" + r.get("Target") for r in rels}
    wb = ET.fromstring(zf.read("xl/workbook.xml"))

    sheets: dict[str, list[list[str]]] = {}
    for s in wb.find(_MAIN + "sheets"):
        name = s.get("name")
        target = rid_to_target[s.get(_REL + "id")]
        sheet = ET.fromstring(zf.read(target))
        data = sheet.find(_MAIN + "sheetData")
        rows: list[list[str]] = []
        for row in data.findall(_MAIN + "row"):
            cells: dict[int, str] = {}
            maxc = 0
            for c in row.findall(_MAIN + "c"):
                idx = _col_index(c.get("r"))
                maxc = max(maxc, idx)
                ctype = c.get("t")
                v = c.find(_MAIN + "v")
                if v is not None:
                    value = shared[int(v.text)] if ctype == "s" else v.text
                else:
                    inline = c.find(_MAIN + "is")
                    value = (
                        "".join(x.text or "" for x in inline.iter(_MAIN + "t"))
                        if inline is not None
                        else ""
                    )
                cells[idx] = value
            values = [cells.get(i, "") for i in range(1, maxc + 1)]
            if any(x != "" for x in values):
                rows.append(values)
        sheets[name] = rows
    return sheets


def _flavor_of(product_name: str) -> str:
    """"Lotus Biscoff Cheesecake 500" -> "Lotus Biscoff"."""
    return re.split(r"\s+Cheesecake\b", product_name)[0].strip()


def read_source(xlsx_path: str) -> SourceData:
    with zipfile.ZipFile(xlsx_path) as zf:
        sheets = _read_sheets(zf)

    src = SourceData()

    # Products -------------------------------------------------------------
    flavor_size_to_pid: dict[tuple[str, int], str] = {}
    for row in sheets["Products"][1:]:
        pid, name, size, sell, cost = (row + [""] * 5)[:5]
        if not pid:
            continue
        size_g = int(float(size))
        flavor = _flavor_of(name)
        src.products.append(
            {
                "product_id": pid,
                "product_name": name,
                "flavor": flavor,
                "size_g": size_g,
                "selling_price": round(float(sell), 2),
                "listed_cost_price": round(float(cost), 2),
            }
        )
        flavor_size_to_pid[(flavor, size_g)] = pid

    # Ingredients ----------------------------------------------------------
    for row in sheets["Ingredients"][1:]:
        iid, name, unit, pack_size, pack_price = (row + [""] * 5)[:5]
        if not iid:
            continue
        src.ingredients.append(
            {
                "ingredient_id": iid,
                "ingredient_name": name,
                "unit": unit.strip(),
                "pack_size": round(float(pack_size), 2),
                "pack_price": round(float(pack_price), 2),
            }
        )

    # Recipe ---------------------------------------------------------------
    for row in sheets["Recipe"][1:]:
        rid, pid, _pname, iid, _iname, qty = (row + [""] * 6)[:6]
        if not rid:
            continue
        src.recipe.append(
            {
                "recipe_id": rid,
                "product_id": pid,
                "ingredient_id": iid,
                "quantity_used": round(float(qty), 3),
            }
        )

    # Customers ------------------------------------------------------------
    for row in sheets["Customers"][1:]:
        cid, name, city = (row + [""] * 3)[:3]
        if not cid:
            continue
        src.customers.append(
            {"customer_id": cid, "customer_name": name, "city": city}
        )

    # Orders ---------------------------------------------------------------
    for row in sheets["Orders"]:
        oid = row[0] if row else ""
        if not re.match(r"^ORD\d+", oid or ""):
            continue  # skip title + header rows
        (
            order_id,
            serial,
            customer_id,
            _cust_name,
            _city,
            product_name,
            product_size,
            unit_price,
            channel,
            payment_method,
            data_type,
            *rest,
        ) = (row + [""] * 12)[:12]
        size_g = int(float(product_size))
        flavor = product_name.strip()
        product_id = flavor_size_to_pid[(flavor, size_g)]
        order_date = _EXCEL_EPOCH + timedelta(days=int(float(serial)))
        src.orders.append(
            {
                "order_id": order_id,
                "order_date": order_date,
                "customer_id": customer_id,
                "product_id": product_id,
                "size_g": size_g,
                "unit_price": round(float(unit_price), 2),
                "channel": channel.strip(),
                "payment_method": payment_method.strip(),
            }
        )

    return src
