# Collection status

## Latest collection observations

- The three Talabat collection requests for McDonald's, KFC, and Nando's at
  Dubai Silicon Oasis returned HTTP 403. Their observed durations were
  approximately 0.5 to 1.6 seconds.
- Noon Food collection for KFC at Dubai Silicon Oasis failed validation on
  `Mighty Zinger Meal`.
- The latest snapshot dates observed during the audit were 2026-10-06.
- The meaning of Talabat's `deliveryFee` field remains unresolved. The
  collector requests could not provide payload evidence for this field.

## Scheduler platform control

`SCHEDULE_PLATFORMS` is a comma-separated allowlist for scheduled collection.
It defaults to `Noon Food`; Talabat targets are skipped unless `Talabat` is
included explicitly. This setting controls scheduler target selection and
does not change API access or platform data already stored in the database.

## Phase 4 fallback

Until the collection and fee questions are resolved, Phase 4 validation can
use hand-recorded menu prices alongside the delivery-app checkout totals.
Record the collection time, validation time, address, and time of day with
each observation.
