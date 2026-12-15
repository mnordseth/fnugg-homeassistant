"""Constants for the fnugg integration."""

from datetime import timedelta

DOMAIN = "fnugg"

CONF_RESORT = "resort"
CONF_RESORT_ID = "resort_id"

API_BASE = "https://api.fnugg.no"
SITE_BASE = "https://fnugg.no"

# Resorts report a few times a day; yr.no forecasts update hourly at most.
UPDATE_INTERVAL = timedelta(minutes=30)

# Required by fnugg's terms of use: https://fnugg.no/artikler/api/
ATTRIBUTION = (
    "Vær- og føredata er levert av fnugg, Yr, Meteorologisk institutt og NRK"
)
