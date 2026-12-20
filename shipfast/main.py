"""T10: the pipeline.

    python -m shipfast.main --data data --out out --api-url http://localhost:8000 --api-key dev-key [--dsn ...]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .api import ApiClient
from .cleaning import clean_shipments, load_reference, read_shipments
from .events import delivery_metrics, read_events
from .load import load_shipments
from .report import carrier_report


def num_text(v, places):
    if v is None:
        return ""
    return f"{v:.{places}f}"


def time_text(v):
    if v is None:
        return ""
    return v.strftime("%Y-%m-%d %H:%M:%S")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--api-url", required=True)
    ap.add_argument("--api-key", required=True)
    ap.add_argument("--dsn", help="optional: also load the clean shipments into PostgreSQL")
    a = ap.parse_args(argv)

    os.makedirs(a.out, exist_ok=True)

    carriers, cities = load_reference(a.data)
    raw = read_shipments(os.path.join(a.data, "shipments.csv"))
    clean, rejects = clean_shipments(raw, carriers, cities)
    print("shipments:", len(raw), "rows,", len(clean), "clean,", len(rejects), "rejected")

    events, ev_stats = read_events(os.path.join(a.data, "events"))
    metrics = delivery_metrics(clean, events)
    print("events:", ev_stats)

    api = ApiClient(a.api_url, a.api_key)
    by_carrier = carrier_report(clean, metrics, carriers, api.get_rate)
    people = api.get_all_customers()
    print("customers:", len(people))

    if a.dsn:
        load_shipments(clean, a.dsn)
        print("loaded to postgres")

    t1 = clean.copy()
    t1["created_at"] = [time_text(v) for v in t1["created_at"]]
    t1["updated_at"] = [time_text(v) for v in t1["updated_at"]]
    t1["weight_kg"] = [num_text(v, 3) for v in t1["weight_kg"]]
    t1["cost"] = [num_text(v, 2) for v in t1["cost"]]
    t1.to_csv(os.path.join(a.out, "clean_shipments.csv"), index=False)

    rejects.to_csv(os.path.join(a.out, "rejects.csv"), index=False)

    t2 = metrics.copy()
    t2["delivered_at"] = [time_text(v) for v in t2["delivered_at"]]
    t2["transit_hours"] = [num_text(v, 2) for v in t2["transit_hours"]]
    t2["on_time"] = t2["on_time"].map({True: "true", False: "false"})
    t2.to_csv(os.path.join(a.out, "delivery_metrics.csv"), index=False)

    t3 = by_carrier.copy()
    t3["on_time_rate"] = [num_text(v, 4) for v in t3["on_time_rate"]]
    t3["avg_transit_hours"] = [num_text(v, 2) for v in t3["avg_transit_hours"]]
    t3["revenue_usd"] = [num_text(v, 2) for v in t3["revenue_usd"]]
    t3.to_csv(os.path.join(a.out, "carrier_report.csv"), index=False)

    reason_counts = {}
    for why in sorted(rejects["reason"]):
        reason_counts[why] = reason_counts.get(why, 0) + 1

    info = {
        "rows_read": len(raw),
        "clean": len(clean),
        "rejected": len(rejects),
        "rejects_by_reason": reason_counts,
        "events": ev_stats,
        "customers": len(people),
    }
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=2)

    print("output folder:", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
