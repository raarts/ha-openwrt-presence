# OpenWrt Presence (Wifi-aanwezigheid)

Home Assistant-integratie die aanwezigheid van personen bepaalt aan de hand van de wifi-koppelingen
op OpenWrt-routers en access points. Alleen-lezen via SSH.

- Detectie: `ubus call hostapd.* get_clients` op alle opgegeven hosts (iwinfo als terugval) plus een
  ARP-vangnet (`ip neigh`, REACHABLE/DELAY/PROBE op `br-lan*`) op de eerste host (de router).
- Per persoon één `device_tracker` (ScannerEntity, bron `router`) met één of meer MAC-adressen.
  Entity-id: `device_tracker.<persoon>_wifi`.
- Er ontstaan **geen** entiteiten voor onbekende clients.
- `consider_away`: pas `not_home` na N minuten zonder waarneming.
- Diagnostics zonder sleutels; MAC-adressen geredacteerd. Nederlands en Engels.

## Installatie via HACS

1. HACS → ⋮ → **Aangepaste repositories** → URL `https://github.com/raarts/ha-openwrt-presence`,
   categorie **Integratie** → Toevoegen.
2. Zoek "OpenWrt Presence", download, herstart Home Assistant.

Handmatig: kopieer `custom_components/openwrt_presence/` naar `<config>/custom_components/`.

## SSH-sleutel

De integratie logt in met een ed25519-sleutel; de host key wordt streng gecontroleerd tegen een `known_hosts`.
Zet beide in de config-map van Home Assistant (zichtbaar als `/config` in de container), mode `600`:

- `/config/openwrt_presence_ed25519`
- `/config/openwrt_presence_known_hosts`

Voeg de publieke sleutel toe aan de router/AP's (`/etc/dropbear/authorized_keys`). Commit nooit sleutels.

## Instellen

Instellingen → Apparaten & services → Integratie toevoegen → **OpenWrt Presence**.
Standaard: hosts `192.168.8.1`, `.2`, `.3`, gebruiker `root`, scan 60 s, afwezig na 5 min.

**Persoon + MAC toevoegen:** Instellingen → Apparaten & services → OpenWrt Presence →
**Tracker toevoegen** (bij het tabblad Diensten/"+"-knop) → kies de persoon en vul één of meer MAC-adressen in
(komma's, spaties of regels). Wijzigen/verwijderen via de ⋮ van de tracker.

De tracker wordt automatisch aan de persoon gekoppeld; lukt dat niet, doe het dan onder
Instellingen → Personen → persoon → Volg apparaten.

## Ontwikkelen

```bash
pip install pytest
pytest tests
```
