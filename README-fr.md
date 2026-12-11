# Serveur multimédia maison

[English](README.md)

Ma stack Jellyfin + *arr auto-hébergée : un seul fichier compose, tous les téléchargements passent par ProtonVPN, Jellyfin accessible via Tailscale. Au départ un fork de [Morzomb/All-jellyfin-media-server](https://github.com/Morzomb/All-jellyfin-media-server) (MIT).

Tout est dans [`compose_files/VPN-Only/`](compose_files/VPN-Only/).

## Services

| Service | Rôle | Adresse |
|---|---|---|
| Jellyfin | lecteur multimédia | `http://media-server:8096` (tailnet) |
| Jellyseerr | demandes | `http://media-server:5055` (tailnet) |
| Tailscale | nœud `media-server`, réseau de Jellyfin + Jellyseerr | - |
| Gluetun | ProtonVPN WireGuard + redirection de port, réseau de qBittorrent | - |
| qBittorrent | téléchargements (uniquement via le VPN) | `http://<hôte>:8080` |
| qbit-port-sync | règle le port redirigé dans qBittorrent, le ré-attache si besoin | - |
| Prowlarr | indexeurs | `http://<hôte>:9696` |
| FlareSolverr | contournement Cloudflare pour Prowlarr | `http://<hôte>:8191` |
| Sonarr / Radarr | séries / films | `http://<hôte>:8989` / `:7878` |
| Bazarr / Translatarr | sous-titres / traduction des sous-titres | `http://<hôte>:6767` / `:6868` |
| Cleanuparr | supprime les téléchargements bloqués, relance la recherche | `http://<hôte>:11011` |

Données dans `COMMON_PATH` (`/home/user/Isyrr`) :

```
configs/                 configs des applis (sauvegardées par update-stack.sh)
qbittorrent/downloads/   catégories radarr/ et sonarr/
radarr/movies/           bibliothèque films   (Jellyfin « Movies »)
sonarr/tv/               bibliothèque séries  (Jellyfin « Shows »)
scripts/qbit-port-sync.sh  contient l'identifiant qBittorrent, hors git
```

## Installation

```bash
cd compose_files/VPN-Only/
cp .env.example .env        # remplir COMMON_PATH, TS_AUTHKEY, PRIVATE_KEY
docker compose -f tailscale-docker-compose.yaml up -d
crontab -e                  # ajouter les deux lignes ci-dessous
```

```
@reboot /home/user/All-jellyfin-media-server/compose_files/VPN-Only/update-stack.sh >> /home/user/backups/update-stack.log 2>&1
17 */6 * * * flock -n /tmp/indexer-janitor.lock /home/user/All-jellyfin-media-server/compose_files/VPN-Only/indexer-janitor.py >> /home/user/backups/indexer-janitor.log 2>&1
```

## VPN

Gluetun utilise son fournisseur ProtonVPN (France, serveurs avec redirection de port) et choisit un nouveau serveur à chaque reconnexion : un serveur en panne ne bloque plus les téléchargements.

**Téléchargements à 0 et `GlueTun-VPN` unhealthy sur tous les serveurs** = Proton n'accepte plus la clé (abonnement expiré ou config révoquée). En créer une nouvelle :

1. account.proton.me : vérifier que l'abonnement VPN Plus est actif.
2. **Téléchargements** > **Configuration WireGuard** : plateforme **GNU/Linux**, **NAT-PMP (redirection de port) activé**, un serveur P2P en France, **Créer**.
3. Copier la valeur `PrivateKey` dans `PRIVATE_KEY=` du `.env` (et `Address` dans `WIREGUARD_ADDR` si ce n'est pas `10.2.0.2/32`).
4. `docker compose -f tailscale-docker-compose.yaml up -d --force-recreate gluetun qbittorrent qbit-port-sync`
5. `docker logs -f GlueTun-VPN` doit afficher `Public IP address is ...` puis `port forwarded is ...`.

qbit-port-sync écrit le port redirigé dans qBittorrent. Son chien de garde ([`qbit-port-watch.sh`](compose_files/VPN-Only/qbit-port-watch.sh)) vérifie chaque minute que qBittorrent écoute sur l'adresse du VPN et le ré-attache sinon (qBittorrent démarré avant WireGuard, reconnexion, nouveau port).

## Câblage

- **qBittorrent** : catégories `radarr` et `sonarr` (chemins `/downloads/radarr`, `/downloads/sonarr`).
- **Sonarr / Radarr** : client qBittorrent, hôte `gluetun`, port `8080`. Dossiers racine `/home/user/Isyrr/sonarr/tv` et `/home/user/Isyrr/radarr/movies`.
- **Liens physiques** (pas de copie, pas de double espace disque) : *Use Hardlinks instead of Copy* activé, plus **Settings > Download Clients > Remote Path Mappings** : hôte `gluetun`, distant `/downloads/`, local `/home/user/Isyrr/qbittorrent/downloads/`. Sans ce mapping, `/downloads` et la bibliothèque sont deux montages différents et l'import retombe sur une copie.
- **Prowlarr** : applis `http://sonarr:8989` et `http://radarr:7878` ; FlareSolverr `http://flaresolverr:8191`. [`indexer-janitor.py`](compose_files/VPN-Only/indexer-janitor.py) désactive les indexeurs morts depuis 7 jours, les réactive quand ils remarchent, et ajoute des indexeurs publics FR/EN qui fonctionnent (30 max). `--dry-run` montre ce qu'il ferait.
- **Jellyseerr** : Jellyfin `http://localhost:8096`, Sonarr/Radarr par nom de conteneur.
- **Cleanuparr** : qBittorrent `http://gluetun:8080`, Sonarr `http://sonarr:8989`, Radarr `http://radarr:7878` ; Queue Cleaner + Seeker activés. Le Download Cleaner supprime les torrents après un ratio de 1,1 ou 7 jours de partage (la bibliothèque n'est jamais touchée).
- **Plugins Jellyfin** : Intro Skipper, Trakt, AniDB, AniList, Chapter Segments Provider, Jellyfin Enhanced, Playback Reporting, Subtitle Extract, TMDb Box Sets, Home Screen Sections (+ File Transformation, Plugin Pages). Dans les plugins Jellyfin, l'URL de Seerr est `http://localhost:5055` (même espace réseau Tailscale).
- Les conteneurs sur le réseau Tailscale ou Gluetun publient leurs ports sur `tailscale` / `gluetun`, pas sur eux-mêmes.

## Mises à jour et sauvegardes

[`update-stack.sh`](compose_files/VPN-Only/update-stack.sh) tourne à chaque démarrage : il télécharge les images et, seulement si l'une a changé, arrête la stack, sauvegarde `configs/` et `scripts/` dans `~/backups/stack-<date>.tar` (3 conservées), puis recrée les conteneurs. Le lancer à la main pour mettre à jour tout de suite.

Restaurer une appli : arrêter la stack, déplacer son dossier, `tar -xf ~/backups/stack-<date>.tar -C /home/user/Isyrr configs/<appli>` (en root).
