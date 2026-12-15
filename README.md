# fnugg for Home Assistant

Snow, weather, and lift and slope status for Norwegian ski resorts, from the open [fnugg.no](https://fnugg.no) API (`api.fnugg.no`). It works for every resort listed on fnugg, more than 120 of them.

<a href="https://fnugg.no"><img src="custom_components/fnugg/brand/logo.png" alt="fnugg" height="48"></a>

> Vær- og føredata er levert av fnugg, Yr, Meteorologisk institutt og NRK.
> ([fnugg's terms for using the data](https://fnugg.no/artikler/api/))

This is an unofficial integration, not made by or affiliated with fnugg. The fnugg name and logo belong to fnugg and are used here only to show where the data comes from.

## Install

**Manually:** copy `custom_components/fnugg` into your Home Assistant `config/custom_components/` folder, then restart Home Assistant.

**HACS:** in HACS → ⋮ → Custom repositories, add `https://github.com/mnordseth/fnugg-homeassistant` (type *Integration*), install **fnugg**, then restart Home Assistant.

Then go to **Settings → Devices & services → Add integration → fnugg**. Type a resort name, or just part of one. If several resorts match, you pick from a list. You can also type the resort's numeric fnugg id directly. Add as many resorts as you like, and each one becomes its own device.

## Entities

Entity ids start with the resort's name, written below as `<resort>` (for example `weather.<resort>`).

| Entity | What it shows |
|---|---|
| `weather.<resort>` | Current conditions and the 5-day forecast from yr.no |
| `sensor.<resort>_snow_depth_in_slopes` / `…_off_piste` | Snow depth, cm |
| `sensor.<resort>_new_snow_today` | New snow, cm |
| `sensor.<resort>_snowfall_last_7_days` | New snow over the last 7 days, cm ("Siste uke" on fnugg). Unknown if the resort hasn't reported in that time |
| `sensor.<resort>_snowfall_last_5_months` | New snow over the last 5 months, cm: roughly the season so far |
| `sensor.<resort>_last_snowfall` | When the resort last reported new snow. The `amount_cm` attribute says how much |
| `sensor.<resort>_temperature`, `…_wind_speed` | Current temperature (°C) and wind (m/s) |
| `sensor.<resort>_conditions` | The resort's own short text report on snow conditions |
| `sensor.<resort>_lifts_open` / `…_slopes_open` | Number open. Attributes list which ones are open and closed, plus open slopes by difficulty |
| `sensor.<resort>_last_report` | When the resort last reported |
| `binary_sensor.<resort>_open` | Whether the resort is open. Attributes include opening hours and the slope map |
| `binary_sensor.<resort>_powder_alarm` | fnugg's powder alarm |
| `binary_sensor.<resort>_<lift>` | One per lift (running / not running). **Disabled by default**: enable the ones you care about |
| `binary_sensor.<resort>_<slope>` | One per slope (open / closed). **Disabled by default**: enable the ones you care about |

### Resorts with top and bottom reports

About 26 resorts (Trysil, Hemsedal, Hafjell, Geilo and others) report conditions separately for the top and the bottom of the mountain, and the two can differ a lot. For those resorts:

- The entities above show the resort's main zone, the one fnugg.no shows first (usually the top).
- The other zone gets its own set, with the zone in the name: `sensor.<resort>_bottom_snow_depth_in_slopes`, `sensor.<resort>_bottom_temperature`, `binary_sensor.<resort>_bottom_powder_alarm`, `weather.<resort>_bottom`, and so on. (For the few resorts whose main zone is the bottom, the extra set is called `top` instead.)
- Snow, snowfall, weather, conditions and powder alarm are per zone. Lifts, slopes, opening status and the forecast are for the whole resort, so they appear once. Only the main weather entity has the forecast.

Resorts with a single report don't get any extra entities.

To enable a lift or slope sensor, open the resort's device page, find it under the hidden entities, and turn it on.

Also available but disabled by default: wind direction, precipitation, pressure, season opening and closing dates.

The integration shows the fnugg icon in Home Assistant 2026.3 and later. The data refreshes every 30 minutes. Lifts and slopes are read when the integration starts, so reload it if the resort adds new ones.

## Example automation

```yaml
automation:
  - alias: "Powder alarm"
    triggers:
      - trigger: state
        entity_id: binary_sensor.<resort>_powder_alarm
        to: "on"
    actions:
      - action: notify.notify
        data:
          message: >
            Powder alarm! {{ states('sensor.<resort>_new_snow_today') }} cm new snow,
            {{ states('sensor.<resort>_lifts_open') }} lifts open.
```

Replace `<resort>` with your resort's entity id prefix, which you can see on the resort's device page.

## Development

```bash
uv venv --python 3.13 && uv pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

The tests use a real resort response from the API, saved in `tests/fixtures/`.

## License

The code is under the [MIT License](LICENSE). The fnugg logo in `custom_components/fnugg/brand/` is not covered by it. The data it shows belongs to fnugg and its sources, and is covered by [fnugg's terms](https://fnugg.no/artikler/api/), not by this license.
