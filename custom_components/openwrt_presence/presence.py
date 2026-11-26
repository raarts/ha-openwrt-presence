"""Pure presence logic (no Home Assistant imports, unit-testable)."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta

from .parsing import normalize_mac


def is_home(
    macs: Iterable[str],
    last_seen: Mapping[str, datetime],
    now: datetime,
    consider_away: timedelta,
) -> bool:
    """Home when any of the MACs was sighted less than consider_away ago."""
    for mac in macs:
        seen = last_seen.get(normalize_mac(mac))
        if seen is not None and now - seen < consider_away:
            return True
    return False


def compute_home(
    trackers: Mapping[str, Iterable[str]],
    sighted: Iterable[str],
    last_seen: dict[str, datetime],
    now: datetime,
    consider_away: timedelta,
) -> dict[str, bool]:
    """Update last_seen (in place) for configured MACs and return home per tracker id.

    Only MACs of configured trackers are ever recorded: unknown clients are ignored, and
    without trackers the result is empty (so no entities exist).
    """
    sighted_set = {normalize_mac(m) for m in sighted}
    result: dict[str, bool] = {}
    for tracker_id, raw_macs in trackers.items():
        macs = [m for m in (normalize_mac(x) for x in raw_macs) if m]
        for mac in macs:
            if mac in sighted_set:
                last_seen[mac] = now
        result[tracker_id] = is_home(macs, last_seen, now, consider_away)
    return result
