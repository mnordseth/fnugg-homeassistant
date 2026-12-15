"""Config flow and entity tests, with the API mocked by a real Gausta response."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fnugg.const import ATTRIBUTION, CONF_RESORT_ID, DOMAIN
from custom_components.fnugg.weather import to_condition

API = "https://api.fnugg.no"


def _search(hits):
    return {"hits": {"total": len(hits), "hits": [
        {"_source": {"id": i, "name": n}} for i, n in hits]}}


async def test_flow_by_id(hass: HomeAssistant, aioclient_mock, gausta_json):
    aioclient_mock.get(f"{API}/get/resort/14", json=gausta_json)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"resort": "14"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Gausta Skisenter"
    assert result["data"] == {CONF_RESORT_ID: 14}


async def test_flow_search_pick(hass: HomeAssistant, aioclient_mock, gausta_json):
    aioclient_mock.get(f"{API}/search", json=_search([(14, "Gausta Skisenter"), (2, "Other")]))
    aioclient_mock.get(f"{API}/get/resort/14", json=gausta_json)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"resort": "gau"})
    assert result["step_id"] == "pick"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_RESORT_ID: "14"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_RESORT_ID: 14}


async def test_flow_errors(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get(f"{API}/search", json=_search([]))
    aioclient_mock.get(f"{API}/get/resort/99999", status=404)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"resort": "zzz"})
    assert result["errors"] == {"base": "not_found"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"resort": "99999"})
    assert result["errors"] == {"base": "not_found"}


async def test_flow_already_configured(hass: HomeAssistant, aioclient_mock, gausta_json):
    MockConfigEntry(domain=DOMAIN, unique_id="14", data={CONF_RESORT_ID: 14}).add_to_hass(hass)
    aioclient_mock.get(f"{API}/get/resort/14", json=gausta_json)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"resort": "14"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_entities(hass: HomeAssistant, aioclient_mock, gausta_json, gausta_reports_json):
    aioclient_mock.get(f"{API}/get/resort/14", json=gausta_json)
    aioclient_mock.get(f"{API}/search", json=gausta_reports_json)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="14", data={CONF_RESORT_ID: 14})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def state(eid):
        s = hass.states.get(eid)
        assert s is not None, f"{eid} missing; have {sorted(hass.states.async_entity_ids())}"
        return s

    assert state("sensor.gausta_skisenter_snow_depth_in_slopes").state == "80.0"
    assert state("sensor.gausta_skisenter_snow_depth_off_piste").state == "6.0"
    assert state("sensor.gausta_skisenter_new_snow_today").state == "4.0"
    assert state("sensor.gausta_skisenter_temperature").state == "-1.0"
    assert state("sensor.gausta_skisenter_wind_speed").state == "6.0"
    assert state("sensor.gausta_skisenter_conditions").state == "Deilig vårsnø"
    lifts = state("sensor.gausta_skisenter_lifts_open")
    assert lifts.state == "6"
    assert lifts.attributes["total"] == 13
    assert "A. Lilleputt" in lifts.attributes["open"]
    slopes = state("sensor.gausta_skisenter_slopes_open")
    assert slopes.state == "18"
    assert slopes.attributes["open_by_difficulty"]["black"] == "2/6"
    assert state("sensor.gausta_skisenter_last_report").state == "2026-12-15T06:45:26+00:00"
    assert state("sensor.gausta_skisenter_snowfall_last_7_days").state == "9.0"
    assert state("sensor.gausta_skisenter_snowfall_last_5_months").state == "9.0"
    last = state("sensor.gausta_skisenter_last_snowfall")
    assert last.state == "2026-12-15T06:45:26+00:00"
    assert last.attributes["amount_cm"] == 4
    assert state("binary_sensor.gausta_skisenter_open").state == "on"
    assert state("binary_sensor.gausta_skisenter_powder_alarm").state == "off"
    assert state("sensor.gausta_skisenter_temperature").attributes["attribution"] == ATTRIBUTION

    weather = state("weather.gausta_skisenter")
    assert weather.state == "partlycloudy"
    assert weather.attributes["temperature"] == -1
    forecast = await hass.services.async_call(
        "weather", "get_forecasts", {"entity_id": weather.entity_id, "type": "daily"},
        blocking=True, return_response=True)
    days = forecast[weather.entity_id]["forecast"]
    assert len(days) == 5
    assert days[0]["condition"] == "snowy"
    assert days[0]["precipitation"] == 3.4

    reg = er.async_get(hass)
    runs = [e for e in er.async_entries_for_config_entry(reg, entry.entry_id)
            if e.unique_id.startswith(("14_lift_", "14_slope_"))]
    assert len([e for e in runs if e.unique_id.startswith("14_lift_")]) == 13
    assert len(runs) == 13 + 46
    assert all(e.disabled_by is er.RegistryEntryDisabler.INTEGRATION for e in runs)
    assert hass.states.get("binary_sensor.gausta_skisenter_a_lilleputt") is None

    # Once the user enables them, lift and slope sensors report their status.
    for eid in ("binary_sensor.gausta_skisenter_a_lilleputt",
                "binary_sensor.gausta_skisenter_c_utsikten",
                "binary_sensor.gausta_skisenter_1_hotellbakken"):
        reg.async_update_entity(eid, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state("binary_sensor.gausta_skisenter_a_lilleputt").state == "on"
    assert state("binary_sensor.gausta_skisenter_c_utsikten").state == "off"
    hotell = state("binary_sensor.gausta_skisenter_1_hotellbakken")
    assert hotell.state == "on" and hotell.attributes["difficulty"] == "red"

    assert await hass.config_entries.async_unload(entry.entry_id)


def test_condition_mapping():
    assert to_condition("Sun") == "sunny"
    assert to_condition("PartlyCloud") == "partlycloudy"
    assert to_condition("Cloud") == "cloudy"
    assert to_condition("LightCloud") == "partlycloudy"
    assert to_condition("LightSnowSun") == "snowy"
    assert to_condition("LightSnow") == "snowy"
    assert to_condition("Sleet") == "snowy-rainy"
    assert to_condition("HeavyRain") == "pouring"
    assert to_condition("RainThunder") == "lightning-rainy"
    assert to_condition("Fog") == "fog"
    assert to_condition(None) is None


async def test_snowfall_failure_keeps_other_data(hass: HomeAssistant, aioclient_mock, gausta_json):
    aioclient_mock.get(f"{API}/get/resort/14", json=gausta_json)
    aioclient_mock.get(f"{API}/search", status=500)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="14", data={CONF_RESORT_ID: 14})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.gausta_skisenter_snow_depth_in_slopes").state == "80.0"
    assert hass.states.get("sensor.gausta_skisenter_snowfall_last_7_days").state == "unknown"
    assert hass.states.get("sensor.gausta_skisenter_last_snowfall").state == "unknown"


def test_snowfall_two_zones():
    from custom_components.fnugg.api import Snowfall
    data = {
        "aggregations": {"snowfall_last_week": {"zone": {"buckets": [
            {"key": "top", "sum": {"value": 19}}, {"key": "bottom", "sum": {"value": 12}}]}}},
        "hits": {"hits": [
            {"_source": {"zone": "bottom", "last_updated": "2026-12-15T07:00:00Z", "snow": {"today": 3}}},
            {"_source": {"zone": "top", "last_updated": "2026-12-14T07:00:00Z", "snow": {"today": 10}}},
            {"_source": {"zone": "top", "last_updated": "2026-12-15T07:00:00Z", "snow": {"today": 0}}},
        ]},
    }
    top = Snowfall.from_api(data, "top")
    assert top.last_week == 19 and top.last_five_months is None
    assert top.last_snowfall.isoformat() == "2026-12-14T07:00:00+00:00"
    assert top.last_snowfall_amount == 10
    bottom = Snowfall.from_api(data, "bottom")
    assert bottom.last_week == 12 and bottom.last_snowfall_amount == 3
