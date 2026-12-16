"""Tests for the Muller Intuis API client."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.muller_intuis.muller_intuisAPI import muller_intuisAPI


def _mock_response(json_data: dict) -> MagicMock:
    """Build a mock aiohttp response usable as an async context manager."""
    response = MagicMock()
    response.json = AsyncMock(return_value=json_data)
    return response


def _mock_session() -> MagicMock:
    """Build a mock aiohttp ClientSession with get/post as context managers."""
    session = MagicMock()
    session.get = MagicMock()
    session.post = MagicMock()
    return session


def _as_context_manager(response: MagicMock) -> MagicMock:
    """Wrap a mock response so `async with x() as resp` yields it."""
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=response)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


@pytest.fixture
def session() -> MagicMock:
    """A mock aiohttp session."""
    return _mock_session()


@pytest.fixture
def api(session: MagicMock) -> muller_intuisAPI:
    """An API client wired up to the mock session."""
    return muller_intuisAPI(
        session=session,
        username="user@example.com",
        password="secret",
        client_id="client-id",
        client_secret="client-secret",
    )


async def test_authenticate_sets_access_token_on_success(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """A successful auth response stores the access token."""
    session.post.return_value = _as_context_manager(
        _mock_response({"access_token": "token-123"})
    )

    await api.authenticate()

    assert api._access_token == "token-123"


async def test_authenticate_leaves_token_unset_on_missing_token(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """A response without an access_token leaves the client unauthenticated."""
    session.post.return_value = _as_context_manager(_mock_response({"error": "bad"}))

    await api.authenticate()

    assert api._access_token is None


async def test_authenticate_swallows_exceptions(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """Authentication errors are logged, not raised."""
    session.post.side_effect = RuntimeError("network down")

    await api.authenticate()  # must not raise

    assert api._access_token is None


async def test_get_homesdata_authenticates_then_fetches(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """get_homesdata re-authenticates (no token yet) then returns the payload."""
    session.post.return_value = _as_context_manager(
        _mock_response({"access_token": "token-123"})
    )
    session.get.return_value = _as_context_manager(
        _mock_response({"body": {"homes": []}})
    )

    result = await api.get_homesdata()

    assert result == {"body": {"homes": []}}
    assert api._access_token == "token-123"


async def test_get_homestatus_fetches_fresh_when_no_cache(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """With an empty cache, get_homestatus fetches from the API."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()
    session.get.return_value = _as_context_manager(
        _mock_response({"body": {"home": {"rooms": []}}})
    )

    result = await api.get_homestatus("home-1")

    assert result == {"body": {"home": {"rooms": []}}}
    session.get.assert_called_once()


async def test_get_homestatus_uses_cache_when_fresh(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """A fresh cache entry is returned without calling the API again."""
    import time

    api._homestatus_cached_data = {"cached": True}
    api._homestatus_cache_timestamp = time.time()

    result = await api.get_homestatus("home-1")

    assert result == {"cached": True}
    session.get.assert_not_called()


async def test_get_homestatus_refetches_when_cache_expired(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """An expired cache entry triggers a fresh fetch."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()
    api._homestatus_cached_data = {"cached": True}
    api._homestatus_cache_timestamp = 0  # long expired

    session.get.return_value = _as_context_manager(_mock_response({"fresh": True}))

    result = await api.get_homestatus("home-1")

    assert result == {"fresh": True}
    session.get.assert_called_once()


async def test_get_homestatus_falls_back_to_cache_on_error(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """A fetch error falls back to stale cached data when available."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()
    api._homestatus_cached_data = {"stale": True}
    api._homestatus_cache_timestamp = 0  # expired, so a refetch is attempted

    session.get.side_effect = RuntimeError("network down")

    result = await api.get_homestatus("home-1")

    assert result == {"stale": True}


async def test_get_homestatus_raises_when_no_cache_and_error(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """A fetch error with nothing cached propagates the exception."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()
    session.get.side_effect = RuntimeError("network down")

    with pytest.raises(RuntimeError):
        await api.get_homestatus("home-1")


def test_clear_cache_resets_cached_state(api: muller_intuisAPI) -> None:
    """clear_cache wipes both the cached payload and its timestamp."""
    api._homestatus_cached_data = {"stale": True}
    api._homestatus_cache_timestamp = 12345.0

    api.clear_cache()

    assert api._homestatus_cached_data == {}
    assert api._homestatus_cache_timestamp == 0


async def test_set_temperature_clears_cache_and_returns_response(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """set_temperature posts the new setpoint and clears the cache afterwards."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()
    api._homestatus_cached_data = {"stale": True}
    api._homestatus_cache_timestamp = __import__("time").time()

    session.post.return_value = _as_context_manager(_mock_response({"status": "ok"}))

    result = await api.set_temperature("home-1", "room-1", 21.5)

    assert result == {"status": "ok"}
    assert api._homestatus_cached_data == {}


async def test_set_temperature_includes_far_future_end_time(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """set_temperature's manual setpoint gets a far-future end time.

    Regression test: the Muller Intuis cloud defaults a "manual" setpoint
    with no therm_setpoint_end_time to expire after ~48 hours, silently
    reverting to the Home schedule.
    """
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()

    session.post.return_value = _as_context_manager(_mock_response({"status": "ok"}))

    now = __import__("time").time()
    await api.set_temperature("home-1", "room-1", 21.5)

    _, kwargs = session.post.call_args
    sent_data = json.loads(kwargs["data"])
    room = sent_data["home"]["rooms"][0]
    assert room["therm_setpoint_mode"] == "manual"
    # At least a year out - comfortably beyond the observed 48h default expiry
    assert room["therm_setpoint_end_time"] > now + 365 * 24 * 60 * 60


async def test_set_mode_clears_cache_and_returns_response(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """set_mode posts the new HVAC mode and clears the cache afterwards."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()
    api._homestatus_cached_data = {"stale": True}

    session.post.return_value = _as_context_manager(_mock_response({"status": "ok"}))

    result = await api.set_mode("home-1", "room-1", "auto")

    assert result == {"status": "ok"}
    assert api._homestatus_cached_data == {}


async def test_set_mode_manual_includes_far_future_end_time(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """set_mode('manual') gets a far-future end time, same as set_temperature."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()

    session.post.return_value = _as_context_manager(_mock_response({"status": "ok"}))

    now = __import__("time").time()
    await api.set_mode("home-1", "room-1", "manual")

    _, kwargs = session.post.call_args
    room = json.loads(kwargs["data"])["home"]["rooms"][0]
    assert room["therm_setpoint_end_time"] > now + 365 * 24 * 60 * 60


@pytest.mark.parametrize("mode", ["home", "off", "hg"])
async def test_set_mode_non_manual_omits_end_time(
    api: muller_intuisAPI, session: MagicMock, mode: str
) -> None:
    """Non-manual modes (home/off/hg) don't need - and shouldn't get - an end time."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()

    session.post.return_value = _as_context_manager(_mock_response({"status": "ok"}))

    await api.set_mode("home-1", "room-1", mode)

    _, kwargs = session.post.call_args
    room = json.loads(kwargs["data"])["home"]["rooms"][0]
    assert "therm_setpoint_end_time" not in room


async def test_set_water_heater_mode_clears_cache_and_returns_response(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """set_water_heater_mode posts the new contactor mode and clears the cache."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()
    api._homestatus_cached_data = {"stale": True}

    session.post.return_value = _as_context_manager(_mock_response({"status": "ok"}))

    result = await api.set_water_heater_mode("home-1", "module-1", "bridge-1", "auto")

    assert result == {"status": "ok"}
    assert api._homestatus_cached_data == {}


async def test_get_measure_builds_rooms_payload_and_returns_response(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """get_measure zips room/bridge IDs into the request and returns the response."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()

    session.post.return_value = _as_context_manager(
        _mock_response({"body": {"home": {"rooms": []}}})
    )

    result = await api.get_measure(
        "home-1", ["room-1", "room-2"], ["bridge-1", "bridge-2"], 1000, 2000
    )

    assert result == {"body": {"home": {"rooms": []}}}
    session.post.assert_called_once()
    _, kwargs = session.post.call_args
    import json

    sent_data = json.loads(kwargs["data"])
    assert sent_data["date_begin"] == 1000
    assert sent_data["date_end"] == 2000
    assert sent_data["home"]["rooms"] == [
        {
            "id": "room-1",
            "bridge": "bridge-1",
            "type": sent_data["home"]["rooms"][0]["type"],
        },
        {
            "id": "room-2",
            "bridge": "bridge-2",
            "type": sent_data["home"]["rooms"][1]["type"],
        },
    ]


async def test_get_measure_raises_on_mismatched_list_lengths(
    api: muller_intuisAPI, session: MagicMock
) -> None:
    """Mismatched room/bridge list lengths raise rather than silently truncating."""
    api._access_token = "token-123"
    api._token_timestamp = __import__("time").time()

    with pytest.raises(ValueError):
        await api.get_measure("home-1", ["room-1", "room-2"], ["bridge-1"], 1000, 2000)
