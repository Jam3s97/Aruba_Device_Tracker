"""Config flow for Aruba Device Tracker."""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.person import persons_with_entity
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .aruba_client import (
    ArubaAuthError,
    ArubaCertificateError,
    ArubaConnectionError,
    ArubaIAPClient,
)
from .const import (
    CONF_CLEANUP_DAYS,
    CONF_CLEANUP_ENABLED,
    CONF_ENABLE_AP_DEVICES,
    CONF_ENABLE_AREA_SENSORS,
    CONF_EXCLUDED_ESSIDS,
    CONF_EXCLUDED_MACS,
    CONF_REMOVE_EXCLUDED_TRACKERS,
    CONF_SCAN_INTERVAL,
    CONF_TRACK_NEW,
    CONF_VERIFY_SSL,
    DEFAULT_CLEANUP_DAYS,
    DEFAULT_CLEANUP_ENABLED,
    DEFAULT_ENABLE_AP_DEVICES,
    DEFAULT_ENABLE_AREA_SENSORS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TRACK_NEW,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    MAX_CLEANUP_DAYS,
    MAX_SCAN_INTERVAL,
    MIN_CLEANUP_DAYS,
    MIN_SCAN_INTERVAL,
    SECTION_EXCLUDED_DEVICES,
    SECTION_EXCLUDED_NETWORKS,
)
from .utils import tracker_unique_id

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from .coordinator import ArubaIAPCoordinator

LOGGER = logging.getLogger(__name__)

# Options that reload the entry when changed, with their defaults. Every other
# option is applied live (see the note in async_setup_entry).
RELOAD_OPTIONS = {
    CONF_ENABLE_AP_DEVICES: DEFAULT_ENABLE_AP_DEVICES,
    CONF_ENABLE_AREA_SENSORS: DEFAULT_ENABLE_AREA_SENSORS,
}

# Credential fields use an explicit password selector so the frontend masks
# them regardless of field naming.
PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

# What format_mac returns for a valid MAC in any common notation.
_FORMATTED_MAC_REGEX = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}")


def _normalise_macs(values: Iterable[str]) -> list[str] | None:
    """
    Return the MACs in the form the integration stores, or None if one is bad.

    format_mac accepts the usual notations (colons, dashes, dots or none)
    and returns anything else unchanged, which the pattern then rejects.
    """
    macs: list[str] = []
    for value in values:
        mac = format_mac(value.strip())
        if not _FORMATTED_MAC_REGEX.fullmatch(mac):
            return None
        if mac not in macs:
            macs.append(mac)
    return macs


def _network_select(options: list[SelectOptionDict]) -> SelectSelector:
    """
    Return a checkbox per network.

    A cluster has a handful of networks, and a list puts each tick next to
    its network's name. Every configured network is offered, so there is no
    need to type one.
    """
    return SelectSelector(
        SelectSelectorConfig(
            options=options, multiple=True, mode=SelectSelectorMode.LIST
        )
    )


def _device_select(options: list[SelectOptionDict]) -> SelectSelector:
    """Return a searchable multi-select of devices that also takes a typed MAC."""
    return SelectSelector(
        SelectSelectorConfig(
            options=options,
            multiple=True,
            custom_value=True,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _network_options(
    coordinator: ArubaIAPCoordinator | None, current: Iterable[str]
) -> list[SelectOptionDict]:
    """List the cluster's networks, plus any already chosen, by SSID."""
    essids = set(current)
    if coordinator is not None:
        essids.update(network["essid"] for network in coordinator.networks.values())
    return [SelectOptionDict(value=e, label=e) for e in sorted(essids, key=str.lower)]


def _tracker_names(
    hass: HomeAssistant, entry_id: str
) -> dict[str, tuple[str | None, str | None]]:
    """Return each tracker's user-set and original name, by MAC."""
    prefix = tracker_unique_id(entry_id, "")
    return {
        reg_entry.unique_id.removeprefix(prefix): (
            reg_entry.name,
            reg_entry.original_name,
        )
        for reg_entry in er.async_entries_for_config_entry(er.async_get(hass), entry_id)
        if reg_entry.domain == "device_tracker"
        and reg_entry.unique_id.startswith(prefix)
    }


def _device_options(
    coordinator: ArubaIAPCoordinator | None,
    current: Iterable[str],
    tracker_names: Mapping[str, tuple[str | None, str | None]],
) -> list[SelectOptionDict]:
    """
    List the devices seen so far, plus any already chosen, by name.

    ``tracker_names`` (from _tracker_names) names devices that are away
    too. A name the user gave the tracker comes first, then the device's
    live hostname, then the tracker's original name.
    """
    macs = dict.fromkeys([*current, *tracker_names])
    live: dict[str, str] = {}
    if coordinator is not None:
        macs.update(dict.fromkeys(coordinator.last_seen))
        live = {mac: c["name"] for mac, c in (coordinator.data or {}).items()}
        macs.update(dict.fromkeys(live))
    options = []
    for mac in macs:
        user_name, original_name = tracker_names.get(mac, (None, None))
        name = user_name or live.get(mac) or original_name
        options.append(
            SelectOptionDict(
                value=mac, label=f"{name} ({mac})" if name and name != mac else mac
            )
        )
    return sorted(options, key=lambda option: option["label"].lower())


async def _test_connection(
    hass: HomeAssistant,
    host: str,
    username: str,
    password: str,
    *,
    verify_ssl: bool = DEFAULT_VERIFY_SSL,
) -> str | None:
    """Test connectivity and API privilege. Returns None on success or an error key."""
    client = ArubaIAPClient(
        host=host, username=username, password=password, verify_ssl=verify_ssl
    )
    try:
        await hass.async_add_executor_job(client.login)
        clients = await hass.async_add_executor_job(client.get_clients)
        await hass.async_add_executor_job(client.logout)
    except ArubaAuthError:
        LOGGER.debug("Aruba IAP rejected the supplied credentials")
        return "invalid_auth"
    except ArubaCertificateError:
        # No traceback: the cause is known and the ~90-line urllib3/ssl stack
        # adds nothing but noise to the log.
        LOGGER.debug("Aruba IAP certificate verification failed for %s", host)
        return "invalid_cert"
    except ArubaConnectionError as err:
        # No traceback: the client already built a one-line diagnosis naming the
        # host and the failure mode (timed out / unreachable / bad response), so
        # the ~95-line urllib3 stack underneath it is pure noise. str(err) is
        # built by the client and never embeds the request URL, so it carries no
        # session token.
        LOGGER.debug("Aruba IAP connection test failed: %s", err)
        return "cannot_connect"
    except Exception:
        LOGGER.exception("Unexpected error during Aruba IAP connection test")
        return "unknown"
    else:
        if clients is None:
            return "api_access_denied"
        return None
    finally:
        await hass.async_add_executor_job(client.close)


class ArubaIAPConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Aruba Device Tracker."""

    VERSION = 1
    # 1.2: device_tracker unique IDs scoped per config entry (see
    # async_migrate_entry in __init__.py).
    MINOR_VERSION = 2

    # Populated by async_step_user and consumed by async_step_tracking. Declared
    # here so reaching step two out of order fails cleanly rather than with an
    # AttributeError.
    _connection_data: dict[str, Any] = {}  # noqa: RUF012

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial user step — connection details."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            verify_ssl = user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)

            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()

            error_key = await _test_connection(
                self.hass, host, username, password, verify_ssl=verify_ssl
            )
            if error_key:
                errors["base"] = error_key
            else:
                self._connection_data = {
                    CONF_HOST: host,
                    CONF_USERNAME: username,
                    CONF_PASSWORD: password,
                    CONF_VERIFY_SSL: verify_ssl,
                }
                return await self.async_step_tracking()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOST,
                        default=(user_input or {}).get(CONF_HOST, ""),
                    ): str,
                    vol.Required(
                        CONF_USERNAME,
                        default=(user_input or {}).get(CONF_USERNAME, ""),
                    ): str,
                    vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                    vol.Optional(
                        CONF_VERIFY_SSL,
                        default=(user_input or {}).get(
                            CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL
                        ),
                    ): bool,
                }
            ),
            errors=errors,
        )

    async def async_step_tracking(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle step 2 — tracking and polling preferences."""
        if user_input is not None:
            data = {
                **self._connection_data,
                CONF_TRACK_NEW: user_input[CONF_TRACK_NEW],
                CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                CONF_CLEANUP_ENABLED: user_input[CONF_CLEANUP_ENABLED],
                CONF_CLEANUP_DAYS: user_input[CONF_CLEANUP_DAYS],
                CONF_ENABLE_AP_DEVICES: user_input[CONF_ENABLE_AP_DEVICES],
                CONF_ENABLE_AREA_SENSORS: user_input[CONF_ENABLE_AREA_SENSORS],
            }
            return self.async_create_entry(
                title=f"Aruba IAP ({self._connection_data[CONF_HOST]})",
                data=data,
            )

        return self.async_show_form(
            step_id="tracking",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_TRACK_NEW, default=DEFAULT_TRACK_NEW): bool,
                    vol.Optional(
                        CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL
                    ): vol.All(
                        int, vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
                    ),
                    vol.Optional(
                        CONF_CLEANUP_ENABLED, default=DEFAULT_CLEANUP_ENABLED
                    ): bool,
                    vol.Optional(
                        CONF_CLEANUP_DAYS, default=DEFAULT_CLEANUP_DAYS
                    ): vol.All(
                        int, vol.Range(min=MIN_CLEANUP_DAYS, max=MAX_CLEANUP_DAYS)
                    ),
                    vol.Optional(
                        CONF_ENABLE_AP_DEVICES, default=DEFAULT_ENABLE_AP_DEVICES
                    ): bool,
                    vol.Optional(
                        CONF_ENABLE_AREA_SENSORS, default=DEFAULT_ENABLE_AREA_SENSORS
                    ): bool,
                }
            ),
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],  # noqa: ARG002
    ) -> config_entries.ConfigFlowResult:
        """Handle re-authentication after the AP rejected our credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Prompt for fresh credentials and verify them before saving."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]

            error_key = await _test_connection(
                self.hass,
                entry.data[CONF_HOST],
                username,
                password,
                verify_ssl=entry.options.get(
                    CONF_VERIFY_SSL,
                    entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                ),
            )
            if error_key:
                errors["base"] = error_key
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_USERNAME,
                        default=entry.data.get(CONF_USERNAME, ""),
                    ): str,
                    vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                }
            ),
            description_placeholders={"host": entry.data.get(CONF_HOST, "")},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Change the AP's address, credentials or certificate verification."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            username = user_input[CONF_USERNAME].strip()
            # The password is deliberately not pre-filled into the form, so a
            # blank submission means "keep the stored password".
            password = user_input.get(CONF_PASSWORD) or entry.data[CONF_PASSWORD]
            verify_ssl = user_input[CONF_VERIFY_SSL]

            if host != entry.unique_id:
                await self.async_set_unique_id(host)
                self._abort_if_unique_id_configured()

            error_key = await _test_connection(
                self.hass, host, username, password, verify_ssl=verify_ssl
            )
            if error_key:
                errors["base"] = error_key
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=host,
                    title=f"Aruba IAP ({host})",
                    data_updates={
                        CONF_HOST: host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_VERIFY_SSL: verify_ssl,
                    },
                    # verify_ssl now lives in data with the other connection
                    # settings. Older versions' options flow stored it in
                    # options, which _option() reads first, so a stale copy
                    # there would silently override the new value.
                    options={
                        key: value
                        for key, value in entry.options.items()
                        if key != CONF_VERIFY_SSL
                    },
                )

        # Prefill from the entry, then from whatever was just submitted, so a
        # failed connection test doesn't wipe the user's edits.
        current = {
            **entry.data,
            CONF_VERIFY_SSL: entry.options.get(
                CONF_VERIFY_SSL, entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)
            ),
            **(user_input or {}),
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=current.get(CONF_HOST, "")): str,
                    vol.Required(
                        CONF_USERNAME, default=current.get(CONF_USERNAME, "")
                    ): str,
                    vol.Optional(CONF_PASSWORD): PASSWORD_SELECTOR,
                    vol.Optional(
                        CONF_VERIFY_SSL, default=current[CONF_VERIFY_SSL]
                    ): bool,
                }
            ),
            description_placeholders={"host": entry.data.get(CONF_HOST, "")},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,  # noqa: ARG004
    ) -> ArubaIAPOptionsFlow:
        """Return the options flow handler."""
        return ArubaIAPOptionsFlow()


class ArubaIAPOptionsFlow(config_entries.OptionsFlow):
    """
    Options flow — tracking and polling preferences.

    Connection details (host, credentials, certificate verification) are
    changed through the reconfigure flow instead, which tests the connection
    and reloads the entry.
    """

    _pending: dict[str, Any]
    _clean_up: bool
    _linked: str

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the tracking and polling options."""
        entry = self.config_entry

        def _current(key: str, default: Any) -> Any:
            return entry.options.get(key, entry.data.get(key, default))

        errors: dict[str, str] = {}
        if user_input is not None:
            # The filter fields arrive nested in their form sections; they
            # are stored flat with the other options. A cleared multi-select can
            # arrive as a missing key, so absent means empty rather than
            # "keep the old list".
            user_input = dict(user_input)
            filter_fields = {
                **user_input.pop(SECTION_EXCLUDED_NETWORKS, {}),
                **user_input.pop(SECTION_EXCLUDED_DEVICES, {}),
            }
            user_input = {
                CONF_EXCLUDED_ESSIDS: [],
                CONF_EXCLUDED_MACS: [],
                **user_input,
                **filter_fields,
            }
            macs = _normalise_macs(user_input[CONF_EXCLUDED_MACS])
            if macs is None:
                # Shown at the top of the form: HA has no per-field error
                # inside a section.
                errors["base"] = "invalid_mac"
            else:
                user_input[CONF_EXCLUDED_MACS] = macs
                user_input[CONF_EXCLUDED_ESSIDS] = sorted(
                    {e.strip() for e in user_input[CONF_EXCLUDED_ESSIDS] if e.strip()}
                )

        if user_input is not None and not errors:
            # A one-time action, not a setting, so it is never saved.
            self._clean_up = user_input.pop(CONF_REMOVE_EXCLUDED_TRACKERS, False)
            self._pending = user_input
            if entry.state is config_entries.ConfigEntryState.LOADED:
                self._linked = self._person_linked_trackers()
                if self._linked:
                    # Removing a tracker takes it off its person for good, so
                    # ask first. Nothing is saved until the user confirms.
                    return await self.async_step_confirm_remove_trackers()
            return self._async_finish()

        coordinator = (
            entry.runtime_data
            if entry.state is config_entries.ConfigEntryState.LOADED
            else None
        )

        def _shown(key: str, default: Any) -> Any:
            # After an error, show what was entered rather than what's saved.
            return (user_input or {}).get(key, _current(key, default))

        essids = _shown(CONF_EXCLUDED_ESSIDS, [])
        macs = _shown(CONF_EXCLUDED_MACS, [])
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_TRACK_NEW,
                        default=_shown(CONF_TRACK_NEW, DEFAULT_TRACK_NEW),
                    ): bool,
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=_shown(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(
                        int, vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
                    ),
                    vol.Optional(
                        CONF_CLEANUP_ENABLED,
                        default=_shown(CONF_CLEANUP_ENABLED, DEFAULT_CLEANUP_ENABLED),
                    ): bool,
                    vol.Optional(
                        CONF_CLEANUP_DAYS,
                        default=_shown(CONF_CLEANUP_DAYS, DEFAULT_CLEANUP_DAYS),
                    ): vol.All(
                        int, vol.Range(min=MIN_CLEANUP_DAYS, max=MAX_CLEANUP_DAYS)
                    ),
                    vol.Optional(
                        CONF_ENABLE_AP_DEVICES,
                        default=_shown(
                            CONF_ENABLE_AP_DEVICES, DEFAULT_ENABLE_AP_DEVICES
                        ),
                    ): bool,
                    vol.Optional(
                        CONF_ENABLE_AREA_SENSORS,
                        default=_shown(
                            CONF_ENABLE_AREA_SENSORS, DEFAULT_ENABLE_AREA_SENSORS
                        ),
                    ): bool,
                    # Suggested rather than default values in both sections:
                    # a default would be filled back in when the user clears
                    # the list.
                    vol.Required(SECTION_EXCLUDED_NETWORKS): section(
                        vol.Schema(
                            {
                                vol.Optional(
                                    CONF_EXCLUDED_ESSIDS,
                                    description={"suggested_value": essids},
                                ): _network_select(
                                    _network_options(coordinator, essids)
                                ),
                                # Unticked unless just ticked on a form that
                                # had an error: it acts once, when saved, and
                                # isn't stored.
                                vol.Optional(
                                    CONF_REMOVE_EXCLUDED_TRACKERS,
                                    default=(user_input or {}).get(
                                        CONF_REMOVE_EXCLUDED_TRACKERS, False
                                    ),
                                ): bool,
                            }
                        ),
                    ),
                    vol.Required(SECTION_EXCLUDED_DEVICES): section(
                        vol.Schema(
                            {
                                vol.Optional(
                                    CONF_EXCLUDED_MACS,
                                    description={"suggested_value": macs},
                                ): _device_select(
                                    _device_options(
                                        coordinator,
                                        macs,
                                        _tracker_names(self.hass, entry.entry_id),
                                    )
                                ),
                            }
                        ),
                    ),
                }
            ),
        )

    async def async_step_confirm_remove_trackers(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Ask before removing trackers that belong to a person."""
        if user_input is None:
            return self.async_show_form(
                step_id="confirm_remove_trackers",
                description_placeholders={"trackers": self._linked},
            )
        # Closing the form instead ends the flow: nothing is saved or removed.
        return self._async_finish()

    def _person_linked_trackers(self) -> str:
        """
        List the trackers saving would remove that belong to a person.

        Those of devices on Excluded devices, and, with the one-time clean-up
        ticked, those of devices on the excluded networks. One markdown line
        per tracker, or an empty string when none belongs to a person. HA's
        person integration drops a deleted tracker from every person and
        doesn't add it back when it returns.
        """
        coordinator = self.config_entry.runtime_data
        options = self._pending
        removing = {
            entity_id
            for mac in options[CONF_EXCLUDED_MACS]
            if (entity_id := coordinator.tracker_entity_id(mac))
        }
        if self._clean_up:
            removing.update(
                coordinator.trackers_on_networks(options[CONF_EXCLUDED_ESSIDS]).values()
            )

        def _name(entity_id: str) -> str:
            state = self.hass.states.get(entity_id)
            return state.name if state else entity_id

        lines = []
        for entity_id in sorted(removing):
            if persons := persons_with_entity(self.hass, entity_id):
                names = ", ".join(sorted(_name(p) for p in persons))
                lines.append(f"- {_name(entity_id)} ({entity_id}), used by {names}")
        return "\n".join(lines)

    @callback
    def _async_finish(self) -> config_entries.ConfigFlowResult:
        """
        Remove what this save removes, then save.

        Excluded devices lose their tracker now, as the confirmation says,
        rather than on the next successful poll. The one-time clean-up runs
        if ticked. Neither can run while the entry isn't loaded; the
        coordinator removes excluded devices' trackers on its first poll.
        """
        options = self._pending
        if self.config_entry.state is config_entries.ConfigEntryState.LOADED:
            coordinator = self.config_entry.runtime_data
            coordinator.async_remove_excluded_macs(options[CONF_EXCLUDED_MACS])
            if self._clean_up:
                self._async_clean_up(options[CONF_EXCLUDED_ESSIDS])
        return self._async_save(options)

    @callback
    def _async_clean_up(self, essids: list[str]) -> None:
        """Remove the trackers of devices connected to ``essids`` now."""
        removed = self.config_entry.runtime_data.async_remove_trackers_on_networks(
            essids
        )
        LOGGER.info(
            "Removed the trackers of %d device(s) on excluded networks", removed
        )

    @callback
    def _async_save(
        self, user_input: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Save the options, applying the poll interval and any reload."""
        entry = self.config_entry
        # Nothing reloads the entry on an options change (see the note in
        # async_setup_entry), so a new poll interval is applied live here.
        if entry.state is config_entries.ConfigEntryState.LOADED:
            entry.runtime_data.update_interval = timedelta(
                seconds=user_input[CONF_SCAN_INTERVAL]
            )
        # Merge rather than replace: options can hold keys this form does
        # not show, such as a verify_ssl written by older versions.
        options = {**entry.options, **user_input}
        reload_needed = any(
            user_input[key] != entry.options.get(key, entry.data.get(key, default))
            for key, default in RELOAD_OPTIONS.items()
        )
        if reload_needed:
            # The only options that need a reload: they decide which
            # platforms and entities are set up. Saved here, before
            # scheduling, because HA starts the reload task eagerly and it
            # would otherwise set up again with the old value. Not an
            # update_listener: see the note in async_setup_entry.
            self.hass.config_entries.async_update_entry(entry, options=options)
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_create_entry(data=options)
