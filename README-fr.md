# Serveur multimédia maison

[English](README.md)

Ma stack Jellyfin et *arr auto-hébergée, dans un seul fichier compose. Chaque téléchargement passe par ProtonVPN, et Tailscale rend Jellyfin et Seerr accessibles de partout. Au départ un fork de [Morzomb/All-jellyfin-media-server](https://github.com/Morzomb/All-jellyfin-media-server) (MIT) ; la configuration Byparr, l'approche Tailscale et les captures d'écran viennent de [AlekNomu/jellyfin-media-server](https://github.com/AlekNomu/jellyfin-media-server).

La stack se trouve dans [`compose_files/VPN-Only/`](compose_files/VPN-Only/).

<p align="center"><img src="docs/stack-diagram.svg" width="100%" alt="Architecture : on accède à Seerr et Jellyfin via Tailscale ; Seerr transmet les demandes à Sonarr/Radarr, qui cherchent sur les trackers via Prowlarr (Byparr pour Cloudflare) et envoient les torrents à qBittorrent dans le tunnel ProtonVPN de Gluetun ; les téléchargements sont liés en dur dans la bibliothèque et diffusés par Jellyfin"></p>

## Services

| | Service | Rôle | Adresse |
|:-:|---|---|---|
| <img src="docs/logos/jellyfin.svg" width="32" height="32" alt=""> | [Jellyfin](https://jellyfin.org) | serveur multimédia | `http://media-server:8096` |
| <img src="docs/logos/seerr.svg" width="32" height="32" alt=""> | [Seerr](https://github.com/seerr-team/seerr) | demandes | `http://media-server:5055` |
| <img src="docs/logos/gluetun.svg" width="32" height="32" alt=""> | [Gluetun](https://github.com/qdm12/gluetun) | tunnel ProtonVPN WireGuard avec redirection de port ; qBittorrent utilise son réseau | |
| <img src="docs/logos/qbittorrent.svg" width="32" height="32" alt=""> | [qBittorrent](https://www.qbittorrent.org) | client torrent, uniquement via le VPN | `http://media-server:8080` |
| <img src="docs/logos/qbittorrent.svg" width="32" height="32" alt=""> | qbit-port-sync | applique le port redirigé dans qBittorrent et le ré-attache si besoin | |
| <img src="docs/logos/prowlarr.svg" width="32" height="32" alt=""> | [Prowlarr](https://prowlarr.com) | gestionnaire d'indexeurs | `http://media-server:9696` |
| <img src="docs/logos/byparr.svg" width="32" height="32" alt=""> | [Byparr](https://github.com/ThePhaseless/Byparr) | contournement Cloudflare pour Prowlarr | interne, `:8191` |
| <img src="docs/logos/sonarr.svg" width="32" height="32" alt=""> | [Sonarr](https://sonarr.tv) | séries | `http://media-server:8989` |
| <img src="docs/logos/radarr.svg" width="32" height="32" alt=""> | [Radarr](https://radarr.video) | films | `http://media-server:7878` |
| <img src="docs/logos/bazarr.svg" width="32" height="32" alt=""> | [Bazarr](https://www.bazarr.media) | sous-titres | `http://media-server:6767` |
| <img src="docs/logos/translatarr.svg" width="32" height="32" alt=""> | [Translatarr](https://github.com/aleknomu/translatarr) | traduit les sous-titres que Bazarr ne trouve pas | `http://media-server:6868` |
| <img src="docs/logos/cleanuparr.png" width="32" height="32" alt=""> | [Cleanuparr](https://github.com/Cleanuparr/Cleanuparr) | supprime les téléchargements bloqués et relance la recherche | `http://media-server:11011` |
| <img src="docs/logos/tailscale.svg" width="32" height="32" alt=""> | [Tailscale](https://tailscale.com) | met le serveur sur mon tailnet sous le nom `media-server` | |

`media-server` est le nom du serveur sur le tailnet (`TS_HOSTNAME` dans `.env`) et répond sur tout appareil où Tailscale est actif. À la maison, l'adresse locale `192.168.0.29` marche aussi.

Les données sont dans `COMMON_PATH` (`/home/user/Isyrr`) :

```
configs/                   configs des applis (sauvegardées par update-stack.sh)
qbittorrent/downloads/     catégories radarr/ et sonarr/
radarr/movies/             bibliothèque films   (Jellyfin « Movies »)
sonarr/tv/                 bibliothèque séries  (Jellyfin « Shows »)
scripts/qbit-port-sync.sh  contient l'identifiant qBittorrent, hors git
```

## Installation

```bash
cd compose_files/VPN-Only/
cp .env.example .env        # remplir COMMON_PATH, PRIVATE_KEY et, pour le premier démarrage, TS_AUTHKEY
docker compose -f tailscale-docker-compose.yaml up -d
crontab -e                  # ajouter les deux lignes ci-dessous
```

```
@reboot /home/user/All-jellyfin-media-server/compose_files/VPN-Only/update-stack.sh >> /home/user/backups/update-stack.log 2>&1
17 */6 * * * flock -n /tmp/indexer-janitor.lock /home/user/All-jellyfin-media-server/compose_files/VPN-Only/indexer-janitor.py >> /home/user/backups/indexer-janitor.log 2>&1
```

## Tailscale

Le conteneur `tailscale` utilise le réseau de l'hôte : il se comporte comme une installation sur l'hôte, sans sudo. Chaque port publié répond sur `http://media-server:<port>` et aucun port n'est ouvert sur la box. L'identité du nœud est stockée dans `configs/tailscale` ; `TS_AUTHKEY` ([admin > Keys](https://login.tailscale.com/admin/settings/keys)) ne sert qu'à la première connexion.

1. Installer l'appli Tailscale sur le téléphone, le portable et la télé, et se connecter avec le même compte. MagicDNS est actif par défaut, donc `http://media-server:8096` marche de partout.
2. Dans la [console d'admin](https://login.tailscale.com/admin/machines), ouvrir `media-server` > **⋯** > **Disable key expiry**. Sinon le serveur quitte le tailnet au bout de 180 jours.
3. Dans les applis Jellyfin, mettre `http://media-server:8096` comme adresse du serveur. La même adresse marche alors à la maison et dehors.

## VPN

Gluetun utilise son fournisseur ProtonVPN, limité aux serveurs français qui permettent la redirection de port, et change de serveur à chaque reconnexion : un serveur en panne ne bloque plus les téléchargements. qBittorrent partage le réseau de Gluetun et n'a aucun accès à Internet quand le tunnel est coupé.

Si les téléchargements restent à 0 et que `GlueTun-VPN` est unhealthy sur tous les serveurs qu'il essaie, Proton n'accepte plus la clé (abonnement terminé ou config révoquée). En créer une nouvelle :

1. Sur account.proton.me, vérifier que l'abonnement VPN Plus est actif.
2. Aller dans **Téléchargements** > **Configuration WireGuard**, choisir la plateforme **GNU/Linux**, activer **NAT-PMP (redirection de port)**, prendre un serveur P2P en France et cliquer sur **Créer**.
3. Copier la valeur de `PrivateKey` dans `PRIVATE_KEY=` du `.env`. Si `Address` n'est pas `10.2.0.2/32`, la copier dans `WIREGUARD_ADDR`.
4. Lancer `docker compose -f tailscale-docker-compose.yaml up -d --force-recreate gluetun qbittorrent qbit-port-sync`.
5. `docker logs -f GlueTun-VPN` doit afficher `Public IP address is ...` puis `port forwarded is ...`.

<details><summary>Captures d'écran</summary>

<img src="docs/images/vpn/protonvpn-1.png" width="600" alt="Téléchargements dans le menu Proton VPN">
<img src="docs/images/vpn/protonvpn-2.png" width="600" alt="Configuration WireGuard : GNU/Linux, NAT-PMP activé">
<img src="docs/images/vpn/protonvpn-3.png" width="600" alt="Configuration WireGuard générée">

</details>

qbit-port-sync écrit le port redirigé dans qBittorrent. Son chien de garde, [`qbit-port-watch.sh`](compose_files/VPN-Only/qbit-port-watch.sh), vérifie chaque minute que qBittorrent écoute sur l'adresse du VPN et le ré-attache sinon. Ça arrive quand qBittorrent démarre avant WireGuard, après une reconnexion ou quand le port change.

## Câblage

qBittorrent a deux catégories, `radarr` et `sonarr`, qui enregistrent dans `/downloads/radarr` et `/downloads/sonarr`.

Sonarr et Radarr utilisent qBittorrent comme client, avec l'hôte `gluetun` et le port `8080`. Leurs dossiers racine sont `/home/user/Isyrr/sonarr/tv` et `/home/user/Isyrr/radarr/movies`.

<details><summary>Captures d'écran</summary>

<img src="docs/images/radarr/download-client.png" width="445" alt="Client qBittorrent dans Radarr">
<img src="docs/images/sonarr/download-client.png" width="445" alt="Client qBittorrent dans Sonarr">

</details>

Les imports sont des liens physiques : un téléchargement terminé ne prend pas de place en plus. Il faut *Use Hardlinks instead of Copy* activé, et un mapping de chemin distant dans **Settings > Download Clients** : hôte `gluetun`, distant `/downloads/`, local `/home/user/Isyrr/qbittorrent/downloads/`. Sans ce mapping, Sonarr et Radarr voient `/downloads` et la bibliothèque comme deux montages, le lien physique échoue et ils copient le fichier.

Prowlarr :

- **Settings > Indexers > + > FlareSolverr** (Byparr parle la même API) : nom `Byparr`, tag `byparr`, hôte `http://byparr:8191/`, délai de requête `120` (sous *Show Advanced*). Prowlarr ne passe par Byparr que quand l'indexeur répond par un défi Cloudflare, donc tous les indexeurs portent le tag.
- **Settings > Apps** : Sonarr `http://sonarr:8989` et Radarr `http://radarr:7878`, serveur Prowlarr `http://prowlarr:9696`, avec la clé d'API de chaque appli (*Settings > General*).
- Prowlarr et Byparr résolvent les noms via `1.1.1.1`, parce que les FAI français bloquent les domaines des trackers dans leurs DNS.
- [`indexer-janitor.py`](compose_files/VPN-Only/indexer-janitor.py) tourne toutes les 6 heures via cron. Il met le tag `byparr` sur chaque indexeur, désactive un indexeur après 7 jours sans requête réussie et le réactive quand son test repasse, et ajoute des indexeurs publics français ou anglais qui réussissent une vraie recherche, jusqu'à 30. `--dry-run` affiche ce qu'il changerait.

<details><summary>Captures d'écran</summary>

<img src="docs/images/prowlarr/byparr.png" width="440" alt="Proxy d'indexeur Byparr dans Prowlarr">
<img src="docs/images/prowlarr/app.png" width="440" alt="Appli Radarr dans Prowlarr">

</details>

Radarr et Sonarr demandent à Jellyfin de rafraîchir sa bibliothèque après chaque import, mise à niveau, renommage ou suppression : un nouveau fichier apparaît en quelques secondes. La connexion se trouve dans **Settings > Connect > Emby / Jellyfin** : hôte `jellyfin`, port `8096`, avec une clé d'API nommée `arr` créée dans **Tableau de bord > Clés API** de Jellyfin.

Seerr joint Jellyfin sur `http://jellyfin:8096`, et Sonarr et Radarr par leur nom de conteneur.

<details><summary>Capture d'écran</summary>

<img src="docs/images/seerr/services.png" width="600" alt="Services Radarr et Sonarr dans Seerr">

</details>

Cleanuparr parle à qBittorrent sur `http://gluetun:8080`, à Sonarr sur `http://sonarr:8989` et à Radarr sur `http://radarr:7878`, avec le Queue Cleaner et le Seeker activés. Son Download Cleaner supprime un torrent après un ratio de 1,1 ou 7 jours de partage et ne touche jamais à la bibliothèque.

<details><summary>Captures d'écran</summary>

<img src="docs/images/cleanuparr/download-client.png" width="500" alt="qBittorrent dans Cleanuparr">
<img src="docs/images/cleanuparr/media-managers.png" width="500" alt="Sonarr et Radarr dans Cleanuparr">
<img src="docs/images/cleanuparr/blocklist.png" width="500" alt="Réglages de la liste de blocage dans Cleanuparr">

</details>

Jellyfin a les plugins Intro Skipper, Trakt, AniDB, AniList, Chapter Segments Provider, Jellyfin Enhanced, Playback Reporting, Subtitle Extract, TMDb Box Sets et Home Screen Sections, qui demande aussi File Transformation et Plugin Pages. Jellyfin Enhanced et Home Screen Sections joignent Seerr sur `http://jellyseerr:5055` ; l'URL externe de Seerr est `http://192.168.0.29:5055`.

Le port de l'interface web de qBittorrent est publié sur le service `gluetun`, parce que qBittorrent tourne dans le réseau de Gluetun.

## Dépannage

| Problème | Solution |
|---|---|
| Téléchargements à 0 et `GlueTun-VPN` unhealthy | Renouveler la clé WireGuard Proton (voir [VPN](#vpn)). |
| VPN OK mais téléchargements toujours à 0 | Regarder `docker logs qbit-port-sync` ; le chien de garde ré-attache qBittorrent en moins d'une minute. |
| Sonarr ou Radarr n'atteint pas qBittorrent | L'hôte est `gluetun`, pas `qbittorrent` ni `localhost`. |
| Les imports copient au lieu de faire des liens physiques | Vérifier le mapping de chemin distant (voir [Câblage](#câblage)). |
| Un téléchargement terminé n'apparaît jamais dans Jellyfin | Si le fichier n'est que dans `downloads/`, Radarr ou Sonarr ne l'a pas récupéré (ajouté à la main dans qBittorrent) : l'importer via *Wanted > Manual Import*. Sinon, cliquer sur *Test* dans la connexion Jellyfin. |
| Un indexeur n'apparaît jamais dans Sonarr ou Radarr | Son test a échoué dans Prowlarr (*System > Logs*). Pour une erreur Cloudflare, vérifier qu'il a le tag `byparr`. |
| Jellyfin injoignable hors de la maison | Activer Tailscale sur l'appareil ; `docker exec tailscale tailscale status` sur le serveur doit le lister. |

## Mises à jour et sauvegardes

[`update-stack.sh`](compose_files/VPN-Only/update-stack.sh) tourne à chaque démarrage. Il télécharge les images et, seulement si l'une a changé, arrête la stack, sauvegarde `configs/` et `scripts/` dans `~/backups/stack-<date>.tar` (les 3 plus récentes sont gardées) et recrée les conteneurs. Le lancer à la main pour mettre à jour tout de suite.

Pour restaurer une appli : arrêter la stack, déplacer son dossier et lancer `tar -xf ~/backups/stack-<date>.tar -C /home/user/Isyrr configs/<appli>` en root.
