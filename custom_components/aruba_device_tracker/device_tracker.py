"""Aruba Device Tracker platform."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.device_tracker import ScannerEntity, SourceType
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo

from .const import (
    ATTR_ACCESS_POINT,
    ATTR_CHANNEL,
    ATTR_DAYS_UNTIL_CLEANUP,
    ATTR_ESSID,
    ATTR_IP_ADDRESS,
    ATTR_LAST_SEEN,
    ATTR_OS,
    CONF_TRACK_NEW,
    DEFAULT_TRACK_NEW,
)
from .utils import tracker_unique_id

if TYPE_CHECKING:
    from collections.abc import Iterable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import ArubaConfigEntry, ArubaIAPCoordinator

LOGGER = logging.getLogger(__name__)

SECONDS_PER_DAY = 86400


# Entities read the coordinator's data and never poll the AP themselves, so
# there is nothing to limit.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArubaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """
    Set up device tracker entities.

    Entities are created for every MAC currently online (from coordinator data)
    plus every MAC previously seen (from coordinator.last_seen storage).  This
    ensures offline devices get an entity immediately on startup rather than
    waiting for the next poll, which is what prevents the 'no longer provided'
    banner.

    Unique IDs are the MAC scoped to this config entry (utils.tracker_unique_id),
    so a device seen by two separate AP entries gets one entity per AP rather
    than the second being dropped as a duplicate. A person entity combines
    them: it is home if any of its router trackers is home.
    """
    coordinator = entry.runtime_data
    tracked: set[str] = set()

    # Build a unique_id -> registry name lookup so offline devices keep their
    # friendly name (e.g. "iPad") rather than falling back to the raw MAC.
    # The entity registry stores the original_name set at creation time and
    # any user-customised name, keyed by unique_id (utils.tracker_unique_id).
    registry = er.async_get(hass)
    registry_names: dict[str, str] = {}
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.domain == "device_tracker":
            stored_name = reg_entry.name or reg_entry.original_name
            if stored_name:
                registry_names[reg_entry.unique_id] = stored_name

    @callback
    def _new_entities_for(macs: Iterable[str]) -> list[ArubaClientEntity]:
        """Build entities for any of `macs` not already tracked."""
        # Read on every call rather than once at setup: the switch and
        # Configure both change this at runtime, without a reload.
        track_new: bool = entry.options.get(
            CONF_TRACK_NEW,
            entry.data.get(CONF_TRACK_NEW, DEFAULT_TRACK_NEW),
        )
        entities: list[ArubaClientEntity] = []
        for mac in macs:
            if mac in tracked:
                continue
            client = (coordinator.data or {}).get(mac)
            if coordinator.is_excluded(mac, client) and not coordinator.has_tracker(
                mac
            ):
                # Filtered out under Configure. Not recorded as tracked, so a
                # device that moves to a network that isn't excluded is
                # looked at again. One that already has a tracker keeps it.
                continue
            tracked.add(mac)
            client_data = client or {}
            # Prefer: live IAP name -> registry stored name -> bare MAC
            initial_name = (
                client_data.get("name")
                or registry_names.get(tracker_unique_id(entry.entry_id, mac))
                or mac
            )
            entities.append(
                ArubaClientEntity(
                    coordinator=coordinator,
                    mac=mac,
                    initial_name=initial_name,
                    new_device_defaults_tracked=track_new,
                )
            )
        return entities

    # ------------------------------------------------------------------
    # Seed from coordinator.last_seen — every MAC ever seen by this
    # integration, including currently offline devices.  This is populated
    # from persistent storage before first_refresh runs, so it's always
    # available here.  Online MACs not yet in last_seen (brand new devices on
    # this very first poll) are picked up by the second loop.
    # ------------------------------------------------------------------
    startup_entities = _new_entities_for(coordinator.last_seen)
    startup_entities.extend(_new_entities_for(coordinator.data or {}))

    if startup_entities:
        async_add_entities(startup_entities)

    # ------------------------------------------------------------------
    # Discover new devices on subsequent coordinator polls.
    # ------------------------------------------------------------------
    @callback
    def _add_new_entities() -> None:
        if not coordinator.data:
            return
        new_entities = _new_entities_for(coordinator.data)
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(coordinator.async_add_listener(_add_new_entities))

    @callback
    def _forget_removed(macs: set[str]) -> None:
        """
        Drop cleaned-up MACs from the tracked set.

        Without this, a device removed by stale-device cleanup would stay in
        `tracked` forever, so if it ever reconnected no entity would be created
        for it until Home Assistant restarted.
        """
        tracked.difference_update(macs)

    entry.async_on_unload(coordinator.async_add_removal_listener(_forget_removed))


class ArubaClientEntity(ScannerEntity):
    """Represents a single Wi-Fi client tracked via Aruba IAP."""

    _attr_should_poll = False

    def __init__(
        self,
        coordinator: ArubaIAPCoordinator,
        mac: str,
        initial_name: str,
        new_device_defaults_tracked: bool,  # noqa: FBT001
    ) -> None:
        """Initialise the tracker entity."""
        super().__init__()
        self._coordinator = coordinator
        self._mac = mac
        self._attr_name = initial_name
        # The MAC arrives already format_mac-normalised (lowercase, colon
        # separated) from ArubaIAPClient.get_clients.
        self._new_device_defaults_tracked = new_device_defaults_tracked
        # Set initial connected state synchronously from coordinator data
        # (first_refresh has already completed before async_setup_entry runs).
        self._connected: bool = mac in (coordinator.data or {})

    async def async_prepare_to_add_to_hass(self) -> None:
        """
        Describe the tracked device before the entity is added.

        Home Assistant 2026.11 fills in device info for a tracker that has
        none, warns that it does, and stops doing so in 2027.11. Setting it
        here, before ScannerEntity's own hook runs, skips that fallback.
        Only 2026.11+ calls this hook. On older versions
        ScannerEntity.device_info is final and returns None, so their own
        device handling (linking to a device another integration made) is
        unchanged.
        """
        self._attr_device_info = self._tracked_device_info()
        await super().async_prepare_to_add_to_hass()

    @callback
    def _tracked_device_info(self) -> DeviceInfo:
        """
        Return device info that links this tracker to its device by MAC.

        The same as Home Assistant 2026.11's fallback, so existing devices
        keep their names: named after the hostname, or after the MAC only
        when this entry has no device for the MAC yet. An offline device
        has no hostname, and the MAC must not replace its known name.
        """
        connections = {(dr.CONNECTION_NETWORK_MAC, self._mac)}
        if self.hostname:
            return DeviceInfo(connections=connections, name=self.hostname)
        if dr.async_get(self.hass).async_get_devices(
            connections=connections,
            config_entry_id=self._coordinator.config_entry.entry_id,
        ):
            return DeviceInfo(connections=connections)
        return DeviceInfo(connections=connections, name=self._mac)

    async def async_added_to_hass(self) -> None:
        """Subscribe to coordinator updates."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._coordinator.async_add_listener(self._handle_coordinator_update)
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update connected state from the latest coordinator data."""
        if self._coordinator.data is not None:
            self._connected = self._mac in self._coordinator.data
        self.async_write_ha_state()

    @property
    def _client_data(self) -> dict[str, Any] | None:
        """Return this device's live IAP data, or None when it is away."""
        return (self._coordinator.data or {}).get(self._mac)

    @property
    def source_type(self) -> SourceType:
        """Return the source type."""
        return SourceType.ROUTER

    @property
    def is_connected(self) -> bool:
        """Return True if the device is currently seen by the IAP."""
        return self._connected

    @property
    def unique_id(self) -> str:
        """
        Return the entry-scoped unique ID.

        Overridden because ScannerEntity returns the bare MAC, which collides
        when two AP entries see the same device. Linking to another
        integration's device still goes through mac_address.
        """
        return tracker_unique_id(self._coordinator.config_entry.entry_id, self._mac)

    @property
    def mac_address(self) -> str:
        """Return the MAC address of the device."""
        return self._mac

    @property
    def hostname(self) -> str | None:
        """Return the hostname reported by the IAP."""
        data = self._client_data
        return data.get("name") if data else None

    @property
    def ip_address(self) -> str | None:
        """
        Return the current IP address reported by the IAP.

        ScannerEntity surfaces this as the standard `ip` state attribute and
        uses it to register the device with HA's MAC/IP discovery helpers.
        """
        data = self._client_data
        return data.get("ip") if data else None

    @property
    def available(self) -> bool:
        """
        Return whether the IAP is answering.

        A device missing from the client list is away, never unavailable.
        Unavailable is reserved for "the AP itself can't be read": after
        UNAVAILABLE_AFTER_FAILED_POLLS failed polls the coordinator stops
        reporting success, and last-known state is no longer trustworthy.
        """
        return self._coordinator.last_update_success

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """
        Return additional state attributes from the IAP.

        Every attribute here is chosen to be *stable* for as long as the
        device's situation doesn't change. Home Assistant writes a recorder
        row whenever the state or any attribute differs from the previous
        one, so an attribute that ticks on every poll costs one database row
        per device per poll — ~2,880/day/device at the default 30s interval.
        Two consequences:

        - `signal` and `speed` are not published at all. The IAP reports
          them and the client still parses them, but they change almost
          continuously, so they were pure recorder churn.
        - `last_seen` / `days_until_cleanup` are published only while the
          device is **away**. For a connected device "last seen" is by
          definition ~now, so it carried no information the `home` state
          didn't already convey, while changing on every single poll.
        """
        attrs: dict[str, Any] = {}

        if self._connected:
            # Live IAP session details. ATTR_IP_ADDRESS duplicates
            # ScannerEntity's standard `ip` attribute; it is kept for
            # backwards compatibility with existing automations and the
            # documented attribute list.
            data = self._client_data
            if data:
                attrs.update(
                    {
                        ATTR_ACCESS_POINT: data.get("access_point"),
                        ATTR_ESSID: data.get("essid"),
                        ATTR_IP_ADDRESS: data.get("ip"),
                        ATTR_OS: data.get("os"),
                        ATTR_CHANNEL: data.get("channel"),
                    }
                )
            return attrs

        # Away: the last-seen timestamp is frozen, so it is both meaningful
        # and stable. Sourced from persistent storage, so it survives
        # restarts unlike the state's last_changed.
        last_seen_iso = self._coordinator.last_seen.get(self._mac)
        if last_seen_iso is None:
            return attrs

        attrs[ATTR_LAST_SEEN] = last_seen_iso
        if self._coordinator.cleanup_enabled:
            try:
                last_seen_dt = datetime.fromisoformat(last_seen_iso)
            except ValueError:
                return attrs
            cleanup_at = last_seen_dt + timedelta(days=self._coordinator.cleanup_days)
            remaining = cleanup_at - datetime.now(tz=UTC)
            attrs[ATTR_DAYS_UNTIL_CLEANUP] = max(
                0, round(remaining.total_seconds() / SECONDS_PER_DAY)
            )

        return attrs

    @property
    def entity_registry_enabled_default(self) -> bool:
        """Return whether this entity is enabled when first created."""
        return self._new_device_defaults_tracked
