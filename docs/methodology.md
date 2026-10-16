# Cartly methodology

## Collection methodology

The project collects the latest available menu and metadata for the configured restaurant/platform/location combinations. Each collection run is logged in the `collection_runs` table with the runtime fields required for operational visibility: platform, restaurant, country, city, location, start/end timestamps, status, items collected, and errors.

A full daily run is performed via:

```bash
python main.py --all
```

This keeps the system scheduler-ready without introducing a heavy processing framework.

## Known total definition

Known totals include only the item subtotal plus any non-NULL fee, discount, or tax values stored in the snapshot. Unknown components remain `NULL` and are not assumed to be zero. Cartly therefore distinguishes clearly between item subtotal, delivery fee, service fee, tax, discount, known total, and unknown components.

## Freshness methodology

Snapshot freshness is evaluated from the collection timestamp. The basket comparison logic keeps fresh, recent, aging, and stale states explicit and deterministically derived from the data in the snapshot. Stale data is reported, not silently replaced.

## Menu parity

Menu parity compares exact normalized item names across available full-menu snapshots for the same restaurant and location. It does not infer demand, popularity, or profitability. It reports shared items, platform-only items, and a parity score based on the overlap of usable items.

## Item matching

Item matching is deterministic and exact-normalized by design. The system uses canonical item tables, platform item mappings, and review/reject states. Supported methods are `exact_normalized`, `deterministic_rule`, and `manual`.

The system explicitly avoids embeddings, LLM matching, and fuzzy AI matching.

Matching evaluation accepts actual labeled item pairs scoped by restaurant and location. Predictions apply the same exact-normalized name rule; precision, recall, and F1 are calculated only from the submitted labels and are not reported as baseline claims. The CLI accepts a JSON array or an object with a `pairs` array using `restaurant`, `location`, `platform_a`, `item_a`, `platform_b`, `item_b`, and boolean `expected_match` fields.

The legacy count-based `GET /item-matching/evaluation` remains available for compatibility and is explicitly marked unverified; use the labeled-pair POST route or CLI for measured results.

Candidate suggestions are generated only from the latest snapshots for the same restaurant, market, and location. Names must normalize exactly or have at least 0.8 token Jaccard overlap across at least two tokens; when both prices exist for a non-exact name pair, they must be within 20%. Suggestions are read-only until explicitly reviewed. Confirmation creates/updates mappings with `manual_review`; rejection is retained as a rejected mapping and is not treated as a match.

The data-quality report includes structured issue status, severity, identity, snapshot ID, issue type, and message. Duplicate normalized names are grouped per snapshot and classified deterministically as exact duplicate records, same source item repeated with differing attributes, explicit variant/modifier, or normalization collision. Original names, source IDs/attributes, and duplicate excess count are reported; no menu record is removed.

Collector price parsing accepts a complete numeric value (optionally with AED/Dhs currency notation) and never extracts digits from arbitrary text. Malformed nonempty source values are retained as text in SQLite's flexible `price_aed` column; zero, negative, malformed, and non-finite values are excluded from analytics and reported with reason. Missing prices remain `NULL`. The schema's additive `menu_status` field distinguishes available, explicitly empty, closed, and not-collected new snapshots. Missing/malformed parser structure raises a parser-specific failed collection run; explicit empty/closed results remain successful collection outcomes.

Snapshots with zero `menu_items` but existing `item_prices` are classified as `legacy_item_prices_only`, not empty menus. True empty snapshots include a reason: source-returned empty, closed/unavailable, or unknown source state. No historical snapshot/menu row is rewritten.

The report continues to check item-count changes outside 0.5x-2x recent median when the baseline is at least five items, fees outside 0-1000 AED, and snapshots older than 30 days. Collection target conditions are reported per target as not executable, never collected, repeated failures, latest failed/partial, empty/closed, legacy partial, stale success, current data, or unavailable freshness. Existing freshness bands and stale thresholds are unchanged. Only executable catalog targets define expected platform coverage.

## Price-gap methodology

`GET /price-gap-analysis` filters by exact restaurant, country, city, location, and platform pair. It reads valid positive available rows from `menu_items`; an item is comparable only through a `confirmed` `exact_normalized` mapping whose normalized name equals the canonical name. Candidate, review, manual, unavailable, malformed, zero, and negative-price rows are excluded.

Snapshots are paired one-to-one by nearest collection time, with a maximum 24-hour separation. This avoids pairing unrelated visits and excludes unmatched history. The signed food-price difference is platform A minus platform B; absolute gap is its magnitude. Percentage gap is absolute gap divided by the lower of the two positive prices. Median and P90 use linear interpolation over the current paired snapshots' comparable items. Threshold percentages count items whose relative gap is strictly greater than 5% or 10%.

Fee comparisons use only `fee_observations` attached to paired snapshots. Missing and invalid fees remain null; median food-price differences and median fee differences are reported separately, without attributing causality. Cheapest-platform change rate is transitions divided by consecutive paired observations per item, aggregated across items. A current platform winner requires at least three comparable items and a strict majority of those items cheaper on that platform. Below that threshold the winner is null with `insufficient_data`; a tie or lack of a strict majority is `no_clear_winner`.

## Collection and data health

`GET /collection-health` uses actual `collection_runs`, snapshots, and item rows. Failure rate counts failed runs divided by all runs; partial runs have a separate count. Durations and output counts use only stored values. A run's snapshot item count falls back to stored `item_prices` only when it has no `menu_items` rows.

Health findings use fixed reported thresholds: a restaurant is stale after 7 days without a successful run or snapshot, a snapshot is stale after 30 days, repeated failure means three consecutive failed/partial attempts, and an item-count drop means below half the recent median when at least five baseline items exist. Platform coverage is compared only with executable configured targets at the same exact location.

`GET /health-report` combines data-quality and collection findings, deduplicating the same snapshot/run finding. `total_checks` counts rule groups executed, not individual rows. Errors are high/error severity; warnings are medium/warning; informational findings are low/info. Overall status is `unhealthy` if errors exist, otherwise `warning` if warnings exist, otherwise `healthy`; informational findings do not lower status. No weighted or arbitrary health score is calculated. Empty collection history is a warning because health cannot be inferred from absent observations.

## Checkout validation and basket trust

Only `POST /checkout-validation` writes rows marked `real_checkout`; ordinary `checkout-feedback` rows are excluded from checkout-accuracy metrics. A valid checkout requires positive finite Cartly and actual totals and a complete Cartly basket comparison. Absolute error is `abs(actual - Cartly)`, and percentage error is absolute error divided by the actual checkout total. Classifications are exact (zero difference), within 1%, within 5%, over 5%, or unable to validate. Within-1 and within-5 rates are cumulative. With no real validation records, the API returns zero counts, null rates/errors, and `no real checkout validations yet`.

The `/cart/compare` `trust` object is deterministic and does not change existing confidence or Cartly Score fields. HIGH requires a complete fresh basket, all cost components known, and at least five scoped real checkout validations. MEDIUM is used when those hard requirements pass but data is aging or a non-major component remains unknown. LOW is used for incomplete baskets, stale/unavailable data, unknown delivery/service fees, or fewer than five real validation samples. Missing costs remain null; no fee is estimated.

Saved-basket comparisons append persisted snapshots. The first comparison reports `no_previous_comparison`; subsequent checks compare the cheapest platform, per-platform known totals, savings, requested-item availability, and unit prices. Material item-price change means a change strictly greater than 5% relative to the prior positive price. Availability and price changes are reported only when both historical comparison results exist; no notification is sent.

## Winner analysis

Winner analysis reports the frequency with which a platform is the cheapest observed platform for comparable items and tracks winner stability across observations. It is a descriptive summary only and does not infer customer preference or success.

## Limitations

The system does not claim:

- live pricing unless the data was newly collected
- demand or popularity without separate research
- profitability without operational data
- customer preference without behavioral evidence
- checkout accuracy unless actual checkout feedback exists

Unknown values are never converted to zero, and no fabricated historical observations are introduced.
