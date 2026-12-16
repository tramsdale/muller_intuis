"""Tests for the Muller Intuis water heater entity."""

from unittest.mock import AsyncMock, MagicMock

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


def _update_with_mode(
    entity: MullerIntuisWaterHeater,
    data_coordinator: MullerIntuisDataUpdateCoordinator,
    room_id: str,
    mode: str | None,
) -> None:
    """Simulate a coordinator update reporting the given contactor mode."""
    entity.async_write_ha_state = MagicMock()
    data_coordinator.data = {
        room_id: MullerIntuisRoom(
            name="Bathroom", room_id=room_id, home_id="home-1", modules=[], mode=mode
        )
    }
    entity._handle_coordinator_update()


class TestContactorModeMapping:
    """Regression tests for mapping upstream contactor_mode to current_operation.

    Bug history: the API reports "temporary_on" for a module that was just
    set to Force On (matching what async_set_operation_mode actually sends),
    but the mapping only recognized "manual"/"on"/"forced"/"force"/
    "override", so Force On (and anything else unrecognized) silently
    fell through to Off.
    """

    def test_temporary_on_maps_to_force_on(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        data_coordinator: MullerIntuisDataUpdateCoordinator,
        sample_room: MullerIntuisRoom,
    ) -> None:
        """contactor_mode=temporary_on must report as Force On, not Off."""
        config_coordinator = MullerIntuisConfigCoordinator(
            hass, entry=None, api=mock_api
        )
        entity = MullerIntuisWaterHeater(
            config_coordinator, data_coordinator, sample_room
        )

        _update_with_mode(entity, data_coordinator, "room-1", "temporary_on")

        assert entity.current_operation == MullerIntuisWaterHeater.MODE_FORCE_ON

    def test_auto_maps_to_auto(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        data_coordinator: MullerIntuisDataUpdateCoordinator,
        sample_room: MullerIntuisRoom,
    ) -> None:
        """contactor_mode=auto reports as Auto."""
        config_coordinator = MullerIntuisConfigCoordinator(
            hass, entry=None, api=mock_api
        )
        entity = MullerIntuisWaterHeater(
            config_coordinator, data_coordinator, sample_room
        )

        _update_with_mode(entity, data_coordinator, "room-1", "auto")

        assert entity.current_operation == MullerIntuisWaterHeater.MODE_AUTO

    def test_off_maps_to_off(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        data_coordinator: MullerIntuisDataUpdateCoordinator,
        sample_room: MullerIntuisRoom,
    ) -> None:
        """contactor_mode=off reports as Off."""
        config_coordinator = MullerIntuisConfigCoordinator(
            hass, entry=None, api=mock_api
        )
        entity = MullerIntuisWaterHeater(
            config_coordinator, data_coordinator, sample_room
        )

        _update_with_mode(entity, data_coordinator, "room-1", "off")

        assert entity.current_operation == MullerIntuisWaterHeater.MODE_OFF

    def test_unrecognized_mode_warns_and_defaults_to_off(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        data_coordinator: MullerIntuisDataUpdateCoordinator,
        sample_room: MullerIntuisRoom,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """An unrecognized contactor_mode defaults to Off but logs a warning."""
        config_coordinator = MullerIntuisConfigCoordinator(
            hass, entry=None, api=mock_api
        )
        entity = MullerIntuisWaterHeater(
            config_coordinator, data_coordinator, sample_room
        )

        _update_with_mode(entity, data_coordinator, "room-1", "some_new_mode")

        assert entity.current_operation == MullerIntuisWaterHeater.MODE_OFF
        assert any("some_new_mode" in record.message for record in caplog.records)

    async def test_force_on_write_matches_recognized_read_mode(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        data_coordinator: MullerIntuisDataUpdateCoordinator,
        sample_room: MullerIntuisRoom,
    ) -> None:
        """The string set_operation_mode('Force On') sends must round-trip.

        Guards against the write and read sides drifting apart again like
        they did for "temporary_on": whatever string async_set_operation_mode
        actually sends to the API for Force On must be in the set of
        strings _map_contactor_mode recognizes as Force On.
        """
        config_coordinator = MullerIntuisConfigCoordinator(
            hass, entry=None, api=mock_api
        )
        entity = MullerIntuisWaterHeater(
            config_coordinator, data_coordinator, sample_room
        )
        entity.water_heater_module_id = "mod-water-heater"
        entity.water_heater_bridge_id = "bridge-1"
        mock_api.set_water_heater_mode = AsyncMock()
        data_coordinator.async_request_refresh = AsyncMock()

        await entity.async_set_operation_mode(MullerIntuisWaterHeater.MODE_FORCE_ON)

        _, _, _, sent_mode = mock_api.set_water_heater_mode.call_args[0]
        assert sent_mode in MullerIntuisWaterHeater._FORCE_ON_MODES
