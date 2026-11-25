# Cartly — Food Delivery Intelligence

Cartly is a Python-based historical intelligence layer for food-delivery market comparison. It preserves the existing FastAPI + SQLite structure and focuses on evidence-based intelligence rather than fake demand or speculative customer metrics.

## Architecture

- `main.py`: collection entry point and scheduler-ready runner
- `database.py`: persistence, matching, historical intelligence, and reporting
- `api.py`: FastAPI endpoints for analysis and operational workflows
- `collectors/`: platform-specific collectors for Talabat and Noon Food
- `configurations.py`: verified restaurant/platform/location catalog
- `generate_report.py`: lightweight HTML restaurant parity report

## Setup

1. Create and activate the virtual environment.
2. Install dependencies from `requirements.txt`.
3. Run the app or collection commands from the project root.

## Full collection command

Daily full collection is supported through the existing configuration catalog:

```bash
python main.py --all
```

Single-restaurant collection remains supported:

```bash
python main.py --platform "Talabat" --country "UAE" --city "Dubai" --restaurant "McDonald's" --location "Dubai Silicon Oasis"
```

## Scheduler guidance

Use an OS scheduler for daily runs. For Windows Task Scheduler, schedule `python main.py --all` once per day. This keeps the project scheduler-ready without introducing a heavy dependency.

## Analysis and report commands

```bash
python generate_report.py --restaurant "McDonald's" --country "UAE" --city "Dubai" --location "Dubai Silicon Oasis" --output "reports/mcdonalds.html"
```

Regenerate the production validation report from the populated database explicitly:

```powershell
python main.py --production-report --production-database "$HOME\food-competitor-intelligence\food_competitor.db" --production-report-output reports/cartly_production_validation.md
```

The report command opens the source database read-only, analyzes a temporary SQLite backup, and writes only the Markdown report.

## API coverage

Key endpoints include:

- `/market-analysis`
- `/data-quality`
- `/health-report`
- `/collection-health`
- `/price-gap-analysis`
- `/collection-runs`
- `/item-matches`
- `/item-matching/evaluation`
- `POST /item-match-candidates/review`
- `/item-match-candidates`
- `/menu-parity`
- `/price-history`
- `/deal-intelligence`
- `/competitive-price`
- `/menu-intelligence`
- `/cart/compare`
- `/checkout-feedback`
- `POST /checkout-validation`
- `GET /checkout-validation`
- `/saved-baskets`
- `POST /saved-baskets/{basket_id}/compare`
- `/restaurant-parity`
- `/meta/locations`
- `/meta/restaurants`
- `/meta/summary`
- `/menu`

## Frontend API

The JSON below is illustrative only; it is not live or seeded data.

### Configuration

`CARTLY_DB_PATH` selects the SQLite database. When unset or empty, Cartly uses the legacy relative `food_competitor.db` path. `CORS_ORIGINS` accepts comma-separated browser origins; whitespace and empty entries are ignored. With no origins configured, cross-origin access remains disabled. Credentials are enabled only when an explicit origin list is configured.

### `GET /meta/locations`

Returns distinct configured locations found in actual snapshot or collection-run records. Each entry has `country`, `city`, and the exact configured `location` identifier. Invalid/incomplete identities are omitted. An empty database returns `[]`.

Illustrative success response:

```json
[
	{"country": "UAE", "city": "Dubai", "location": "Dubai Silicon Oasis"}
]
```

Illustrative empty response:

```json
[]
```

### `GET /meta/restaurants`

Required query parameter: `location`. Optional filters: `country`, `city`. The location must exist in database records and match the configured catalog. Duplicate snapshots do not duplicate restaurant/platform identities.

Each result contains `restaurant` (display name), `restaurant_id` (the identifier accepted by `/menu`), `platform`, `location`, `country`, and `city`.

Missing `location` returns HTTP 422; an unknown location returns HTTP 404. If a location name matches multiple cities/countries, HTTP 400 asks for `city` and/or `country`; Cartly never chooses a match silently.

Illustrative response:

```json
[
	{
		"restaurant": "McDonald's",
		"restaurant_id": "McDonald's",
		"platform": "Talabat",
		"location": "Dubai Silicon Oasis",
		"country": "UAE",
		"city": "Dubai"
	}
]
```

### `GET /menu`

Required: `restaurant`, `location`. Optional: `platform`, `q`, `limit` (default 50, range 1-100), and `country`/`city` to resolve an otherwise ambiguous location. The limit applies independently per platform. Search is a case-insensitive substring match on item names.

Only the newest snapshot or collection attempt for the exact restaurant, platform, and configured location is considered. Closed, failed, empty, invalid, or missing current data returns no items and reports the state and `checked_at`; it never falls back to older prices. A stale but valid snapshot returns its real items with the existing freshness status/label and `should_refresh=true`. Unknown prices and availability remain `null`; invalid stored prices are not returned as valid prices. Invalid limits return HTTP 422; unknown location, restaurant, or unsupported platform returns HTTP 404; ambiguous location returns HTTP 400.

Illustrative closed newest-snapshot response:

```json
{
	"restaurant": "McDonald's",
	"restaurant_id": "McDonald's",
	"location": "Dubai Silicon Oasis",
	"country": "UAE",
	"city": "Dubai",
	"q": null,
	"limit": 50,
	"limit_scope": "per_platform",
	"platforms": [
		{
			"platform": "Talabat",
			"restaurant": "McDonald's",
			"location": "Dubai Silicon Oasis",
			"status": "closed",
			"available": false,
			"snapshot_id": 123,
			"checked_at": "2026-10-16T10:00:00+00:00",
			"age_minutes": 5,
			"freshness_status": "fresh",
			"freshness_label": "Prices checked 5 min ago",
			"should_refresh": true,
			"invalid_item_count": 0,
			"items_truncated": false,
			"items": []
		}
	]
}
```

Illustrative stale-but-valid item response (the values are examples, not current prices):

```json
{
	"platform": "Talabat",
	"restaurant": "McDonald's",
	"location": "Dubai Silicon Oasis",
	"status": "available",
	"available": true,
	"snapshot_id": 122,
	"checked_at": "2026-10-14T10:00:00+00:00",
	"freshness_status": "stale",
	"should_refresh": true,
	"items": [
		{
			"name": "Example item",
			"price": null,
			"price_status": "unknown",
			"available": null,
			"category": null,
			"platform_item_id": null,
			"platform": "Talabat",
			"restaurant": "McDonald's",
			"location": "Dubai Silicon Oasis",
			"checked_at": "2026-10-14T10:00:00+00:00",
			"status": "available",
			"freshness_status": "stale",
			"freshness_label": "Prices may be outdated — checked 2 days ago"
		}
	]
}
```

Illustrative error response:

```json
{"detail": "Configured location not found"}
```

### `GET /meta/summary`

Returns distinct configured location, platform, and restaurant counts, the latest run whose status is `success`, and a freshness distribution using the existing `fresh`, `recent`, `aging`, and `stale` thresholds. Attempts without a valid snapshot contribute to `unknown`; they do not become successful collection timestamps. Duplicate snapshots do not increase identity counts.

Illustrative empty-database response:

```json
{
	"locations": [],
	"location_count": 0,
	"platforms": [],
	"platform_count": 0,
	"restaurant_count": 0,
	"latest_successful_collection_at": null,
	"freshness_distribution": {"fresh": 0, "recent": 0, "aging": 0, "stale": 0, "unknown": 0}
}
```

## Data pipeline

The pipeline records snapshots, menu items, collection runs, canonical items, and deterministic item mappings. Unknown values remain `NULL` and are never fabricated.

Evaluate item matching with a JSON file containing labeled pairs (`expected_match` must be a JSON boolean):

```bash
python main.py --evaluate-item-matches item_match_labels.json
```

The same dataset can be submitted as `{"pairs": [...]}` to `POST /item-matching/evaluation`. Evaluation predictions use exact normalized names only. `GET /item-match-candidates` returns deterministic suggestions for a specific restaurant, market, and location; suggestions are not mappings until explicitly confirmed through `POST /item-match-candidates/review`.

## Intelligence layer

The project supports:

- collection logging and retry-friendly execution
- exact normalized item matching
- market and price-gap analysis
- deal intelligence against historical observations
- menu parity and basket comparison
- trust feedback and saved-basket foundations
- restaurant parity monitoring

`POST /checkout-validation` records a real platform checkout observation separately from ordinary feedback. `GET /checkout-validation` calculates accuracy metrics only from records explicitly written through this validation route; with none present, it returns `no real checkout validations yet`. `/cart/compare` adds an evidence-based `trust` explanation while retaining its existing fields and Cartly Score values.

`POST /saved-baskets/{basket_id}/compare` stores a comparison-history snapshot and reports detected changes against the prior comparison. Its first call returns `no_previous_comparison`; it does not send notifications.

`GET /price-gap-analysis` requires restaurant, country, city, location, `platform_a`, and `platform_b`; optional `days` and `item_limit` bound the historical window and returned item details. It uses valid available menu prices joined by confirmed `exact_normalized` mappings only. Snapshot pairs must be within 24 hours. A platform winner is reported only with at least three comparable items and a strict majority cheaper count; otherwise it is `null`.

`GET /collection-health` summarizes stored run outcomes and snapshot evidence, including per-platform/per-restaurant status, failure streaks, freshness, output counts, item-count drops, and configured platform coverage. `GET /health-report` combines those findings with `/data-quality` checks. Its status is `unhealthy` when any errors exist, `warning` when warnings exist and there are no errors, otherwise `healthy`; no numeric health score is fabricated. `total_checks` counts rule groups, not rows or findings.

## Limitations

This project does not claim:

- fake demand or popularity
- fake profitability
- customer preference
- live checkout accuracy without actual checkout data
- automatic AI matching

It also avoids cross-location or cross-restaurant mixing, and does not fabricate historical observations.
