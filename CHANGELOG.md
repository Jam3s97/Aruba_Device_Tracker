# Changelog

Release notes for every version, newest first. Each version's section is also its release notes on GitHub, which Home Assistant shows when an update is available.

## v2.3.0 - 2026-12-12

### What you'll notice after upgrading

- **New sensors appear if Access points as devices is on** (it's on by default). Each access point gets a channel sensor for each radio, and the IAP device gets a **Conductor** sensor. They don't add any requests to your AP.

#### Your device trackers are unchanged.

### New

- **Conductor sensor.** Shows which access point is currently running your cluster (the Virtual Controller). Its history shows every time another AP takes over. See [Access Points](https://github.com/Jam3s97/Aruba_Device_Tracker#access-points)
- **Channel sensors.** Each access point shows the channel each radio is using, named by band: **5 GHz channel**, **2.4 GHz channel**, and **6 GHz channel** on 600 and 700 series models. Their history shows when an AP changed channel. They're listed under the device's **Diagnostic** section. See [Access Points](https://github.com/Jam3s97/Aruba_Device_Tracker#access-points)
- **Excluded networks.** Under **Configure**, tick the networks whose devices shouldn't get trackers, such as an IoT or guest network. A device that already has a tracker keeps it, so a phone that joins the guest network is still tracked. A one-time option also removes the trackers already on those networks. See [Excluding Networks or Devices](https://github.com/Jam3s97/Aruba_Device_Tracker#excluding-networks-or-devices)
- **Excluded devices.** Under **Configure**, pick devices that should never be tracked, on any network. Any tracker they already have is removed when you save. Same effect as disabling an entity but this also removes the entity.
- **A warning before removing someone's tracker.** Home Assistant takes a removed tracker off its person and doesn't add it back. If saving would remove a tracker that belongs to a person, you're shown which ones and asked to confirm first.
- **Screenshots in the README**, so you can see what the integration gives you before installing.

Excluded networks and devices still count in the **Clients** sensors, because they're still using your Wi-Fi.

### Fixes

- **Clients on … sensors** now say that renaming a network's SSID renames the sensor after a restart. Before, the README said it happened straight away, but it never did. The entity ID stays the same.

### Housekeeping

- From Home Assistant 2026.12, the Marketplace page no longer repeats the badges and install steps, since you're already on the install page.
- The diagnostics download hides your excluded networks and devices, and lists each radio's channel.
- A demo instance for development with a made-up Aruba cluster, used for the README screenshots. It doesn't affect your install.
- Development tool updates (the devcontainer and the test workflow). These don't affect your install.
- Minimum Home Assistant version unchanged (2026.3.2). Tested on 2026.3.2, 2026.9.4 and 2026.12.2.

## v2.2.2 - 2026-11-24

### Fixes

- **Removing the integration now cleans up after itself.** Deleting an entry left its saved last-seen times behind in Home Assistant's `.storage` folder for good. That file is now deleted along with the entry.

### New

- **Clearer setup.** The username and password fields now explain what's needed. The same help text appears when you reconfigure or re-enter your credentials.
- **Ready for the Marketplace.** From Home Assistant 2026.11, HACS is built in as the **Marketplace**. The README now covers installing and removing the integration with the Marketplace (Home Assistant 2026.11 or later) and with HACS (2026.10 or earlier), and the integration is listed in the Marketplace's **Network presence** category.
- **Removal instructions.** The README now explains how to remove the integration and what to tidy up afterwards.

### Housekeeping

- The fixes and tidy-ups in this release came from a review with [Home Assistant Marketplace skills](https://github.com/Jam3s97/home-assistant-marketplace-skills), a new agent skill I wrote for reviewing Home Assistant custom integrations.
- Tidy-ups following Home Assistant's integration quality guidelines. Your devices, entities, entity IDs and names are unchanged..
- If you use debug logging, polling messages now come from `custom_components.aruba_device_tracker.coordinator`. Your existing debug logging setting still covers them.
- Development tool updates (ruff, hassfest, the devcontainer and the test workflow). These don't affect your install.

## v2.2.1 - 2026-11-08

## 🎉 Now in the HACS default store! 🎉

### Fixes

- **No more warning on Home Assistant 2026.11.** Home Assistant logged that this integration "does not provide device info" for its device trackers, and that it would stop working in Home Assistant 2027.11. The integration now provides it, so the warning is gone and it's ready for 2027.11.

#### Your device trackers are unchanged.

Their devices, names and links to other integrations stay exactly as they were, on every Home Assistant version.

### Housekeeping

- Minimum Home Assistant version unchanged (2026.3.2). Tested on 2026.3.2, 2026.9.4 and 2026.11.0.
- Development tool updates (pytest, ruff, pip). These don't affect your install.

## v2.2.0 - 2026-10-27

## 🎉 Now in the HACS default store! 🎉
- Aruba_Device_Tracker passed HACS review and has been added to the default store.

### Behaviour changes - read before upgrading

- **Your access points now appear as devices**, each with a **Connectivity** and a **Clients** sensor. On by default; it adds one extra request to your AP per poll. Turn it off under **Configure → Access points as devices**.
- **New sensors on the IAP device:** **Total clients**, and a **Clients on …** sensor per Wi-Fi network (one extra request every 30 minutes).
- **The IAP device is recreated once** to group it with your access points. Entity IDs and history carry over, but **an area or custom name you gave it is reset**.
- **The IAP device's settings have moved to its Configuration section**, so they're left out of auto-generated dashboards and voice commands such as "turn off all switches".

#### Your device trackers are unchanged.

### New

- **Access points as devices.** **Connectivity** shows when an AP drops out of the cluster, and **Clients** counts the devices on it. See [Access Points](https://github.com/Jam3s97/Aruba_Device_Tracker#access-points)
- **A "Controller and access points" group** on the integration's page, keeping the IAP device and your APs together.
- **Clients per network**, a client count sensor for each SSID on your controller. See [Clients per Network](https://github.com/Jam3s97/Aruba_Device_Tracker#clients-per-network)
- **Area sensors** (off by default): the area of the access point each device is connected to. See [Area Sensors](https://github.com/Jam3s97/Aruba_Device_Tracker#area-sensors)
- **Setup asks about the new options**, and both can be changed later under **Configure**.
- **Diagnostics download**, with names, addresses, SSIDs and serial numbers removed, plus a **Report an AP model or firmware** issue form. See [Reporting a Problem or a New AP Model](https://github.com/Jam3s97/Aruba_Device_Tracker#reporting-a-problem-or-a-new-ap-model)

### Fixes

- A command your AP account isn't allowed to run now warns once instead of on every poll.

### Housekeeping

- New README section on [randomised (private) MAC addresses](https://github.com/Jam3s97/Aruba_Device_Tracker#randomised-private-mac-addresses), which explains why a phone can show up twice as `device_tracker.phone` and `device_tracker.phone_2`.
- Minimum Home Assistant version unchanged (2026.3.2). Tested on 2026.3.2, 2026.9.4 and 2026.10.2.

## v2.2.0-beta.4 - 2026-10-24

> [!WARNING]
> **This is a beta.** It's only offered in HACS if you've turned on beta versions for this integration.

### Fixes

- **No more deprecation warnings on Home Assistant 2026.10.** On 2026.10 and later, starting the integration logged warnings that it "accesses `DeviceEntry.config_entries`" and "`DeviceEntry.config_entries_subentries`". Nothing was broken, but those would have stopped working in Home Assistant 2027.10. Now fixed, and still compatible back to 2026.3.

### Housekeeping

- Automated tests pass on Home Assistant 2026.3.2 (the minimum), 2026.9.4 and 2026.10.2.

> [!NOTE]
> **Coming from 2.1.x?** Read the [2.2.0-beta.1](https://github.com/Jam3s97/Aruba_Device_Tracker/releases/tag/v2.2.0-beta.1), [beta.2](https://github.com/Jam3s97/Aruba_Device_Tracker/releases/tag/v2.2.0-beta.2) and [beta.3](https://github.com/Jam3s97/Aruba_Device_Tracker/releases/tag/v2.2.0-beta.3) notes too.

## v2.2.0-beta.3 - 2026-10-24

> [!WARNING]
> **This is a beta.** Please report anything odd, and if you can, attach a diagnostics download.

### Behaviour changes — read before upgrading

- **New "Clients on …" sensors appear automatically.** The IAP device gets one for each Wi-Fi network on your controller (see below). To find out which networks exist, the integration sends one extra request to your AP every 30 minutes.
- **The IAP device's settings have moved to its Configuration section.** Track new devices, Auto-remove stale devices, Poll interval and Auto-remove stale devices after now appear under **Configuration** on the IAP device page instead of **Controls**. They work exactly as before and keep their entity IDs. They're now also left out of auto-generated dashboards and voice commands, so "turn off all switches" no longer turns off Track new devices or Auto-remove. If you added them to a dashboard yourself, they stay there.

### New

- **Clients per network.** The IAP device gets a **Clients on …** sensor for each network (SSID) configured on your controller, for example *Clients on Home*, counting the devices connected to it across the whole cluster.
  - Networks with nobody on them show 0, and a network that's disabled on the controller shows as unavailable.
  - Renaming a network's SSID renames its sensor, and deleting a network on the controller removes its sensor.
  - This works whether or not **Access points as devices** is on.
- **Area sensors** (off by default). Turn on **Configure → Area sensors** and every enabled device tracker gets an **Area** sensor showing the area of the access point it's connected to.
  - Each one starts disabled, so you enable just the ones you want, such as phones and tablets.
  - Give your access points an area first. A notice under **Settings → Repairs** lists any that are missing.
  - The area is the area of the nearest access point, not proof that the device is in that room.
  - Needs **Access points as devices**.
- **Setup asks about the access point options.** When you add the integration, you can now choose **Access points as devices** (on by default) and **Area sensors** (off by default) straight away.

### Fixes

- Renaming an access point on the controller no longer logs a deprecation warning on Home Assistant 2026.9.

### Housekeeping

- The diagnostics download now includes your network list too, with network names replaced by placeholders.
- The README has new sections for **Clients per Network**, **Area Sensors**, and **randomised (private) MAC addresses**. That last one explains why a phone can show up twice, as `device_tracker.phone` and `device_tracker.phone_2`: most phones use a different private MAC address for each SSID. It also covers how to fix it.
- Automated tests pass on Home Assistant 2026.3.2 (the minimum) and 2026.9.4. Tested live on 2026.9.4.

> [!NOTE]
> **Coming from 2.1.x?** Read the [2.2.0-beta.1](https://github.com/Jam3s97/Aruba_Device_Tracker/releases/tag/v2.2.0-beta.1) and [2.2.0-beta.2](https://github.com/Jam3s97/Aruba_Device_Tracker/releases/tag/v2.2.0-beta.2) notes too. They cover the access point devices, their sensors, the diagnostics download and the device grouping.

## v2.2.0-beta.2 - 2026-10-23

> [!WARNING]
> **This is a beta.** Please report anything odd, and if you can, attach a diagnostics download.

### Behaviour changes — read before upgrading

- **The IAP device and your access points are recreated once.** To group them (see below), the integration removes them and adds them back the first time it starts after upgrading. Their entity IDs, history and entity settings carry over. **An area or custom name you set on the IAP device or an AP device is reset**, so set it again afterwards.

### New

- **A "Controller and access points" group.** On the integration's page, the IAP device and all your access points are now listed together in their own group, apart from devices Home Assistant has linked to your trackers (such as a camera or vacuum another integration already knows about). Those stay in Home Assistant's own "Devices that don't belong to a sub-entry" section, which Home Assistant always shows first.
- **Total clients works without access point devices.** It counts the devices your trackers already see, so it now stays even if you turn off **Access points as devices**.
- **Deleting the group** from its **⋮** menu turns off **Access points as devices**. The IAP device comes straight back in the group, with its settings and **Total clients**.

### Housekeeping

- Automated tests pass on Home Assistant 2026.3.2 (the minimum) and 2026.9.4. The upgrade itself was tested live on 2026.9.4.

> [!NOTE]
> **Coming from 2.1.x?** Read the [2.2.0-beta.1 notes](https://github.com/Jam3s97/Aruba_Device_Tracker/releases/tag/v2.2.0-beta.1) too: they cover the access point devices, the sensors and the diagnostics download.

## v2.2.0-beta.1 - 2026-10-23

> [!WARNING]
> **This is a beta.** Please report anything odd, and if you can, attach a diagnostics download (see below).

### Behaviour changes — read before upgrading

- **Your access points now appear as devices.** After upgrading, each AP in your cluster shows up as a new device with a **Connectivity** sensor and a **Clients** sensor, and the IAP device gets a **Total clients** sensor. This is **on by default**. If you don't want it, turn off **Configure → Access points as devices**; that removes the AP devices and sensors again.
- **One extra request to your AP per poll** while the feature is on, to read the access point list.

Your device trackers are not changed: same entities, same names, same history, same attributes.

### New

- **Access points as devices.** Each AP is named as it is on the controller and shows its model and serial number.
  - **Connectivity** shows **Disconnected** when an AP drops out of the cluster, for example when it loses power. In testing, that showed up within about 2 minutes, and a rebooting AP showed **Connected** again about 3 minutes after power returned.
  - **Clients** counts the devices connected to that AP. It's unavailable while the AP is offline, rather than showing 0.
  - **Total clients** counts every connected device in the cluster.
  - An AP that goes offline keeps its device, so a reboot doesn't lose its name or area. Once you've retired an AP for good, you can delete its device from the device page.
  - If a problem reading the access point list ever comes up, only the AP sensors go unavailable. Device tracking carries on as normal.
- **Diagnostics download.** Under **Settings → Devices & services → Aruba Device Tracker → ⋮ → Download diagnostics**. It includes the raw client and access point tables from your AP, with device names, MAC addresses, IP addresses, SSIDs, AP names and serial numbers replaced by placeholders, and your host and login removed.
- **"Report an AP model or firmware" issue form.** The integration has only been tested on a few models (AP-505 and AP-365 so far), so reports from other hardware are very welcome, whether everything works or not.

### Fixes

- Includes the fixes from 2.1.2: devices whose OS column was blank on the AP no longer show the wrong access point, SSID and channel, and SSIDs with a space in them are read correctly.
- If your AP account isn't allowed to run a command, the warning is now logged once instead of on every poll.

### Housekeeping

- The README explains the new access point devices, and recommends setting up the integration with your **Virtual Controller IP** (the AP list is read from the cluster's conductor).
- Tested against Home Assistant 2026.3.2 (the minimum) and 2026.9.4.

> [!NOTE]
> **Downgrading** to 2.1.x leaves the AP sensors behind as unavailable entities. Delete them from **Settings → Entities**, or turn the feature off before downgrading.

## v2.1.2 - 2026-10-23

## 🎉 Now in the HACS default store! 🎉
- Aruba_Device_Tracker passed HACS review and has been added to the default store.

### Fixes

- Some devices showed the wrong **access point**, **SSID**, **OS** and **channel**. It happened when the AP left a column blank for that device, most often the OS column for devices it couldn't identify. Every value after the blank moved one column to the left, so the SSID showed up as the OS and the channel as the access point. These devices now show the right values, and the OS shows as *Unknown*.
- SSIDs that contain a space (for example `Guest WiFi`) are now read correctly.

Presence (home / away) was never affected.

### Housekeeping

- The client list is now read column by column using the AP's table header. If a header can't be found, or a row doesn't line up with it, the integration falls back to the old method. It never drops a device, so an odd firmware format can't mark a present device as away.
- New test fixture: an anonymised `show clients` capture from real hardware, which includes a device with a blank OS column.

## v2.1.1 - 2026-10-21

### Fixes

- **Track new devices now works right away.** New devices follow the current setting without a reload.
- **Turning tracking back on restores trackers disabled by the integration.** Trackers disabled by you stay disabled.
- **Control values update after Configure changes.**

## v2.1.0 - 2026-10-19

### ⚠️ Behaviour changes — read before upgrading

- **AP outages now show as `unavailable`.** Previously, if the IAP stopped answering, every tracker stayed frozen at its last state for the outage lasted. Now one or two failed polls are still ignored, but after **3 failed polls in a row** trackers become `unavailable` until the AP responds. A device that has simply left is still `not_home`.
  - Automations triggered on leaving `home` **without** a `to:` state will now fire during an AP outage. If that matters to you, add `to: not_home`.
- **IP address and credentials have moved to Reconfigure.** To change the IP address, username, password or certificate verification, open the integration card's **⋮** menu → **Reconfigure**. **Configure** now holds only the tracking settings (track new devices, poll interval, stale-device cleanup).
- **Downgrading to 2.0.x is not recommended.** This release migrates tracker unique IDs (see below). If you roll back afterwards, 2.0.x will create a duplicate of every tracker.

### New

- **Multiple clusters and standalone APs are supported properly.** Tracker unique IDs are now scoped per integration entry. If you run a second cluster or a standalone AP as its own entry, a device seen by both now gets one tracker per AP (e.g. `device_tracker.phone` and `device_tracker.phone_2`) instead of the second AP's view being silently dropped. Add both trackers to a [person](https://www.home-assistant.io/integrations/person/) for a single home/away answer.
  - **Single-cluster setups:** nothing visible changes. Existing entity IDs, names, history and customisations are kept by an automatic one-time migration on first start.
- **Reconfigure flow** tests the new connection before saving anything, keeps your edits if the test fails, and reloads the integration once saved. Leave the password blank to keep the stored one.

### Fixes

- **No more "everyone left" at startup.** If the AP hiccuped during the first poll after a Home Assistant restart, every device briefly flipped to away, firing "left home" automations. Setup now waits and retries instead.
- **No leaked AP sessions on failed setup.** Each setup retry used to leave a logged-in REST session on the AP. They're now logged out and closed.
- **Quieter logs during outages.** The per-poll warning (~2,880/day at the default interval) is gone; the outage and the recovery are each logged once.
- **Poll interval changes from Configure apply immediately**, without a reload.

### Housekeeping

- Removed a redundant `loggers` entry from `manifest.json`.
- README: new sections for Reconfigure and for multiple clusters / standalone APs.

**Full changelog:** https://github.com/Jam3s97/Aruba_Device_Tracker/compare/v2.0.0...v2.1.0

## v2.0.0 - 2026-09-29

### Release notes - v2.0.0

### Breaking changes
#### Removed signal and speed attributes
The `signal` and `speed` attributes have been removed from tracker entities. Home Assistant writes a row to its recorder database whenever an entity's state or any of its attributes changes, and these two changed on almost every poll - roughly 2,880 database rows per day per device at the default 30 second interval, for values that were already stale by the time you read them. The IAP still reports them and the integration still parses them, so they remain visible in debug logs.

#### last_seen and days_until_cleanup are now away-only
These two attributes are now published only while a device is away. For a device that is currently connected, `last_seen` was always approximately "now", so it changed on every poll while telling you nothing that the `home` state did not already convey. While a device is away the timestamp is frozen, which is both meaningful and stable.

#### What to check before upgrading
Both changes fail quietly - Any automations or dashboard using templates reading the removed attribute return `None` rather than raising an error, so an automation can stop working without any log entry. For "how long has this device been home", use the entity's built-in `last_changed` attribute instead.

No reconfiguration is required, entity IDs are unchanged, and the stored last-seen history migrates itself.

### Added
#### Re-authentication
If the IAP rejects the stored credentials - for example after the admin password is rotated - Home Assistant now prompts you to re-enter them. Previously the integration logged warnings indefinitely with no user-facing prompt.

#### SSL certificate verification option
A new "Verify SSL certificate" option is available during setup and in the options flow. Use this if you have applied an SSL certificate on your AP that HA can verify. It defaults to off, because Instant APs ship with a self-signed certificate that cannot be validated. If verification is enabled and the certificate cannot be verified, the setup form will report an error.

#### Retry on startup
A temporary connection failure during startup no longer leaves the integration dead until manually reloaded. Home Assistant now retries with backoff, which matters when the AP takes longer to come up than Home Assistant does.

#### Standard IP attribute
Tracker entities now populate the standard `ip` attribute, which also enables Home Assistant's MAC-to-IP device discovery. The existing `ip_address` attribute is unchanged.

### Fixed
#### Session token could appear in logs
The IAP's REST API takes the session token as a URL query parameter, and the HTTP library includes the full URL in its error messages. This could write a live session token into `home-assistant.log` and into the error text shown in the UI. Error messages are now redacted, and the login response body is no longer logged.

#### Two non clustered access points overwrote each other's history
Last-seen history was stored under a single shared key, so two configured APs overwrote each other. Storage is now scoped per configuration entry, and existing history is migrated automatically without deleting the old file.

#### Devices removed by cleanup could not come back
A device removed by stale-device cleanup that later reconnected never got a new entity until Home Assistant was restarted. It now reappears on the next poll.

#### Connection cleanup on reload
The HTTP session is now properly closed when the integration unloads, and logout only happens once platforms have unloaded successfully.

#### Missing translations
The "Auto-remove stale devices" and "Auto-remove stale devices after" fields were missing from the English translation file and displayed as raw key names in the setup and options forms.

### Changed
#### Reduced database and disk writes
Beyond the attribute changes above, a device that stays connected to the same access point now writes one recorder row when it arrives and one when it leaves, instead of one on every poll. Last-seen history is written with a coalesced delayed save rather than rewriting the whole file every poll, which matters on SD-card installs. Stale-device cleanup now runs at most hourly instead of scanning the entity registry on every poll - staleness is measured in days, so there was nothing to gain.

#### Entity names
The four control entities now use translation keys instead of hard-coded English names, so they can be localised. Their display names change to sentence case, for example "Track New Devices" becomes "Track new devices". Entity IDs are unaffected.

### Internal
#### Error handling
The REST client now raises typed exceptions rather than returning booleans, which is what allows authentication failures to be told apart from connection failures and routed to re-authentication or retry as appropriate.

#### Typing and dead code
The coordinator is now generic over its client data and receives its configuration entry explicitly. Removed an unused `test_connection` method, an unused port constant, and a unique-ID assignment on tracker entities that Home Assistant never read.

#### Tests
The test suite has grown from 29 to 74 tests, including coverage that pins the attribute-stability behaviour described above so a per-poll attribute cannot be reintroduced unnoticed.

## v1.4.0 - 2026-09-05

### Release notes - v1.4.0

### Added
#### Last-seen / cleanup attributes
Tracker entities now expose `last_seen` and `days_until_cleanup` as state attributes, sourced from persistent storage. These are populated whether the device is currently online or away, so you can see when a device was last seen and how long until it's due for stale-device cleanup - even after a restart.

### Changed
#### Live IAP attributes
Access point, ESSID, IP, OS, channel, and speed attributes are now only shown while the device is actively connected, separating them from the always-available last-seen/cleanup attributes above.

### Internal
#### Devcontainer
Added the Claude Code devcontainer feature and VS Code extension, with a persistent config volume mount, for contributors using Claude Code in the dev container.

## v1.3.1 - 2026-07-22

### Release notes - v1.3.1

### Fixed
#### Poll interval config
 Poll interval changes made via the options form (Settings → Configure) now apply immediately to the running coordinator, instead of requiring a restart. Changes made via the Poll Interval number entity were unaffected and continue to work as before.

### Changed
#### Option flow form
The options form now writes connection settings (host/username/password) and tracking/polling settings (track new devices, poll interval, cleanup) separately, avoiding a stale duplicate copy of the latter that previously sat unused in the config entry.
####  Stale Device Cleanup
Cleanup runs now log at debug level even when no stale devices are found, and at info level when devices are removed, for better visibility into what the cleanup feature is actually doing.

### Internal
#### Code housekeeping
Deduplicated the device info builder shared by the Number and Switch entities into a single utils.py module.
Fixed Pylance/ruff typing warnings from HA core API changes (ConfigFlowResult, DeviceInfo import path).

## v1.3.0 - 2026-07-17

### Release notes - v1.3.0

### Added
* Legacy TLS renegotiation fallback
The client now automatically detects and works around AP firmware that doesn't support secure TLS renegotiation (RFC 5746), which previously surfaced as a generic Aruba IAP login connection error on affected setups. The fallback only activates after the specific UNSAFE_LEGACY_RENEGOTIATION_DISABLED error is seen, so behavior is unchanged for APs that already support secure renegotiation. (Fixes #41). Thanks to @Greyhash-dev for the original report and fix)

* Improved diagnostics for malformed API responses
When the IAP returns a response that fails JSON parsing, debug logs now include the response status code, Content-Length header, actual body size, and a snippet of the body content. This makes it possible to distinguish empty responses, truncated responses, and unexpected content when troubleshooting intermittent connectivity issues.

### Changed

* Client now uses a persistent requests.Session() internally instead of issuing one-off requests, laying the groundwork for the TLS fallback above.

## v1.2.3 - 2026-06-09

Bug Fix: Restore Device Grouping
Reverts an unintended change introduced in v1.2.2 that prevented tracker entities from being associated with their corresponding HA devices.
When a ScannerEntity exposes a mac_address property, Home Assistant intentionally uses it to link the tracker entity to any existing device in the device registry that shares that MAC address. Grouping your Aruba tracker entity alongside the device's other entities (e.g. your vacuum, camera, or other integration). This is the correct and intended HA behaviour, matching how the built-in nmap_tracker integration works.
v1.2.2 added a device_info = None property in an attempt to prevent unexpected device grouping, but this was based on a misunderstanding of HA's design. That property has been removed.

## v1.2.2 - 2026-06-09

Bug Fix - Prevent tracker entities being associated with a device.
Explicitly returning None prevents HA from auto-creating a device registry entry using the mac_address property as a CONNECTION_NETWORK_MAC connection, which would cause these entities to be incorrectly merged into existing devices (vacuums, cameras, etc.) that share the same MAC.

## v1.2.1 - 2026-06-09

What's New
Offline devices no longer show as unavailable after HA restart
Previously, devices that were away when HA rebooted would briefly flash unavailable and show an "entity no longer provided" warning. Devices now correctly restore their away state immediately on startup without any unavailable period.
Auto-remove stale devices
Device tracker entities for devices not seen for a configurable number of days can now be automatically removed. Configured during setup and editable via the integration options:

Auto-Remove Stale Devices: enable/disable the feature (default: on)
Auto-Remove Stale Devices After: number of days before a device is considered stale (default: 30, range: 1–365)

Both settings are also available as entities on the IAP device card for quick toggling without entering the options flow.

## v1.2.0 - 2026-06-09

What's New
Offline devices no longer show as unavailable after HA restart
Previously, devices that were away when HA rebooted would briefly flash unavailable and show an "entity no longer provided" warning. Devices now correctly restore their away state immediately on startup without any unavailable period.
Auto-remove stale devices
Device tracker entities for devices not seen for a configurable number of days can now be automatically removed. Configured during setup and editable via the integration options:

Auto-Remove Stale Devices: enable/disable the feature (default: on)
Auto-Remove Stale Devices After: number of days before a device is considered stale (default: 30, range: 1–365)

Both settings are also available as entities on the IAP device card for quick toggling without entering the options flow.

## v1.1.2 - 2026-06-05

Enhance error handling for Aruba IAP connections
login(). now catches three specific cases before the generic fallback:
ConnectTimeout → clean warning that the AP is unreachable
ConnectionError → clean warning to check host/network
JSONDecodeError → clean warning for invalid response
Exception → kept as the last resort with full traceback
_show_cmd(). Add three specific catches:
JSONDecodeError → warns the AP returned empty/invalid body, notes it'll retry next poll
Timeout → warns the command timed out
ConnectionError → warns the AP may be unreachable
Exception → kept as the last resort with full traceback

## v1.1.1 - 2026-06-04

Test release v1.1.1
