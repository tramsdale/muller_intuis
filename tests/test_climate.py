"""Tests for the Muller Intuis climate entity."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.climate import PRESET_AWAY, HVACMode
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


async def test_async_set_preset_mode_away_sends_hg(
    hass: HomeAssistant,
    mock_api: MagicMock,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    sample_room: MullerIntuisRoom,
) -> None:
    """Setting the AWAY preset sends Intuis's non-expiring frost-guard mode.

    This is the lever for a "long-term away" automation: unlike "manual"
    setpoints, "hg" doesn't carry a default expiry, so it won't silently
    revert to the Home schedule after ~48 hours.
    """
    config_coordinator = MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)
    entity = MullerIntuisClimate(config_coordinator, data_coordinator, sample_room)
    mock_api.set_mode = AsyncMock()
    data_coordinator.async_request_refresh = AsyncMock()

    await entity.async_set_preset_mode(PRESET_AWAY)

    mock_api.set_mode.assert_awaited_once_with("home-1", "room-1", "hg")


async def test_handle_coordinator_update_maps_hg_to_away_preset(
    hass: HomeAssistant,
    mock_api: MagicMock,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    sample_room: MullerIntuisRoom,
) -> None:
    """Intuis reporting mode='hg' is reflected as HEAT + the AWAY preset."""
    config_coordinator = MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)
    entity = MullerIntuisClimate(config_coordinator, data_coordinator, sample_room)
    entity.async_write_ha_state = MagicMock()

    updated_room = MullerIntuisRoom(
        name="Lounge",
        room_id="room-1",
        home_id="home-1",
        modules=[],
        mode="hg",
        current_temperature=18.0,
        target_temperature=18.0,
    )
    data_coordinator.data = {"room-1": updated_room}
    entity._handle_coordinator_update()

    assert entity.hvac_mode == HVACMode.HEAT
    assert entity.preset_mode == PRESET_AWAY
