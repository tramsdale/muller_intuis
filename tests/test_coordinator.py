"""Tests for the Muller Intuis coordinators."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.muller_intuis.coordinator import (
    MullerIntuisConfigCoordinator,
    MullerIntuisDataUpdateCoordinator,
    MullerIntuisEnergyCoordinator,
)
from custom_components.muller_intuis.models import MullerIntuisData

HOMESDATA_PAYLOAD = {
    "body": {
        "homes": [
            {
                "id": "home-1",
                "name": "My Home",
                "rooms": [
                    {"id": "room-1", "name": "Lounge", "type": "livingroom"},
                    {"id": "room-2", "name": "Bathroom", "type": "bathroom"},
                ],
                "modules": [
                    {"id": "mod-thermostat", "type": "NMH", "name": "Thermostat"},
                    {"id": "mod-water-heater", "type": "NMW", "name": "Water Heater"},
                ],
            }
        ]
    }
}


@pytest.fixture
def mock_api() -> MagicMock:
    """A mock muller_intuisAPI client."""
    return MagicMock()


@pytest.fixture
def config_coordinator(
    hass: HomeAssistant, mock_api: MagicMock
) -> MullerIntuisConfigCoordinator:
    """A config coordinator with no data loaded yet."""
    return MullerIntuisConfigCoordinator(hass, entry=None, api=mock_api)


@pytest.fixture
def populated_config_coordinator(
    config_coordinator: MullerIntuisConfigCoordinator,
) -> MullerIntuisConfigCoordinator:
    """A config coordinator pre-populated with sample home/room/device data."""
    config_coordinator._config_data = MullerIntuisData.from_api_response(
        HOMESDATA_PAYLOAD, {}
    )
    # Rooms need bridge_id/modules set up for the energy coordinator's room
    # iteration; wire module 1 (thermostat) to room-1 and module 2
    # (water heater) to room-2, matching the setup real homesdata would have.
    config_coordinator._config_data.rooms["room-1"].modules = ["mod-thermostat"]
    config_coordinator._config_data.rooms["room-1"].bridge_id = "bridge-1"
    config_coordinator._config_data.rooms["room-2"].modules = ["mod-water-heater"]
    config_coordinator._config_data.rooms["room-2"].bridge_id = "bridge-2"
    return config_coordinator


class TestMullerIntuisConfigCoordinator:
    """Tests for MullerIntuisConfigCoordinator."""

    async def test_async_get_config_data_success(
        self, config_coordinator: MullerIntuisConfigCoordinator, mock_api: MagicMock
    ) -> None:
        """A successful homesdata fetch populates and returns config data."""
        mock_api.get_homesdata = AsyncMock(return_value=HOMESDATA_PAYLOAD)

        result = await config_coordinator.async_get_config_data()

        assert result.home_id == "home-1"
        assert config_coordinator.data is result

    async def test_async_get_config_data_raises_on_empty_response(
        self, config_coordinator: MullerIntuisConfigCoordinator, mock_api: MagicMock
    ) -> None:
        """An empty homesdata response raises UpdateFailed."""
        mock_api.get_homesdata = AsyncMock(return_value={})

        with pytest.raises(UpdateFailed):
            await config_coordinator.async_get_config_data()

    async def test_async_get_config_data_wraps_api_errors(
        self, config_coordinator: MullerIntuisConfigCoordinator, mock_api: MagicMock
    ) -> None:
        """An API exception is wrapped in UpdateFailed."""
        mock_api.get_homesdata = AsyncMock(side_effect=RuntimeError("boom"))

        with pytest.raises(UpdateFailed):
            await config_coordinator.async_get_config_data()


class TestMullerIntuisDataUpdateCoordinator:
    """Tests for MullerIntuisDataUpdateCoordinator."""

    def _make_coordinator(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        config_coordinator: MullerIntuisConfigCoordinator,
    ) -> MullerIntuisDataUpdateCoordinator:
        return MullerIntuisDataUpdateCoordinator(
            hass, entry=None, api=mock_api, config_coordinator=config_coordinator
        )

    async def test_raises_when_config_data_unavailable(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """No config data yet means the status update can't proceed."""
        coordinator = self._make_coordinator(hass, mock_api, config_coordinator)

        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()

    async def test_raises_when_homestatus_empty(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """An empty homestatus response raises UpdateFailed."""
        mock_api.get_homestatus = AsyncMock(return_value={})
        coordinator = self._make_coordinator(
            hass, mock_api, populated_config_coordinator
        )

        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()

    async def test_raises_on_error_key_in_response(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """An 'error' key in the homestatus response raises UpdateFailed."""
        mock_api.get_homestatus = AsyncMock(return_value={"error": "bad token"})
        coordinator = self._make_coordinator(
            hass, mock_api, populated_config_coordinator
        )

        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()

    async def test_updates_room_with_thermostat_mode(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """A room without a water heater takes its mode from the thermostat status."""
        mock_api.get_homestatus = AsyncMock(
            return_value={
                "body": {
                    "home": {
                        "rooms": [
                            {
                                "id": "room-1",
                                "therm_measured_temperature": 20.5,
                                "therm_setpoint_temperature": 21.0,
                                "therm_setpoint_mode": "home",
                            }
                        ],
                        "modules": [],
                    }
                }
            }
        )
        coordinator = self._make_coordinator(
            hass, mock_api, populated_config_coordinator
        )

        result = await coordinator._async_update_data()

        room1 = result["room-1"]
        assert room1.current_temperature == 20.5
        assert room1.target_temperature == 21.0
        assert room1.mode == "home"

    async def test_updates_room_with_water_heater_contactor_mode(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """A room with a water heater module takes its mode from contactor_mode."""
        mock_api.get_homestatus = AsyncMock(
            return_value={
                "body": {
                    "home": {
                        "rooms": [
                            {"id": "room-2", "therm_setpoint_mode": "home"},
                        ],
                        "modules": [
                            {"id": "mod-water-heater", "contactor_mode": "auto"},
                        ],
                    }
                }
            }
        )
        coordinator = self._make_coordinator(
            hass, mock_api, populated_config_coordinator
        )

        result = await coordinator._async_update_data()

        # The water heater's contactor_mode wins over the room thermostat mode
        assert result["room-2"].mode == "auto"

    async def test_wraps_unexpected_errors(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """Unexpected exceptions during the update are wrapped in UpdateFailed."""
        mock_api.get_homestatus = AsyncMock(side_effect=RuntimeError("boom"))
        coordinator = self._make_coordinator(
            hass, mock_api, populated_config_coordinator
        )

        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()


class TestMullerIntuisEnergyCoordinator:
    """Tests for MullerIntuisEnergyCoordinator."""

    def test_init_raises_when_config_data_unavailable(
        self, hass: HomeAssistant, mock_api: MagicMock, config_coordinator
    ) -> None:
        """Construction fails fast if config data hasn't been loaded yet."""
        with pytest.raises(ValueError):
            MullerIntuisEnergyCoordinator(hass, mock_api, config_coordinator)

    async def test_first_refresh_does_not_require_a_config_entry(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """async_config_entry_first_refresh works despite having no config_entry.

        This coordinator is never constructed with a config_entry, so the
        base DataUpdateCoordinator implementation would otherwise warn
        ("only supported for coordinators with a config entry") on every
        call. The override should just delegate to async_refresh instead.
        """
        mock_api.get_measure = AsyncMock(return_value={"body": {"home": {"rooms": []}}})
        coordinator = MullerIntuisEnergyCoordinator(
            hass, mock_api, populated_config_coordinator
        )
        assert coordinator.config_entry is None

        await coordinator.async_config_entry_first_refresh()

        assert coordinator.last_update_success is True

    async def test_update_data_builds_room_and_bridge_lists(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """Rooms with both modules and a bridge ID are passed to get_measure."""
        mock_api.get_measure = AsyncMock(return_value={"body": {"home": {"rooms": []}}})
        coordinator = MullerIntuisEnergyCoordinator(
            hass, mock_api, populated_config_coordinator
        )

        result = await coordinator._async_update_data()

        assert result.home_id == "home-1"
        mock_api.get_measure.assert_called_once()
        args, _ = mock_api.get_measure.call_args
        home_id, roomlist, bridgelist, _start, _end = args
        assert home_id == "home-1"
        assert set(roomlist) == {"room-1", "room-2"}
        assert set(bridgelist) == {"bridge-1", "bridge-2"}

    async def test_update_data_raises_when_measurement_response_empty(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """An empty measurement response raises UpdateFailed."""
        mock_api.get_measure = AsyncMock(return_value={})
        coordinator = MullerIntuisEnergyCoordinator(
            hass, mock_api, populated_config_coordinator
        )

        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()

    async def test_update_data_raises_on_error_key(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """An 'error' key in the measurement response raises UpdateFailed."""
        mock_api.get_measure = AsyncMock(return_value={"error": "bad request"})
        coordinator = MullerIntuisEnergyCoordinator(
            hass, mock_api, populated_config_coordinator
        )

        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()

    async def test_update_data_raises_when_config_data_cleared(
        self,
        hass: HomeAssistant,
        mock_api: MagicMock,
        populated_config_coordinator: MullerIntuisConfigCoordinator,
    ) -> None:
        """If config data becomes unavailable later, updates raise cleanly."""
        coordinator = MullerIntuisEnergyCoordinator(
            hass, mock_api, populated_config_coordinator
        )
        populated_config_coordinator._config_data = None

        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()
