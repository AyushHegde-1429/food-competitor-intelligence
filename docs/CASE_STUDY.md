# Cartly case study

## Scope and method

This case study uses existing stored snapshots for configured Talabat and
Noon Food restaurant menus in Dubai, UAE. The parity calculation uses the
latest successful snapshot at each exact restaurant, country, city,
location, and platform identity. It includes only basket-eligible menu
items and compares normalized names; it does not infer a match from similar
wording.

The snapshot-history audit found 52 snapshots with collection-run records,
all dated 2026-10-06, plus 46 earlier snapshots without run records dated
2026-09-02 through 2026-10-05. Data reliability is under review. The
run-record snapshots alone do not provide a multi-day time series.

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

## Menu parity

The eight exact restaurant/location pairs with successful snapshots from
both platforms are:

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
| **Weighted total** | **8 paired identities** | **1,068 / 1,424** | **75.00%** |

The figures are based on the latest successful snapshot for each platform
and exact location identity. Locations represented on only one platform are
not included in the paired total.

## Matching decision

A report-only formatting normalization audit over the same paired menus
changed the aggregate from 1,068 / 1,424 to 1,071 / 1,421. That is three
additional shared names, equivalent to 0.21% of the original union; the
resulting normalized parity is 75.37%. The earlier proposal's acceptance
gate was approximately 25% for formatting/encoding-only gains. The observed
0.21% is below that gate, so the broader fuzzy matching layer remains
shelved. These figures measure name overlap only; no fuzzy precision or
recall has been established.

## Fee observations

For the latest successful snapshot of each restaurant/location/platform
identity:

| Platform | Delivery fee `NULL` | AED 0.00 | Positive | Service fee `NULL` |
|---|---:|---:|---:|---:|
| Talabat | 0 / 14 | 14 / 14 | 0 / 14 | 14 / 14 |
| Noon Food | 0 / 12 | 7 / 12 | 5 / 12 | 12 / 12 |

The five positive Noon Food delivery-fee values were AED 2.90, AED 3.90, or
AED 4.90. The Talabat collector reads the source `deliveryFee` field, but
its meaning has not been independently verified. Three later Talabat
collection attempts returned HTTP 403 before payload data was available.
Service fees were not present in the stored menu snapshots.

## Checkout validation

**Not yet completed.** The stored data does not establish how menu estimates
compare with platform checkout totals. The recorded menu and fee observations
must not be presented as checkout validation.

## Results to add after Phase 4 validation

> TODO: Add the number of baskets checked, validation date range, and
> platforms covered from hand-recorded observations.

> TODO: Add basket-level subtotal and checkout-total differences using the
> validation sheet. Include the collection time, validation time, exact
> address, and time of day for each observation.

> TODO: Reassess fee behavior only with documented source or checkout
> evidence. Do not interpret an unavailable fee as zero.
