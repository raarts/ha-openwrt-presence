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
    CONF_KNOWN_HOSTS,
    CONF_MACS,
    CONF_PERSON,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_CONSIDER_AWAY,
    DEFAULT_HOSTS,
    DEFAULT_KEY_FILE,
    DEFAULT_KNOWN_HOSTS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_USERNAME,
    DOMAIN,
    SUBENTRY_TRACKER,
)
from .parsing import parse_mac_list


def _settings_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOSTS, default=defaults[CONF_HOSTS]): selector.TextSelector(
                selector.TextSelectorConfig(multiple=True)
            ),
            vol.Required(CONF_USERNAME, default=defaults[CONF_USERNAME]): str,
            vol.Required(CONF_KEY_FILE, default=defaults[CONF_KEY_FILE]): str,
            vol.Required(CONF_KNOWN_HOSTS, default=defaults[CONF_KNOWN_HOSTS]): str,
            vol.Required(CONF_SCAN_INTERVAL, default=defaults[CONF_SCAN_INTERVAL]): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=10, max=600, step=1, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(CONF_CONSIDER_AWAY, default=defaults[CONF_CONSIDER_AWAY]): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=240, step=1, unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX
                )
            ),
        }
    )


DEFAULTS: dict[str, Any] = {
    CONF_HOSTS: DEFAULT_HOSTS,
    CONF_USERNAME: DEFAULT_USERNAME,
    CONF_KEY_FILE: DEFAULT_KEY_FILE,
    CONF_KNOWN_HOSTS: DEFAULT_KNOWN_HOSTS,
    CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
    CONF_CONSIDER_AWAY: DEFAULT_CONSIDER_AWAY,
}


async def _validate(hass, user_input: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Clean the input and check the files exist. Returns (data, errors)."""
    errors: dict[str, str] = {}
    data = dict(user_input)
    data[CONF_HOSTS] = [h.strip() for h in user_input[CONF_HOSTS] if h.strip()]
    data[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
    data[CONF_CONSIDER_AWAY] = int(user_input[CONF_CONSIDER_AWAY])
    if not data[CONF_HOSTS]:
        errors[CONF_HOSTS] = "no_hosts"
    if not await hass.async_add_executor_job(os.path.isfile, data[CONF_KEY_FILE]):
        errors[CONF_KEY_FILE] = "file_not_found"
    if not await hass.async_add_executor_job(os.path.isfile, data[CONF_KNOWN_HOSTS]):
        errors[CONF_KNOWN_HOSTS] = "file_not_found"
    return data, errors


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

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for hosts, SSH credentials and timings."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await _validate(self.hass, user_input)
            if not errors and (err := await _test_connection(data)):
                errors["base"] = err
            if not errors:
                return self.async_create_entry(title="OpenWrt Presence", data=data)
        defaults = user_input or DEFAULTS
        return self.async_show_form(step_id="user", data_schema=_settings_schema(defaults), errors=errors)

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
    """Change hosts, SSH paths and timings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit the settings."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await _validate(self.hass, user_input)
            if not errors and (err := await _test_connection(data)):
                errors["base"] = err
            if not errors:
                return self.async_create_entry(data=data)
        current = {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init", data_schema=_settings_schema(user_input or current), errors=errors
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
