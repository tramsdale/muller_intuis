"""Tests for Muller Intuis sensor statistics metadata."""

from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.muller_intuis import sensor as sensor_module
from custom_components.muller_intuis.sensor import (
    MullerIntuisEnergyStatisticsHandler,
    backfill_energy,
)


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


async def test_upload_dual_statistics_sets_mean_type_when_available(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """When StatisticMeanType is importable, metadata includes mean_type."""
    fake_mean_type = MagicMock()
    with (
        patch.object(sensor_module, "StatisticMeanType", fake_mean_type),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._upload_dual_statistics([{"start": None, "mean": 1, "sum": 1}])

    _, metadata, _ = mock_upload.call_args[0]
    assert metadata["has_mean"] is True
    assert metadata["has_sum"] is True
    assert metadata["mean_type"] == fake_mean_type.ARITHMETIC
    assert metadata["unit_class"] == "energy"


async def test_upload_dual_statistics_omits_mean_type_on_old_core(
    handler: MullerIntuisEnergyStatisticsHandler,
) -> None:
    """On older cores without StatisticMeanType, has_mean/has_sum alone are sent."""
    with (
        patch.object(sensor_module, "StatisticMeanType", None),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await handler._upload_dual_statistics([{"start": None, "mean": 1, "sum": 1}])

    _, metadata, _ = mock_upload.call_args[0]
    assert metadata["has_mean"] is True
    assert "mean_type" not in metadata
    assert metadata["unit_class"] == "energy"


async def test_backfill_energy_sets_mean_type_none_when_available(
    hass: HomeAssistant,
) -> None:
    """backfill_energy's sum-only metadata gets mean_type=NONE when available."""
    fake_mean_type = MagicMock()
    with (
        patch.object(sensor_module, "StatisticMeanType", fake_mean_type),
        patch.object(sensor_module, "async_add_external_statistics") as mock_upload,
    ):
        await backfill_energy(hass, "Test Sensor", 100.0, 1)

    _, metadata, _ = mock_upload.call_args[0]
    assert metadata["has_mean"] is False
    assert metadata["mean_type"] == fake_mean_type.NONE
    assert metadata["unit_class"] == "energy"
