"""T9: idempotent load into PostgreSQL."""
from __future__ import annotations

import psycopg  # noqa: F401

DDL = """
CREATE SCHEMA IF NOT EXISTS shipfast;
CREATE TABLE IF NOT EXISTS shipfast.shipments (
    shipment_id    text PRIMARY KEY,
    customer_phone text,
    carrier_code   text NOT NULL,
    origin_city    text NOT NULL,
    dest_city      text NOT NULL,
    created_at     timestamp NOT NULL,
    promised_date  date,
    weight_kg      numeric(10,3) NOT NULL,
    cost           numeric(14,2) NOT NULL,
    currency       char(3) NOT NULL,
    status         text NOT NULL,
    updated_at     timestamp NOT NULL
);
"""

insert_sql = """
INSERT INTO shipfast.shipments
    (shipment_id, customer_phone, carrier_code, origin_city, dest_city, created_at,
     promised_date, weight_kg, cost, currency, status, updated_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (shipment_id) DO UPDATE SET
    customer_phone = EXCLUDED.customer_phone,
    carrier_code = EXCLUDED.carrier_code,
    origin_city = EXCLUDED.origin_city,
    dest_city = EXCLUDED.dest_city,
    created_at = EXCLUDED.created_at,
    promised_date = EXCLUDED.promised_date,
    weight_kg = EXCLUDED.weight_kg,
    cost = EXCLUDED.cost,
    currency = EXCLUDED.currency,
    status = EXCLUDED.status,
    updated_at = EXCLUDED.updated_at
WHERE EXCLUDED.updated_at > shipfast.shipments.updated_at
"""


def load_shipments(clean, dsn: str) -> None:
    """T9. Create the table if needed and upsert `clean` (re-running must not duplicate; older data never wins)."""
    table = clean.astype(object).where(clean.notna(), None)

    values = []
    for rec in table.to_dict("records"):
        values.append((
            rec["shipment_id"],
            rec["customer_phone"],
            rec["carrier_code"],
            rec["origin_city"],
            rec["dest_city"],
            rec["created_at"],
            rec["promised_date"],
            rec["weight_kg"],
            rec["cost"],
            rec["currency"],
            rec["status"],
            rec["updated_at"],
        ))

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(DDL)
            if len(values) > 0:
                cur.executemany(insert_sql, values)
