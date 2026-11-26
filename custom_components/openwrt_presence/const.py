"""Constants for OpenWrt Presence."""
from __future__ import annotations

DOMAIN = "openwrt_presence"

CONF_HOSTS = "hosts"
CONF_USERNAME = "username"
CONF_KEY_FILE = "key_file"
CONF_KNOWN_HOSTS = "known_hosts"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_CONSIDER_AWAY = "consider_away"
CONF_KEY_MODE = "key_mode"
CONF_USE_EXISTING_KEY = "use_existing_key"
CONF_PERSON = "person"
CONF_MACS = "macs"

SUBENTRY_TRACKER = "tracker"

KEY_MODE_GENERATED = "generated"
KEY_MODE_EXISTING = "existing"

DEFAULT_HOSTS = ["192.168.8.1", "192.168.8.2", "192.168.8.3"]
DEFAULT_USERNAME = "root"
DEFAULT_KEY_FILE = "/config/openwrt_presence_ed25519"
DEFAULT_KNOWN_HOSTS = "/config/openwrt_presence_known_hosts"
DEFAULT_SCAN_INTERVAL = 60  # seconds
DEFAULT_CONSIDER_AWAY = 5  # minutes

SSH_TIMEOUT = 8

# Read-only commands (no uci set, no restart).
HOSTAPD_CMD = 'for n in $(ubus list "hostapd.*"); do ubus call "$n" get_clients; done'
IWINFO_CMD = "for i in $(iwinfo | awk '/ESSID/{print $1}'); do iwinfo \"$i\" assoclist; done"
NEIGH_CMD = "ip -4 neigh show"
