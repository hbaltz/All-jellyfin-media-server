# Home media server

[Français](README-fr.md)

My self-hosted Jellyfin + *arr stack: one compose file, everything downloaded through ProtonVPN, Jellyfin reachable over Tailscale. Started as a fork of [Morzomb/All-jellyfin-media-server](https://github.com/Morzomb/All-jellyfin-media-server) (MIT).

Everything lives in [`compose_files/VPN-Only/`](compose_files/VPN-Only/).

## Services

| Service | Role | Address |
|---|---|---|
| Jellyfin | media player | `http://media-server:8096` (tailnet) |
| Jellyseerr | requests | `http://media-server:5055` (tailnet) |
| Tailscale | tailnet node `media-server`, network for Jellyfin + Jellyseerr | - |
| Gluetun | ProtonVPN WireGuard + port forwarding, network for qBittorrent | - |
| qBittorrent | downloads (VPN only) | `http://<host>:8080` |
| qbit-port-sync | sets the forwarded port in qBittorrent, re-binds it if needed | - |
| Prowlarr | indexers | `http://<host>:9696` |
| FlareSolverr | Cloudflare solver for Prowlarr | `http://<host>:8191` |
| Sonarr / Radarr | TV / movies | `http://<host>:8989` / `:7878` |
| Bazarr / Translatarr | subtitles / subtitle translation | `http://<host>:6767` / `:6868` |
| Cleanuparr | removes stuck downloads, re-searches | `http://<host>:11011` |

Data in `COMMON_PATH` (`/home/user/Isyrr`):

```
configs/                 app configs (backed up by update-stack.sh)
qbittorrent/downloads/   radarr/ and sonarr/ categories
radarr/movies/           movie library  (Jellyfin "Movies")
sonarr/tv/               TV library     (Jellyfin "Shows")
scripts/qbit-port-sync.sh  holds the qBittorrent login, kept out of git
```

## Install

```bash
cd compose_files/VPN-Only/
cp .env.example .env        # fill COMMON_PATH, TS_AUTHKEY, PRIVATE_KEY
docker compose -f tailscale-docker-compose.yaml up -d
crontab -e                  # add the two lines below
```

```
@reboot /home/user/All-jellyfin-media-server/compose_files/VPN-Only/update-stack.sh >> /home/user/backups/update-stack.log 2>&1
17 */6 * * * flock -n /tmp/indexer-janitor.lock /home/user/All-jellyfin-media-server/compose_files/VPN-Only/indexer-janitor.py >> /home/user/backups/indexer-janitor.log 2>&1
```

## VPN

Gluetun uses its ProtonVPN provider (France, port-forwarding servers) and picks a new server on every reconnect, so one dead server can't stop downloads.

**Downloads at 0 and `GlueTun-VPN` unhealthy on every server** = Proton no longer accepts the key (expired subscription or revoked config). Make a new one:

1. account.proton.me: check the VPN Plus subscription is active.
2. **Downloads** > **WireGuard configuration**: platform **GNU/Linux**, **NAT-PMP (Port Forwarding) ON**, any France P2P server, **Create**.
3. Copy the `PrivateKey` value into `PRIVATE_KEY=` in `.env` (and `Address` into `WIREGUARD_ADDR` if it is not `10.2.0.2/32`).
4. `docker compose -f tailscale-docker-compose.yaml up -d --force-recreate gluetun qbittorrent qbit-port-sync`
5. `docker logs -f GlueTun-VPN` must show `Public IP address is ...` then `port forwarded is ...`.

qbit-port-sync writes the forwarded port into qBittorrent. Its watchdog ([`qbit-port-watch.sh`](compose_files/VPN-Only/qbit-port-watch.sh)) checks every minute that qBittorrent listens on the VPN address and re-binds it if not (qBittorrent started before WireGuard, reconnect, new port).

## Wiring

- **qBittorrent**: categories `radarr` and `sonarr` (save paths `/downloads/radarr`, `/downloads/sonarr`).
- **Sonarr / Radarr**: download client qBittorrent, host `gluetun`, port `8080`. Root folders `/home/user/Isyrr/sonarr/tv` and `/home/user/Isyrr/radarr/movies`.
- **Hardlinks** (no copy, no double disk use): *Use Hardlinks instead of Copy* ON, plus **Settings > Download Clients > Remote Path Mappings**: host `gluetun`, remote `/downloads/`, local `/home/user/Isyrr/qbittorrent/downloads/`. Without the mapping, `/downloads` and the library are different mounts and the import falls back to copying.
- **Prowlarr**: apps `http://sonarr:8989` and `http://radarr:7878`; FlareSolverr `http://flaresolverr:8191`. [`indexer-janitor.py`](compose_files/VPN-Only/indexer-janitor.py) disables indexers dead for 7 days, re-enables them when they work again, and adds working public FR/EN indexers (max 30). `--dry-run` shows what it would do.
- **Jellyseerr**: Jellyfin `http://localhost:8096`, Sonarr/Radarr by container name.
- **Cleanuparr**: qBittorrent `http://gluetun:8080`, Sonarr `http://sonarr:8989`, Radarr `http://radarr:7878`; Queue Cleaner + Seeker on. Download Cleaner deletes torrents after ratio 1.1 or 7 days of seeding (the library is never touched).
- **Jellyfin plugins**: Intro Skipper, Trakt, AniDB, AniList, Chapter Segments Provider, Jellyfin Enhanced, Playback Reporting, Subtitle Extract, TMDb Box Sets, Home Screen Sections (+ File Transformation, Plugin Pages). Seerr URL inside Jellyfin plugins is `http://localhost:5055` (same Tailscale network namespace).
- Containers on the Tailscale or Gluetun network publish their ports on `tailscale` / `gluetun`, not on themselves.

## Updates and backups

[`update-stack.sh`](compose_files/VPN-Only/update-stack.sh) runs at every boot: pulls images and, only if one changed, stops the stack, backs up `configs/` and `scripts/` to `~/backups/stack-<date>.tar` (3 kept), then recreates the containers. Run it by hand to update now.

Restore an app: stop the stack, move its folder aside, `tar -xf ~/backups/stack-<date>.tar -C /home/user/Isyrr configs/<app>` (as root).
