# Cartly Production Validation Report

- Generated (UTC): 2026-10-08T17:09:40.787547+00:00
- Source database: `C:\Users\hegde\food-competitor-intelligence\food_competitor.db`
- Source SHA-256: `127bbc38050f635080ba90ade5353a8aafd6174c40100c5729336a361d48a56a`
- Source integrity: `ok` (read-only connection plus temporary SQLite backup snapshot).
- Production database writes: `none`; source checksum was verified unchanged after analysis.
- Historical window: 37 days, starting at the oldest parseable persisted snapshot.

## A. Executive Summary

- Restaurant-market records with snapshots: **12**; restaurant-location scopes including configured scopes: **25**.
- Valid two-platform price-gap comparisons: **9**; comparable item observations: **1257**.
- Scopes/pairs with insufficient comparison data: **16**.
- Collection health: **warning**; overall health: **unhealthy**.
- Data-quality findings: **129 errors**, **994 warnings**, **639 informational**.
- These are internal persisted-data findings only. No live platform accuracy or checkout accuracy is claimed.

## B. Dataset Coverage

- Snapshots: **98**; menu rows: **14657**; fee observations: **26**.
- Restaurants: **12**; platforms: **2** (Noon Food, Talabat); non-empty locations: **15**.
- Latest snapshot freshness bands: fresh **0**, recent **0**, aging **0**, stale **33**, unavailable **0**.

### Restaurant/Location Platform Coverage

| Restaurant | Country | City | Location | Platforms represented | Talabat data | Noon Food data | Two-platform comparison | Configured platforms missing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bikanervala | UAE | Dubai | Al Furjan Pavilion, Al Furjan, Dubai | Noon Food | No | Yes | insufficient comparison data | None |
| Bikanervala | UAE | Dubai | Discovery Gardens | Noon Food | No | Yes | insufficient comparison data | None |
| Bikanervala | UAE | Dubai | International City | Talabat | Yes | No | insufficient comparison data | None |
| Burger King | UAE | Dubai | 24MX+V25 Dubai - United Arab Emirates | Noon Food | No | Yes | insufficient comparison data | None |
| Burger King | UAE | Dubai | Discovery Gardens | Noon Food | No | Yes | insufficient comparison data | None |
| Burger King | UAE | Dubai | Dubai Silicon Oasis | Talabat | Yes | No | insufficient comparison data | None |
| Jazeel | UAE | Dubai | Dubai Silicon Oasis | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| KFC | UAE | Dubai | 499W+W8 Dubai - United Arab Emirates | Noon Food | No | Yes | insufficient comparison data | None |
| KFC | UAE | Dubai | Dubai Silicon Oasis | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| Laffah | UAE | Dubai | Dubai Silicon Oasis | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| McDonald's | UAE | Dubai | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | Noon Food | No | Yes | insufficient comparison data | None |
| McDonald's | UAE | Dubai | Deira | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| McDonald's | UAE | Dubai | Dubai Media City | Talabat | Yes | No | insufficient comparison data | None |
| McDonald's | UAE | Dubai | Dubai Silicon Oasis | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| Nando's | UAE | Dubai | Dubai Silicon Oasis | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| Saravana Bhavan | UAE | Dubai | Al Karama | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| Saravanaa Bhavan | UAE | Dubai | Karama | Noon Food | No | Yes | insufficient comparison data | None |
| Saravanaa Bhavan | UAE | Dubai | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | Noon Food | No | Yes | insufficient comparison data | None |
| Subway | UAE | Dubai | Discovery Gardens | Noon Food | No | Yes | insufficient comparison data | None |
| Subway | UAE | Dubai | Dubai Silicon Oasis | Noon Food, Talabat | Yes | Yes | comparison possible | None |
| Subway | UAE | Dubai | FB03, Jumeirah Park Pavilion, Al Worood, Al Asayel Street, Jumeirah Park, Dubai | Noon Food | No | Yes | insufficient comparison data | None |
| The Cheesecake Factory | UAE | Dubai | DIFC | Talabat | Yes | No | insufficient comparison data | None |
| Wagamama | UAE | Dubai | Dubai Hills | None | No | No | insufficient comparison data | talabat |
| Wagamama Restaurant | UAE | Dubai | Dubai Hills | Talabat | Yes | No | insufficient comparison data | None |
| Zaatar w Zeit | UAE | Dubai | Dubai Silicon Oasis | Noon Food, Talabat | Yes | Yes | comparison possible | None |

### Latest Snapshot per Restaurant/Platform/Location

| Restaurant | Country | City | Location | Platform | Snapshot ID | Collected at | Freshness | Age minutes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bikanervala | UAE | Dubai | Al Furjan Pavilion, Al Furjan, Dubai | Noon Food | 21 | 2026-09-08T14:50:38.814562 | stale | 43519 |
| Bikanervala | UAE | Dubai | Discovery Gardens | Noon Food | 82 | 2026-10-06T17:15:24.588741 | stale | 3054 |
| Bikanervala | UAE | Dubai | International City | Talabat | 81 | 2026-10-06T17:15:22.049209 | stale | 3054 |
| Burger King | UAE | Dubai | 24MX+V25 Dubai - United Arab Emirates | Noon Food | 19 | 2026-09-08T14:39:28.402442 | stale | 43530 |
| Burger King | UAE | Dubai | Discovery Gardens | Noon Food | 78 | 2026-10-06T17:15:14.144080 | stale | 3054 |
| Burger King | UAE | Dubai | Dubai Silicon Oasis | Talabat | 77 | 2026-10-06T17:15:09.602288 | stale | 3054 |
| Jazeel | UAE | Dubai | Dubai Silicon Oasis | Noon Food | 94 | 2026-10-06T17:15:47.565325 | stale | 3053 |
| Jazeel | UAE | Dubai | Dubai Silicon Oasis | Talabat | 93 | 2026-10-06T17:15:45.299988 | stale | 3053 |
| KFC | UAE | Dubai | 499W+W8 Dubai - United Arab Emirates | Noon Food | 18 | 2026-09-08T14:39:22.050436 | stale | 43530 |
| KFC | UAE | Dubai | Dubai Silicon Oasis | Noon Food | 76 | 2026-10-06T17:15:08.181814 | stale | 3054 |
| KFC | UAE | Dubai | Dubai Silicon Oasis | Talabat | 75 | 2026-10-06T17:15:05.591849 | stale | 3054 |
| Laffah | UAE | Dubai | Dubai Silicon Oasis | Noon Food | 90 | 2026-10-06T17:15:39.821332 | stale | 3054 |
| Laffah | UAE | Dubai | Dubai Silicon Oasis | Talabat | 89 | 2026-10-06T17:15:36.282750 | stale | 3054 |
| McDonald's | UAE | Dubai | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | Noon Food | 29 | 2026-09-08T15:00:57.465249 | stale | 43508 |
| McDonald's | UAE | Dubai | Deira | Noon Food | 97 | 2026-10-06T17:15:53.507098 | stale | 3053 |
| McDonald's | UAE | Dubai | Deira | Talabat | 96 | 2026-10-06T17:15:49.959689 | stale | 3053 |
| McDonald's | UAE | Dubai | Dubai Media City | Talabat | 73 | 2026-10-06T17:15:00.739951 | stale | 3054 |
| McDonald's | UAE | Dubai | Dubai Silicon Oasis | Noon Food | 74 | 2026-10-06T17:15:04.254672 | stale | 3054 |
| McDonald's | UAE | Dubai | Dubai Silicon Oasis | Talabat | 95 | 2026-10-06T17:15:48.732744 | stale | 3053 |
| Nando's | UAE | Dubai | Dubai Silicon Oasis | Noon Food | 88 | 2026-10-06T17:15:35.038942 | stale | 3054 |
| Nando's | UAE | Dubai | Dubai Silicon Oasis | Talabat | 87 | 2026-10-06T17:15:32.344249 | stale | 3054 |
| Saravanaa Bhavan | UAE | Dubai | Al Karama | Noon Food | 45 | 2026-10-05T20:10:39.158530 | stale | 4319 |
| Saravanaa Bhavan | UAE | Dubai | Al Karama | Talabat | 83 | 2026-10-06T17:15:25.906058 | stale | 3054 |
| Saravanaa Bhavan | UAE | Dubai | Karama | Noon Food | 84 | 2026-10-06T17:15:28.448159 | stale | 3054 |
| Saravanaa Bhavan | UAE | Dubai | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | Noon Food | 27 | 2026-09-08T14:53:33.064328 | stale | 43516 |
| Subway | UAE | Dubai | Discovery Gardens | Noon Food | 80 | 2026-10-06T17:15:20.442806 | stale | 3054 |
| Subway | UAE | Dubai | Dubai Silicon Oasis | Noon Food | 98 | 2026-10-06T17:15:58.183871 | stale | 3053 |
| Subway | UAE | Dubai | Dubai Silicon Oasis | Talabat | 79 | 2026-10-06T17:15:15.979267 | stale | 3054 |
| Subway | UAE | Dubai | FB03, Jumeirah Park Pavilion, Al Worood, Al Asayel Street, Jumeirah Park, Dubai | Noon Food | 13 | 2026-09-08T14:27:30.519288 | stale | 43542 |
| The Cheesecake Factory | UAE | Dubai | DIFC | Talabat | 85 | 2026-10-06T17:15:29.728018 | stale | 3054 |
| Wagamama Restaurant | UAE | Dubai | Dubai Hills | Talabat | 86 | 2026-10-06T17:15:31.114466 | stale | 3054 |
| Zaatar w Zeit | UAE | Dubai | Dubai Silicon Oasis | Noon Food | 92 | 2026-10-06T17:15:44.170383 | stale | 3053 |
| Zaatar w Zeit | UAE | Dubai | Dubai Silicon Oasis | Talabat | 91 | 2026-10-06T17:15:41.454380 | stale | 3053 |

## C. Price-Gap Findings

| Restaurant | Country | City | Location | Platform A | Platform B | Items | Median abs gap | Median gap % | P90 abs gap | P90 gap % | >5% different | >10% different | A cheaper | B cheaper | Equal | Winner | Latest delivery/service fee gap A-B |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Jazeel | UAE | Dubai | Dubai Silicon Oasis | Noon Food | Talabat | 69 | 0.00 | 0.00% | 0.00 | 0.00% | 2.90% | 0.00% | 3 | 0 | 66 | Not claimed (no_clear_winner) | 0.00 / Unavailable |
| KFC | UAE | Dubai | Dubai Silicon Oasis | Noon Food | Talabat | 92 | 0.00 | 0.00% | 0.00 | 0.00% | 7.61% | 7.61% | 0 | 7 | 85 | Not claimed (no_clear_winner) | 0.00 / Unavailable |
| Laffah | UAE | Dubai | Dubai Silicon Oasis | Noon Food | Talabat | 179 | 0.00 | 0.00% | 0.00 | 0.00% | 1.68% | 1.12% | 2 | 1 | 176 | Not claimed (no_clear_winner) | 0.00 / Unavailable |
| McDonald's | UAE | Dubai | Deira | Noon Food | Talabat | 221 | 0.00 | 0.00% | 0.00 | 0.00% | 0.00% | 0.00% | 0 | 0 | 221 | Not claimed (no_clear_winner) | 3.90 / Unavailable |
| McDonald's | UAE | Dubai | Dubai Silicon Oasis | Noon Food | Talabat | 225 | 0.00 | 0.00% | 0.00 | 0.00% | 0.00% | 0.00% | 0 | 0 | 225 | Not claimed (no_clear_winner) | 0.00 / Unavailable |
| Nando's | UAE | Dubai | Dubai Silicon Oasis | Noon Food | Talabat | 121 | 0.00 | 0.00% | 0.00 | 0.00% | 0.83% | 0.83% | 1 | 0 | 120 | Not claimed (no_clear_winner) | 0.00 / Unavailable |
| Saravana Bhavan | UAE | Dubai | Al Karama | Noon Food | Talabat | 110 | 4.40 | 25.00% | 6.81 | 25.00% | 99.09% | 99.09% | 0 | 110 | 0 | Talabat | Unavailable / Unavailable |
| Subway | UAE | Dubai | Dubai Silicon Oasis | Noon Food | Talabat | 168 | 0.00 | 0.00% | 0.00 | 0.00% | 0.00% | 0.00% | 0 | 0 | 168 | Not claimed (no_clear_winner) | 0.00 / Unavailable |
| Zaatar w Zeit | UAE | Dubai | Dubai Silicon Oasis | Noon Food | Talabat | 72 | 1.00 | 3.85% | 3.00 | 14.15% | 41.67% | 19.44% | 0 | 46 | 26 | Talabat | 0.00 / Unavailable |

- Confirmed mappings: **3978**; valid confirmed exact_normalized platform-item mappings: **3978**; shared canonical items across platforms: **1439**.

| Restaurant | Location | Platform A | Platform B | Paired transitions | Cheapest-platform changes | Change rate |
| --- | --- | --- | --- | --- | --- | --- |
| Jazeel | Dubai Silicon Oasis | Noon Food | Talabat | 138 | 0 | 0.00% |
| KFC | Dubai Silicon Oasis | Noon Food | Talabat | 182 | 4 | 2.20% |
| Laffah | Dubai Silicon Oasis | Noon Food | Talabat | 357 | 0 | 0.00% |
| McDonald's | Deira | Noon Food | Talabat | 442 | 0 | 0.00% |
| McDonald's | Dubai Silicon Oasis | Noon Food | Talabat | 225 | 0 | 0.00% |
| Nando's | Dubai Silicon Oasis | Noon Food | Talabat | 240 | 0 | 0.00% |
| Saravana Bhavan | Al Karama | Noon Food | Talabat | 0 | 0 | Unavailable |
| Subway | Dubai Silicon Oasis | Noon Food | Talabat | 232 | 0 | 0.00% |
| Zaatar w Zeit | Dubai Silicon Oasis | Noon Food | Talabat | 140 | 0 | 0.00% |

## D. Collection Health

- Runs: **52 total**, **52 successful**, **0 failed**, **0 partial**.
- Success rate: **100.00%**; failure rate: **0.00%**.
- Latest successful collection: **2026-10-06T14:15:58.216860+00:00** (source: collection_run); latest failed: **Unavailable**.
- Average recorded duration: **2.66 seconds**; snapshots produced: **52**; items reported produced: **10688**.
- Stale targets: **6**; stale snapshots: **29**; significant item-count drops: **0**.

### Per-Platform Collection Health

| Platform | Runs | Success | Failed | Partial | Success rate | Failure rate | Health |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Deliveroo | 0 | 0 | 0 | 0 | Unavailable | Unavailable | not_executable |
| DoorDash | 0 | 0 | 0 | 0 | Unavailable | Unavailable | not_executable |
| Grubhub | 0 | 0 | 0 | 0 | Unavailable | Unavailable | not_executable |
| Noon Food | 24 | 24 | 0 | 0 | 100.00% | 0.00% | warning |
| Ownly | 0 | 0 | 0 | 0 | Unavailable | Unavailable | not_executable |
| Swiggy | 0 | 0 | 0 | 0 | Unavailable | Unavailable | not_executable |
| Talabat | 28 | 28 | 0 | 0 | 100.00% | 0.00% | warning |
| Uber Eats | 0 | 0 | 0 | 0 | Unavailable | Unavailable | not_executable |
| Zomato | 0 | 0 | 0 | 0 | Unavailable | Unavailable | not_executable |

### Per-Target Collection Status

| Restaurant | Platform | Location | Configuration | Target status | Freshness | Latest snapshot | Reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| McDonald's | Talabat | Dubai Media City | executable | successful_but_stale | stale | 73 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| McDonald's | Noon Food | Dubai Silicon Oasis | executable | successful_but_stale | stale | 74 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| KFC | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 75 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| KFC | Noon Food | Dubai Silicon Oasis | executable | successful_but_stale | stale | 76 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Burger King | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 77 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Burger King | Noon Food | Discovery Gardens | executable | successful_but_stale | stale | 78 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Subway | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 79 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Subway | Noon Food | Discovery Gardens | executable | successful_but_stale | stale | 80 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Bikanervala | Talabat | International City | executable | successful_but_stale | stale | 81 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Bikanervala | Noon Food | Discovery Gardens | executable | successful_but_stale | stale | 82 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Saravanaa Bhavan | Talabat | Al Karama | executable | successful_but_stale | stale | 83 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Saravanaa Bhavan | Noon Food | Karama | executable | successful_but_stale | stale | 84 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| The Cheesecake Factory | Talabat | DIFC | executable | successful_but_stale | stale | 85 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Wagamama | Talabat | Dubai Hills | executable | successful_but_stale | stale | 86 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Nando's | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 87 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Nando's | Noon Food | Dubai Silicon Oasis | executable | successful_but_stale | stale | 88 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Laffah | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 89 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Laffah | Noon Food | Dubai Silicon Oasis | executable | successful_but_stale | stale | 90 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Zaatar w Zeit | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 91 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Zaatar w Zeit | Noon Food | Dubai Silicon Oasis | executable | successful_but_stale | stale | 92 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Jazeel | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 93 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Jazeel | Noon Food | Dubai Silicon Oasis | executable | successful_but_stale | stale | 94 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| McDonald's | Talabat | Dubai Silicon Oasis | executable | successful_but_stale | stale | 95 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| McDonald's | Talabat | Deira | executable | successful_but_stale | stale | 96 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| McDonald's | Noon Food | Deira | executable | successful_but_stale | stale | 97 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| Subway | Noon Food | Dubai Silicon Oasis | executable | successful_but_stale | stale | 98 | A persisted snapshot exists but exceeds the existing stale freshness threshold. |
| McDonald's | Noon Food | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | not_configured | not_executable | stale | 29 | Catalog status is not_configured; this target is not executable by the current collectors. |
| KFC | Noon Food | 499W+W8 Dubai - United Arab Emirates | not_configured | not_executable | stale | 18 | Catalog status is not_configured; this target is not executable by the current collectors. |
| Burger King | Noon Food | 24MX+V25 Dubai - United Arab Emirates | not_configured | not_executable | stale | 19 | Catalog status is not_configured; this target is not executable by the current collectors. |
| Subway | Noon Food | FB03, Jumeirah Park Pavilion, Al Worood, Al Asayel Street, Jumeirah Park, Dubai | not_configured | not_executable | stale | 13 | Catalog status is not_configured; this target is not executable by the current collectors. |
| Bikanervala | Noon Food | Al Furjan Pavilion, Al Furjan, Dubai | not_configured | not_executable | stale | 21 | Catalog status is not_configured; this target is not executable by the current collectors. |
| Wagamama Restaurant | Talabat | Dubai Hills | not_configured | not_executable | stale | 86 | Catalog status is not_configured; this target is not executable by the current collectors. |
| Saravanaa Bhavan | Noon Food | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | not_configured | not_executable | stale | 27 | Catalog status is not_configured; this target is not executable by the current collectors. |
| Saravanaa Bhavan | Noon Food | Al Karama | not_configured | not_executable | stale | 45 | Catalog status is not_configured; this target is not executable by the current collectors. |
| McDonald's | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| KFC | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Burger King | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Subway | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Pizza Hut | Talabat | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Pizza Hut | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Pizza Hut | Noon Food | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Bikanervala | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Saravanaa Bhavan | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| The Cheesecake Factory | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| The Cheesecake Factory | Noon Food | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Wagamama | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Wagamama | Noon Food | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Nando's | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Laffah | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Zaatar w Zeit | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Jazeel | Deliveroo | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| McDonald's | Swiggy | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| McDonald's | Zomato | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| McDonald's | Ownly | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| KFC | Swiggy | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| KFC | Zomato | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| KFC | Ownly | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Burger King | Swiggy | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Burger King | Zomato | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Burger King | Ownly | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Subway | Swiggy | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Subway | Zomato | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Subway | Ownly | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| McDonald's | DoorDash | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| McDonald's | Uber Eats | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| McDonald's | Grubhub | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| KFC | DoorDash | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| KFC | Uber Eats | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| KFC | Grubhub | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Burger King | DoorDash | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Burger King | Uber Eats | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Burger King | Grubhub | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Subway | DoorDash | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Subway | Uber Eats | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |
| Subway | Grubhub | (missing) | planned | not_executable | Unavailable | Unavailable | Catalog status is planned; this target is not executable by the current collectors. |

### Configured Platform Coverage

| Restaurant | Country | City | Location | Expected | Recent success | Missing | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| McDonald's | UAE | Dubai | Dubai Media City | talabat | talabat | None | complete |
| McDonald's | UAE | Dubai | Dubai Silicon Oasis | noon food, talabat | noon food, talabat | None | complete |
| KFC | UAE | Dubai | Dubai Silicon Oasis | noon food, talabat | noon food, talabat | None | complete |
| Burger King | UAE | Dubai | Dubai Silicon Oasis | talabat | talabat | None | complete |
| Burger King | UAE | Dubai | Discovery Gardens | noon food | noon food | None | complete |
| Subway | UAE | Dubai | Dubai Silicon Oasis | noon food, talabat | noon food, talabat | None | complete |
| Subway | UAE | Dubai | Discovery Gardens | noon food | noon food | None | complete |
| Bikanervala | UAE | Dubai | International City | talabat | talabat | None | complete |
| Bikanervala | UAE | Dubai | Discovery Gardens | noon food | noon food | None | complete |
| Saravanaa Bhavan | UAE | Dubai | Al Karama | talabat | noon food, talabat | None | complete |
| Saravanaa Bhavan | UAE | Dubai | Karama | noon food | noon food | None | complete |
| The Cheesecake Factory | UAE | Dubai | DIFC | talabat | talabat | None | complete |
| Wagamama | UAE | Dubai | Dubai Hills | talabat | talabat | None | complete |
| Nando's | UAE | Dubai | Dubai Silicon Oasis | noon food, talabat | noon food, talabat | None | complete |
| Laffah | UAE | Dubai | Dubai Silicon Oasis | noon food, talabat | noon food, talabat | None | complete |
| Zaatar w Zeit | UAE | Dubai | Dubai Silicon Oasis | noon food, talabat | noon food, talabat | None | complete |
| Jazeel | UAE | Dubai | Dubai Silicon Oasis | noon food, talabat | noon food, talabat | None | complete |
| McDonald's | UAE | Dubai | Deira | noon food, talabat | noon food, talabat | None | complete |

### Stale Targets and Significant Item-Count Drops

| Finding | Restaurant | Platform | Location | Details |
| --- | --- | --- | --- | --- |
| Stale target | McDonald's | Noon Food | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | 2026-09-08T15:00:57.465249 |
| Stale target | KFC | Noon Food | 499W+W8 Dubai - United Arab Emirates | 2026-09-08T14:39:22.050436 |
| Stale target | Burger King | Noon Food | 24MX+V25 Dubai - United Arab Emirates | 2026-09-08T14:39:28.402442 |
| Stale target | Subway | Noon Food | FB03, Jumeirah Park Pavilion, Al Worood, Al Asayel Street, Jumeirah Park, Dubai | 2026-09-08T14:27:30.519288 |
| Stale target | Bikanervala | Noon Food | Al Furjan Pavilion, Al Furjan, Dubai | 2026-09-08T14:50:38.814562 |
| Stale target | Saravanaa Bhavan | Noon Food | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | 2026-09-08T14:53:33.064328 |
| Stale snapshot | McDonald's | Talabat | Dubai Media City | 2026-09-02T19:57:04.069352 |
| Stale snapshot | McDonald's | Talabat | Dubai Media City | 2026-09-04T20:46:05.745184 |
| Stale snapshot | McDonald's | Talabat | Dubai Media City | 2026-09-06T17:30:14.244094 |
| Stale snapshot | McDonald's | Talabat | Dubai Media City | 2026-09-06T17:43:36.588055 |
| Stale snapshot | McDonald's | Talabat | Dubai Media City | 2026-09-06T20:00:53.394755 |
| Stale snapshot | McDonald's | Talabat | Dubai Media City | 2026-09-08T14:32:44.989526 |
| Stale snapshot | McDonald's | Talabat | Dubai Media City | 2026-09-08T15:00:48.151032 |
| Stale snapshot | McDonald's | Noon Food | Dubai Silicon Oasis | 2026-09-02T19:51:12.467083 |
| Stale snapshot | KFC | Talabat | Dubai Silicon Oasis | 2026-09-07T20:01:23.511132 |
| Stale snapshot | KFC | Talabat | Dubai Silicon Oasis | 2026-09-08T14:39:05.980253 |
| Stale snapshot | Burger King | Talabat | Dubai Silicon Oasis | 2026-09-08T14:18:24.049442 |
| Stale snapshot | Burger King | Talabat | Dubai Silicon Oasis | 2026-09-08T14:39:11.824054 |
| Stale snapshot | Subway | Talabat | Dubai Silicon Oasis | 2026-09-08T14:27:20.277055 |
| Stale snapshot | Bikanervala | Talabat | International City | 2026-09-08T14:50:27.797904 |
| Stale snapshot | Saravanaa Bhavan | Talabat | Al Karama | 2026-09-08T14:50:52.394138 |
| Stale snapshot | Saravanaa Bhavan | Talabat | Al Karama | 2026-09-08T14:53:16.630607 |
| Stale snapshot | The Cheesecake Factory | Talabat | DIFC | 2026-09-08T14:51:15.950295 |
| Stale snapshot | McDonald's | Noon Food | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | 2026-09-06T19:58:29.445169 |
| Stale snapshot | McDonald's | Noon Food | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | 2026-09-08T14:33:11.828259 |
| Stale snapshot | McDonald's | Noon Food | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | 2026-09-08T15:00:57.465249 |
| Stale snapshot | KFC | Noon Food | 499W+W8 Dubai - United Arab Emirates | 2026-09-07T20:01:35.266341 |
| Stale snapshot | KFC | Noon Food | 499W+W8 Dubai - United Arab Emirates | 2026-09-08T14:39:22.050436 |
| Stale snapshot | Burger King | Noon Food | 24MX+V25 Dubai - United Arab Emirates | 2026-09-08T14:18:48.700312 |
| Stale snapshot | Burger King | Noon Food | 24MX+V25 Dubai - United Arab Emirates | 2026-09-08T14:39:28.402442 |
| Stale snapshot | Subway | Noon Food | FB03, Jumeirah Park Pavilion, Al Worood, Al Asayel Street, Jumeirah Park, Dubai | 2026-09-08T14:27:30.519288 |
| Stale snapshot | Bikanervala | Noon Food | Al Furjan Pavilion, Al Furjan, Dubai | 2026-09-08T14:50:38.814562 |
| Stale snapshot | Wagamama Restaurant | Talabat | Dubai Hills | 2026-09-08T14:52:08.406785 |
| Stale snapshot | Saravanaa Bhavan | Noon Food | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | 2026-09-08T14:52:32.898427 |
| Stale snapshot | Saravanaa Bhavan | Noon Food | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | 2026-09-08T14:53:33.064328 |

## E. Data-Quality Findings

- Overall health: **unhealthy**; total checks: **21 rule groups**.
- Data-quality checks: **14**; errors: **129**, warnings: **994**, informational: **639**.
- Affected restaurants: **12**; platforms: **2**; locations: **16**; snapshots: **83**.

### Issue Breakdown

| Issue type | Count |
| --- | --- |
| duplicate_normalized_item | 1572 |
| extreme_item_count_change | 1 |
| invalid_price | 129 |
| legacy_item_prices_only | 27 |
| stale_snapshot | 29 |
| unmatched_menu_item | 4 |

### Duplicate Normalized-Name Classifications

| Classification | Duplicate extra records |
| --- | --- |
| exact_duplicate_records | 469 |
| legitimate_variant_or_modifier | 146 |
| normalization_collision | 4 |
| same_source_item_multiple_records | 1015 |

### Findings (first 100)

| Severity | Issue | Reason/classification | Restaurant | Platform | Location | Snapshot | Source value | Message |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Noon Food | Dubai Silicon Oasis | 1 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Talabat | Dubai Media City | 2 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Talabat | Dubai Media City | 3 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Talabat | Dubai Media City | 4 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Talabat | Dubai Media City | 5 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Noon Food | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | 6 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Talabat | Dubai Media City | 7 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | KFC | Talabat | Dubai Silicon Oasis | 8 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | KFC | Noon Food | 499W+W8 Dubai - United Arab Emirates | 9 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Burger King | Talabat | Dubai Silicon Oasis | 10 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Burger King | Noon Food | 24MX+V25 Dubai - United Arab Emirates | 11 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Subway | Talabat | Dubai Silicon Oasis | 12 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Subway | Noon Food | FB03, Jumeirah Park Pavilion, Al Worood, Al Asayel Street, Jumeirah Park, Dubai | 13 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Talabat | Dubai Media City | 14 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | McDonald's | Noon Food | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | 15 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | KFC | Talabat | Dubai Silicon Oasis | 16 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Burger King | Talabat | Dubai Silicon Oasis | 17 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | KFC | Noon Food | 499W+W8 Dubai - United Arab Emirates | 18 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Burger King | Noon Food | 24MX+V25 Dubai - United Arab Emirates | 19 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Bikanervala | Talabat | International City | 20 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Bikanervala | Noon Food | Al Furjan Pavilion, Al Furjan, Dubai | 21 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Saravana Bhavan | Talabat | Al Karama | 22 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | The Cheesecake Factory | Talabat | DIFC | 23 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Wagamama Restaurant | Talabat | Dubai Hills | 24 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Saravanaa Bhavan | Noon Food | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | 25 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Saravana Bhavan | Talabat | Al Karama | 26 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| low | legacy_item_prices_only | legacy_partial_snapshot | Saravanaa Bhavan | Noon Food | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | 27 | Unavailable | Snapshot has requested-item price observations but no full-menu rows; this is legacy partial coverage, not an empty collected menu. |
| medium | extreme_item_count_change | Unavailable | Subway | Talabat | Dubai Silicon Oasis | 53 | Unavailable | Menu item count changed by more than 50% versus recent snapshots. |
| high | invalid_price | non_positive_source_value | Jazeel | Talabat | Dubai Silicon Oasis | 40 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 55 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Jazeel | Talabat | Dubai Silicon Oasis | 67 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 81 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 81 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 81 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 81 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 81 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 81 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |
| high | invalid_price | non_positive_source_value | Bikanervala | Talabat | International City | 81 | 0.0 | Menu item source price is malformed, non-finite, zero, or negative. |

First 100 of 1762 findings shown; counts include all findings.

## F. Insufficient Comparison Data

| Restaurant | Country | City | Location | Platform A | Platform B | Shared exact mappings | Reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bikanervala | UAE | Dubai | Al Furjan Pavilion, Al Furjan, Dubai | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Bikanervala | UAE | Dubai | Discovery Gardens | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Bikanervala | UAE | Dubai | International City | Talabat | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Burger King | UAE | Dubai | 24MX+V25 Dubai - United Arab Emirates | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Burger King | UAE | Dubai | Discovery Gardens | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Burger King | UAE | Dubai | Dubai Silicon Oasis | Talabat | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| KFC | UAE | Dubai | 499W+W8 Dubai - United Arab Emirates | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| McDonald's | UAE | Dubai | 49CW+578 - Dubai Silicon Oasis - Dubai - United Arab Emirates | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| McDonald's | UAE | Dubai | Dubai Media City | Talabat | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Saravanaa Bhavan | UAE | Dubai | Karama | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Saravanaa Bhavan | UAE | Dubai | Shop # 6 & 7, Abdul Aziz Mirza Bldg - Al Karama - Dubai - United Arab Emirates 25.242223, 55.305696 | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Subway | UAE | Dubai | Discovery Gardens | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Subway | UAE | Dubai | FB03, Jumeirah Park Pavilion, Al Worood, Al Asayel Street, Jumeirah Park, Dubai | Noon Food | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| The Cheesecake Factory | UAE | Dubai | DIFC | Talabat | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Wagamama | UAE | Dubai | Dubai Hills | Unavailable | talabat | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |
| Wagamama Restaurant | UAE | Dubai | Dubai Hills | Talabat | Unavailable | 0 | Only one or no platforms have persisted snapshots for this configured/observed restaurant-location scope. |

## G. Important Limitations

- The report uses persisted internal observations; live platform correctness was not independently verified.
- No checkout validation is present; checkout accuracy is not claimed.
- Price gaps use only confirmed exact_normalized mappings, valid positive prices, available menu rows, and matching restaurant/country/city/location/platform boundaries.
- Snapshot comparisons use a maximum 24-hour time difference; absent fee observations and unmatched data remain unavailable.
- Winners require at least three comparable items and a strict majority; otherwise no winner is claimed.
- Repeated or configured-but-unobserved data must be distinguished from a measured zero.

## H. Recommended Next Actions

1. Review high-severity data-quality findings and address collection/parser causes without rewriting historical records.
2. Refresh stale configured restaurant/platform/location targets and investigate missing platform coverage.
3. Increase reviewed exact-confirmed mapping coverage where comparisons are insufficient.
4. Collect paired fee observations where fee deltas are required.
5. Perform explicit checkout validation before making any checkout-accuracy claim.
