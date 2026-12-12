"""
A fake Aruba Instant cluster for screenshots and demos.

Serves the IAP REST endpoints the integration uses (login, logout, show-cmd)
over HTTPS on 127.0.0.1:4343, with a household's worth of made-up APs,
networks and clients. Some clients roam between rooms or leave home on a
fixed timetable, so history graphs and Area sensors have something to show.

Everything here is invented: names, MACs, IPs and serials.
"""

from __future__ import annotations

import hashlib
import json
import ssl
import sys
import time
from pathlib import Path

from aiohttp import web

# The self-signed certificate is made by `scripts/demo/run`, in the ignored
# demo config folder, so no key is ever committed.
CERT_DIR = Path(__file__).resolve().parents[2] / "config" / "demo"
GOOD_SIGNAL = 25
START = time.time()

# --------------------------------------------------------------------------
# Access points: name, model, radio0 (5 GHz), radio1 (2.4 GHz), radio2, serial
# --------------------------------------------------------------------------
APS = [
    # name,        type,           r0,    r1,   r2,   serial,       ip
    ("LoungeAP", "515(indoor)", "36", "1", "-", "CNL7KD0R21", "192.168.1.2"),
    ("KitchenAP", "505(indoor)", "44", "6", "-", "CNL7KD0R5M", "192.168.1.3"),
    ("HallwayAP", "505(indoor)", "52", "11", "-", "CNL7KD0T08", "192.168.1.4"),
    ("OfficeAP", "635(indoor)", "100", "1", "37", "CNR3HX0B4P", "192.168.1.5"),
    ("BedroomAP", "505(indoor)", "149", "6", "-", "CNL7KD0V9C", "192.168.1.6"),
    ("GardenAP", "565(outdoor)", "161", "11", "-", "CNP2JT0A6E", "192.168.1.7"),
]
CONDUCTOR = "LoungeAP"
AP_BY_NAME = {ap[0]: ap for ap in APS}

# --------------------------------------------------------------------------
# Networks: profile, ESSID, VLAN, band, key management
# --------------------------------------------------------------------------
NETWORKS = [
    ("Home", "Home", "VLAN 10", "all", "WPA3-SAE"),
    ("IoT", "IoT", "VLAN 20", "2.4ghz", "WPA2-AES"),
    ("Visitors", "Guest", "VLAN 30", "all", "WPA2-AES"),
]
SUBNET = {"Home": "192.168.1", "IoT": "192.168.20", "Guest": "192.168.30"}

# --------------------------------------------------------------------------
# Clients. "where" is either an AP name, or a timetable of (AP or None for
# away, seconds) that repeats. band "5" uses the AP's radio0 channel, "2.4"
# its radio1 channel.
# --------------------------------------------------------------------------
CLIENTS = [
    # name, os, essid, band, where
    (
        "Alex-iPhone",
        "iOS",
        "Home",
        "5",
        [
            ("BedroomAP", 300),
            ("HallwayAP", 120),
            ("KitchenAP", 420),
            ("LoungeAP", 600),
            ("OfficeAP", 480),
            ("GardenAP", 240),
            (None, 600),
        ],
    ),
    (
        "Sam-Pixel-8",
        "Android",
        "Home",
        "5",
        [
            ("LoungeAP", 600),
            ("KitchenAP", 300),
            (None, 900),
            ("HallwayAP", 120),
            ("BedroomAP", 480),
        ],
    ),
    (
        "Kids-iPad",
        "iOS",
        "Home",
        "5",
        [("BedroomAP", 1200), ("LoungeAP", 900), ("KitchenAP", 300)],
    ),
    (
        "Robot-Vacuum",
        "Linux",
        "IoT",
        "2.4",
        [
            ("LoungeAP", 1500),
            ("KitchenAP", 240),
            ("HallwayAP", 180),
            ("OfficeAP", 240),
            ("BedroomAP", 240),
            ("HallwayAP", 120),
        ],
    ),
    ("Alex-MacBook-Pro", "OS X", "Home", "5", "OfficeAP"),
    ("Sam-Work-Laptop", "Win 10", "Home", "5", "OfficeAP"),
    ("Office-Printer", "NOFP", "Home", "2.4", "OfficeAP"),
    ("Living-Room-TV", "Linux", "Home", "5", "LoungeAP"),
    ("Games-Console", "NOFP", "Home", "5", "LoungeAP"),
    ("Lounge-Speaker", "NOFP", "IoT", "2.4", "LoungeAP"),
    ("Kitchen-Display", "Android", "IoT", "2.4", "KitchenAP"),
    ("Fridge", "NOFP", "IoT", "2.4", "KitchenAP"),
    ("Washing-Machine", "NOFP", "IoT", "2.4", "KitchenAP"),
    ("Thermostat", "NOFP", "IoT", "2.4", "HallwayAP"),
    ("Front-Doorbell", "Linux", "IoT", "2.4", "HallwayAP"),
    ("Bedroom-Speaker", "NOFP", "IoT", "2.4", "BedroomAP"),
    ("Garden-Camera", "Linux", "IoT", "2.4", "GardenAP"),
    ("Irrigation-Controller", "NOFP", "IoT", "2.4", "GardenAP"),
    ("Smart-Plug-1", "NOFP", "IoT", "2.4", "LoungeAP"),
    ("Smart-Plug-2", "NOFP", "IoT", "2.4", "BedroomAP"),
    # A visitor's phone with no hostname, around for part of each hour.
    ("", "Android", "Guest", "5", [("LoungeAP", 1500), (None, 2100)]),
]


def _digest(*parts: object) -> bytes:
    return hashlib.sha256("|".join(map(str, parts)).encode()).digest()


def _mac(name: str, index: int) -> str:
    raw = bytearray(_digest("mac", name, index)[:6])
    # Locally administered, unicast: never a real vendor's address.
    raw[0] = (raw[0] & 0xFC) | 0x02
    return ":".join(f"{b:02x}" for b in raw)


def _where(spec: str | list[tuple[str | None, int]], now: float) -> str | None:
    if isinstance(spec, str):
        return spec
    cycle = sum(seconds for _, seconds in spec)
    offset = (now - START) % cycle
    for ap, seconds in spec:
        if offset < seconds:
            return ap
        offset -= seconds
    return spec[-1][0]


def current_clients(now: float) -> list[dict[str, str]]:
    """Return the clients connected right now, as table cells."""
    rows = []
    bucket = int(now // 30)
    for index, (name, os_name, essid, band, spec) in enumerate(CLIENTS):
        ap = _where(spec, now)
        if ap is None:
            continue
        _, _, r0, r1, _, _, _ = AP_BY_NAME[ap]
        # Phones use 2.4 GHz out in the garden.
        if band == "5" and ap == "GardenAP" and essid == "Home":
            use_band = "2.4"
        else:
            use_band = band
        channel = r0 if use_band == "5" else r1
        if use_band == "5":
            phy = "a-HE" if os_name in {"iOS", "Android", "OS X"} else "AC"
        else:
            phy = "GN"
        noise = _digest("sig", name, bucket)
        signal = 22 + noise[0] % 40
        speed = (286, 173, 144, 86, 72, 65)[noise[1] % 6]
        quality = "good" if signal > GOOD_SIGNAL else "ok"
        has_v6 = essid == "Home" and os_name != "NOFP"
        rows.append(
            {
                "Name": name,
                "IP Address": f"{SUBNET[essid]}.{20 + index * 3}",
                "MAC Address": _mac(name or "guest", index),
                "OS": os_name,
                "ESSID": essid,
                "Access Point": ap,
                "Channel": channel,
                "Type": phy,
                "Role": essid,
                "IPv6 Address": f"fe80::{index + 1:x}" if has_v6 else "--",
                "Signal": f"{signal}({quality})",
                "Speed (mbps)": f"{speed}(good)",
            }
        )
    return rows


def _table(headers: list[str], rows: list[dict[str, str]]) -> list[str]:
    widths = [
        max([len(h)] + [len(row.get(h, "")) for row in rows]) + 2 for h in headers
    ]
    lines = ["".join(h.ljust(w) for h, w in zip(headers, widths, strict=True))]
    lines.append(
        "".join(("-" * len(h)).ljust(w) for h, w in zip(headers, widths, strict=True))
    )
    lines.extend(
        "".join(row.get(h, "").ljust(w) for h, w in zip(headers, widths, strict=True))
        for row in rows
    )
    return lines


def show_clients(now: float) -> str:
    """Return `show clients` output for the clients connected at `now`."""
    rows = current_clients(now)
    headers = [
        "Name",
        "IP Address",
        "MAC Address",
        "OS",
        "ESSID",
        "Access Point",
        "Channel",
        "Type",
        "Role",
        "IPv6 Address",
        "Signal",
        "Speed (mbps)",
    ]
    lines = ["", "Client List", "-----------", *_table(headers, rows)]
    lines += [f"Number of Clients   :{len(rows)}", f"Info timestamp      :{int(now)}"]
    return "\n".join(lines) + "\n"


def _age(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 86400}d:{s % 86400 // 3600}h:{s % 3600 // 60}m:{s % 60}s"


def show_aps(now: float) -> str:
    """Return `show aps` output, with client counts as at `now`."""
    counts: dict[str, int] = {}
    for client in current_clients(now):
        counts[client["Access Point"]] = counts.get(client["Access Point"], 0) + 1
    rows = []
    for index, (name, ap_type, r0, r1, r2, serial, ip) in enumerate(APS):
        util = _digest("util", name, int(now // 60))
        rows.append(
            {
                "Name": name,
                "IP Address": ip + ("*" if name == CONDUCTOR else ""),
                "Mode": "access",
                "Spectrum": "disable",
                "Clients": str(counts.get(name, 0)),
                "Type": ap_type,
                "IPv6 Address": "--",
                "Mesh Role": "Portal",
                "Zone": "-",
                "Serial #": serial,
                "radio0 Channel": r0,
                "radio0 Power (dBm)": "18",
                "radio0 Utilization (%)": f"{2 + util[0] % 12}(good)",
                "radio0 Noise Floor (dBm)": "-96(good)",
                "radio1 Channel": r1,
                "radio1 Power (dBm)": "9",
                "radio1 Utilization (%)": f"{10 + util[1] % 30}(good)",
                "radio1 Noise Floor (dBm)": "-94(good)",
                "radio2 Channel": r2,
                "radio2 Power (dBm)": "21" if r2 != "-" else "-",
                "radio2 Utilization (%)": "1(good)" if r2 != "-" else "-",
                "radio2 Noise Floor (dBm)": "-99(good)" if r2 != "-" else "-",
                "Need Antenna Config": "No",
                "From Port": "none",
                "Config Id": "12",
                "Config Csum": "48213",
                "Ext SSID Active": "disable",
                "Age": _age(now - START + 41 * 86400 - index * 97),
                "Link Local IP Address": "--",
                "Uplink Port": "eth0",
                "Hierarchy Mode": "member",
                "Crash Info": "No",
            }
        )
    headers = list(rows[0])
    lines = [
        "",
        "",
        "COMMAND=show aps",
        "",
        f"{len(rows)} Access Points",
        "-" * len(f"{len(rows)} Access Points"),
        *_table(headers, rows),
    ]
    return "\n".join(lines) + "\n"


def show_network(now: float) -> str:
    """Return `show network` output, with client counts as at `now`."""
    counts: dict[str, int] = {}
    for client in current_clients(now):
        counts[client["ESSID"]] = counts.get(client["ESSID"], 0) + 1
    rows = [
        {
            "Profile Name": profile,
            "ESSID": essid,
            "Clients": str(counts.get(essid, 0)),
            "Type": "guest" if profile == "Visitors" else "employee",
            "Band": band,
            "Authentication Method": "None",
            "Key Management": key,
            "IP Assignment": vlan,
            "Status": "Enabled",
            "Zone": "-",
            "Coding": "Default",
            "Active": "Yes",
            "Max IPv4 Users": "N/A",
            "MBSSID Group Profile": "N/A",
        }
        for profile, essid, vlan, band, key in NETWORKS
    ]
    headers = list(rows[0])
    lines = ["", "", "COMMAND=show network", "\r", "Networks", "--------"]
    return "\n".join(lines + _table(headers, rows)) + "\n"


COMMANDS = {
    "show clients": show_clients,
    "show aps": show_aps,
    "show network": show_network,
}
SID = "demo-session-0001"


async def login(request: web.Request) -> web.Response:
    """Accept any non-empty username and password."""
    body = json.loads(await request.text() or "{}")
    if not body.get("user") or not body.get("passwd"):
        return web.json_response(
            {"Status": "Failed", "Status-code": 1, "Error message": "Invalid user"}
        )
    return web.json_response({"Status": "Success", "Status-code": 0, "sid": SID})


async def logout(_request: web.Request) -> web.Response:
    """End the session (there is only ever one)."""
    return web.json_response({"Status": "Success", "Status-code": 0})


async def show_cmd(request: web.Request) -> web.Response:
    """Run one of the supported show commands."""
    cmd = request.query.get("cmd", "")
    if request.query.get("sid") != SID:
        return web.json_response(
            {"Status": "Failed", "Status-code": 1, "Error message": "Invalid session"}
        )
    handler = COMMANDS.get(cmd)
    if handler is None:
        return web.json_response(
            {"Status": "Failed", "Status-code": 2, "Error message": "Unknown command"}
        )
    return web.json_response(
        {
            "Status": "Success",
            "Status-code": 0,
            "Command output": handler(time.time()),
        }
    )


def main() -> None:
    """Serve the fake IAP, or print one command's output and exit."""
    if len(sys.argv) > 1:
        # e.g. `fake_iap.py "show clients"` prints a table and exits.
        print(COMMANDS[sys.argv[1]](time.time()))
        return
    app = web.Application()
    app.add_routes(
        [
            web.post("/rest/login", login),
            web.post("/rest/logout", logout),
            web.get("/rest/show-cmd", show_cmd),
        ]
    )
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(CERT_DIR / "cert.pem", CERT_DIR / "key.pem")
    web.run_app(app, host="127.0.0.1", port=4343, ssl_context=context)


if __name__ == "__main__":
    main()
