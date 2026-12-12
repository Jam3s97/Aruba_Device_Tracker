"""
Tests for the tracker filter: networks and MACs that get no new tracker.

Same approach as the other suites: the real coordinator, platform and flow
code against small fakes, without a running Home Assistant.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from homeassistant.data_entry_flow import section

from custom_components.aruba_device_tracker import config_flow, device_tracker
from custom_components.aruba_device_tracker.sensor import ArubaClientAreaSensor
from custom_components.aruba_device_tracker.sensor import (
    async_setup_entry as sensor_setup_entry,
)
from tests.test_ap_devices import fake_coordinator, setup_platform
from tests.test_coordinator_cleanup import ENTRY_ID, iso_ago, make_coordinator
from tests.test_device_tracker_setup import FakeCoordinator

PHONE = "aa:bb:cc:dd:ee:01"
PLUG = "aa:bb:cc:dd:ee:02"


def client(mac: str, essid: str) -> dict:
    """Build a parsed client on network ``essid``."""
    return {"mac": mac, "name": mac, "essid": essid, "access_point": "LoungeAP"}


def registered(entity_id: str, unique_id: str) -> SimpleNamespace:
    """Build an entity-registry entry of this config entry."""
    return SimpleNamespace(
        entity_id=entity_id,
        unique_id=unique_id,
        domain=entity_id.split(".", 1)[0],
        config_entry_id=ENTRY_ID,
        name=None,
        original_name=None,
        disabled_by=None,
    )


def tracker(mac: str) -> SimpleNamespace:
    """Build a tracker's registry entry."""
    return registered(f"device_tracker.{mac.replace(':', '')}", f"{ENTRY_ID}_{mac}")


def filtered_coordinator(clients, *, essids=(), macs=(), last_seen=None):
    """Build a real coordinator whose next poll returns ``clients``."""
    coordinator = make_coordinator(
        last_seen=last_seen, cleanup_enabled=False, get_clients=lambda: clients
    )
    coordinator.config_entry.options.update(
        excluded_essids=list(essids), excluded_macs=list(macs)
    )
    return coordinator


def poll(coordinator):
    """Run one coordinator update and store its result as HA would."""
    coordinator.data = asyncio.run(coordinator._async_update_data())
    return coordinator.data


# ---------------------------------------------------------------------------
# Coordinator
# ---------------------------------------------------------------------------


class TestIsExcluded:
    def test_by_mac_whether_connected_or_not(self):
        coordinator = filtered_coordinator({}, macs=[PLUG])

        assert coordinator.is_excluded(PLUG, None) is True
        assert coordinator.is_excluded(PLUG, client(PLUG, "Home")) is True
        assert coordinator.is_excluded(PHONE, None) is False

    def test_by_network_only_while_connected(self):
        coordinator = filtered_coordinator({}, essids=["IoT"])

        assert coordinator.is_excluded(PLUG, client(PLUG, "IoT")) is True
        assert coordinator.is_excluded(PLUG, client(PLUG, "Home")) is False
        # Away, its network is unknown.
        assert coordinator.is_excluded(PLUG, None) is False

    def test_read_from_the_options_on_every_call(self):
        coordinator = filtered_coordinator({})
        assert coordinator.is_excluded(PLUG, None) is False

        coordinator.config_entry.options["excluded_macs"] = [PLUG]

        assert coordinator.is_excluded(PLUG, None) is True


class TestPoll:
    def test_untracked_device_on_an_excluded_network_is_not_remembered(
        self,
        ent_reg,  # noqa: ARG002
    ):
        """Last-seen seeds trackers at startup, so it would create one."""
        coordinator = filtered_coordinator(
            {PLUG: client(PLUG, "IoT"), PHONE: client(PHONE, "Home")},
            essids=["IoT"],
            last_seen={PLUG: iso_ago(1)},  # e.g. its tracker was deleted
        )

        data = poll(coordinator)

        assert set(coordinator.last_seen) == {PHONE}
        # Still connected as far as the counts are concerned.
        assert set(data) == {PLUG, PHONE}

    def test_tracked_device_on_an_excluded_network_keeps_its_tracker(self, ent_reg):
        """A phone that joins the guest network is still tracked."""
        ent_reg.entries.append(tracker(PHONE))
        coordinator = filtered_coordinator(
            {PHONE: client(PHONE, "Guest")}, essids=["Guest"]
        )

        poll(coordinator)

        assert PHONE in coordinator.last_seen
        assert ent_reg.removed == []

    def test_a_list_about_to_be_saved_is_removed_at_once(self, ent_reg):
        """The options flow passes the list before it is saved."""
        ent_reg.entries += [tracker(PLUG), tracker(PHONE)]
        coordinator = filtered_coordinator({}, last_seen={PLUG: iso_ago(1)})

        coordinator.async_remove_excluded_macs([PLUG])

        assert ent_reg.removed == ["device_tracker.aabbccddee02"]
        assert PLUG not in coordinator.last_seen

    def test_excluded_mac_loses_its_tracker_and_area_sensor(self, ent_reg):
        ent_reg.entries += [
            tracker(PLUG),
            registered("sensor.plug_area", f"{ENTRY_ID}_area_{PLUG}"),
            tracker(PHONE),
        ]
        coordinator = filtered_coordinator(
            {PLUG: client(PLUG, "Home"), PHONE: client(PHONE, "Home")},
            macs=[PLUG],
            last_seen={PLUG: iso_ago(1)},
        )
        told: list[set[str]] = []
        coordinator.async_add_removal_listener(told.append)

        data = poll(coordinator)

        assert sorted(ent_reg.removed) == [
            "device_tracker.aabbccddee02",
            "sensor.plug_area",
        ]
        assert set(coordinator.last_seen) == {PHONE}
        assert told == [{PLUG}]
        assert PLUG in data  # still counted

    def test_excluded_mac_already_gone_is_not_removed_again(self, ent_reg):
        coordinator = filtered_coordinator({}, macs=[PLUG])
        told: list[set[str]] = []
        coordinator.async_add_removal_listener(told.append)

        poll(coordinator)

        assert ent_reg.removed == []
        assert told == []

    def test_one_time_clean_up_removes_trackers_on_the_networks_now(self, ent_reg):
        """Only devices connected to those networks, and only with a tracker."""
        home = "aa:bb:cc:dd:ee:03"
        ent_reg.entries += [
            tracker(PLUG),
            registered("sensor.plug_area", f"{ENTRY_ID}_area_{PLUG}"),
            tracker(home),
        ]
        coordinator = filtered_coordinator({}, last_seen={PLUG: iso_ago(0)})
        coordinator.data = {
            PLUG: client(PLUG, "IoT"),  # tracked: removed
            PHONE: client(PHONE, "IoT"),  # no tracker: nothing to remove
            home: client(home, "Home"),  # another network: kept
        }
        told: list[set[str]] = []
        coordinator.async_add_removal_listener(told.append)

        removed = coordinator.async_remove_trackers_on_networks(["IoT", "Guest"])

        assert removed == 1
        assert sorted(ent_reg.removed) == [
            "device_tracker.aabbccddee02",
            "sensor.plug_area",
        ]
        assert told == [{PLUG}]
        assert PLUG not in coordinator.last_seen

    def test_trackers_on_networks_lists_connected_tracked_devices(self, ent_reg):
        """What the options flow checks for persons before the clean-up."""
        ent_reg.entries += [tracker(PHONE), tracker(PLUG)]
        coordinator = filtered_coordinator({})
        coordinator.data = {
            PHONE: client(PHONE, "Home"),
            PLUG: client(PLUG, "IoT"),
            "aa:bb:cc:dd:ee:03": client("aa:bb:cc:dd:ee:03", "IoT"),  # untracked
        }

        assert coordinator.trackers_on_networks(["IoT"]) == {
            PLUG: "device_tracker.aabbccddee02"
        }

    def test_one_time_clean_up_with_nothing_to_remove(self, ent_reg):
        coordinator = filtered_coordinator({})
        coordinator.data = {PLUG: client(PLUG, "IoT")}

        assert coordinator.async_remove_trackers_on_networks(["IoT"]) == 0
        assert ent_reg.removed == []

    def test_a_cleaned_up_phone_is_remembered_again_off_the_network(self, ent_reg):
        """Not while it stays on the excluded network; again once it leaves."""
        ent_reg.entries.append(tracker(PHONE))
        coordinator = filtered_coordinator({}, essids=["IoT"])
        coordinator.data = {PHONE: client(PHONE, "IoT")}
        coordinator.async_remove_trackers_on_networks(["IoT"])
        ent_reg.entries.clear()  # what the registry removal leaves

        coordinator.client.get_clients = lambda: {PHONE: client(PHONE, "IoT")}
        poll(coordinator)
        assert PHONE not in coordinator.last_seen

        coordinator.client.get_clients = lambda: {PHONE: client(PHONE, "Home")}
        poll(coordinator)
        assert PHONE in coordinator.last_seen

    def test_stale_cleanup_tells_listeners_once(self, ent_reg):
        """Cleanup shares the filter's removal path, with one notification."""
        ent_reg.entries += [tracker(PHONE), tracker(PLUG)]
        coordinator = make_coordinator(
            last_seen={PHONE: iso_ago(40), PLUG: iso_ago(50)}, get_clients=dict
        )
        told: list[set[str]] = []
        coordinator.async_add_removal_listener(told.append)

        asyncio.run(coordinator._async_cleanup_stale_devices())

        assert told == [{PHONE, PLUG}]
        assert coordinator.last_seen == {}
        assert len(ent_reg.removed) == 2


# ---------------------------------------------------------------------------
# Device tracker platform
# ---------------------------------------------------------------------------


def setup_trackers(coordinator):
    """Run the tracker platform setup and return (added, poll listener)."""
    entry = coordinator.config_entry
    entry.runtime_data = coordinator
    added: list = []
    asyncio.run(
        device_tracker.async_setup_entry(SimpleNamespace(), entry, added.extend)
    )
    return added, coordinator.listeners[0]


@pytest.fixture
def tracker_coordinator(monkeypatch):
    """Return a tracker-platform coordinator stand-in with an empty registry."""
    monkeypatch.setattr(device_tracker.er, "async_get", lambda *_: None)
    monkeypatch.setattr(
        device_tracker.er, "async_entries_for_config_entry", lambda *_: []
    )
    entry = SimpleNamespace(
        entry_id=ENTRY_ID,
        data={"track_new_devices": True},
        options={},
        async_on_unload=lambda *_: None,
    )
    return FakeCoordinator(entry)


class TestTrackerPlatform:
    def test_excluded_new_device_gets_no_tracker(self, tracker_coordinator):
        tracker_coordinator.data = {PLUG: {"name": "Plug"}, PHONE: {"name": "Phone"}}
        tracker_coordinator.excluded = {PLUG}

        added, _ = setup_trackers(tracker_coordinator)

        assert [e.mac_address for e in added] == [PHONE]

    def test_looked_at_again_once_no_longer_excluded(self, tracker_coordinator):
        """E.g. it moved from the IoT network to one that isn't excluded."""
        tracker_coordinator.data = {PLUG: {"name": "Plug"}}
        tracker_coordinator.excluded = {PLUG}
        added, poll_listener = setup_trackers(tracker_coordinator)
        assert added == []

        tracker_coordinator.excluded = set()
        poll_listener()

        assert [e.mac_address for e in added] == [PLUG]

    def test_a_cleaned_up_phone_comes_back_on_another_network(
        self, tracker_coordinator
    ):
        """
        The one-time clean-up caught a phone on the IoT network.

        It gets no tracker while it stays there, and a new one as soon as it
        is seen on a network that isn't excluded.
        """
        tracker_coordinator.data = {PHONE: {"name": "Phone"}}
        tracker_coordinator.trackers = {PHONE}
        added, poll_listener = setup_trackers(tracker_coordinator)
        assert [e.mac_address for e in added] == [PHONE]

        # The clean-up removes the tracker and tells the platform.
        tracker_coordinator.trackers = set()
        tracker_coordinator.excluded = {PHONE}  # still on the IoT network
        for listener in tracker_coordinator.removal_listeners:
            listener({PHONE})
        poll_listener()
        assert len(added) == 1

        tracker_coordinator.excluded = set()  # now on another network
        poll_listener()

        assert [e.mac_address for e in added] == [PHONE, PHONE]
        assert added[1].entity_registry_enabled_default is True

    def test_existing_tracker_is_kept(self, tracker_coordinator):
        tracker_coordinator.data = {PHONE: {"name": "Phone"}}
        tracker_coordinator.excluded = {PHONE}
        tracker_coordinator.trackers = {PHONE}

        added, _ = setup_trackers(tracker_coordinator)

        assert [e.mac_address for e in added] == [PHONE]

    def test_offline_excluded_device_is_not_seeded(self, tracker_coordinator):
        tracker_coordinator.last_seen = {PLUG: iso_ago(1), PHONE: iso_ago(1)}
        tracker_coordinator.excluded = {PLUG}

        added, _ = setup_trackers(tracker_coordinator)

        assert [e.mac_address for e in added] == [PHONE]


# ---------------------------------------------------------------------------
# Area sensors
# ---------------------------------------------------------------------------


class TestAreaSensors:
    def test_none_for_an_excluded_device_without_a_tracker(
        self,
        dev_reg,  # noqa: ARG002
        ent_reg,  # noqa: ARG002
    ):
        coordinator = fake_coordinator(
            data={PLUG: client(PLUG, "IoT"), PHONE: client(PHONE, "Home")}
        )
        coordinator.config_entry.options = {"track_new_devices": True}
        coordinator.is_excluded = lambda mac, _client: mac == PLUG

        added = setup_platform(sensor_setup_entry, coordinator)

        assert [e.mac for e in added if isinstance(e, ArubaClientAreaSensor)] == [PHONE]


# ---------------------------------------------------------------------------
# Options flow
# ---------------------------------------------------------------------------

BASE_OPTIONS = {
    "track_new_devices": False,
    "scan_interval": 30,
    "cleanup_enabled": True,
    "cleanup_days": 30,
    "enable_ap_devices": True,
    "enable_area_sensors": False,
}


def make_options_flow(*, current=None, coordinator=None, persons=None, names=None):
    """
    Build the options flow for an entry, loaded when there is a coordinator.

    ``persons`` maps a tracker's entity ID to the persons using it, and
    ``names`` maps entity IDs to friendly names.
    """
    entry = SimpleNamespace(
        entry_id=ENTRY_ID,
        data={},
        options=current or {"enable_ap_devices": True},
        state=(
            config_flow.config_entries.ConfigEntryState.LOADED if coordinator else None
        ),
        runtime_data=coordinator,
    )
    names = names or {}
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_update_entry=lambda *_args, **_kwargs: None,
            async_schedule_reload=lambda *_args: None,
        ),
        states=SimpleNamespace(
            get=lambda entity_id: (
                SimpleNamespace(name=names[entity_id]) if entity_id in names else None
            )
        ),
        persons=persons or {},
    )

    class Flow(config_flow.ArubaIAPOptionsFlow):
        config_entry = entry

    flow = Flow()
    flow.hass = hass
    return flow


@pytest.fixture(autouse=True)
def _registry(ent_reg):
    """Give every test the fake entity registry; the options form reads it."""
    return ent_reg


@pytest.fixture(autouse=True)
def _persons(monkeypatch):
    """Answer persons_with_entity from the fake hass's ``persons`` map."""
    monkeypatch.setattr(
        config_flow,
        "persons_with_entity",
        lambda hass, entity_id: hass.persons.get(entity_id, []),
    )


def run_options_flow(user_input, **kwargs):
    """Run the options flow's first step and return its result."""
    return asyncio.run(make_options_flow(**kwargs).async_step_init(user_input))


def field(result, name):
    """Return a form field's schema key and selector, inside sections too."""
    for key, value in result["data_schema"].schema.items():
        if str(key) == name:
            return key, value
        if isinstance(value, section):
            for inner_key, inner_value in value.schema.schema.items():
                if str(inner_key) == name:
                    return inner_key, inner_value
    raise KeyError(name)


def submitted(**filter_fields):
    """Build what the form submits: the filter fields nested in their sections."""
    devices = {k: v for k, v in filter_fields.items() if k == "excluded_macs"}
    networks = {k: v for k, v in filter_fields.items() if k != "excluded_macs"}
    return {
        **BASE_OPTIONS,
        "excluded_networks": networks,
        "excluded_devices": devices,
    }


class TestOptionsFlow:
    def test_macs_are_normalised_and_deduplicated(self):
        result = run_options_flow(
            submitted(
                excluded_macs=["AA-BB-CC-DD-EE-02", "aabbccddee02", PHONE],
                excluded_essids=[" IoT ", "Guest", "IoT"],
            )
        )

        assert result["data"]["excluded_macs"] == [PLUG, PHONE]
        assert result["data"]["excluded_essids"] == ["Guest", "IoT"]
        # Saved flat, like every other option, not nested in the sections.
        assert "excluded_networks" not in result["data"]
        assert "excluded_devices" not in result["data"]

    def test_a_bad_mac_is_an_error_and_keeps_what_was_entered(self):
        result = run_options_flow(
            {**submitted(excluded_macs=[PHONE, "not-a-mac"]), "scan_interval": 45}
        )

        assert result["type"] == "form"
        # HA has no per-field errors inside a form section.
        assert result["errors"] == {"base": "invalid_mac"}
        key, _ = field(result, "excluded_macs")
        assert key.description == {"suggested_value": [PHONE, "not-a-mac"]}
        # The other fields keep what was entered too.
        key, _ = field(result, "scan_interval")
        assert key.default() == 45

    def test_clearing_the_lists_saves_them_empty(self):
        """A cleared multi-select may be left out of the submitted form."""
        result = run_options_flow(
            submitted(),
            current={"excluded_macs": [PLUG], "excluded_essids": ["IoT"]},
        )

        assert result["data"]["excluded_macs"] == []
        assert result["data"]["excluded_essids"] == []

    def test_form_offers_networks_and_devices_seen(self):
        coordinator = SimpleNamespace(
            networks={"IoT-profile": {"essid": "IoT"}, "Home": {"essid": "Home"}},
            data={PHONE: {"name": "Phone"}},
            last_seen={PHONE: iso_ago(0), PLUG: iso_ago(3)},
            update_interval=None,
        )

        result = run_options_flow(
            None,
            current={"excluded_essids": ["Old"], "excluded_macs": [PLUG]},
            coordinator=coordinator,
        )

        key, selector = field(result, "excluded_essids")
        assert key.description == {"suggested_value": ["Old"]}
        assert [o["value"] for o in selector.config["options"]] == [
            "Home",
            "IoT",
            "Old",
        ]
        # A checkbox per network.
        assert selector.config["mode"] == "list"
        assert selector.config["multiple"] is True
        key, selector = field(result, "excluded_macs")
        assert key.description == {"suggested_value": [PLUG]}
        assert [o["label"] for o in selector.config["options"]] == [
            PLUG,
            f"Phone ({PHONE})",
        ]
        assert selector.config["custom_value"] is True

    def test_away_devices_are_named_from_their_trackers(self, ent_reg):
        """A name the user gave the tracker beats the live hostname."""
        away = "aa:bb:cc:dd:ee:03"
        renamed = tracker(PHONE)
        renamed.name = "Alex's phone"
        remembered = tracker(away)
        remembered.original_name = "Tablet"
        ent_reg.entries += [renamed, remembered]
        coordinator = SimpleNamespace(
            networks={},
            data={PHONE: {"name": "android-phone"}},
            last_seen={PHONE: iso_ago(0), away: iso_ago(2)},
            update_interval=None,
        )

        result = run_options_flow(None, coordinator=coordinator)

        _, selector = field(result, "excluded_macs")
        assert [o["label"] for o in selector.config["options"]] == [
            f"Alex's phone ({PHONE})",
            f"Tablet ({away})",
        ]
        assert selector.config["multiple"] is True


class TestOneTimeCleanUp:
    def coordinator(self, trackers=None):
        """
        Return a loaded entry's coordinator that records clean-up calls.

        ``trackers`` maps MAC to tracker entity ID for the devices on the
        excluded networks right now; each is on IoT.
        """
        calls: list[list[str]] = []
        excluded: list[list[str]] = []
        trackers = trackers or {}
        return SimpleNamespace(
            networks={},
            data={mac: client(mac, "IoT") for mac in trackers},
            last_seen={},
            update_interval=None,
            calls=calls,
            excluded=excluded,
            trackers_on_networks=lambda _essids: dict(trackers),
            tracker_entity_id=trackers.get,
            async_remove_trackers_on_networks=lambda essids: (
                calls.append(list(essids)) or 3
            ),
            async_remove_excluded_macs=lambda macs: excluded.append(list(macs)),
        )

    def test_ticked_removes_once_and_is_not_saved(self):
        coordinator = self.coordinator()

        result = run_options_flow(
            submitted(excluded_essids=["IoT"], remove_excluded_trackers=True),
            coordinator=coordinator,
        )

        assert coordinator.calls == [["IoT"]]
        assert "remove_excluded_trackers" not in result["data"]
        assert result["data"]["excluded_essids"] == ["IoT"]

    def test_unticked_removes_nothing(self):
        coordinator = self.coordinator()

        run_options_flow(submitted(excluded_essids=["IoT"]), coordinator=coordinator)

        assert coordinator.calls == []

    def test_not_run_when_the_form_has_an_error(self):
        coordinator = self.coordinator()

        result = run_options_flow(
            submitted(
                excluded_essids=["IoT"],
                excluded_macs=["not-a-mac"],
                remove_excluded_trackers=True,
            ),
            coordinator=coordinator,
        )

        assert coordinator.calls == []
        # Still ticked, so saving after fixing the MAC does the clean-up.
        key, _ = field(result, "remove_excluded_trackers")
        assert key.default() is True

    def test_the_box_starts_unticked(self):
        result = run_options_flow(
            None,
            current={"remove_excluded_trackers": True},  # never saved, but safe
            coordinator=self.coordinator(),
        )

        key, _ = field(result, "remove_excluded_trackers")
        assert key.default() is False

    def test_without_a_loaded_entry_it_does_nothing(self):
        result = run_options_flow(submitted(remove_excluded_trackers=True))

        assert "remove_excluded_trackers" not in result["data"]


class TestPersonConfirmation:
    """The clean-up asks first when a tracker it would remove has a person."""

    PHONE_TRACKER = "device_tracker.phone"
    PLUG_TRACKER = "device_tracker.plug"

    def flow(self, persons, current=None):
        coordinator = TestOneTimeCleanUp().coordinator(
            {PHONE: self.PHONE_TRACKER, PLUG: self.PLUG_TRACKER}
        )
        flow = make_options_flow(
            current=current,
            coordinator=coordinator,
            persons=persons,
            names={self.PHONE_TRACKER: "Phone", "person.alex": "Alex"},
        )
        return flow, coordinator

    def test_asks_before_removing_and_lists_only_linked_trackers(self):
        flow, coordinator = self.flow({self.PHONE_TRACKER: ["person.alex"]})

        result = asyncio.run(
            flow.async_step_init(
                submitted(excluded_essids=["IoT"], remove_excluded_trackers=True)
            )
        )

        assert result["type"] == "form"
        assert result["step_id"] == "confirm_remove_trackers"
        assert result["description_placeholders"] == {
            "trackers": "- Phone (device_tracker.phone), used by Alex"
        }
        assert coordinator.calls == []

    def test_confirming_removes_and_saves(self):
        flow, coordinator = self.flow({self.PHONE_TRACKER: ["person.alex"]})
        asyncio.run(
            flow.async_step_init(
                submitted(excluded_essids=["IoT"], remove_excluded_trackers=True)
            )
        )

        result = asyncio.run(flow.async_step_confirm_remove_trackers({}))

        assert coordinator.calls == [["IoT"]]
        assert result["type"] == "create_entry"
        assert result["data"]["excluded_essids"] == ["IoT"]
        assert "remove_excluded_trackers" not in result["data"]

    def test_falls_back_to_entity_ids_without_a_state(self):
        flow, _ = self.flow({self.PLUG_TRACKER: ["person.sam", "person.alex"]})

        result = asyncio.run(
            flow.async_step_init(
                submitted(excluded_essids=["IoT"], remove_excluded_trackers=True)
            )
        )

        assert result["description_placeholders"]["trackers"] == (
            "- device_tracker.plug (device_tracker.plug), used by Alex, person.sam"
        )

    def test_no_person_removes_straight_away(self):
        flow, coordinator = self.flow({})

        result = asyncio.run(
            flow.async_step_init(
                submitted(excluded_essids=["IoT"], remove_excluded_trackers=True)
            )
        )

        assert result["type"] == "create_entry"
        assert coordinator.calls == [["IoT"]]

    def test_not_asked_when_the_box_is_unticked(self):
        flow, coordinator = self.flow({self.PHONE_TRACKER: ["person.alex"]})

        result = asyncio.run(flow.async_step_init(submitted(excluded_essids=["IoT"])))

        assert result["type"] == "create_entry"
        assert coordinator.calls == []

    def test_entry_unloaded_before_confirming_saves_without_removing(self):
        flow, coordinator = self.flow({self.PHONE_TRACKER: ["person.alex"]})
        asyncio.run(
            flow.async_step_init(
                submitted(excluded_essids=["IoT"], remove_excluded_trackers=True)
            )
        )
        flow.config_entry.state = None

        result = asyncio.run(flow.async_step_confirm_remove_trackers({}))

        assert result["type"] == "create_entry"
        assert coordinator.calls == []

    def test_asks_before_excluding_a_device_with_a_person(self):
        flow, coordinator = self.flow({self.PHONE_TRACKER: ["person.alex"]})

        result = asyncio.run(flow.async_step_init(submitted(excluded_macs=[PHONE])))

        assert result["step_id"] == "confirm_remove_trackers"
        assert result["description_placeholders"] == {
            "trackers": "- Phone (device_tracker.phone), used by Alex"
        }

        assert coordinator.excluded == []  # nothing until confirmed

        result = asyncio.run(flow.async_step_confirm_remove_trackers({}))

        assert result["type"] == "create_entry"
        assert result["data"]["excluded_macs"] == [PHONE]
        assert coordinator.excluded == [[PHONE]]
        assert coordinator.calls == []  # the box wasn't ticked

    def test_an_excluded_device_that_still_has_a_tracker_is_asked_about(self):
        """Saved while the entry wasn't loaded, say: saving removes it now."""
        flow, _ = self.flow(
            {self.PHONE_TRACKER: ["person.alex"]},
            current={"excluded_macs": [PHONE]},
        )

        result = asyncio.run(flow.async_step_init(submitted(excluded_macs=[PHONE])))

        assert result["step_id"] == "confirm_remove_trackers"

    def test_excluded_device_without_a_person_is_removed_on_save(self):
        flow, coordinator = self.flow({})

        result = asyncio.run(flow.async_step_init(submitted(excluded_macs=[PHONE])))

        assert result["type"] == "create_entry"
        # Now, not on the next successful poll.
        assert coordinator.excluded == [[PHONE]]

    def test_one_list_for_both_reasons_without_repeats(self):
        """A device both newly excluded and on the network appears once."""
        flow, _ = self.flow(
            {self.PHONE_TRACKER: ["person.alex"], self.PLUG_TRACKER: ["person.alex"]}
        )

        result = asyncio.run(
            flow.async_step_init(
                submitted(
                    excluded_essids=["IoT"],
                    excluded_macs=[PHONE],
                    remove_excluded_trackers=True,
                )
            )
        )

        assert result["description_placeholders"]["trackers"] == (
            "- Phone (device_tracker.phone), used by Alex\n"
            "- device_tracker.plug (device_tracker.plug), used by Alex"
        )
