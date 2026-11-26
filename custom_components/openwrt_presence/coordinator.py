"""Data update coordinator: scans routers/APs over SSH, applies consider_away."""
from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging

import asyncssh

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CONSIDER_AWAY,
    CONF_HOSTS,
    CONF_KEY_FILE,
    CONF_KNOWN_HOSTS,
    CONF_MACS,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_CONSIDER_AWAY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    HOSTAPD_CMD,
    IWINFO_CMD,
    NEIGH_CMD,
    SSH_TIMEOUT,
)
from .parsing import (
    parse_hostapd_clients,
    parse_iwinfo_assoclist,
    parse_neigh,
)
from .presence import compute_home

_LOGGER = logging.getLogger(__name__)


@dataclass
class ScanResult:
    """Outcome of one scan."""

    sighted: set[str] = field(default_factory=set)
    host_clients: dict[str, int | None] = field(default_factory=dict)  # None = host unreadable
    neigh_count: int | None = None


async def _ssh_run(host: str, command: str, username: str, key_file: str, known_hosts: str) -> str:
    """Run one read-only command; strict host key checking against known_hosts."""
    # Read key material in the executor: asyncssh would otherwise open files in the event loop.
    loop = asyncio.get_running_loop()
    key = await loop.run_in_executor(None, asyncssh.read_private_key, key_file)
    known = await loop.run_in_executor(None, asyncssh.read_known_hosts, known_hosts)
    async with asyncssh.connect(
        host,
        username=username,
        client_keys=[key],
        known_hosts=known,
        config=None,
        agent_path=None,
        connect_timeout=SSH_TIMEOUT,
        login_timeout=SSH_TIMEOUT,
    ) as conn:
        result = await asyncio.wait_for(conn.run(command, check=True), SSH_TIMEOUT)
        return str(result.stdout or "")


class OpenwrtPresenceCoordinator(DataUpdateCoordinator[dict[str, bool]]):
    """Coordinator; data maps subentry_id -> home (bool)."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        cfg = {**entry.data, **entry.options}
        self.hosts: list[str] = list(cfg[CONF_HOSTS])
        self.username: str = cfg[CONF_USERNAME]
        self.key_file: str = cfg[CONF_KEY_FILE]
        self.known_hosts: str = cfg[CONF_KNOWN_HOSTS]
        self.consider_away = timedelta(minutes=cfg.get(CONF_CONSIDER_AWAY, DEFAULT_CONSIDER_AWAY))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=cfg.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
        )
        self.last_seen: dict[str, datetime] = {}
        self.last_result = ScanResult()
        self._failing: set[str] = set()

    # -- sources ------------------------------------------------------------------------

    async def _run(self, host: str, command: str) -> str:
        return await _ssh_run(host, command, self.username, self.key_file, self.known_hosts)

    def _warn(self, source: str, err: Exception) -> None:
        """Warn once per failing source; later failures only at debug level."""
        if source not in self._failing:
            self._failing.add(source)
            _LOGGER.warning("OpenWrt Presence: %s mislukt: %s: %s", source, type(err).__name__, err)
        else:
            _LOGGER.debug("OpenWrt Presence: %s nog steeds mislukt: %s", source, err)

    def _ok(self, source: str) -> None:
        if source in self._failing:
            self._failing.discard(source)
            _LOGGER.info("OpenWrt Presence: %s werkt weer", source)

    async def _assoc_for_host(self, host: str) -> set[str] | None:
        """Associated MACs on one host (hostapd, iwinfo as fallback); None when unreadable."""
        source = f"hostapd op {host}"
        macs: set[str] | None
        try:
            macs = parse_hostapd_clients(await self._run(host, HOSTAPD_CMD))
            self._ok(source)
        except Exception as err:  # noqa: BLE001 - never crash a scan
            self._warn(source, err)
            macs = None
        if macs:
            return macs
        source = f"iwinfo op {host}"
        try:
            result = parse_iwinfo_assoclist(await self._run(host, IWINFO_CMD))
            self._ok(source)
            return result
        except Exception as err:  # noqa: BLE001
            self._warn(source, err)
            return macs

    async def _neigh(self, host: str) -> set[str] | None:
        source = f"neigh op {host}"
        try:
            macs = parse_neigh(await self._run(host, NEIGH_CMD))
            self._ok(source)
            return macs
        except Exception as err:  # noqa: BLE001
            self._warn(source, err)
            return None

    async def async_scan(self) -> ScanResult:
        """Query all hosts (assoc lists) and the router (neigh) concurrently."""
        result = ScanResult()
        assoc = await asyncio.gather(*(self._assoc_for_host(h) for h in self.hosts))
        neigh_task = await self._neigh(self.hosts[0]) if self.hosts else None
        for host, macs in zip(self.hosts, assoc, strict=True):
            result.host_clients[host] = None if macs is None else len(macs)
            result.sighted |= macs or set()
        result.neigh_count = None if neigh_task is None else len(neigh_task)
        result.sighted |= neigh_task or set()
        return result

    # -- coordinator --------------------------------------------------------------------

    async def _async_update_data(self) -> dict[str, bool]:
        try:
            result = await self.async_scan()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("OpenWrt Presence: scan mislukt: %s: %s", type(err).__name__, err)
            result = ScanResult()
        self.last_result = result
        return self.apply(result.sighted, dt_util.utcnow())

    def apply(self, sighted: Iterable[str], now: datetime) -> dict[str, bool]:
        """Record sightings at `now` and compute home per configured tracker."""
        trackers = {
            sid: sub.data.get(CONF_MACS, []) for sid, sub in self.config_entry.subentries.items()
        }
        return compute_home(trackers, sighted, self.last_seen, now, self.consider_away)
