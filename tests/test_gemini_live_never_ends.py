"""Recovery of an established Gemini Live conversation, with scripted sockets."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from websockets.exceptions import ConnectionClosed
from websockets.frames import Close

from freefall.live.agent import LiveAgent
from freefall.live.fake import FakeLiveBackend
from freefall.providers import gemini_live
from freefall.providers.base import ProviderError
from freefall.providers.gemini_keys import KEY_FILE_ENV
from freefall.providers.gemini_live import GeminiLiveSession


def dropped(code=1011, reason="overloaded"):
    return ConnectionClosed(Close(code, reason), None)


def socket(*incoming):
    cm = AsyncMock()
    cm.__aenter__.return_value.recv.side_effect = [
        json.dumps(item) if isinstance(item, dict) else item for item in incoming
    ]
    return cm


def session(monkeypatch, *sockets, base_url="http://localhost", reconnect_context=None):
    # No network calls are needed for these mocked connections.
    monkeypatch.setattr(gemini_live, "connect", Mock(side_effect=sockets))
    monkeypatch.setattr(gemini_live, "RECONNECT_WAITS_S", (0,))
    return GeminiLiveSession(model="test", api_key="test", base_url=base_url, reconnect_context=reconnect_context)


def setup(cm):
    return json.loads(cm.__aenter__.return_value.send.await_args_list[0].args[0])["setup"]


READY = {"setupComplete": {}}
TURN = {"serverContent": {"turnComplete": True}}
TICKET = {"sessionResumptionUpdate": {"resumable": True, "newHandle": "ticket"}}


def test_expired_keys_advance_in_slot_order_and_drop_the_old_session_ticket(monkeypatch, tmp_path):
    keys = tmp_path / ".env"
    keys.write_text("".join(f"GEMINI_API_KEY_{n}=test-{n}\n" for n in range(1, 5)), encoding="utf-8")
    monkeypatch.setenv(KEY_FILE_ENV, str(keys))
    expired = socket({"error": {"code": "API_KEY_INVALID"}})
    opened = socket(READY, TICKET, dropped(1008, "API key expired"))
    quota = {"error": {"status": "RESOURCE_EXHAUSTED", "code": 429}}
    recovered = socket(READY, quota, TURN)
    history = Mock(return_value="Recent conversation: the user's project is Falcon.")
    s = session(monkeypatch, expired, opened, recovered, base_url=gemini_live.DEFAULT_BASE_URL, reconnect_context=history)

    async def run():
        async with s:
            assert await s.recv_message() == TICKET
            assert await s.recv_message() == {"serverContent": {"interrupted": True}}
            assert await s.recv_message() == quota
            assert await s.recv_message() == TURN
        used = [c.kwargs["additional_headers"]["x-goog-api-key"] for c in gemini_live.connect.call_args_list]
        assert used == ["test-1", "test-2", "test-3"]
        assert setup(expired)["model"] == setup(recovered)["model"]
        assert "handle" not in setup(recovered)["sessionResumption"]
        assert expired.__aenter__.return_value.send.await_count == opened.__aenter__.return_value.send.await_count == 1
        recovery_context = json.loads(recovered.__aenter__.return_value.send.await_args_list[1].args[0])
        assert recovery_context == {
            "clientContent": {
                "turns": [{"role": "user", "parts": [{"text": history.return_value}]}],
                "turnComplete": False,
            }
        }
        history.assert_called_once()

    asyncio.run(run())


def test_resume_after_transient_failures_keeps_the_ticket(monkeypatch):
    first = socket(READY, TICKET, dropped())
    busy = socket({"error": {"status": "UNAVAILABLE"}})
    recovered = socket(READY, TURN)
    s = session(monkeypatch, first, OSError("DNS unavailable"), busy, recovered)

    async def run():
        async with s:
            assert await s.recv_message() == TICKET
            assert await s.recv_message() == TURN
            assert not s.reconnecting
        assert s.state.reconnect_count == 3
        assert setup(busy)["sessionResumption"] == setup(recovered)["sessionResumption"] == {"handle": "ticket"}
        busy.__aexit__.assert_awaited_once()

    asyncio.run(run())


@pytest.mark.parametrize("with_ticket", [True, False])
def test_fresh_setup_preserves_the_session_configuration(monkeypatch, with_ticket):
    first = socket(READY, *([TICKET] if with_ticket else []), dropped(1006, ""))
    refused = socket({"error": {"status": "INVALID_ARGUMENT"}})
    recovered = socket(READY, TURN)
    s = session(monkeypatch, first, *([refused] if with_ticket else []), recovered)

    async def run():
        async with s:
            if with_ticket:
                await s.recv_message()
            assert await s.recv_message() == TURN
            assert setup(recovered) == setup(first)
            assert s.state.valid_handle() is None

    asyncio.run(run())


@pytest.mark.parametrize("during_setup", [False, True])
def test_permanent_refusal_reaches_the_caller(monkeypatch, during_setup):
    first = socket(READY, dropped() if during_setup else dropped(1008, "API key not valid"))
    refused = socket({"error": {"status": "PERMISSION_DENIED"}})
    s = session(monkeypatch, first, refused)

    async def run():
        async with s:
            with pytest.raises(ProviderError, match="PERMISSION_DENIED" if during_setup else "API key not valid"):
                await s.recv_message()
            assert s.state.reconnect_count == int(during_setup)

    asyncio.run(run())


@pytest.mark.parametrize("backoff", [False, True])
def test_close_cancels_recovery_and_media_waits_for_setup(monkeypatch, backoff):
    async def run():
        first = socket(READY, dropped())
        replacement = socket()
        entered = asyncio.Event()

        async def waiting():
            entered.set()
            if backoff:
                return json.dumps({"error": {"status": "UNAVAILABLE"}})
            await asyncio.Future()

        replacement.__aenter__.return_value.recv.side_effect = waiting
        s = session(monkeypatch, first, replacement)
        monkeypatch.setattr(gemini_live, "RECONNECT_WAITS_S", (60,))
        await s.connect()
        reading = asyncio.create_task(s.recv_message())
        async with asyncio.timeout(2):
            await entered.wait()
            assert s.reconnecting
            with pytest.raises(ProviderError, match="not connected"):
                await s.send_audio(b"pcm")
            await s.close()
        assert reading.cancelled() and not s.reconnecting and s._ws is None
        replacement.__aenter__.return_value.send.assert_awaited_once()  # only setup
        replacement.__aexit__.assert_awaited_once()

    asyncio.run(run())


def test_sends_that_fail_while_it_reconnects_never_end_live():
    agent = LiveAgent(SimpleNamespace(), FakeLiveBackend(), None, None)
    agent.backend.reconnecting = True
    agent._failing_since["audio"] = -1e9
    assert not agent._send_failed("audio", ProviderError("not connected"))
    agent.backend.reconnecting = False
    assert not agent._send_failed("audio", ProviderError("not connected"))
