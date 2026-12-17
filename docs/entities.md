# Entities

All entity IDs are prefixed with `sensor.nexxtmove_<username>_` (or `button.nexxtmove_`).

## Account device

| Entity | Type | Description |
| --- | --- | --- |
| `profile` | `sensor` | Profile info (username, email, tokens, ...) |
| `recent_charges` | `sensor` | Number of charges in history; full charge list in `charges` attribute |
| `non_invoiced` | `sensor` | Total non-invoiced amount (€); non-invoiced charge list in `charges` attribute |
| `consumption` | `sensor` | Total energy consumption (kWh) |
| `refresh` | `button` | Trigger an immediate data refresh |

## Company device

| Entity | Type | Description |
| --- | --- | --- |
| `company` | `sensor` | Company info (name, type, billing address, ...) |

## Residential location device

| Entity | Type | Description |
| --- | --- | --- |
| `residential_location_<id>` | `sensor` | Residential location info (name, city, ...) |

## Work location device

| Entity | Type | Description |
| --- | --- | --- |
| `work_location_<id>` | `sensor` | Work location info (name, city, ...) |

## Charging device

| Entity | Type | Description |
| --- | --- | --- |
| `charging_device_<id>` | `sensor` | Charging device info (name, type, building, ...) |
| `charging_device_<id>_this_month_cost` | `sensor` | Total cost (€) for the current month; `monthly` attribute contains full month-by-month history; `dates` and `values` contain per-session detail for the current month |
| `charging_device_<id>_this_month_energy` | `sensor` | Total energy (kWh) for the current month; `dates` and `values` contain per-session detail |
| `charging_device_<id>_this_month_charges` | `sensor` | Number of charge sessions for the current month |
| `charging_device_<id>_year_cost` | `sensor` | Total cost (€) for the current year; `yearly` attribute contains year-by-year totals; `monthly_by_year` contains month-by-month breakdown per year (used by the built-in chart) |
| `charging_device_<id>_events` | `sensor` | Number of device events; full event list in `events` attribute |

## Charging point device

| Entity | Type | Description |
| --- | --- | --- |
| `charging_point_<id>` | `sensor` | Charging point info (name, type, status, price, ...) |
| `charging_point_<id>_price` | `sensor` | Price per kWh (€/kWh) |
| `charging_point_<id>_events` | `sensor` | Number of charging point events; full event list in `events` attribute |

## Notes

- `recent_charges` accumulates a persistent history of charge sessions across updates (merged by `csid`)
- `this_month_cost` state = current month total; historical months are available via the `monthly` attribute
- `year_cost` state = current year total; all years are available via the `yearly` attribute
- The `monthly_by_year` attribute on `year_cost` is used by the built-in Lovelace card for the year chart
- Attributes containing large lists (`charges`, `events`, `dates`, `values`, `monthly`, `yearly`, `monthly_by_year`) are excluded from the HA recorder to avoid database bloat
