"""Best-effort: add a tracker entity to a person's device_trackers."""
from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)


async def async_link_person(hass: HomeAssistant, person_entity_id: str, tracker_entity_id: str) -> bool:
    """Add tracker_entity_id to the person's trackers; True when linked (or already linked).

    Uses the person integration's storage collection (no public API for this in core), so every
    failure is caught: the user can still link it manually under Instellingen -> Personen.
    """
    try:
        from homeassistant.components.person import DATA_PERSON  # noqa: PLC0415
        from homeassistant.components.person.const import CONF_DEVICE_TRACKERS  # noqa: PLC0415

        entry = er.async_get(hass).async_get(person_entity_id)
        if entry is None or entry.platform != "person":
            return False
        collection = hass.data[DATA_PERSON].storage_collection
        item = collection.data.get(entry.unique_id)
        if item is None:
            return False
        trackers = list(item.get(CONF_DEVICE_TRACKERS, []))
        if tracker_entity_id in trackers:
            return True
        await collection.async_update_item(
            entry.unique_id, {CONF_DEVICE_TRACKERS: [*trackers, tracker_entity_id]}
        )
        return True
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning(
            "Kon %s niet automatisch aan %s koppelen (%s); doe dit onder Instellingen > Personen",
            tracker_entity_id, person_entity_id, err,
        )
        return False
