"""Live in Drive on the whole desktop: the brain may see which apps are open,
bring one forward and tile windows (freefall/live/app_windows.py). A session
bound to one app does not get it: it stays on that app."""

import sys

from freefall_pc import events, hooks
from freefall_pc.features.frame_mask import app_key


def allowed(req):
    return (
        sys.platform == "win32"
        and isinstance(req.get("live"), dict)
        and req.get("mode") == "drive"
        and req.get("desktop") is True
        and not req.get("app")
    )


@hooks.on_client_started
def attach(ctx):
    """Before the client connects: its session takes this as it is made."""
    if not allowed(ctx.request) or ctx.hub is None:
        return
    try:
        from freefall.live.app_windows import AppWindows

        ctx.hub.app_windows = AppWindows(hidden=[app_key(n) for n in ctx.request.get("exclude_apps") or []])
    except Exception as exc:  # noqa: BLE001 - Live works without it
        events.log("app windows: " + type(exc).__name__)
