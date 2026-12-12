"""
Set up the demo Home Assistant: onboarding, the integration, areas and people.

Runs beside `hass` (see `scripts/demo/run`). It waits for HA to answer, then
does only what is missing, so it is safe on every start.
"""

from __future__ import annotations

import asyncio
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import aiohttp

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

HA = "http://127.0.0.1:8123"
CLIENT_ID = f"{HA}/"
REDIRECT_URI = f"{HA}/?auth_callback=1"
# The demo's login. The name is one of the made-up household, so no real name
# shows in the sidebar of a screenshot.
USER = {"name": "Alex", "username": "demo", "password": "demo-password"}
DOMAIN = "aruba_device_tracker"

# The fake IAP answers on 127.0.0.1, which looks odd in screenshots, so the
# controller is renamed to look like a LAN address.
REAL_TITLE = "Aruba IAP (127.0.0.1)"
SHOWN_TITLE = "Aruba IAP (192.168.1.2)"
REAL_SLUG = "aruba_iap_127_0_0_1"
SHOWN_SLUG = "aruba_iap_192_168_1_2"

# AP name -> area name. Missing areas are created.
AP_AREAS = {
    "LoungeAP": "Living Room",
    "KitchenAP": "Kitchen",
    "HallwayAP": "Hallway",
    "OfficeAP": "Office",
    "BedroomAP": "Bedroom",
    "GardenAP": "Garden",
}
PEOPLE = {"Alex": "device_tracker.alex_iphone", "Sam": "device_tracker.sam_pixel_8"}
AREA_SENSORS = [
    "sensor.alex_iphone_area",
    "sensor.sam_pixel_8_area",
    "sensor.kids_ipad_area",
    "sensor.robot_vacuum_area",
]

POLL_SECONDS = 2
HA_START_POLLS = 300
REGISTRY_POLLS = 60


def log(msg: str) -> None:
    """Print a progress line, marked as coming from this script."""
    print(f"[demo seed] {msg}", flush=True)


async def wait_for_ha(session: aiohttp.ClientSession) -> bool:
    """Wait for HA to answer, and return whether onboarding is already done."""
    for _ in range(HA_START_POLLS):
        try:
            async with session.get(f"{HA}/api/onboarding") as resp:
                if resp.status == HTTPStatus.OK:
                    steps = await resp.json()
                    return any(s["step"] == "user" and s["done"] for s in steps)
                if resp.status == HTTPStatus.NOT_FOUND:
                    # Once onboarding is finished HA stops serving the view.
                    return True
        except aiohttp.ClientError:
            pass
        await asyncio.sleep(POLL_SECONDS)
    msg = "Home Assistant did not start"
    raise SystemExit(msg)


async def _token(session: aiohttp.ClientSession, code: str) -> str:
    """Exchange an authorization code for an access token."""
    async with session.post(
        f"{HA}/auth/token",
        data={"grant_type": "authorization_code", "code": code, "client_id": CLIENT_ID},
    ) as resp:
        resp.raise_for_status()
        return (await resp.json())["access_token"]


async def onboard(session: aiohttp.ClientSession) -> str:
    """Create the demo user, finish onboarding, and return an access token."""
    async with session.post(
        f"{HA}/api/onboarding/users",
        json={**USER, "client_id": CLIENT_ID, "language": "en"},
    ) as resp:
        resp.raise_for_status()
        token = await _token(session, (await resp.json())["auth_code"])
    auth = {"Authorization": f"Bearer {token}"}
    for step, body in (
        ("core_config", {}),
        ("analytics", {}),
        ("integration", {"client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI}),
    ):
        async with session.post(
            f"{HA}/api/onboarding/{step}", json=body, headers=auth
        ) as resp:
            if resp.status >= HTTPStatus.BAD_REQUEST:
                log(f"onboarding step {step}: HTTP {resp.status} {await resp.text()}")
    log(f"onboarded: log in as {USER['username']} / {USER['password']}")
    return token


async def login(session: aiohttp.ClientSession) -> str:
    """Log in as the demo user and return an access token."""
    async with session.post(
        f"{HA}/auth/login_flow",
        json={
            "client_id": CLIENT_ID,
            "handler": ["homeassistant", None],
            "redirect_uri": REDIRECT_URI,
        },
    ) as resp:
        flow = await resp.json()
    async with session.post(
        f"{HA}/auth/login_flow/{flow['flow_id']}",
        json={
            "client_id": CLIENT_ID,
            "username": USER["username"],
            "password": USER["password"],
        },
    ) as resp:
        code = (await resp.json())["result"]
    return await _token(session, code)


async def add_integration(session: aiohttp.ClientSession, auth: dict[str, str]) -> None:
    """Add the integration through its config flow, pointed at the fake IAP."""
    base = f"{HA}/api/config/config_entries/flow"
    async with session.post(base, json={"handler": DOMAIN}, headers=auth) as resp:
        flow = await resp.json()
    steps = [
        {
            "host": "127.0.0.1",
            "username": "admin",
            "password": "demo",
            "verify_ssl": False,
        },
        {
            "track_new_devices": True,
            "scan_interval": 30,
            "cleanup_enabled": True,
            "cleanup_days": 30,
            "enable_ap_devices": True,
            "enable_area_sensors": True,
        },
    ]
    for data in steps:
        async with session.post(
            f"{base}/{flow['flow_id']}", json=data, headers=auth
        ) as resp:
            flow = await resp.json()
        if flow.get("errors"):
            msg = f"config flow error: {flow}"
            raise SystemExit(msg)
    if flow.get("type") != "create_entry":
        msg = f"config flow did not finish: {flow}"
        raise SystemExit(msg)
    log(f"integration added: {flow.get('title')}")


class WebSocket:
    """A minimal client for HA's websocket API."""

    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        """Wrap an authenticated websocket."""
        self.ws = ws
        self.msg_id = 0

    async def call(self, msg_type: str, **data: object) -> Any:
        """Send one command and return its result (None if it failed)."""
        self.msg_id += 1
        await self.ws.send_json({"id": self.msg_id, "type": msg_type, **data})
        while True:
            reply = await self.ws.receive_json()
            if reply.get("id") == self.msg_id:
                if not reply.get("success"):
                    log(f"{msg_type} failed: {reply.get('error')}")
                return reply.get("result")


async def connect(
    session: aiohttp.ClientSession, token: str
) -> aiohttp.ClientWebSocketResponse:
    """Open and authenticate a websocket."""
    raw = await session.ws_connect(f"{HA}/api/websocket")
    await raw.receive_json()
    await raw.send_json({"type": "auth", "access_token": token})
    await raw.receive_json()
    return raw


async def wait_until_running(ws: WebSocket) -> None:
    """
    Wait until HA has finished starting.

    HA answers HTTP requests before every integration is loaded, so on a
    restart the commands of `person` and `config` can be missing for a while
    ("Unknown command").
    """
    for _ in range(HA_START_POLLS):
        config = await ws.call("get_config")
        if config and config.get("state") == "RUNNING":
            return
        await asyncio.sleep(POLL_SECONDS)
    msg = "Home Assistant did not finish starting"
    raise SystemExit(msg)


async def wait_for[T](check: Callable[[], Awaitable[T]], what: str) -> T | None:
    """Poll `check` until it returns something truthy, or give up."""
    for _ in range(REGISTRY_POLLS):
        if result := await check():
            return result
        await asyncio.sleep(POLL_SECONDS)
    log(f"gave up waiting for {what}")
    return None


async def configure(ws: WebSocket) -> None:
    """Give each AP an area, and enable a few Area sensors."""
    areas = {
        a["name"]: a["area_id"] for a in await ws.call("config/area_registry/list")
    }
    for name in AP_AREAS.values():
        if name not in areas:
            created = await ws.call("config/area_registry/create", name=name)
            areas[name] = created["area_id"]

    async def ap_devices() -> list[dict[str, Any]]:
        devices = await ws.call("config/device_registry/list")
        return [d for d in devices if d.get("name") in AP_AREAS]

    devices = await wait_for(ap_devices, "AP devices") or []
    for device in devices:
        await ws.call(
            "config/device_registry/update",
            device_id=device["id"],
            area_id=areas[AP_AREAS[device["name"]]],
        )
    log(f"areas set on {len(devices)} AP devices")

    async def area_sensors_registered() -> bool:
        found = {e["entity_id"] for e in await ws.call("config/entity_registry/list")}
        return set(AREA_SENSORS) <= found

    await wait_for(area_sensors_registered, "Area sensors")
    for entity_id in AREA_SENSORS:
        await ws.call(
            "config/entity_registry/update", entity_id=entity_id, disabled_by=None
        )
    log("Area sensors enabled (HA reloads the integration in about 30s)")


async def rename_controller(ws: WebSocket) -> None:
    """Show the controller as a LAN address, through the UI's own renames."""
    entry = (await ws.call("config_entries/get", domain=DOMAIN))[0]
    if entry["title"] != SHOWN_TITLE:
        await ws.call(
            "config_entries/update", entry_id=entry["entry_id"], title=SHOWN_TITLE
        )
    for device in await ws.call("config/device_registry/list"):
        if (
            device.get("name") == REAL_TITLE
            and device.get("name_by_user") != SHOWN_TITLE
        ):
            await ws.call(
                "config/device_registry/update",
                device_id=device["id"],
                name_by_user=SHOWN_TITLE,
            )
    for entity in await ws.call("config/entity_registry/list"):
        if REAL_SLUG in entity["entity_id"]:
            await ws.call(
                "config/entity_registry/update",
                entity_id=entity["entity_id"],
                new_entity_id=entity["entity_id"].replace(REAL_SLUG, SHOWN_SLUG),
            )
    log(f"controller shown as {SHOWN_TITLE}")


async def link_people(ws: WebSocket) -> None:
    """Give each person their phone's tracker, without duplicating anyone."""
    # Onboarding made a person for the user ("Alex"): give it the tracker
    # rather than adding a second Alex, and drop any duplicate.
    people = (await ws.call("person/list"))["storage"]
    for name, tracker in PEOPLE.items():
        same = sorted(
            (p for p in people if p["name"] == name),
            key=lambda p: p.get("user_id") is None,
        )
        if not same:
            await ws.call("person/create", name=name, device_trackers=[tracker])
            continue
        keep, *extra = same
        await ws.call(
            "person/update",
            person_id=keep["id"],
            name=name,
            user_id=keep.get("user_id"),
            device_trackers=[tracker],
            picture=keep.get("picture"),
        )
        for dup in extra:
            await ws.call("person/delete", person_id=dup["id"])
    log("people linked")


async def main() -> None:
    """Set up whatever the demo instance is still missing."""
    async with aiohttp.ClientSession() as session:
        if await wait_for_ha(session):
            token = await login(session)
        else:
            token = await onboard(session)
        auth = {"Authorization": f"Bearer {token}"}
        async with await connect(session, token) as raw:
            ws = WebSocket(raw)
            await wait_until_running(ws)
            async with session.get(
                f"{HA}/api/config/config_entries/entry", headers=auth
            ) as resp:
                entries = await resp.json()
            new = not any(e["domain"] == DOMAIN for e in entries)
            if new:
                await add_integration(session, auth)
                await configure(ws)
            await rename_controller(ws)
            await link_people(ws)
        log("done")


if __name__ == "__main__":
    asyncio.run(main())
