"""Drive: time for the app's cursor to reach a target before the step goes out.

With request field `cursor_glide`, a batch waits while the cursor travels to its
first pointer target (Activity.batch_current), so the person sees where a click
goes before it lands. Stop and corrections are checked again after the wait."""

import math

from freefall_pc import hooks

SHORTEST_MS, LONGEST_MS, MS_PER_PIXEL = 120, 320, 0.2


def validate(value, req):
    if value is not True or req.get("mode") != "drive":
        raise ValueError("Unexpected cursor setting.")


hooks.request_field("cursor_glide", validate)


def travel_ms(ctx, at):
    """How long the cursor takes to `at` from its last target; 0 when it is not shown moving or is there."""
    if not ctx.request.get("cursor_glide"):
        return 0
    last, ctx.state["cursor_at"] = ctx.state.get("cursor_at"), at
    if last == at:
        return 0
    if last is None:
        return LONGEST_MS
    return round(min(LONGEST_MS, SHORTEST_MS + MS_PER_PIXEL * math.dist(last, at)))
