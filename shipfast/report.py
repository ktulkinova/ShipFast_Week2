"""T8: carrier report."""
from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = ["carrier_code", "carrier_name", "shipments", "delivered", "on_time_rate",
                  "avg_transit_hours", "revenue_usd"]


def carrier_report(clean: pd.DataFrame, metrics: pd.DataFrame, carriers: list[dict], get_rate) -> pd.DataFrame:
    """T8. One row per carrier in carriers.json, sorted by carrier_code. get_rate(date, currency) -> float."""
    by_shipment = {}
    for rec in metrics.to_dict("records"):
        by_shipment[rec["shipment_id"]] = rec

    acc = {}
    for item in carriers:
        acc[item["code"]] = {
            "title": item["name"],
            "count": 0,
            "done": 0,
            "in_time": 0,
            "with_promise": 0,
            "hour_list": [],
            "usd": 0.0,
        }

    for rec in clean.to_dict("records"):
        if rec["status"] == "cancelled":
            continue
        if rec["carrier_code"] not in acc:
            continue
        box = acc[rec["carrier_code"]]

        box["count"] += 1
        per_usd = get_rate(rec["created_at"].date(), rec["currency"])
        box["usd"] += float(rec["cost"]) / per_usd

        extra = by_shipment.get(rec["shipment_id"])
        if extra is None:
            continue
        if not pd.isna(extra["delivered_at"]):
            box["done"] += 1
            if not pd.isna(extra["transit_hours"]):
                box["hour_list"].append(extra["transit_hours"])
        if not pd.isna(extra["on_time"]):
            box["with_promise"] += 1
            if extra["on_time"]:
                box["in_time"] += 1

    lines = []
    for code in sorted(acc):
        box = acc[code]

        share = None
        if box["with_promise"] > 0:
            share = round(box["in_time"] / box["with_promise"], 4)

        mean_hours = None
        if len(box["hour_list"]) > 0:
            mean_hours = round(sum(box["hour_list"]) / len(box["hour_list"]), 2)

        lines.append({
            "carrier_code": code,
            "carrier_name": box["title"],
            "shipments": box["count"],
            "delivered": box["done"],
            "on_time_rate": share,
            "avg_transit_hours": mean_hours,
            "revenue_usd": round(box["usd"], 2),
        })

    table = pd.DataFrame(lines, columns=REPORT_COLUMNS, dtype=object)
    table["shipments"] = table["shipments"].astype(int)
    table["delivered"] = table["delivered"].astype(int)
    table["revenue_usd"] = table["revenue_usd"].astype(float)
    return table
