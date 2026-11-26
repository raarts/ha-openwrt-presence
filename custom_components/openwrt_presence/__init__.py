"""OpenWrt Presence: presence from OpenWrt router/AP association lists."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_KEY_FILE, CONF_KEY_MODE, CONF_KNOWN_HOSTS, KEY_MODE_GENERATED
from .coordinator import OpenwrtPresenceCoordinator
from .keys import remove_generated_files

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["device_tracker"]

type OpenwrtPresenceConfigEntry = ConfigEntry[OpenwrtPresenceCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: OpenwrtPresenceConfigEntry) -> bool:
    """Set up from a config entry."""
    coordinator = OpenwrtPresenceCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OpenwrtPresenceConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: OpenwrtPresenceConfigEntry) -> None:
    """Reload on options or subentry changes."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_remove_entry(hass: HomeAssistant, entry: OpenwrtPresenceConfigEntry) -> None:
    """Delete the generated key pair (only files inside .storage; an existing user key is never touched)."""
    cfg = {**entry.data, **entry.options}
    if cfg.get(CONF_KEY_MODE) == KEY_MODE_GENERATED:
        await hass.async_add_executor_job(
            remove_generated_files, hass.config.path(".storage"), cfg[CONF_KEY_FILE], cfg[CONF_KNOWN_HOSTS]
        )
