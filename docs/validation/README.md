# Phase 4 basket validation

Use the sheet to compare Cartly's menu-based basket estimate with the app's
checkout view. Validate each basket within 2 hours of its `collected_at`
timestamp, use the same delivery address represented by the country, city, and
location, and do not apply promo codes. Record the time of day in `notes` for
each validation.

The CSV template is [baskets_template.csv](./baskets_template.csv). The export
script fills the Cartly-side fields and leaves app-side values blank. It writes
one row per item per platform; `cartly_subtotal` is repeated for each item row
from the same basket and platform. The `location` cell includes country, city,
and location so the tested address context is preserved.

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

`--db` is optional. Without it, the script uses a new isolated temporary
database, not the repository's default database. When `--db` is supplied, the
script opens that database read-only, copies it to a temporary database, and
runs `/cart/compare` against the copy. The selected database itself is never
passed to the API app for writes.

## Validation protocol

1. Export the basket from the selected snapshot database.
2. Before validating, confirm that the snapshot was collected no more than
   2 hours ago. Re-export from a newer snapshot if needed.
3. Open the specified restaurant in each delivery app at the same address.
   Do not change the address during the comparison.
4. Add the listed quantities without applying promo codes or other discounts.
5. Record the validation time of day in `notes`, then enter the app's observed
   unit prices, subtotal, fees, discount, tax, and total in the `app_*` fields.
6. Note any unavailable items, changed names, or other relevant differences.
