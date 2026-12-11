# Home media server

[Français](README-fr.md)

My self-hosted Jellyfin and *arr stack, in one compose file. Every download goes through ProtonVPN, and Tailscale makes Jellyfin and Seerr reachable from anywhere. It started as a fork of [Morzomb/All-jellyfin-media-server](https://github.com/Morzomb/All-jellyfin-media-server) (MIT); the Byparr setup, the Tailscale approach and the screenshots come from [AlekNomu/jellyfin-media-server](https://github.com/AlekNomu/jellyfin-media-server).

The stack lives in [`compose_files/VPN-Only/`](compose_files/VPN-Only/).

<p align="center"><img src="docs/stack-diagram.svg" width="100%" alt="Architecture: you reach Seerr and Jellyfin over Tailscale; Seerr asks Sonarr/Radarr, which search trackers through Prowlarr (Byparr for Cloudflare) and send torrents to qBittorrent inside Gluetun's ProtonVPN tunnel; downloads are hardlinked into the library and streamed by Jellyfin"></p>

## Services

| | Service | Role | Address |
|:-:|---|---|---|
| <img src="docs/logos/jellyfin.svg" width="32" height="32" alt=""> | [Jellyfin](https://jellyfin.org) | media server | `http://media-server:8096` |
| <img src="docs/logos/seerr.svg" width="32" height="32" alt=""> | [Seerr](https://github.com/seerr-team/seerr) | requests | `http://media-server:5055` |
| <img src="docs/logos/gluetun.svg" width="32" height="32" alt=""> | [Gluetun](https://github.com/qdm12/gluetun) | ProtonVPN WireGuard tunnel with port forwarding; qBittorrent uses its network | |
| <img src="docs/logos/qbittorrent.svg" width="32" height="32" alt=""> | [qBittorrent](https://www.qbittorrent.org) | torrent client, VPN only | `http://media-server:8080` |
| <img src="docs/logos/qbittorrent.svg" width="32" height="32" alt=""> | qbit-port-sync | applies the forwarded port in qBittorrent and re-binds it when needed | |
| <img src="docs/logos/prowlarr.svg" width="32" height="32" alt=""> | [Prowlarr](https://prowlarr.com) | indexer manager | `http://media-server:9696` |
| <img src="docs/logos/byparr.svg" width="32" height="32" alt=""> | [Byparr](https://github.com/ThePhaseless/Byparr) | Cloudflare solver for Prowlarr | internal, `:8191` |
| <img src="docs/logos/sonarr.svg" width="32" height="32" alt=""> | [Sonarr](https://sonarr.tv) | TV shows | `http://media-server:8989` |
| <img src="docs/logos/radarr.svg" width="32" height="32" alt=""> | [Radarr](https://radarr.video) | movies | `http://media-server:7878` |
| <img src="docs/logos/bazarr.svg" width="32" height="32" alt=""> | [Bazarr](https://www.bazarr.media) | subtitles | `http://media-server:6767` |
| <img src="docs/logos/translatarr.svg" width="32" height="32" alt=""> | [Translatarr](https://github.com/aleknomu/translatarr) | translates subtitles Bazarr cannot find | `http://media-server:6868` |
| <img src="docs/logos/cleanuparr.png" width="32" height="32" alt=""> | [Cleanuparr](https://github.com/Cleanuparr/Cleanuparr) | removes stuck downloads and searches again | `http://media-server:11011` |
| <img src="docs/logos/tailscale.svg" width="32" height="32" alt=""> | [Tailscale](https://tailscale.com) | puts the server on my tailnet as `media-server` | |

`media-server` is the server's name on the tailnet (`TS_HOSTNAME` in `.env`) and resolves on any device with Tailscale on. At home, the LAN address `192.168.0.29` works too.

Data lives in `COMMON_PATH` (`/home/user/Isyrr`):

```
configs/                   app configs (backed up by update-stack.sh)
qbittorrent/downloads/     radarr/ and sonarr/ categories
radarr/movies/             movie library  (Jellyfin "Movies")
sonarr/tv/                 TV library     (Jellyfin "Shows")
scripts/qbit-port-sync.sh  holds the qBittorrent login, kept out of git
```

## Install

```bash
cd compose_files/VPN-Only/
cp .env.example .env        # fill COMMON_PATH, PRIVATE_KEY and, for the first start, TS_AUTHKEY
docker compose -f tailscale-docker-compose.yaml up -d
crontab -e                  # add the two lines below
```

```
@reboot /home/user/All-jellyfin-media-server/compose_files/VPN-Only/update-stack.sh >> /home/user/backups/update-stack.log 2>&1
17 */6 * * * flock -n /tmp/indexer-janitor.lock /home/user/All-jellyfin-media-server/compose_files/VPN-Only/indexer-janitor.py >> /home/user/backups/indexer-janitor.log 2>&1
```

## Tailscale

The `tailscale` container uses the host's network, so it behaves like a host install without needing sudo. Every published port is reachable at `http://media-server:<port>` and no router port is open. The node's identity is stored in `configs/tailscale`; `TS_AUTHKEY` ([admin > Keys](https://login.tailscale.com/admin/settings/keys)) is only read on the first login.

1. Install the Tailscale app on the phone, laptop and TV, and sign in with the same account. MagicDNS is on by default, so `http://media-server:8096` works from anywhere.
2. In the [admin console](https://login.tailscale.com/admin/machines), open `media-server` > **⋯** > **Disable key expiry**. Otherwise the server drops off the tailnet after 180 days.
3. In the Jellyfin apps, set the server address to `http://media-server:8096`. The same address then works at home and away.

## VPN

Gluetun uses its ProtonVPN provider, limited to French servers that allow port forwarding, and picks a different server on each reconnect, so one dead server cannot stop the downloads. qBittorrent shares Gluetun's network and has no Internet access when the tunnel is down.

If downloads sit at 0 and `GlueTun-VPN` is unhealthy on every server it tries, Proton no longer accepts the key (the subscription ended or the config was revoked). Create a new one:

1. On account.proton.me, check that the VPN Plus subscription is active.
2. Go to **Downloads** > **WireGuard configuration**, choose platform **GNU/Linux**, turn **NAT-PMP (Port Forwarding)** on, pick any French P2P server and click **Create**.
3. Copy the `PrivateKey` value into `PRIVATE_KEY=` in `.env`. If `Address` is not `10.2.0.2/32`, copy it into `WIREGUARD_ADDR`.
4. Run `docker compose -f tailscale-docker-compose.yaml up -d --force-recreate gluetun qbittorrent qbit-port-sync`.
5. `docker logs -f GlueTun-VPN` should print `Public IP address is ...` and then `port forwarded is ...`.

<details><summary>Screenshots</summary>

<img src="docs/images/vpn/protonvpn-1.png" width="600" alt="Downloads in the Proton VPN menu">
<img src="docs/images/vpn/protonvpn-2.png" width="600" alt="WireGuard configuration: GNU/Linux, NAT-PMP on">
<img src="docs/images/vpn/protonvpn-3.png" width="600" alt="Generated WireGuard configuration">

</details>

qbit-port-sync writes the forwarded port into qBittorrent. Its watchdog, [`qbit-port-watch.sh`](compose_files/VPN-Only/qbit-port-watch.sh), checks every minute that qBittorrent listens on the VPN address and re-binds it when it does not. That happens when qBittorrent starts before WireGuard, after a reconnect, or when the port changes.

## Wiring

qBittorrent has two categories, `radarr` and `sonarr`, saving to `/downloads/radarr` and `/downloads/sonarr`.

Sonarr and Radarr use qBittorrent as their download client, with host `gluetun` and port `8080`. Their root folders are `/home/user/Isyrr/sonarr/tv` and `/home/user/Isyrr/radarr/movies`.

<details><summary>Screenshots</summary>

<img src="docs/images/radarr/download-client.png" width="445" alt="qBittorrent download client in Radarr">
<img src="docs/images/sonarr/download-client.png" width="445" alt="qBittorrent download client in Sonarr">

</details>

Imports are hardlinks, so a finished download takes no extra space. That needs *Use Hardlinks instead of Copy* on, plus a remote path mapping in **Settings > Download Clients**: host `gluetun`, remote `/downloads/`, local `/home/user/Isyrr/qbittorrent/downloads/`. Without the mapping, Sonarr and Radarr see `/downloads` and the library as two mounts, the hardlink fails and they copy the file.

Prowlarr:

- **Settings > Indexers > + > FlareSolverr** (Byparr speaks the same API): name `Byparr`, tag `byparr`, host `http://byparr:8191/`, request timeout `120` (under *Show Advanced*). Prowlarr only sends a request through Byparr when the indexer answers with a Cloudflare challenge, so every indexer carries the tag.
- **Settings > Apps**: Sonarr `http://sonarr:8989` and Radarr `http://radarr:7878`, Prowlarr server `http://prowlarr:9696`, with the API key from each app's *Settings > General*.
- Prowlarr and Byparr resolve names through `1.1.1.1`, because French ISPs block tracker domains in their DNS.
- [`indexer-janitor.py`](compose_files/VPN-Only/indexer-janitor.py) runs every 6 hours from cron. It tags every indexer `byparr`, disables an indexer after 7 days without a successful query and re-enables it once its test passes, and adds public French or English indexers that pass a real search, up to 30. `--dry-run` prints what it would change.

<details><summary>Screenshots</summary>

<img src="docs/images/prowlarr/byparr.png" width="440" alt="Byparr indexer proxy in Prowlarr">
<img src="docs/images/prowlarr/app.png" width="440" alt="Radarr app in Prowlarr">

</details>

Radarr and Sonarr tell Jellyfin to refresh its library after every import, upgrade, rename or delete, so a new file shows up within seconds. The connection is in **Settings > Connect > Emby / Jellyfin**: host `jellyfin`, port `8096`, with an API key named `arr` from Jellyfin's **Dashboard > API Keys**.

Seerr reaches Jellyfin at `http://jellyfin:8096` and Sonarr and Radarr by container name.

<details><summary>Screenshot</summary>

<img src="docs/images/seerr/services.png" width="600" alt="Radarr and Sonarr services in Seerr">

</details>

Cleanuparr talks to qBittorrent at `http://gluetun:8080`, Sonarr at `http://sonarr:8989` and Radarr at `http://radarr:7878`, with the Queue Cleaner and the Seeker on. Its Download Cleaner deletes a torrent after a ratio of 1.1 or 7 days of seeding and never touches the library.

<details><summary>Screenshots</summary>

<img src="docs/images/cleanuparr/download-client.png" width="500" alt="qBittorrent in Cleanuparr">
<img src="docs/images/cleanuparr/media-managers.png" width="500" alt="Sonarr and Radarr in Cleanuparr">
<img src="docs/images/cleanuparr/blocklist.png" width="500" alt="Blocklist settings in Cleanuparr">

</details>

Jellyfin runs Intro Skipper, Trakt, AniDB, AniList, Chapter Segments Provider, Jellyfin Enhanced, Playback Reporting, Subtitle Extract, TMDb Box Sets and Home Screen Sections, which also needs File Transformation and Plugin Pages. Jellyfin Enhanced and Home Screen Sections reach Seerr at `http://jellyseerr:5055`; the external Seerr URL is `http://192.168.0.29:5055`.

qBittorrent's WebUI port is published on the `gluetun` service, because qBittorrent runs in Gluetun's network.

## Troubleshooting

| Problem | Fix |
|---|---|
| Downloads at 0 and `GlueTun-VPN` unhealthy | Renew the Proton WireGuard key (see [VPN](#vpn)). |
| VPN healthy, downloads still at 0 | Check `docker logs qbit-port-sync`; the watchdog re-binds qBittorrent within a minute. |
| Sonarr or Radarr cannot reach qBittorrent | The host is `gluetun`, not `qbittorrent` or `localhost`. |
| Imports copy instead of hardlinking | Check the remote path mapping (see [Wiring](#wiring)). |
| A finished download never shows up in Jellyfin | If the file is still only in `downloads/`, Radarr or Sonarr did not grab it (it was added by hand in qBittorrent): import it from *Wanted > Manual Import*. Otherwise click *Test* on the Jellyfin connection. |
| An indexer never shows up in Sonarr or Radarr | Its test failed in Prowlarr (*System > Logs*). For a Cloudflare error, check that it has the `byparr` tag. |
| Jellyfin unreachable away from home | Turn Tailscale on on the device; `docker exec tailscale tailscale status` on the server should list it. |

## Updates and backups

[`update-stack.sh`](compose_files/VPN-Only/update-stack.sh) runs at every boot. It pulls the images and, only when one changed, stops the stack, backs up `configs/` and `scripts/` to `~/backups/stack-<date>.tar` (the 3 newest are kept) and recreates the containers. Run it by hand to update right away.

To restore one app, stop the stack, move its folder aside and run `tar -xf ~/backups/stack-<date>.tar -C /home/user/Isyrr configs/<app>` as root.
