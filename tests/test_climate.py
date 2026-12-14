"""Tests for the Muller Intuis climate entity."""

from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.muller_intuis.climate import MullerIntuisClimate
from custom_components.muller_intuis.coordinator import (
    MullerIntuisConfigCoordinator,
    MullerIntuisDataUpdateCoordinator,
)
from custom_components.muller_intuis.models import MullerIntuisRoom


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
    """A sample room for entity construction."""
    return MullerIntuisRoom(
        name="Lounge", room_id="room-1", home_id="home-1", modules=[]
    )


def test_device_info_skipped_without_config_entry(
    hass: HomeAssistant,
    mock_api: MagicMock,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    sample_room: MullerIntuisRoom,
) -> None:
    """YAML-based setup has no config entry, so device_info must not be set."""
    config_coordinator = MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)

    entity = MullerIntuisClimate(config_coordinator, data_coordinator, sample_room)

    assert entity.device_info is None
    # unique_id must still be set independent of device attachment
    assert entity.unique_id == "muller_intuis_climate_room_room-1"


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

    entity = MullerIntuisClimate(config_coordinator, data_coordinator, sample_room)

    assert entity.device_info is not None
    assert entity.device_info["name"] == "Lounge"


def test_native_current_and_target_temperature_reflect_internal_state(
    hass: HomeAssistant,
    mock_api: MagicMock,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    sample_room: MullerIntuisRoom,
) -> None:
    """native_current_temperature/native_target_temperature expose entity state."""
    config_coordinator = MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)
    entity = MullerIntuisClimate(config_coordinator, data_coordinator, sample_room)

    entity._current_temperature = 19.5
    entity._target_temperature = 21.0

    assert entity.native_current_temperature == 19.5
    assert entity.native_target_temperature == 21.0
