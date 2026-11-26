"""Diagnostics (no key material; MACs redacted)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import OpenwrtPresenceConfigEntry
from .const import CONF_MACS

TO_REDACT = {CONF_MACS, "mac", "macs"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: OpenwrtPresenceConfigEntry
) -> dict[str, Any]:
    """Return diagnostics: hosts, client counts, subentries (MACs redacted)."""
    coordinator = entry.runtime_data
    return {
        "entry": {"data": dict(entry.data), "options": dict(entry.options)},
        "consider_away_seconds": coordinator.consider_away.total_seconds(),
        "scan_interval_seconds": (
            coordinator.update_interval.total_seconds() if coordinator.update_interval else None
        ),
        "hosts": {
            host: {"clients": count, "readable": count is not None}
            for host, count in coordinator.last_result.host_clients.items()
        },
        "router_neigh_fresh_clients": coordinator.last_result.neigh_count,
        "total_sighted_configured_and_unconfigured": len(coordinator.last_result.sighted),
        "trackers": [
            async_redact_data(
                {
                    "title": sub.title,
                    "person": sub.data.get("person"),
                    "macs": sub.data.get(CONF_MACS, []),
                    "mac_count": len(sub.data.get(CONF_MACS, [])),
                    "home": (coordinator.data or {}).get(sid),
                },
                TO_REDACT,
            )
            for sid, sub in entry.subentries.items()
        ],
    }
