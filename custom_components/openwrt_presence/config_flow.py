"""Config flow, options flow and tracker subentry flow."""
from __future__ import annotations

import os
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_CONSIDER_AWAY,
    CONF_HOSTS,
    CONF_KEY_FILE,
    CONF_KEY_MODE,
    CONF_KNOWN_HOSTS,
    CONF_MACS,
    CONF_PERSON,
    CONF_SCAN_INTERVAL,
    CONF_USE_EXISTING_KEY,
    CONF_USERNAME,
    DEFAULT_CONSIDER_AWAY,
    DEFAULT_HOSTS,
    DEFAULT_KEY_FILE,
    DEFAULT_KNOWN_HOSTS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_USERNAME,
    DOMAIN,
    KEY_MODE_EXISTING,
    KEY_MODE_GENERATED,
    SUBENTRY_TRACKER,
)
from .keys import (
    GENERATED_KEY_NAME,
    GENERATED_KNOWN_HOSTS_NAME,
    ensure_generated_key,
    fetch_host_key,
    pin_host_keys,
    public_key_from_file,
)
from .parsing import parse_mac_list

STORAGE_DIR = ".storage"


def _number(min_: int, max_: int, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=min_, max=max_, step=1, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX
        )
    )


def _base_fields(defaults: dict[str, Any]) -> dict[Any, Any]:
    return {
        vol.Required(CONF_HOSTS, default=defaults[CONF_HOSTS]): selector.TextSelector(
            selector.TextSelectorConfig(multiple=True)
        ),
        vol.Required(CONF_USERNAME, default=defaults[CONF_USERNAME]): str,
        vol.Required(CONF_SCAN_INTERVAL, default=defaults[CONF_SCAN_INTERVAL]): _number(10, 600, "s"),
        vol.Required(CONF_CONSIDER_AWAY, default=defaults[CONF_CONSIDER_AWAY]): _number(1, 240, "min"),
    }


def _user_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Initial step: base settings plus the advanced "use an existing key" switch."""
    fields = _base_fields(defaults)
    fields[vol.Required(CONF_USE_EXISTING_KEY, default=defaults.get(CONF_USE_EXISTING_KEY, False))] = bool
    return vol.Schema(fields)


def _existing_key_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_KEY_FILE, default=defaults[CONF_KEY_FILE]): str,
            vol.Required(CONF_KNOWN_HOSTS, default=defaults[CONF_KNOWN_HOSTS]): str,
        }
    )


def _options_schema(defaults: dict[str, Any], existing: bool) -> vol.Schema:
    fields = _base_fields(defaults)
    if existing:
        fields[vol.Required(CONF_KEY_FILE, default=defaults[CONF_KEY_FILE])] = str
        fields[vol.Required(CONF_KNOWN_HOSTS, default=defaults[CONF_KNOWN_HOSTS])] = str
    return vol.Schema(fields)


DEFAULTS: dict[str, Any] = {
    CONF_HOSTS: DEFAULT_HOSTS,
    CONF_USERNAME: DEFAULT_USERNAME,
    CONF_KEY_FILE: DEFAULT_KEY_FILE,
    CONF_KNOWN_HOSTS: DEFAULT_KNOWN_HOSTS,
    CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
    CONF_CONSIDER_AWAY: DEFAULT_CONSIDER_AWAY,
}


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    data = dict(user_input)
    data[CONF_HOSTS] = [h.strip() for h in user_input[CONF_HOSTS] if h.strip()]
    data[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
    data[CONF_CONSIDER_AWAY] = int(user_input[CONF_CONSIDER_AWAY])
    return data


async def _check_files(hass, data: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not await hass.async_add_executor_job(os.path.isfile, data[CONF_KEY_FILE]):
        errors[CONF_KEY_FILE] = "file_not_found"
    if not await hass.async_add_executor_job(os.path.isfile, data[CONF_KNOWN_HOSTS]):
        errors[CONF_KNOWN_HOSTS] = "file_not_found"
    return errors


def _generated_paths(hass) -> tuple[str, str]:
    return (
        hass.config.path(STORAGE_DIR, GENERATED_KEY_NAME),
        hass.config.path(STORAGE_DIR, GENERATED_KNOWN_HOSTS_NAME),
    )


async def _public_key(hass, key_file: str) -> str:
    """Public key for display; a short note when the file is unreadable (never any private data)."""
    return await hass.async_add_executor_job(public_key_from_file, key_file) or "(unavailable)"


async def _test_connection(data: dict[str, Any]) -> str | None:
    """Try one read-only command on the first host; error key or None."""
    import asyncssh  # noqa: PLC0415

    from .coordinator import _ssh_run  # noqa: PLC0415

    try:
        await _ssh_run(data[CONF_HOSTS][0], "true", data[CONF_USERNAME], data[CONF_KEY_FILE], data[CONF_KNOWN_HOSTS])
    except asyncssh.HostKeyNotVerifiable:
        return "host_key"
    except asyncssh.PermissionDenied:
        return "auth"
    except Exception:  # noqa: BLE001
        return "cannot_connect"
    return None


class OpenwrtPresenceConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up the (single) OpenWrt Presence entry."""

    VERSION = 1

    def __init__(self) -> None:
        self._settings: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for hosts and timings; then either show the generated key or ask for an existing one."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            if not data[CONF_HOSTS]:
                errors[CONF_HOSTS] = "no_hosts"
            else:
                self._settings = data
                if data.pop(CONF_USE_EXISTING_KEY):
                    return await self.async_step_existing_key()
                self._settings.pop(CONF_USE_EXISTING_KEY, None)
                return await self.async_step_generated_key()
        return self.async_show_form(
            step_id="user", data_schema=_user_schema(user_input or DEFAULTS), errors=errors
        )

    async def async_step_existing_key(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Advanced: use an existing private key and known_hosts file."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**self._settings, **user_input, CONF_KEY_MODE: KEY_MODE_EXISTING}
            data.pop(CONF_USE_EXISTING_KEY, None)
            errors = await _check_files(self.hass, data)
            if not errors and (err := await _test_connection(data)):
                errors["base"] = err
            if not errors:
                return self.async_create_entry(title="OpenWrt Presence", data=data)
        return self.async_show_form(
            step_id="existing_key", data_schema=_existing_key_schema(user_input or DEFAULTS), errors=errors
        )

    async def async_step_generated_key(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Generate an ed25519 key (kept in .storage, mode 600) and show the public key to install."""
        key_file, known_hosts = _generated_paths(self.hass)
        public = await self.hass.async_add_executor_job(ensure_generated_key, key_file)
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                **self._settings,
                CONF_KEY_MODE: KEY_MODE_GENERATED,
                CONF_KEY_FILE: key_file,
                CONF_KNOWN_HOSTS: known_hosts,
            }
            # Trust on first use: pin the host keys the hosts present now.
            try:
                pinned = {h: await fetch_host_key(h) for h in data[CONF_HOSTS]}
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
            else:
                await self.hass.async_add_executor_job(pin_host_keys, known_hosts, pinned)
                if err := await _test_connection(data):
                    errors["base"] = err
                else:
                    return self.async_create_entry(title="OpenWrt Presence", data=data)
        return self.async_show_form(
            step_id="generated_key",
            data_schema=vol.Schema({}),
            description_placeholders={"public_key": public},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options flow (same settings as the initial setup)."""
        return OpenwrtPresenceOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        """One subentry type: a person tracker."""
        return {SUBENTRY_TRACKER: TrackerSubentryFlow}


class OpenwrtPresenceOptionsFlow(OptionsFlow):
    """Change hosts, timings (and key paths when an existing key is used)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit the settings; the public key stays visible here."""
        errors: dict[str, str] = {}
        current = {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}
        existing = current.get(CONF_KEY_MODE) != KEY_MODE_GENERATED
        if user_input is not None:
            data = _clean(user_input)
            merged = {**current, **data}
            if not data[CONF_HOSTS]:
                errors[CONF_HOSTS] = "no_hosts"
            if existing:
                errors.update(await _check_files(self.hass, merged))
            if not errors and (err := await _test_connection(merged)):
                errors["base"] = err
            if not errors:
                return self.async_create_entry(data=data)
        public = await _public_key(self.hass, current[CONF_KEY_FILE])
        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(user_input or current, existing),
            description_placeholders={"public_key": public},
            errors=errors,
        )


class TrackerSubentryFlow(ConfigSubentryFlow):
    """Add or change a tracker: a person plus one or more MAC addresses."""

    def _schema(self, person: str | None, macs: str) -> vol.Schema:
        person_key = vol.Required(CONF_PERSON, default=person) if person else vol.Required(CONF_PERSON)
        return vol.Schema(
            {
                person_key: selector.EntitySelector(selector.EntitySelectorConfig(domain="person")),
                vol.Required(CONF_MACS, default=macs): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
            }
        )

    def _title(self, person_entity_id: str) -> str:
        state = self.hass.states.get(person_entity_id)
        return state.name if state else person_entity_id.split(".", 1)[1].replace("_", " ").title()

    async def _handle(self, user_input: dict[str, Any] | None, step_id: str, reconfigure: bool) -> SubentryFlowResult:
        entry = self._get_entry()
        subentry = self._get_reconfigure_subentry() if reconfigure else None
        errors: dict[str, str] = {}
        if user_input is not None:
            person = user_input[CONF_PERSON]
            try:
                macs = parse_mac_list(user_input[CONF_MACS])
            except ValueError:
                macs = []
                errors[CONF_MACS] = "invalid_mac"
            else:
                if not macs:
                    errors[CONF_MACS] = "no_macs"
            for sid, other in entry.subentries.items():
                if subentry is not None and sid == subentry.subentry_id:
                    continue
                if other.data.get(CONF_PERSON) == person:
                    errors[CONF_PERSON] = "already_configured"
            if not errors:
                data = {CONF_PERSON: person, CONF_MACS: macs}
                if subentry is not None:
                    return self.async_update_and_abort(
                        entry, subentry, title=self._title(person), data=data
                    )
                return self.async_create_entry(title=self._title(person), data=data)
        person_default = (user_input or (subentry.data if subentry else {})).get(CONF_PERSON)
        if user_input is not None:
            macs_default = user_input[CONF_MACS]
        else:
            macs_default = "\n".join(subentry.data[CONF_MACS]) if subentry else ""
        return self.async_show_form(
            step_id=step_id, data_schema=self._schema(person_default, macs_default), errors=errors
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add a tracker."""
        return await self._handle(user_input, "user", reconfigure=False)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Change a tracker."""
        return await self._handle(user_input, "reconfigure", reconfigure=True)
