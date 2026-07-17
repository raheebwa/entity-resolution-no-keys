# O(n) cross-source entity resolution — reference implementation

A standalone, runnable extraction of the entity-resolution algorithm from a
single-author medallion lakehouse over public-record data. It resolves the same
real-world place across two structurally incompatible sources — **with no shared
join key** — cleanly, in the standard library, without an O(n²) cross product and
without dropping the coordless rows that carry the facts the other source lacks.

The full architecture story is in the companion case study:
[**lakehouse-architecture**](https://github.com/raheebwa/lakehouse-architecture).

## The problem

Two sources describe the same places but share no identifier:

- **geo rows** — always coordinate-located, sparse contact facts (think
  OpenStreetMap points);
- **listings** — rich contact/price facts, but *often coordless* (think parsed
  travel-guide listings).

Three traps sink a naive implementation:

1. comparing every geo row against every listing is **O(n²)** — a cross product
   that doesn't scale;
2. "only match rows that both have coordinates" **silently drops** exactly the
   coordless listings that hold the facts the geo source lacks — you delete the
   reason you added the second source;
3. hashing an id from `name + coords` **collides** two same-named coordless rows
   into one — you lose data a second way.

## The approach

- a **~110 m coordinate grid** buckets located rows, so matching a listing means
  scanning its own cell and the eight neighbours — effectively **O(n)**;
- a **token-overlap coefficient** `|A ∩ B| / min(|A|,|B|)` matches dirty names
  after uppercasing and stripping business suffixes;
- **haversine** picks the nearest candidate within a 100 m radius;
- on a match, the **merge-primary is the row with more fields filled**, the geo
  source's coordinates always win, and `source_urls` / `licences` are unioned;
- **coordless listings are kept**, with a **dual hashing scheme** (`name + phone +
  source article` instead of `name + coords`) so same-named coordless rows get
  stable, non-colliding ids.

## Layout

| File | Role | Dependency |
|---|---|---|
| `resolver.py` | The algorithm — grid, haversine, token match, merge, dual hash | stdlib only |
| `sources.py` | Two synthetic in-memory sources (stand in for the real loaders) | stdlib only |
| `demo.py` | Runs the resolver and prints the unified set | stdlib only |
| `to_parquet.py` | *Optional* — persists the unified records to Parquet | `duckdb` |

The grid / haversine / token-overlap / merge / hash core in `resolver.py` is
**verbatim** from production; only the business suffixes are genericized and the
two real loaders are swapped for synthetic records. The data here is public
(OpenStreetMap / travel-guide shaped) — nothing redacted.

## Clone and run

Requires Python 3.10+ (uses `X | Y` type unions). No install needed for the demo:

```bash
git clone https://github.com/raheebwa/entity-resolution-no-keys && cd entity-resolution-no-keys
python demo.py
```

Expected output:

```
geo=3  listings=4  ->  unified=6

  89c999b209c47a9f  both      (0.31700,32.58100)      Riverside Hotel         phone=+256 000 000 001
  93364df2c350a8d3  listing   (coordless)             Nakato Guesthouse       phone=+256 000 000 002
  4de0073007de3a44  listing   (coordless)             Nakato Guesthouse       phone=+256 000 000 003
  aef1ee6fc3107fec  listing   (0.36600,29.98000)      Rwenzori Backpackers    phone=+256 000 000 004
  05cf8dd9b9a406b1  geo       (0.42200,33.20400)      Blue Nile Cafe          phone=-
  ac044aae07378fe3  geo       (-0.60900,30.64800)     Kingfisher Lodge        phone=-

  all 6 ids unique — coordless rows did not collide.
```

Read that output as the proof:

- **Riverside Hotel** (geo) and **Riverside Hotel Ltd** (listing) merged into one
  `both` row — fuzzy name + ~40 m apart — keeping the geo coordinates and the
  listing's phone;
- both **Nakato Guesthouse** rows survived as *distinct* coordless entities (the
  dual hash did its job — same name, different ids);
- **Rwenzori Backpackers** had no nearby geo match, so it passed through
  listing-only;
- the two unmatched geo rows (**Blue Nile Cafe**, **Kingfisher Lodge**) passed
  through geo-only.

### Optional: persist to Parquet (the silver-layer step)

```bash
pip install -r requirements.txt
python to_parquet.py
```

Writes `venues.parquet` (typed, zstd-compressed) and reads it back — the only
place DuckDB is used, kept out of the core so the resolver stays dependency-free.

## Tuning

Four knobs at the top of `resolver.py`: `DEDUP_RADIUS_M` (match radius),
`NAME_OVERLAP_MIN` (name-match strictness), `GRID_DEG` (bucket size — keep it ≳
the match radius so a true match never straddles more than the 3×3 neighbourhood),
and `BIZ_SUFFIXES` (tokens stripped before name comparison — set these to your
domain's noise words).

## Author

**Aheebwa Ramadhan** — founder-engineer at [Badrama Technologies](https://badrama.com). Payments and messaging infrastructure, East Africa.

Extracted from the lakehouse described in the [architecture case study](https://github.com/raheebwa/lakehouse-architecture) — one of a series at **[badrama.com](https://badrama.com)**.
