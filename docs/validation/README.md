# Phase 4 basket validation

Use the sheet to compare Cartly's menu-based basket estimate with the app's
checkout view. Validate each basket within 2 hours of its `collected_at`
timestamp, use the same delivery address in both apps, and do not apply promo
codes. Start with prepaid/card payment; record the payment method and time of
day in their respective columns.

The CSV template is [baskets_template.csv](./baskets_template.csv). The export
script fills the Cartly-side fields and leaves app-observation fields blank.
It writes one row per item per platform; `cartly_subtotal` and
`cartly_service_fee_estimate` are repeated for each item row from the same
basket and platform. The `location` cell includes country, city, and area.
`address_or_distance` is left blank for the validator to record the address
used (or a measured distance, if that is what is available).

Example:

```powershell
python scripts/export_basket.py `
  --restaurant "McDonald's" `
  --country UAE `
  --city Dubai `
  --location "Dubai Silicon Oasis" `
  --item "1 pc McPops" 1 `
  --item "3 pcs Chicken Tenders" 2 `
  --db "C:\data\food_competitor.db" `
  --output "basket-validation.csv"
```

`--db` is required. The exporter never defaults to the repository database:
it opens only the explicitly supplied path read-only, copies it to a temporary
database, and runs `/cart/compare` against the copy. The selected database
itself is never passed to the API app for writes. Cartly's service-fee value
is an unverified estimate from the API, not an app-observed fee.

## Validation protocol

1. Export the basket from the explicitly selected snapshot database.
2. Before validating, confirm that the snapshot was collected no more than
   2 hours ago. Re-export from a newer snapshot if needed.
3. Open the specified restaurant in each delivery app using the same delivery
   address. Record the address or measured distance in `address_or_distance`;
   do not change the address during the comparison.
4. Add the listed quantities without applying promo codes. Use prepaid/card
   payment first and record it in `payment_method`. If you also check cash,
   record any displayed cash-handling fee in `cash_handling_fee_shown`.
5. Record the validation date/time and time of day in `validated_at` and
   `time_of_day`.
6. Enter app-observed unit prices, subtotal, pre-discount subtotal, fees,
   discount, tax, and checkout total in the corresponding `app_*` fields.
   Leave fields blank when the app does not show the value.
7. Note unavailable items, changed names, or other relevant differences.
