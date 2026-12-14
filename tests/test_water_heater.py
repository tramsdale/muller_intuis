"""Tests for the Muller Intuis water heater entity."""

from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.muller_intuis.coordinator import (
    MullerIntuisConfigCoordinator,
    MullerIntuisDataUpdateCoordinator,
)
from custom_components.muller_intuis.models import MullerIntuisRoom
from custom_components.muller_intuis.water_heater import MullerIntuisWaterHeater


@pytest.fixture
def mock_api() -> MagicMock:
    """A mock muller_intuisAPI client."""
    return MagicMock()


@pytest.fixture
def data_coordinator(
    hass: HomeAssistant, mock_api: MagicMock
) -> MullerIntuisDataUpdateCoordinator:
    """A data coordinator wired to a config coordinator with no config entry."""
    config_coordinator = MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)
    return MullerIntuisDataUpdateCoordinator(
        hass, entry=None, api=mock_api, config_coordinator=config_coordinator
    )


@pytest.fixture
def sample_room() -> MullerIntuisRoom:
    """A sample room with a water heater module attached."""
    return MullerIntuisRoom(
        name="Bathroom",
        room_id="room-1",
        home_id="home-1",
        modules=["mod-water-heater"],
    )


def test_device_info_skipped_without_config_entry(
    hass: HomeAssistant,
    mock_api: MagicMock,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    sample_room: MullerIntuisRoom,
) -> None:
    """YAML-based setup has no config entry, so device_info must not be set."""
    config_coordinator = MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)

    entity = MullerIntuisWaterHeater(config_coordinator, data_coordinator, sample_room)

    assert entity.device_info is None
    # unique_id must still be set independent of device attachment
    assert entity.unique_id == "muller_intuis_water_heater_room_room-1"


def test_device_info_set_with_config_entry(
    hass: HomeAssistant,
    mock_api: MagicMock,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    sample_room: MullerIntuisRoom,
) -> None:
    """Config-entry-based setup can safely attach a device."""
    config_coordinator = MullerIntuisConfigCoordinator(
        hass, entry=MagicMock(), api=mock_api
    )

    entity = MullerIntuisWaterHeater(config_coordinator, data_coordinator, sample_room)

    assert entity.device_info is not None
    assert entity.device_info["name"] == "Bathroom Water Heater"


def test_native_temperatures_are_disabled(
    hass: HomeAssistant,
    mock_api: MagicMock,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    sample_room: MullerIntuisRoom,
) -> None:
    """Water heaters don't report temperature; both native_* properties are None."""
    config_coordinator = MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)
    entity = MullerIntuisWaterHeater(config_coordinator, data_coordinator, sample_room)

    assert entity.native_current_temperature is None
    assert entity.native_target_temperature is None
