# Lovelace examples

## Bundled Nexxtmove Device Card

The integration includes a built-in Lovelace card that is automatically registered when the integration is set up. No manual installation needed.

![Nexxtmove Device Card](https://raw.githubusercontent.com/geertmeersman/nexxtmove/main/images/screenshots/nexxtmove-device-card.png)

```yaml
type: custom:nexxtmove-device-card
device_id: <your_device_id>
```

The card supports Dutch, English, German and French.

---

## This month graphs

<details><summary>Show markdown code</summary>

**Replace `<username>` by your Nexxtmove username and `<deviceid>` by your Nexxtmove charging device id**

```yaml
type: custom:config-template-card
variables:
  sensor:
    cost: sensor.nexxtmove_<username>_charging_device_<deviceid>_this_month_cost
    energy: sensor.nexxtmove_<username>_charging_device_<deviceid>_this_month_energy
    charges: sensor.nexxtmove_<username>_charging_device_<deviceid>_this_month_charges
entities:
  - ${sensor.cost}
  - ${sensor.energy}
  - ${sensor.charges}
card:
  type: vertical-stack
  cards:
    - type: custom:apexcharts-card
      apex_config:
        tooltip:
          enabled: true
          followCursor: true
          x:
            show: false
            format: dd MMM
          'y':
            show: true
      graph_span: 1month
      header:
        standard_format: false
        show: true
        show_states: false
        title: ${'Nexxtmove costs this month €'}
      now:
        show: true
      series:
        - entity: ${sensor.cost}
          name: Home
          type: column
          color: 73C56C
          show:
            legend_value: false
          float_precision: 2
          data_generator: |
            return entity.attributes.dates.map((day, index) => {
              return [new Date(day), entity.attributes.values[index].home];
            });
        - entity: ${sensor.cost}
          name: Work
          type: column
          color: ff8d00
          show:
            legend_value: false
          float_precision: 2
          data_generator: |
            return entity.attributes.dates.map((day, index) => {
              return [new Date(day), entity.attributes.values[index].work];
            });
        - entity: ${sensor.cost}
          name: Payment
          type: column
          color: 00a8ff
          show:
            legend_value: false
          float_precision: 2
          data_generator: |
            return entity.attributes.dates.map((day, index) => {
              return [new Date(day), entity.attributes.values[index].payment];
            });
        - entity: ${sensor.cost}
          name: Guest
          type: column
          color: d100a0
          show:
            legend_value: false
          float_precision: 2
          data_generator: |
            return entity.attributes.dates.map((day, index) => {
              return [new Date(day), entity.attributes.values[index].guest];
            });
```

</details>

## Monthly cost table

<details><summary>Show markdown code</summary>

**Replace `<username>` by your Nexxtmove username and `<deviceid>` by your Nexxtmove charging device id**

Requires the [flex-table-card](https://github.com/custom-cards/flex-table-card) custom card.

```yaml
type: custom:flex-table-card
title: Monthly charging costs
entities:
  include: sensor.nexxtmove_<username>_charging_device_<deviceid>_monthly_cost
columns:
  - name: Month
    attr_as_list: monthly
    modify: x.month
  - name: Home (€)
    attr_as_list: monthly
    modify: parseFloat(x.home).toFixed(2)
  - name: Work (€)
    attr_as_list: monthly
    modify: parseFloat(x.work).toFixed(2)
  - name: Sessions
    attr_as_list: monthly
    modify: x.sessions
  - name: kWh
    attr_as_list: monthly
    modify: parseFloat(x.energy_kwh).toFixed(1)
```

</details>

## Latest charges table

![Latest charges](https://github.com/geertmeersman/nexxtmove/raw/main/images/screenshots/latest_charges.png)

<details><summary>Show markdown code</summary>

**Replace `<username>` by your Nexxtmove username**

```yaml
type: markdown
content: >
  |Date/Time|Duration|Consumption|Cost|Status|

  |----:|----:|----:|----:|----:|

  {%- set charges = state_attr('sensor.nexxtmove_<username>_recent_charges', 'charges') or [] -%}
  {%- set ns = namespace(total_kwh=0, total_cost=0) -%}
  {%- for charge in charges -%}
    {%- set start_ts = as_timestamp(charge.startTimestamp, default=0) -%}
    {%- set end_ts = as_timestamp(charge.endTimestamp, default=0) -%}
    {%- set cost = charge.costVat | float(default=0) | round(2) -%}
    {%- set duration = end_ts - start_ts -%}
    {%- set hours = (duration // 3600) | int(default=0) -%}
    {%- set minutes = ((duration % 3600) // 60) | int(default=0) -%}
    {%- set kwh = charge.energyConsumedKWh | float(default=0) | round(1) -%}
    {%- set is_cleared = charge.cleared | bool(default=false) -%}
    {%- set status_icon = "✅" if is_cleared else "⏳" -%}
    {%- if not is_cleared -%}
      {%- set ns.total_kwh = ns.total_kwh + kwh -%}
      {%- set ns.total_cost = ns.total_cost + cost -%}
    {%- endif %}
  | {{ start_ts | timestamp_custom("%d-%m %H:%M") }} | {{ hours }}u {{ minutes }}m | {{ kwh }} kWh | € {{ "%.2f" | format(cost) }} | {{ status_icon }} |
  {%- endfor %}
  | **Total (⏳)** | | **{{ ns.total_kwh | round(1) }} kWh** | **€ {{ "%.2f" | format(ns.total_cost) }}** | |
title: Latest charges
```

</details>
