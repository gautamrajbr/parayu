"""Which Live sessions may arrange the PC's windows, and that hidden apps stay
hidden (features/app_windows.py)."""

import asyncio
import sys
from types import SimpleNamespace

import pytest

from freefall_pc.features import app_windows

DRIVE = dict(live={}, mode="drive", desktop=True, app="")


@pytest.mark.parametrize(
    "change", [dict(live=None), dict(mode="background"), dict(mode="guide"), dict(desktop=False), dict(app="Notepad")]
)
def test_only_live_in_drive_on_the_whole_desktop(monkeypatch, change):
    monkeypatch.setattr(sys, "platform", "win32")
    assert app_windows.allowed(DRIVE)
    assert not app_windows.allowed({**DRIVE, **change})


def test_the_brain_has_it_before_the_client_connects(monkeypatch):
    import freefall.live.app_windows as brain

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(brain, "Win32", lambda: None)
    hub = SimpleNamespace(app_windows=None)
    app_windows.attach(SimpleNamespace(request={**DRIVE, "mode": "background"}, hub=hub))
    assert hub.app_windows is None
    app_windows.attach(SimpleNamespace(request={**DRIVE, "exclude_apps": ["KeePass.exe"]}, hub=hub))
    assert hub.app_windows.hidden == {"keepass"}


@pytest.mark.parametrize("owner", [True, False])
def test_the_hub_gives_it_to_the_owners_session_as_it_is_created(monkeypatch, owner):
    """By `session.created` the session has it: Live may start on that event."""
    from freefall import server

    seen = []

    class Session:
        def __init__(self, cfg, ws, task_ids=None):
            self.owner = False

        async def create(self, data):
            seen.append(self.app_windows)

        async def close(self):
            pass

    class Socket:
        request = SimpleNamespace(path="/v1/session")

        async def recv(self):
            return '{"type": "session.create", "data": {}}'

        def __aiter__(self):
            return self

        async def __anext__(self):
            raise StopAsyncIteration

        async def close(self, *a):
            pass

    monkeypatch.setattr(server, "Session", Session)
    hub = server.Hub(None)
    hub.app_windows = "windows"
    monkeypatch.setattr(hub, "owner_proof", lambda data: "proof" if owner else None)
    asyncio.run(hub.websocket(Socket()))
    assert seen == ["windows" if owner else None]
