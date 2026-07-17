#!/usr/bin/env python3
"""Run the resolver over the two synthetic sources and print the unified set."""

from resolver import dedup, id_for
from sources import GEO_ROWS, LISTINGS

if __name__ == "__main__":
    unified = dedup(GEO_ROWS, LISTINGS)
    print(f"geo={len(GEO_ROWS)}  listings={len(LISTINGS)}  ->  unified={len(unified)}\n")
    for rec in unified:
        coords = f"({rec['lat']:.5f},{rec['lon']:.5f})" if rec["lat"] is not None else "(coordless)"
        print(f"  {id_for(rec)}  {rec['source']:8s}  {coords:22s}  "
              f"{rec.get('name'):22s}  phone={rec.get('phone') or '-'}")
    ids = [id_for(r) for r in unified]
    assert len(ids) == len(set(ids)), "id collision detected"
    print(f"\n  all {len(ids)} ids unique — coordless rows did not collide.")
