"""Device tracker platform: one ScannerEntity per configured person tracker (subentry)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import ScannerEntity, SourceType
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import OpenwrtPresenceConfigEntry
from .const import CONF_MACS, CONF_PERSON, DOMAIN, SUBENTRY_TRACKER
from .coordinator import OpenwrtPresenceCoordinator
from .person_link import async_link_person


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenwrtPresenceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create entities only for configured trackers (never for unknown clients)."""
    coordinator = entry.runtime_data
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_TRACKER:
            continue
        async_add_entities(
            [OpenwrtPresenceTracker(coordinator, subentry)], config_subentry_id=subentry.subentry_id
        )


class OpenwrtPresenceTracker(CoordinatorEntity[OpenwrtPresenceCoordinator], ScannerEntity):
    """Home/not_home for one person, from one or more MAC addresses."""

    _attr_has_entity_name = False
    _attr_entity_registry_enabled_default = True  # ScannerEntity defaults to disabled
    _attr_source_type = SourceType.ROUTER

    def __init__(self, coordinator: OpenwrtPresenceCoordinator, subentry: ConfigSubentry) -> None:
        super().__init__(coordinator)
        self._subentry_id = subentry.subentry_id
        self._person: str | None = subentry.data.get(CONF_PERSON)
        self._macs: list[str] = list(subentry.data.get(CONF_MACS, []))
        self._unique_id = f"{coordinator.config_entry.entry_id}_{subentry.subentry_id}"
        # entity_id: device_tracker.<person>_wifi (cannot clash with other trackers)
        self._attr_name = f"{subentry.title} Wifi"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._unique_id)},
            name=subentry.title,
            manufacturer="OpenWrt",
            model="OpenWrt Presence",
        )

    @property
    def unique_id(self) -> str:
        """ScannerEntity derives unique_id from the MAC; we track several, so use the subentry."""
        return self._unique_id

    async def async_added_to_hass(self) -> None:
        """Entity id is known now: add it to the person's device_trackers (best effort)."""
        await super().async_added_to_hass()
        if self._person:
            await async_link_person(self.hass, self._person, self.entity_id)

    @property
    def is_connected(self) -> bool:
        """True when the person's device was sighted within consider_away."""
        return bool((self.coordinator.data or {}).get(self._subentry_id, False))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the MAC addresses that are tracked."""
        return {"macs": self._macs}
