"""T5–T6: tracking events and delivery metrics."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import parse_datetime

fields = ["event_id", "shipment_id", "type", "ts"]


def decode_line(text):
    try:
        item = json.loads(text)
    except ValueError:
        return None
    if not isinstance(item, dict):
        return None

    for key in fields:
        v = item.get(key)
        if not isinstance(v, str) or v.strip() == "":
            return None

    try:
        when = parse_datetime(item["ts"])
    except ValueError:
        return None

    return {
        "event_id": item["event_id"],
        "shipment_id": item["shipment_id"],
        "type": item["type"],
        "ts": when,
    }


def read_events(folder) -> tuple[pd.DataFrame, dict]:
    """T5. Read every *.jsonl file in folder -> (events DataFrame, stats dict)."""
    stats = {"files": 0, "lines": 0, "bad_lines": 0, "duplicates": 0, "events": 0}
    kept = []
    known_ids = set()

    jsonl_files = sorted(pathlib.Path(folder).glob("*.jsonl"))
    for one_file in jsonl_files:
        stats["files"] += 1
        with open(one_file, encoding="utf-8") as fh:
            for text in fh:
                text = text.strip()
                if text == "":
                    continue
                stats["lines"] += 1

                item = decode_line(text)
                if item is None:
                    stats["bad_lines"] += 1
                    continue

                if item["event_id"] in known_ids:
                    stats["duplicates"] += 1
                    continue
                known_ids.add(item["event_id"])
                kept.append(item)

    events = pd.DataFrame(kept, columns=fields)
    events["ts"] = pd.to_datetime(events["ts"])
    events = events.sort_values(["ts", "event_id"]).reset_index(drop=True)
    stats["events"] = len(events)
    return events, stats


def delivery_metrics(clean: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """T6. One row per clean shipment: shipment_id, delivered_at, transit_hours, on_time."""
    arrivals = {}
    for sid, kind, when in zip(events["shipment_id"], events["type"], events["ts"]):
        if kind != "delivered":
            continue
        if sid not in arrivals:
            arrivals[sid] = []
        arrivals[sid].append(when)

    result = []
    for rec in clean.to_dict("records"):
        start = rec["created_at"]
        deadline = rec["promised_date"]

        arrived = None
        if rec["status"] != "cancelled":
            for when in arrivals.get(rec["shipment_id"], []):
                if when < start:
                    continue
                if arrived is None or when < arrived:
                    arrived = when

        hours = None
        in_time = None
        if arrived is not None:
            hours = round((arrived - start).total_seconds() / 3600, 2)
            if not pd.isna(deadline):
                in_time = arrived.date() <= deadline

        result.append({
            "shipment_id": rec["shipment_id"],
            "delivered_at": arrived,
            "transit_hours": hours,
            "on_time": in_time,
        })

    metrics = pd.DataFrame(result, columns=["shipment_id", "delivered_at", "transit_hours", "on_time"], dtype=object)
    metrics = metrics.sort_values("shipment_id").reset_index(drop=True)
    return metrics
