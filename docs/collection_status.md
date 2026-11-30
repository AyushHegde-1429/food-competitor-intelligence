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

## Snapshot history audit

The database contains 52 snapshots with collection-run records, all dated
2026-10-06, plus 46 earlier snapshots without run records dated 2026-09-02
through 2026-10-05. Data reliability is under review.

  ## Platform terms

  Fetched once on 2026-11-26:

  - `https://www.talabat.com/robots.txt` returned a robots file containing
    `User-agent: *` and sitemap URLs, with no `Allow` or `Disallow` directives
    in the fetched response. No access permission or restriction is inferred
    from this observation.
  - `https://www.talabat.com/uae/terms-and-conditions` returned HTTP 404. No
    terms passage was available from that URL; it was not retried.

  The current Talabat collector sends this `User-Agent` value, which presents
  the request as a browser:

  ```text
  Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36
  ```

  The collector does not use this as a workaround for access blocking.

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
