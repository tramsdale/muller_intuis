"""Tests for Muller Intuis data models."""

from custom_components.muller_intuis.models import (
    MullerIntuisData,
    MullerIntuisDevice,
    MullerIntuisEnergyData,
    MullerIntuisEnergyMeasurement,
    MullerIntuisRoom,
    format_timestamp_readable,
)


def test_format_timestamp_readable_converts_numeric_timestamp() -> None:
    """Numeric timestamps are rendered as human-readable strings."""
    from datetime import datetime

    expected = datetime.fromtimestamp(0).strftime("%Y-%m-%d %H:%M:%S")
    assert format_timestamp_readable(0) == expected


def test_format_timestamp_readable_passes_through_non_numeric() -> None:
    """Non-numeric values are returned unchanged (stringified)."""
    assert format_timestamp_readable("already-a-string") == "already-a-string"
    assert format_timestamp_readable(None) == "None"


def test_format_timestamp_readable_handles_out_of_range_timestamp() -> None:
    """Values that can't be converted to a datetime fall back to str()."""
    assert format_timestamp_readable(99999999999999) == "99999999999999"


class TestMullerIntuisDevice:
    """Tests for MullerIntuisDevice."""

    def test_from_api_data_maps_fields(self) -> None:
        """from_api_data maps the expected API keys onto the dataclass."""
        device = MullerIntuisDevice.from_api_data(
            "module-1",
            {
                "name": "Thermostat",
                "bridge": "bridge-1",
                "current_temperature": 19.5,
                "target_temperature": 21.0,
                "mode": "home",
                "open_window": False,
                "boost_status": True,
                "presence": True,
                "type": "NMH",
            },
        )

        assert device.device_id == "module-1"
        assert device.name == "Thermostat"
        assert device.bridge_id == "bridge-1"
        assert device.current_temperature == 19.5
        assert device.target_temperature == 21.0
        assert device.mode == "home"
        assert device.open_window is False
        assert device.boost_status is True
        assert device.presence is True
        assert device.muller_type == "NMH"

    def test_from_api_data_defaults_missing_fields_to_none(self) -> None:
        """Missing optional API keys default to None rather than raising."""
        device = MullerIntuisDevice.from_api_data("module-2", {})

        assert device.device_id == "module-2"
        assert device.name is None
        assert device.muller_type is None

    def test_is_climate_device_true_for_nmh(self) -> None:
        """NMH devices are climate-capable."""
        device = MullerIntuisDevice(device_id="d1", muller_type="NMH")
        assert device.is_climate_device() is True

    def test_is_climate_device_false_for_other_types(self) -> None:
        """Non-NMH devices (e.g. water heaters) are not climate-capable."""
        device = MullerIntuisDevice(device_id="d2", muller_type="NMW")
        assert device.is_climate_device() is False


class TestMullerIntuisRoom:
    """Tests for MullerIntuisRoom."""

    def test_from_api_data_maps_fields(self) -> None:
        """from_api_data maps API keys and injects room_id/home_id."""
        room = MullerIntuisRoom.from_api_data(
            room_id="room-1",
            home_id="home-1",
            data={"name": "Lounge", "therm_relay": "bridge-9", "type": "livingroom"},
        )

        assert room.room_id == "room-1"
        assert room.home_id == "home-1"
        assert room.name == "Lounge"
        assert room.bridge_id == "bridge-9"
        assert room.room_type == "livingroom"
        assert room.modules == []

    def test_from_api_data_defaults_name_when_missing(self) -> None:
        """A missing name defaults to an empty string, not None."""
        room = MullerIntuisRoom.from_api_data(
            room_id="room-2", home_id="home-1", data={}
        )
        assert room.name == ""

    def test_from_api_data_preserves_modules_list(self) -> None:
        """Module IDs attached to the room are preserved."""
        room = MullerIntuisRoom.from_api_data(
            room_id="room-3",
            home_id="home-1",
            data={"modules": ["mod-a", "mod-b"]},
        )
        assert room.modules == ["mod-a", "mod-b"]


class TestMullerIntuisData:
    """Tests for MullerIntuisData."""

    def _sample_homesdata(self) -> dict:
        return {
            "body": {
                "homes": [
                    {
                        "id": "home-1",
                        "name": "My Home",
                        "rooms": [
                            {"id": "room-1", "name": "Lounge", "type": "livingroom"},
                        ],
                        "modules": [
                            {"id": "mod-1", "type": "NMH", "name": "Thermostat"},
                        ],
                    }
                ]
            }
        }

    def test_from_api_response_builds_homes_rooms_and_devices(self) -> None:
        """from_api_response builds the full object graph from a homesdata payload."""
        data = MullerIntuisData.from_api_response(self._sample_homesdata(), {})

        assert data.home_id == "home-1"
        assert set(data.rooms) == {"room-1"}
        assert set(data.devices) == {"mod-1"}
        assert data.homes["home-1"].name == "My Home"
        assert data.devices["mod-1"].muller_type == "NMH"

    def test_from_api_response_handles_empty_payload(self) -> None:
        """An empty homesdata payload yields empty collections, not an error."""
        data = MullerIntuisData.from_api_response({}, {})

        assert data.home_id == ""
        assert data.homes == {}
        assert data.rooms == {}
        assert data.devices == {}

    def test_get_device_by_id(self) -> None:
        """get_device returns the matching device when an ID is given."""
        data = MullerIntuisData.from_api_response(self._sample_homesdata(), {})
        device = data.get_device("mod-1")
        assert device is not None
        assert device.device_id == "mod-1"

    def test_get_device_falls_back_to_first_available(self) -> None:
        """get_device without an ID (or with an unknown one) returns some device."""
        data = MullerIntuisData.from_api_response(self._sample_homesdata(), {})
        assert data.get_device("unknown-id").device_id == "mod-1"
        assert data.get_device().device_id == "mod-1"

    def test_get_device_returns_none_when_no_devices(self) -> None:
        """get_device returns None when there are no devices at all."""
        data = MullerIntuisData.from_api_response({}, {})
        assert data.get_device() is None

    def test_get_room_by_id_and_fallback(self) -> None:
        """get_room mirrors get_device's lookup/fallback behaviour."""
        data = MullerIntuisData.from_api_response(self._sample_homesdata(), {})
        assert data.get_room("room-1").room_id == "room-1"
        assert data.get_room("unknown").room_id == "room-1"
        assert data.get_room().room_id == "room-1"

    def test_get_room_returns_none_when_no_rooms(self) -> None:
        """get_room returns None when there are no rooms at all."""
        data = MullerIntuisData.from_api_response({}, {})
        assert data.get_room() is None


class TestMullerIntuisEnergyMeasurement:
    """Tests for MullerIntuisEnergyMeasurement."""

    def test_from_api_data_maps_fields(self) -> None:
        """from_api_data maps and coerces the expected API keys."""
        measurement = MullerIntuisEnergyMeasurement.from_api_data(
            {
                "timestamp": "123",
                "energy": "45.6",
                "room_id": "room-1",
                "device_id": "device-1",
            }
        )
        assert measurement.timestamp == "123"
        assert measurement.energy_wh == 45.6
        assert measurement.room_id == "room-1"
        assert measurement.device_id == "device-1"

    def test_from_api_data_defaults_energy_to_zero(self) -> None:
        """A missing energy value defaults to 0.0."""
        measurement = MullerIntuisEnergyMeasurement.from_api_data({})
        assert measurement.energy_wh == 0.0


class TestMullerIntuisEnergyData:
    """Tests for MullerIntuisEnergyData."""

    def test_from_api_response_sums_per_room_measurements(self) -> None:
        """Each hourly entry's sub-values are summed into a cumulative total."""
        response = {
            "body": {
                "home": {
                    "rooms": [
                        {
                            "id": "room-1",
                            "measures": [
                                {
                                    "beg_time": 1000,
                                    "step_time": 3600,
                                    # One sub-list of values per hourly entry
                                    "value": [[10, 5], [20], [None, 3]],
                                }
                            ],
                        }
                    ]
                }
            }
        }

        energy_data = MullerIntuisEnergyData.from_api_response(
            response, start_date=1000, end_date=2000, home_id="home-1"
        )

        assert energy_data.home_id == "home-1"
        assert energy_data.start_date == 1000
        assert energy_data.end_date == 2000
        assert len(energy_data.measurements) == 3

        energies = [m.energy_wh for m in energy_data.measurements]
        # Each hourly entry's sub-values are summed independently (None -> 0)
        assert energies == [15, 20, 3]
        assert all(m.room_id == "room-1" for m in energy_data.measurements)

    def test_from_api_response_handles_no_rooms(self) -> None:
        """A response with no rooms yields no measurements."""
        energy_data = MullerIntuisEnergyData.from_api_response(
            {}, start_date=0, end_date=0, home_id="home-1"
        )
        assert energy_data.measurements == []

    def test_from_api_response_skips_rooms_without_measures(self) -> None:
        """Rooms present but with no measures contribute no measurements."""
        response = {"body": {"home": {"rooms": [{"id": "room-1", "measures": []}]}}}
        energy_data = MullerIntuisEnergyData.from_api_response(
            response, start_date=0, end_date=0, home_id="home-1"
        )
        assert energy_data.measurements == []
