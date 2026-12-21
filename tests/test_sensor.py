"""Tests for Muller Intuis sensor statistics metadata."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.muller_intuis import sensor as sensor_module
from custom_components.muller_intuis.models import (
    MullerIntuisData,
    MullerIntuisEnergyMeasurement,
)
from custom_components.muller_intuis.sensor import MullerIntuisEnergyStatisticsHandler


@pytest.fixture
def handler(hass: HomeAssistant) -> MullerIntuisEnergyStatisticsHandler:
    """An energy statistics handler with a mock coordinator."""
    return MullerIntuisEnergyStatisticsHandler(
        hass=hass,
        coordinator=MagicMock(),
        home_id="home-1",
        room_id="room-1",
        room_name="Lounge",
        energy_type="heating",
    )


async def test_upload_sum_statistics_sets_mean_type_none_when_available(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """When StatisticMeanType is importable, metadata declares mean_type=NONE.

    This is a cumulative meter, not an average-able value, so has_mean must
    be False and mean_type (when available) must be NONE - not ARITHMETIC.
    """
    fake_mean_type = MagicMock()
    with (
        patch.object(sensor_module, "StatisticMeanType", fake_mean_type),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._upload_sum_statistics([{"start": None, "sum": 1}])

    _, metadata, _ = mock_upload.call_args[0]
    assert metadata["has_mean"] is False
    assert metadata["has_sum"] is True
    assert metadata["mean_type"] == fake_mean_type.NONE
    assert metadata["unit_class"] == "energy"


async def test_upload_sum_statistics_omits_mean_type_on_old_core(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """On older cores without StatisticMeanType, has_mean/has_sum alone are sent."""
    with (
        patch.object(sensor_module, "StatisticMeanType", None),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._upload_sum_statistics([{"start": None, "sum": 1}])

    _, metadata, _ = mock_upload.call_args[0]
    assert metadata["has_mean"] is False
    assert "mean_type" not in metadata
    assert metadata["unit_class"] == "energy"


def _fake_recorder_instance(last_sum_rows: list, during_period_rows: dict) -> MagicMock:
    """Build a fake recorder instance dispatching based on the called function."""

    async def fake_executor_job(func, *args):
        if func is sensor_module.get_last_statistics:
            return {args[2]: last_sum_rows} if last_sum_rows else {}
        if func is sensor_module.statistics_during_period:
            return during_period_rows
        raise AssertionError(f"unexpected executor job: {func}")

    instance = MagicMock()
    instance.async_add_executor_job = AsyncMock(side_effect=fake_executor_job)
    return instance


async def test_cumulative_sum_continues_from_last_stored_value(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """The running sum must continue from the last stored value, not restart at 0.

    Regression test: after a long outage, the bounded lookback window used
    for change detection may not contain any prior statistics, even though
    HA has a last-ever stored value much further back. Restarting at 0 in
    that case produced a large negative step on the energy dashboard.
    """
    fake_instance = _fake_recorder_instance(
        last_sum_rows=[{"sum": 500000.0}],
        during_period_rows={},  # Nothing in the narrow lookback window
    )
    measurements = [
        MullerIntuisEnergyMeasurement(
            timestamp=1000, energy_wh=100.0, room_id="room-1"
        ),
        MullerIntuisEnergyMeasurement(
            timestamp=4600, energy_wh=200.0, room_id="room-1"
        ),
    ]

    with (
        patch.object(sensor_module, "get_instance", return_value=fake_instance),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._process_energy_with_comparison(
            measurements, dt_util.utcnow(), dt_util.utcnow()
        )

    _, _, statistics = mock_upload.call_args[0]
    assert [s["sum"] for s in statistics] == [500100.0, 500300.0]


async def test_cumulative_sum_starts_at_zero_with_no_prior_history(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """With no prior statistics at all, the running sum starts at 0 as before."""
    fake_instance = _fake_recorder_instance(last_sum_rows=[], during_period_rows={})
    measurements = [
        MullerIntuisEnergyMeasurement(
            timestamp=1000, energy_wh=100.0, room_id="room-1"
        ),
    ]

    with (
        patch.object(sensor_module, "get_instance", return_value=fake_instance),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._process_energy_with_comparison(
            measurements, dt_util.utcnow(), dt_util.utcnow()
        )

    _, _, statistics = mock_upload.call_args[0]
    assert [s["sum"] for s in statistics] == [100.0]


async def test_refetched_hours_are_not_counted_twice(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """Re-fetched hours start from the sum stored before them, not the latest.

    Regression test: each hourly refresh re-fetches ~26 hours that are mostly
    already stored. Continuing from the latest stored sum added all of those
    hours again on every refresh, inflating the totals roughly 26-fold.
    """
    fake_instance = _fake_recorder_instance(
        last_sum_rows=[{"sum": 9999.0}],
        during_period_rows={
            "muller_intuis:muller_intuis_energy_home-1_room-1": [
                {"start": 3600.0, "sum": 1000.0},
                {"start": 7200.0, "sum": 1100.0},
                {"start": 10800.0, "sum": 9999.0},
            ]
        },
    )
    measurements = [
        MullerIntuisEnergyMeasurement(
            timestamp=7200, energy_wh=100.0, room_id="room-1"
        ),
        MullerIntuisEnergyMeasurement(
            timestamp=10800, energy_wh=50.0, room_id="room-1"
        ),
    ]

    with (
        patch.object(sensor_module, "get_instance", return_value=fake_instance),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._process_energy_with_comparison(
            measurements, dt_util.utcnow(), dt_util.utcnow()
        )

    _, _, statistics = mock_upload.call_args[0]
    # Continues from the 3600 row (1000), not the latest stored value (9999)
    assert [s["sum"] for s in statistics] == [1100.0, 1150.0]


async def test_heating_statistic_excludes_hot_water(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """A heating statistic records only the heating share of the room total."""
    fake_instance = _fake_recorder_instance(last_sum_rows=[], during_period_rows={})
    measurements = [
        MullerIntuisEnergyMeasurement(
            timestamp=1000,
            energy_wh=500.0,
            room_id="room-1",
            heating_wh=100.0,
            hot_water_wh=400.0,
        ),
    ]

    with (
        patch.object(sensor_module, "get_instance", return_value=fake_instance),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._process_energy_with_comparison(
            measurements, dt_util.utcnow(), dt_util.utcnow()
        )

    _, _, statistics = mock_upload.call_args[0]
    assert [s["sum"] for s in statistics] == [100.0]


async def test_bathroom_without_water_heater_module_is_classified_as_heating(
    hass: HomeAssistant,
) -> None:
    """A bathroom/utility room with no water-heater module stays "heating".

    Regression test: the immediate-processing pass (which runs whenever the
    energy coordinator already has data at startup) used to also treat any
    room_type of "bathroom"/"utility" as hot_water regardless of whether the
    room actually had a water-heater module, creating a second, phantom
    muller_intuis_hot_water_energy_... statistic series for rooms that only
    ever had ordinary heating.
    """
    homesdata = {
        "body": {
            "homes": [
                {
                    "id": "home-1",
                    "name": "My Home",
                    "rooms": [
                        {
                            "id": "room-1",
                            "name": "Family Bathroom",
                            "type": "bathroom",
                        },
                    ],
                    "modules": [
                        {"id": "mod-thermostat", "type": "NMH", "name": "Thermostat"},
                    ],
                }
            ]
        }
    }
    data = MullerIntuisData.from_api_response(homesdata)
    data.rooms["room-1"].modules = ["mod-thermostat"]

    config_coordinator = MagicMock()
    config_coordinator.data = data

    energy_coordinator = MagicMock()
    energy_coordinator.data = MagicMock(measurements=[])
    energy_coordinator.async_add_listener = MagicMock()

    await sensor_module._setup_energy_statistics_handlers(
        hass,
        {
            "config_coordinator": config_coordinator,
            "energy_coordinator": energy_coordinator,
        },
        MagicMock(),
    )

    # Exactly one handler must be registered for the room - not a second,
    # differently-classified one from the immediate-processing pass.
    energy_coordinator.async_add_listener.assert_called_once()
    (registered_callback,) = energy_coordinator.async_add_listener.call_args[0]
    registered_handler = registered_callback.__self__
    assert registered_handler.energy_type == "heating"
    assert "hot_water" not in registered_handler.unique_id
