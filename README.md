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
