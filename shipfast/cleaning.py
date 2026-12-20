"""T4: shipment cleaning."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight  # noqa: F401

CLEAN_COLUMNS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
                 "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]

allowed_status = ["created", "in_transit", "delivered", "cancelled", "lost"]


def load_reference(data_dir) -> tuple[list[dict], dict]:
    """Given: returns (carriers, cities) from carriers.json and cities.json."""
    d = pathlib.Path(data_dir)
    carriers = json.loads((d / "carriers.json").read_text(encoding="utf-8"))["carriers"]
    cities = json.loads((d / "cities.json").read_text(encoding="utf-8"))
    return carriers, cities


def read_shipments(path) -> pd.DataFrame:
    """Given: every column as a string, empty cells as "" (not NaN)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def fix_status(s):
    s = s.strip().lower()
    s = s.replace("-", "_").replace(" ", "_")
    if s == "canceled":
        s = "cancelled"
    return s


def inspect_version(rec, known_carriers, city_map):
    try:
        born = parse_datetime(rec["created_at"])
        deadline = parse_date(rec["promised_date"])
    except ValueError:
        return None, "BAD_DATE"
    if born is None:
        return None, "BAD_DATE"

    try:
        kilos = parse_weight(rec["weight_kg"])
    except ValueError:
        return None, "BAD_WEIGHT"
    if kilos is None or kilos <= 0:
        return None, "BAD_WEIGHT"

    try:
        price = parse_amount(rec["cost"])
    except ValueError:
        return None, "BAD_COST"
    if price is None or price <= 0:
        return None, "BAD_COST"

    code = rec["carrier_code"].strip().upper()
    if code not in known_carriers:
        return None, "UNKNOWN_CARRIER"

    city_from = city_map.get(rec["origin_city"].strip().casefold())
    city_to = city_map.get(rec["dest_city"].strip().casefold())
    if city_from is None or city_to is None:
        return None, "UNKNOWN_CITY"

    state = fix_status(rec["status"])
    if state not in allowed_status:
        return None, "BAD_STATUS"

    ready = {
        "shipment_id": rec["shipment_id"].strip(),
        "customer_phone": normalize_phone(rec["customer_phone"]),
        "carrier_code": code,
        "origin_city": city_from,
        "dest_city": city_to,
        "created_at": born,
        "promised_date": deadline,
        "weight_kg": kilos,
        "cost": price,
        "currency": rec["currency"].strip().upper(),
        "status": state,
        "updated_at": parse_datetime(rec["updated_at"]),
    }
    return ready, None


def clean_shipments(raw: pd.DataFrame, carriers: list[dict], cities: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T4. Returns (clean, rejects). See TASKS.md for the exact rules, columns and order."""
    known_carriers = []
    for item in carriers:
        known_carriers.append(item["code"])

    city_map = {}
    for main_name, other_names in cities.items():
        city_map[main_name.strip().casefold()] = main_name
        for other in other_names:
            city_map[other.strip().casefold()] = main_name

    bad = []
    newest = {}
    line_no = 0
    for rec in raw.to_dict("records"):
        line_no += 1
        sid = rec["shipment_id"].strip()
        if sid == "":
            bad.append({"row": line_no, "shipment_id": "", "reason": "MISSING_ID"})
            continue
        changed = parse_datetime(rec["updated_at"])
        if sid not in newest or changed >= newest[sid][2]:
            newest[sid] = [line_no, rec, changed]

    good = []
    for sid in newest:
        line_no = newest[sid][0]
        rec = newest[sid][1]
        ready, why = inspect_version(rec, known_carriers, city_map)
        if why is None:
            good.append(ready)
        else:
            bad.append({"row": line_no, "shipment_id": sid, "reason": why})

    clean = pd.DataFrame(good, columns=CLEAN_COLUMNS, dtype=object)
    clean["created_at"] = pd.to_datetime(clean["created_at"])
    clean["updated_at"] = pd.to_datetime(clean["updated_at"])
    clean["weight_kg"] = clean["weight_kg"].astype(float)
    clean = clean.sort_values("shipment_id").reset_index(drop=True)

    rejects = pd.DataFrame(bad, columns=["row", "shipment_id", "reason"])
    rejects["row"] = rejects["row"].astype(int)
    rejects = rejects.sort_values("row").reset_index(drop=True)

    return clean, rejects
