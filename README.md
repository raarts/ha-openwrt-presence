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

The integration logs in over SSH with an ed25519 key and strictly checks the host keys against a
`known_hosts` file.

### Default: the integration generates the key for you

1. Settings > Devices & services > Add integration > **OpenWrt Presence**, fill in hosts and timings
   and leave **Advanced: use an existing private key** off.
2. The next step generates an ed25519 key pair and shows the **public key** in a code block. Copy
   it. The private key is stored in `<config>/.storage/openwrt_presence_ed25519` (mode `600`); it is
   never shown, logged, or included in diagnostics.
3. Add the public key to the router **and every access point** (see below), then select **Submit**.
   On submit the integration pins the SSH host keys the hosts present at that moment (trust on first
   use, stored in `<config>/.storage/openwrt_presence_known_hosts`) and runs a read-only test login.
   If the test fails with "SSH key rejected", the key is not yet on that host; add it and submit again.
4. The same public key is shown later in the integration's **Configure** (options) dialog.

Removing the integration deletes the generated key and known_hosts files.

### Advanced: use an existing key

Switch on **Advanced: use an existing private key** and give the paths (inside the Home Assistant
container) of the private key and a `known_hosts` file, for example
`/config/openwrt_presence_ed25519` and `/config/openwrt_presence_known_hosts`, mode `600`. The key
must already be authorised on the router and all APs. Such files are never deleted by the integration.

### Adding the public key on OpenWrt (router and every AP)

Do this on **each** host listed in the integration.

**LuCI:** go to **System** > **Administration**, open the **SSH-Keys** tab, paste the public key
line into the field ("Paste or drag SSH key file…") and click **Add key**.
The page has no separate save button: LuCI writes the keys to `/etc/dropbear/authorized_keys` with
mode `0600` right away (verified in the LuCI source, see below).

**Shell alternative** (on the OpenWrt device, as root):

```sh
echo 'ssh-ed25519 AAAA... homeassistant-openwrt-presence' >> /etc/dropbear/authorized_keys
chmod 600 /etc/dropbear/authorized_keys
```

Notes:

- OpenWrt's default SSH server is **dropbear**, which reads `/etc/dropbear/authorized_keys` for `root`
  (not `~/.ssh/authorized_keys`). If you replaced dropbear with OpenSSH (`openssh-server`), use
  `~/.ssh/authorized_keys` of the login user instead.
- The file must contain one key per line and must not be writable by others (mode `600`); dropbear
  ignores keys otherwise.
- The integration only runs read-only commands (`ubus call hostapd.* get_clients`, `iwinfo`,
  `ip neigh`).

Sources (consulted 2026-11-26): the LuCI source of the official OpenWrt LuCI repository, which
defines the menu and the tab: `modules/luci-mod-system/root/usr/share/luci/menu.d/luci-mod-system.json`
(**System** > **Administration** > **SSH-Keys**) and
`modules/luci-mod-system/htdocs/luci-static/resources/view/system/sshkeys.js` (the **Add key**
button, `/etc/dropbear/authorized_keys`, mode `0600`), both at https://github.com/openwrt/luci.
The OpenWrt wiki page https://openwrt.org/docs/guide-user/security/dropbear.public-key.auth could not
be read automatically (bot protection), so the dropbear/OpenSSH notes above are general knowledge
and not quoted from that page.

## Development

```bash
pip install pytest
pytest tests
```
