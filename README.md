# Cartly

Cartly compares restaurant menu snapshots from Talabat and Noon Food in
Dubai, UAE. It stores collection history, identifies exact-normalized menu
overlap, and estimates basket costs from known menu prices and known cost
components. It does not represent a platform checkout or promise that a menu
snapshot is still current.

## Architecture

```mermaid
flowchart LR
    Browser["React + TypeScript frontend"] -->|"HTTP API requests"| API["FastAPI API"]
    API --> DB[("SQLite database")]
    Scheduler["Sequential scheduler"] --> Collectors["Talabat / Noon Food collectors"]
    Collectors --> Platforms["Platform endpoints"]
    Collectors --> DB
    DB --> Snapshots["Collection runs, snapshots, menu items"]
    Snapshots --> Analytics["Parity, price history, basket comparison"]
    Analytics --> API
```

The scheduler and API share one SQLite database. Collection runs are
sequential, use a per-host delay, and open a cooldown circuit after repeated
HTTP 403/429 responses. The scheduler records failed or blocked attempts
without replacing the last successful snapshot.

## Data model

| Table | Purpose |
|---|---|
| `collection_runs` | Target identity, timing, outcome, error, and optional snapshot reference for each attempt |
| `restaurant_snapshots` | Platform, restaurant, market/location, collection time, status, and recorded cost metadata |
| `menu_items` | Item names, prices, availability, category, and source item IDs for a snapshot |
| `item_prices` | Legacy price rows retained for compatibility |
| `canonical_items`, `item_mappings` | Canonical item records and reviewed platform mappings |
| `scheduler_heartbeat` | Most recent scheduler run summary |
| `checkout_feedback`, `checkout_validations` | Feedback and explicitly recorded checkout-validation evidence |
| `saved_baskets` | Saved basket inputs and comparison history |

Snapshots are append-oriented evidence. A failed collection does not rewrite
an earlier snapshot. The API reports the state and timestamp of the relevant
collection attempt instead of silently substituting an older menu.

The database contains 52 snapshots with collection-run records, all dated
2026-10-06, and 46 earlier snapshots without run records, dated 2026-09-02
through 2026-10-05. Data reliability is under review.

## What the history can and cannot show

The database contains 98 snapshots, including 46 without collection-run
records; 27 of those 46 have no menu rows. The usable multi-date price
comparisons are the 2026-10-05 to 2026-10-06 pairs and the 2026-09-08 to
2026-10-06 McDonald's / Dubai Media City / Talabat pair. Other populated
snapshots do not establish additional multi-date comparisons for this study.

Across 16 restaurant/location/platform identities with 2,579 shared priced
items on 2026-10-05 and 2026-10-06, four item prices changed. The median
absolute percentage change was 0%; the maximum was 66.67%. There were 18
distinct normalized item names added and 92 removed between the paired
menus. The four price changes were KFC / Dubai Silicon Oasis / Noon Food
sauces, each changing from AED 3.00 to AED 1.00.

For McDonald's / Dubai Media City / Talabat, 217 shared priced items were
compared between 2026-09-08 and 2026-10-06. Two prices changed; the median
absolute percentage change was 0%, the maximum was 2.70%, with 10 names
added and 8 removed. Hot Honey McCrispy Medium Meal changed from AED 37.00
to AED 36.00; Hot Honey McCrispy Large Meal changed from AED 40.00 to AED
39.00.

These are two-date snapshot comparisons, not evidence of a trend. Price
volatility is not reported because the history is insufficient for its
minimum snapshot-count and date-span requirements. Discount authenticity
is not computed because no original-price field is stored.

## Duplicate menu rows and category coverage

Across all snapshots, Talabat has 662 more menu rows than distinct platform
item IDs (about 9.9%); Noon Food has no excess rows. The duplicates
appear to be caused by items listed in several menu sections. Saravanaa
Bhavan on Talabat has about two rows per item. The 6 October Saravanaa
snapshot retained 57.7% of the 5 October names and is treated as unreliable;
the cause is not established. Category coverage on distinct items is 9.4%
for Talabat and 82.6% for Noon Food. The real database is migrated only on
first use of the current code.

## Matching and measured parity

Basket matching is exact-normalized, not fuzzy. The basket eligibility helper
uses the item's normalized name and excludes rows with unknown, invalid, or
non-positive prices, unavailable items, modifiers, and add-ons. Similar names
are not treated as the same item unless their normalized keys are equal.

The latest successful data audit found eight restaurant/location identities
with snapshots from both platforms. Across those pairs there were 1,068
shared eligible names in a union of 1,424 names: **75.00% weighted exact
parity**. A separate report-only formatting normalization (NFKC, casefold,
punctuation-to-space, ampersand expansion, whitespace collapse, and joining
digit/letter spacing) yielded 1,071 shared names in a 1,421-name union:
three additional shared names, or 0.21% of the original union. That measured
formatting-only uplift is below the approximately 25% gate used when the
proposed fuzzy layer was considered. The fuzzy layer therefore remains
shelved; this does not establish precision or recall for semantic matches.

| Restaurant | Location | Shared / union | Exact parity |
|---|---|---:|---:|
| Jazeel | Dubai Silicon Oasis | 68 / 109 | 62.39% |
| KFC | Dubai Silicon Oasis | 72 / 83 | 86.75% |
| Laffah | Dubai Silicon Oasis | 179 / 179 | 100.00% |
| McDonald's | Deira | 204 / 288 | 70.83% |
| McDonald's | Dubai Silicon Oasis | 208 / 284 | 73.24% |
| Nando's | Dubai Silicon Oasis | 98 / 113 | 86.73% |
| Subway | Dubai Silicon Oasis | 168 / 178 | 94.38% |
| Zaatar w Zeit | Dubai Silicon Oasis | 71 / 190 | 37.37% |

These are menu-parity observations from the stored snapshots, not a measured
checkout success rate. The denominator is the union of eligible normalized
names for each exact restaurant/market/location pair.

## Freshness and cost estimates

Cartly stores snapshots with their collection timestamps. Freshness labels
are calculated from snapshot age; `GET /health/collection` also reports
whether each platform's latest successful snapshot is older than twice the
scheduler interval. A stale label is a warning about age, not a refresh or a
claim that a platform has been checked at request time.

Basket item subtotals are calculated from eligible menu prices and requested
quantities. A known total includes only cost components that have values in
the snapshot; unavailable fees, discounts, or tax remain unknown rather than
being silently converted to zero. The comparison basis indicates whether
known costs or item subtotals can be compared consistently. An estimated
total is not a platform checkout total.

Stored fee observations show why this distinction matters: among the latest
successful snapshots, Talabat had a recorded delivery fee of AED 0.00 in 14
of 14 platform/location records, while Noon Food had AED 0.00 in 7 of 12 and
a positive recorded fee in 5 of 12. The meaning of Talabat's source
`deliveryFee` value has not been independently established. Service fees
were unavailable (`NULL`) in all 26 records.

## Current scope and limitations

- The configured market represented by the stored data is Dubai, UAE.
- The two configured delivery platforms are Talabat and Noon Food.
- Matching is exact-normalized; semantic or fuzzy matches are not asserted.
- Snapshot data is historical evidence, not a live menu or checkout quote.
- The latest snapshot date observed in the database audit was 2026-10-06.
- Three Talabat collection requests for McDonald's, KFC, and Nando's at
  Dubai Silicon Oasis returned HTTP 403. The Talabat access path remains
  unresolved; the scheduler does not attempt to work around access blocks.
- Checkout validation against platform receipts has not been completed.
- SQLite allows one writer at a time. WAL and a busy timeout help readers and
  the sequential scheduler coexist, but do not support multi-writer scaling.

See [docs/collection_status.md](./docs/collection_status.md) for recent
collection observations, [docs/methodology.md](./docs/methodology.md) for
calculation details, and [docs/DEPLOY.md](./docs/DEPLOY.md) for deployment
limits and setup.

## Data location

Cartly selects its SQLite database with `CARTLY_DB_PATH`. If the variable is
unset or empty, it uses `food_competitor.db` in the current working
directory. Avoid keeping a database in a synchronized folder such as
OneDrive. For a local Windows copy outside the repository, this task backed
up the existing database to `C:\cartly-data\food_competitor.db` using
SQLite's backup API; the original file was left unchanged.

Set the path in PowerShell before starting the API or scheduler:

```powershell
$env:CARTLY_DB_PATH = "C:\cartly-data\food_competitor.db"
```

In Docker Compose, the API and scheduler use `/data/food_competitor.db` on
their shared persistent volume.

## Brand independence

Cartly is an independent project and is not affiliated with or endorsed by Talabat, Noon Food or any restaurant shown. Brand names and logos belong to their owners.

## Run locally

### Backend API

Use Python 3.11 or newer and install the backend dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn api:app --reload --host 127.0.0.1 --port 8000
```

Set `CARTLY_DB_PATH` as described in [Data location](#data-location). Set
`CORS_ORIGINS` to a comma-separated list of allowed browser origins; an empty
value disables cross-origin browser access. Data-writing API routes require
`CARTLY_ADMIN_TOKEN`.

### Scheduler

The scheduler requires `SCHEDULE_INTERVAL_MINUTES` to be at least 60; its
default is 180 minutes. It collects targets sequentially, with a default
five-second per-host minimum delay plus up to three seconds of jitter.

```powershell
python scheduler.py --once
python scheduler.py --loop
```

After two consecutive 403/429 responses from a host, the scheduler marks
remaining targets at that host as blocked for the default 12-hour cooldown.
It continues with other hosts and does not retry the blocked host in the same
run.

### Frontend

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

`VITE_API_BASE` defaults to `/api`; the Vite development proxy forwards API
requests to the local backend. Set it to the API origin when building the
frontend for a separately hosted API.

### Tests and build

Run the backend tests with `pytest` installed in the active Python
environment. Point the test run at a disposable database path:

```powershell
$env:CARTLY_DB_PATH = Join-Path $env:TEMP "cartly-test.sqlite"
python -m pytest -q
Remove-Item Env:CARTLY_DB_PATH
```

Run frontend checks from `frontend`:

```powershell
npm test
npm run build
```

The API's interactive documentation is available at `/docs` while the
backend is running.
