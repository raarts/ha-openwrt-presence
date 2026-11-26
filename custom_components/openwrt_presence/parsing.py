"""Pure parsers for OpenWrt output (no Home Assistant imports)."""
from __future__ import annotations

import json
import re

MAC_RE = re.compile(r"(?i)\b([0-9a-f]{2}(?::[0-9a-f]{2}){5})\b")
_STRICT_MAC_RE = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")
FRESH_NEIGH_STATES = {"REACHABLE", "DELAY", "PROBE"}


def normalize_mac(mac: object) -> str:
    """Lowercase colon-separated MAC (accepts '-' separators); '' if it is not a MAC."""
    text = str(mac).strip().lower().replace("-", ":")
    return text if _STRICT_MAC_RE.fullmatch(text) else ""


def parse_mac_list(text: str) -> list[str]:
    """Split user input on commas/whitespace/newlines; raise ValueError on an invalid MAC."""
    macs: list[str] = []
    for part in re.split(r"[\s,;]+", text.strip()):
        if not part:
            continue
        mac = normalize_mac(part)
        if not mac:
            raise ValueError(part)
        if mac not in macs:
            macs.append(mac)
    return macs


def parse_hostapd_clients(output: str) -> set[str]:
    """MACs from concatenated `ubus call hostapd.* get_clients` JSON documents."""
    macs: set[str] = set()
    decoder = json.JSONDecoder()
    pos, text = 0, output.strip()
    while pos < len(text):
        doc, end = decoder.raw_decode(text, pos)
        for mac, info in (doc.get("clients") or {}).items():
            if (not isinstance(info, dict) or info.get("assoc", True)) and normalize_mac(mac):
                macs.add(normalize_mac(mac))
        pos = end
        while pos < len(text) and text[pos].isspace():
            pos += 1
    return macs


def parse_iwinfo_assoclist(output: str) -> set[str]:
    """MACs from `iwinfo <iface> assoclist`: a line starting with a MAC is one station."""
    macs: set[str] = set()
    for line in output.splitlines():
        match = MAC_RE.match(line.strip())
        if match:
            macs.add(normalize_mac(match.group(1)))
    return macs


def parse_neigh(output: str) -> set[str]:
    """MACs with a fresh (REACHABLE/DELAY/PROBE) entry on a br-lan* interface."""
    macs: set[str] = set()
    for line in output.splitlines():
        words = line.split()
        if "lladdr" not in words or words.index("lladdr") + 1 >= len(words):
            continue
        state = words[-1].upper()
        dev = words[words.index("dev") + 1] if "dev" in words else ""
        mac = normalize_mac(words[words.index("lladdr") + 1])
        if mac and dev.startswith("br-lan") and state in FRESH_NEIGH_STATES:
            macs.add(mac)
    return macs
