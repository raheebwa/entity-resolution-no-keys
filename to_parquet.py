#!/usr/bin/env python3
"""Optional: persist the unified records to Parquet via DuckDB.

The resolver itself is pure stdlib. In the real lakehouse the unified records
land in a typed Parquet file (the silver layer). This shows that final step —
the only place DuckDB is needed — kept separate so `demo.py` runs with zero
installs.

    pip install duckdb
    python to_parquet.py            # writes ./venues.parquet, then reads it back
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from resolver import dedup, id_for
from sources import GEO_ROWS, LISTINGS

OUT = Path(__file__).resolve().parent / "venues.parquet"

DDL = """
CREATE TABLE venues (
    entity_id VARCHAR, name VARCHAR, sub_type VARCHAR,
    lat DOUBLE, lon DOUBLE, phone VARCHAR, website VARCHAR,
    price_text VARCHAR, opening_hours VARCHAR, source VARCHAR,
    source_urls VARCHAR[], licence VARCHAR
)
"""


def _row(rec: dict) -> tuple:
    return (
        id_for(rec), rec.get("name"), rec.get("sub_type"),
        rec["lat"], rec["lon"], rec.get("phone"), rec.get("website"),
        rec.get("price_text"), rec.get("opening_hours"), rec["source"],
        rec["source_urls"], " | ".join(rec["licences"]),
    )


def main() -> None:
    unified = dedup(GEO_ROWS, LISTINGS)
    con = duckdb.connect(":memory:")
    con.execute(DDL)
    con.executemany(
        "INSERT INTO venues VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [_row(r) for r in unified],
    )
    con.execute(f"COPY venues TO '{OUT}' (FORMAT parquet, COMPRESSION zstd)")
    print(f"wrote {OUT}")
    rows = con.execute(
        f"SELECT source, count(*) FROM read_parquet('{OUT}') GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    print("by source:", dict(rows))


if __name__ == "__main__":
    main()
