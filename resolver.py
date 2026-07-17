#!/usr/bin/env python3
"""O(n) cross-source entity resolution — the core algorithm.

Two sources describe the same real-world places but share no join key:

  A. geo rows  — always coordinate-located, sparse contact facts.
  B. listings  — rich contact/price facts, but often COORDLESS.

The resolution avoids all three traps a naive version falls into:

  1. an O(|A| x |B|) cross product         -> a ~110 m coordinate grid,
                                              so matching scans a 3x3
                                              neighbourhood: effectively O(n);
  2. dropping coordless rows (which hold    -> coordless listings are KEPT and
     the facts source A lacks)                 passed through untouched;
  3. id collisions when two same-named      -> a dual hashing scheme keys
     coordless rows hash together              coordless rows on name+phone+
                                               source instead of name+coords.

The grid / haversine / token-overlap / merge / hash core here is verbatim from
the production venue-resolution stage of a public-record lakehouse (it fused
OpenStreetMap points with travel-guide listings). Business suffixes are
genericized; nothing else changed.

Pure standard library — no third-party dependency.
"""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict

# --- Tunable knobs ---------------------------------------------------------
DEDUP_RADIUS_M = 100.0            # two rows are the same place within this
NAME_OVERLAP_MIN = 0.6           # token-overlap coefficient threshold
GRID_DEG = 0.001                 # ~110 m cells for the spatial match bucket
BIZ_SUFFIXES = frozenset({       # stripped before name comparison (generic)
    "INC", "LLC", "LTD", "LIMITED", "CO", "CORP", "GROUP",
})

# Scalar fields that count toward "more fields filled" + carried on merge.
MERGE_FIELDS = ("name", "phone", "website", "price_text", "opening_hours", "sub_type")


# --------------------------------------------------------------------------- #
# Name normalisation + fuzzy match
# --------------------------------------------------------------------------- #
def name_tokens(name: str | None) -> frozenset[str]:
    """Uppercase, drop punctuation + business suffixes -> token set."""
    if not name:
        return frozenset()
    cleaned = "".join(c if c.isalnum() else " " for c in name.upper())
    return frozenset(t for t in cleaned.split() if t and t not in BIZ_SUFFIXES)


def name_match(a: frozenset[str], b: frozenset[str]) -> bool:
    """Token-overlap coefficient |A n B| / min(|A|,|B|) >= NAME_OVERLAP_MIN."""
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= NAME_OVERLAP_MIN


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.asin(math.sqrt(h))


def _filled(rec: dict) -> int:
    return sum(1 for f in MERGE_FIELDS if rec.get(f))


# --------------------------------------------------------------------------- #
# Merge two matched records
# --------------------------------------------------------------------------- #
def merge(primary: dict, secondary: dict, lat: float, lon: float) -> dict:
    """`primary` has >= filled fields; coordinates already chosen by the caller
    (the geo source wins). source_urls + licences unioned; source='both'."""
    merged = {"lat": lat, "lon": lon, "source": "both"}
    for f in MERGE_FIELDS:
        merged[f] = primary.get(f) or secondary.get(f)
    seen, urls = set(), []
    for u in (*primary["source_urls"], *secondary["source_urls"]):
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
    merged["source_urls"] = urls
    merged["licences"] = list(dict.fromkeys((*primary["licences"], *secondary["licences"])))
    return merged


# --------------------------------------------------------------------------- #
# The dedup itself — O(n) via grid bucketing
# --------------------------------------------------------------------------- #
def dedup(geo_rows: list[dict], listings: list[dict]) -> list[dict]:
    """Match each listing to a nearby same-named geo row; merge on hit, else
    keep both. Coordless listings pass through untouched."""
    grid: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for rec in geo_rows:
        cell = (int(rec["lat"] // GRID_DEG), int(rec["lon"] // GRID_DEG))
        grid[cell].append(rec)

    merged_geo: set[int] = set()   # id() of geo rows consumed by a merge
    unified: list[dict] = []

    for w in listings:
        if w["lat"] is None or w["lon"] is None:
            # Coordless content can't be geo-matched. Pass it through rather
            # than drop the contact facts it carries. (A region-scoped name
            # dedup against geo rows is a deliberate future refinement.)
            unified.append(w)
            continue
        ci, cj = int(w["lat"] // GRID_DEG), int(w["lon"] // GRID_DEG)
        best, best_d = None, DEDUP_RADIUS_M
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for o in grid.get((ci + di, cj + dj), ()):
                    if id(o) in merged_geo:
                        continue
                    if not name_match(w["_tokens"], o["_tokens"]):
                        continue
                    d = haversine_m(w["lat"], w["lon"], o["lat"], o["lon"])
                    if d <= best_d:
                        best, best_d = o, d
        if best is None:
            unified.append(w)
        else:
            merged_geo.add(id(best))
            primary, secondary = (best, w) if _filled(best) >= _filled(w) else (w, best)
            # geo coordinates win — `best` is always a geo row here.
            unified.append(merge(primary, secondary, best["lat"], best["lon"]))

    for o in geo_rows:
        if id(o) not in merged_geo:
            unified.append(o)
    return unified


def entity_id(name: str | None, lat: float | None, lon: float | None,
              extra: str = "") -> str:
    """Stable id. Coordless rows key on name + `extra` (phone + source article)
    instead of coords, so same-named coordless rows don't collide."""
    n = (name or "").strip().upper()
    if lat is None or lon is None:
        key = f"{n}|NOCOORD|{extra}"
    else:
        key = f"{n}|{round(lat, 4)}|{round(lon, 4)}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def id_for(rec: dict) -> str:
    """entity_id for a unified record, building the coordless `extra` key."""
    extra = f"{rec.get('phone') or ''}|{(rec.get('source_urls') or [''])[0]}"
    return entity_id(rec.get("name"), rec["lat"], rec["lon"], extra)
