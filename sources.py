#!/usr/bin/env python3
"""Two synthetic in-memory sources standing in for the real loaders.

In the production pipeline these are:
  * GEO_ROWS  <- OpenStreetMap points (Overpass API), always coordinate-located;
  * LISTINGS  <- travel-guide listing templates, rich facts, often coordless.

Here they are hand-written records so the resolver runs with zero I/O and zero
network. The record shape is exactly what `resolver.dedup` expects.
"""

from __future__ import annotations

from resolver import name_tokens


def _mk(name, lat, lon, source, url, licence, **facts) -> dict:
    """Build one record in the shape the resolver expects, with `_tokens`
    precomputed (the real loaders do this at parse time)."""
    rec = {
        "name": name, "lat": lat, "lon": lon,
        "phone": None, "website": None, "price_text": None,
        "opening_hours": None, "sub_type": None,
        "source": source, "source_urls": [url], "licences": [licence],
    }
    rec.update(facts)
    rec["_tokens"] = name_tokens(name)
    return rec


# Source A: always geo-located, sparse facts.
GEO_ROWS = [
    _mk("Riverside Hotel Ltd", 0.31700, 32.58100, "geo",
        "https://example.org/geo/1", "OpenData: ODbL-1.0", sub_type="hotel"),
    _mk("Blue Nile Cafe",       0.42200, 33.20400, "geo",
        "https://example.org/geo/2", "OpenData: ODbL-1.0", sub_type="cafe"),
    _mk("Kingfisher Lodge",    -0.60900, 30.64800, "geo",
        "https://example.org/geo/3", "OpenData: ODbL-1.0", sub_type="lodge"),
]

# Source B: rich facts, some COORDLESS (lat/lon None).
LISTINGS = [
    # ~40 m from geo/1 with a fuzzy-matching name -> should MERGE.
    _mk("Riverside Hotel", 0.31735, 32.58105, "listing",
        "https://example.org/guide/riverside", "Guide: CC-BY-SA-4.0",
        phone="+256 000 000 001", price_text="from $40"),
    # Coordless but carries a phone -> should be KEPT, not dropped.
    _mk("Nakato Guesthouse", None, None, "listing",
        "https://example.org/guide/nakato", "Guide: CC-BY-SA-4.0",
        phone="+256 000 000 002", price_text="from $18"),
    # Another coordless with the SAME name -> must NOT collide with the above.
    _mk("Nakato Guesthouse", None, None, "listing",
        "https://example.org/guide/nakato-annex", "Guide: CC-BY-SA-4.0",
        phone="+256 000 000 003"),
    # No nearby geo match -> passes through as listing-only.
    _mk("Rwenzori Backpackers", 0.36600, 29.98000, "listing",
        "https://example.org/guide/rwenzori", "Guide: CC-BY-SA-4.0",
        phone="+256 000 000 004"),
]
