# OpenWrt Presence

Home Assistant integration that determines whether people are home from the Wi-Fi associations on
OpenWrt routers and access points. Read-only, over SSH.

- Detection: `ubus call hostapd.* get_clients` on every configured host (iwinfo as fallback), plus an
  ARP safety net (`ip neigh`, REACHABLE/DELAY/PROBE on `br-lan*`) on the first host (the router).
- One `device_tracker` per person (ScannerEntity, source `router`) with one or more MAC addresses.
  Entity id: `device_tracker.<person>_wifi`.
- **No** entities are created for unknown clients.
- `consider_away`: only goes `not_home` after N minutes without a sighting.
- Diagnostics without keys; MAC addresses redacted. English and Dutch UI.

## Installation

Home Assistant 2026.11 and newer ship the former HACS as the built-in **Marketplace** integration
(HACS can no longer be installed there). Older versions still use HACS. Verified against the
documentation on 2026-11-26 (see Sources). The exact labels of the Marketplace UI are as documented
there; your UI language may show translated labels (the Dutch labels are not documented, so they
are not listed here).

### Home Assistant 2026.11 or newer: Marketplace

1. Go to **Settings** > **Marketplace**.
2. In the upper-right corner, select **Add from link**.
3. Under **GitHub link**, enter `https://github.com/raarts/ha-openwrt-presence` (or
   `raarts/ha-openwrt-presence`) and select **Add**. If asked, select the type **Integration**
   under **Type** and select **Add** again.
4. Marketplace requires a connected GitHub account for custom repositories; follow the **Continue**
   prompt (code + GitHub link) if it asks.
5. Install "OpenWrt Presence" from the repository page, then restart Home Assistant.

This repository ships a `hacs.json`; without one, a custom repository stays installed but cannot be
updated through the Marketplace.

### Home Assistant 2026.10 or older: HACS

1. HACS > three dots (top right) > **Custom repositories**.
2. Add the URL `https://github.com/raarts/ha-openwrt-presence`, select type **Integration**, click **ADD**.
3. Download "OpenWrt Presence" and restart Home Assistant.

### Manual

Copy `custom_components/openwrt_presence/` to `<config>/custom_components/` and restart.

### Sources (consulted 2026-11-26)

- https://www.home-assistant.io/integrations/marketplace/ (custom repositories, "Coming from HACS")
- https://www.home-assistant.io/blog/2026/11/04/release-202611/ (HACS becomes the Marketplace)
- https://hacs.xyz/docs/marketplace/ (HACS is built into Home Assistant as the Marketplace from 2026.11)
- https://hacs.xyz/docs/faq/custom_repositories/ (custom repositories in HACS 2026.10 and older)

Not verifiable from these sources: Dutch UI labels, and whether the list of added links is shown as
"Added from links" or "Custom repositories" (the two documents differ).

## SSH key

The integration logs in with an ed25519 key and strictly checks the host key against a `known_hosts`
file. Put both in the Home Assistant config directory (`/config` in the container), mode `600`:

- `/config/openwrt_presence_ed25519`
- `/config/openwrt_presence_known_hosts`

Add the public key to the router/APs (`/etc/dropbear/authorized_keys`). Never commit keys.

## Setup

Settings > Devices & services > Add integration > **OpenWrt Presence**.
Defaults: hosts `192.168.8.1`, `.2`, `.3`, user `root`, scan 60 s, away after 5 min.

**Add a person + MAC:** Settings > Devices & services > OpenWrt Presence > **Add tracker**
(subentry) > pick the person and enter one or more MAC addresses (commas, spaces or new lines).
Edit or remove via the tracker's menu.

The tracker is linked to the person automatically; if that fails, do it under
Settings > People > person > Track devices.

## Development

```bash
pip install pytest
pytest tests
```
