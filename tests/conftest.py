"""Shared fixtures."""

import json
from pathlib import Path

import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "gausta.json"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def gausta_json() -> dict:
    return json.loads(FIXTURE.read_text())


@pytest.fixture
def gausta_reports_json() -> dict:
    return json.loads((FIXTURE.parent / "gausta_weather_reports.json").read_text())


@pytest.fixture
def trysil_json() -> dict:
    return json.loads((FIXTURE.parent / "trysil.json").read_text())


@pytest.fixture
def trysil_reports_json() -> dict:
    return json.loads((FIXTURE.parent / "trysil_weather_reports.json").read_text())
