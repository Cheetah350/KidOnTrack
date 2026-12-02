# KidOnTrack 0.1.1 — version candidate

> **Historical development record — not an active instruction.** This document describes a previous internal development stage. Old branches, pull requests, commits, CI runs and artifacts were not transferred to this repository. Historical results are not validation of the current RC1 snapshot. Follow `AGENTS.md` and the current RC1 specification; CI remains manual and must not run without owner approval.

Plan. Prepare. Remember. — Assistant quotidien pour tous les enfants et familles.

Cette version succède à MyRoutine 0.1.0, déjà déployée sur test-nas. Elle conserve le moteur de tâches et le stockage SQLite, et ajoute l'identité KidOnTrack, FR/NL/EN/DE, l'association QR et la gestion des sessions. Un seul conteneur, UID 10001, limite 256 Mio, Python Bookworm avec le digest déjà testé sur test-nas. Aucun changement de Podman ou unrelated private services. Ce n'est pas encore une version auditée pour une exposition publique.

## Mise à jour depuis MyRoutine 0.1.0 (test-nas)

### 1 — Sur development-workstation, dans le dossier décompressé

```sh
podman build --platform linux/amd64 --format docker -t localhost/kidontrack:0.1.1 .
podman save --format docker-archive -o kidontrack-0.1.1-amd64.tar localhost/kidontrack:0.1.1
scp kidontrack-0.1.1-amd64.tar admin@IP_DU_NAS:~/
scp docker-compose.yml admin@IP_DU_NAS:~/kidontrack-compose.yml
```

Remplacer IP_DU_NAS. Ne pas transférer `.env.example` par-dessus le `.env` existant. Ne pas installer Docker sur Fedora.

### 2 — Sur test-nas, sauvegarde et migration

```sh
cd /volume1/docker/myroutine
sudo docker load -i ~/kidontrack-0.1.1-amd64.tar
sudo docker tag localhost/kidontrack:0.1.1 kidontrack:0.1.1
sudo cp docker-compose.yml docker-compose.v0.1.0.yml
sudo cp .env .env.v0.1.0
sudo chmod 600 .env.v0.1.0
sudo docker-compose exec myroutine python -m myroutine.cli backup /app/data/pre-v0.1.1.sqlite3
sudo docker-compose down
sudo cp ~/kidontrack-compose.yml docker-compose.yml
sudo docker-compose config
sudo docker-compose up -d
sudo docker-compose ps
sudo docker-compose logs --tail=80 kidontrack
curl http://127.0.0.1:8088/api/health
```

Arrêter si une commande échoue. La sauvegarde `pre-v0.1.1.sqlite3` doit exister avant `down`. Si elle existe déjà, choisir un nom unique et le noter pour rollback. Garder la copie protégée et en réaliser une seconde copie indépendante sur un support sûr. Aucun `down -v`, aucun effacement du volume. Le dossier `/volume1/docker/myroutine`, le fichier `data/myroutine.sqlite3`, le cookie et les variables `MYROUTINE_*` restent volontairement identiques pour compatibilité. Ne pas créer un nouvel admin : reprendre le compte existant. L'image d'origine doit rester disponible.

Résultat attendu : `{"status":"ok","version":"0.1.1"}`. Attendre le prochain healthcheck avant de juger l'état `healthy`. Vérifier ensuite `sudo docker stats --no-stream kidontrack` au repos, après le démarrage et le premier login. `42,94 Mio` était une mesure de 0.1.0, non une mesure de cette version.

### 3 — Test local avant HTTPS

Sur development-workstation :

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8088:127.0.0.1:8088 admin@IP_DU_NAS
```

Ouvrir http://localhost:8088 et utiliser les identifiants existants. Certains navigateurs refusent les cookies Secure sur HTTP, même en local. Ne pas désactiver les cookies Secure pour un accès familial. Dans ce cas passer directement au test HTTPS privé après configuration des droits. Tester la présence des comptes/tâches/historique, le changement de langue dans Paramètres et les préférences individuelles. Le QR reste volontairement indisponible tant que l'origine HTTPS exacte n'est pas définie.

### 4 — HTTPS privé via Tailscale (configuration manuelle)

Avant tout changement, vérifier l'état de Tailscale et les règles existantes. Installer le paquet Synology officiel compatible avec DSM si nécessaire. Sur test-nas, la commande `tailscale` peut se trouver dans `/var/packages/Tailscale/target/bin/tailscale`. Vérifier `tailscale version`, `tailscale status`, `tailscale serve status` et `tailscale serve --help`. Ne pas modifier une configuration Serve existante sans vérification. Activer MagicDNS et certificats HTTPS dans l'administration Tailscale. Ne pas utiliser Funnel. Aucun port WAN à ouvrir.

**Politique réseau avant d'ajouter les enfants** : comptes Tailscale distincts et non administrateurs, règles minimales, uniquement le port TCP dédié à KidOnTrack sur test-nas. Les règles Tailscale sont additives : une règle générale autorisant tout, un autre grant ou un partage de sous-réseau peut contourner la restriction. Ne pas remplacer en bloc la politique existante (risque pour unrelated private services). Contrôler aussi les ACL historiques et les grants, aucune route LAN ni exit node pour les enfants. Choisir un port dédié libre, par exemple 8443, pour ne pas partager le port DSM HTTPS. Vérifier qu'aucun autre service n'écoute sur ce port côté Tailscale. Exemple conceptuel de grant, à adapter aux identités et à un sélecteur exact du NAS :

```json
{"src":["group:kidontrack-children"],"dst":["tag:kidontrack-nas"],"ip":["tcp:8443"]}
```

Ne pas appliquer ce fragment seul : groupe/tag doivent être définis, et attribuer un tag à un appareil existant peut changer son identité et ses droits. Utiliser de préférence un sélecteur ciblant le NAS existant et tester la politique dans l'éditeur Tailscale. Vérifier l'absence de droits sur DSM, SMB, SSH, 8088 et les autres machines à partir d'un compte enfant. Docker 20.10.3 peut exposer des ports publiés sur loopback à certains hôtes du même segment L2 : vérifier 8088 depuis un autre poste et bloquer l'accès direct par les mesures pare-feu adaptées, sans changer arbitrairement le réseau du NAS. L'accès HTTPS seul ne constitue pas une isolation réseau.

Si la version de Serve le permet, et uniquement après vérification de la politique :

```sh
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8088
sudo tailscale serve status
```

Si binaire non disponible via PATH, utiliser son chemin absolu. La syntaxe varie sur les anciennes versions ; ne pas utiliser une variante publique. Copier l'URL privée exacte affichée, par exemple `https://test-nas.EXEMPLE.ts.net:8443` (exemple fictif, sans slash final). Dans `/volume1/docker/myroutine/.env`, définir :

```dotenv
MYROUTINE_BIND=127.0.0.1
MYROUTINE_PORT=8088
MYROUTINE_SECURE_COOKIE=true
MYROUTINE_ORIGIN=https://test-nas.EXEMPLE.ts.net:8443
```

Puis `sudo docker-compose up -d --force-recreate kidontrack`. Utiliser dorénavant cette URL HTTPS ; le tunnel HTTP local ne pourra plus effectuer de requêtes avec une origine différente. Le NAS et les appareils doivent rester connectés à Tailscale pour accéder au serveur privé. Tester avec un appareil autorisé et un appareil non autorisé (Wi-Fi extérieur/4G), puis vérifier que les autres ports et machines sont inaccessibles avec le compte enfant. Ne pas publier l'URL ou activer Funnel. Les certificats Tailscale publics peuvent révéler le nom DNS dans les registres de transparence des certificats ; choisir un nom non sensible.

Sources : https://tailscale.com/docs/integrations/synology ; https://tailscale.com/docs/reference/tailscale-cli/serve ; https://tailscale.com/docs/features/access-control/grants ; https://tailscale.com/docs/how-to/set-up-https-certificates .

### 5 — Installation mobile et QR

Depuis l'interface admin : Comptes (créer un enfant si besoin), Appareils, sélectionner l'enfant, générer QR. Le QR contient une URL HTTPS privée avec un jeton dans le fragment, valable 10 minutes, usage unique. Le jeton est un secret temporaire : ne pas partager de capture. Une nouvelle invitation remplace la précédente pour cet enfant. QR sans identifiants permanents, confirmation explicite sur l'appareil.

- Android : ouvrir l'URL sur un navigateur compatible avec installation PWA, utiliser Installer l'application/Ajouter à l'écran d'accueil. Puis associer depuis l'application installée si la session n'a pas été transférée. 
- iOS/iPadOS : Safari → Partager → Ajouter à l'écran d'accueil. Ouvrir KidOnTrack depuis l'icône ; choisir Associer un appareil et coller le code affiché par le parent. Si le QR a été consommé dans Safari et la session n'est pas transférée, générer un nouveau code. La procédure nécessite une confirmation manuelle de l'OS et l'accès privé Tailscale. 

Le code de secours est le jeton complet (43 caractères), pas un PIN court. Les sessions QR durent 30 jours; les sessions login enfant 7 jours et admin 1 jour. Chaque session apparaît dans Appareils et peut être révoquée. Une révocation met fin à la session mais ne bloque pas une nouvelle connexion si le mot de passe est connu. En cas de perte, révoquer également l'accès Tailscale de l'appareil et changer le mot de passe si nécessaire. Les parents peuvent révoquer leurs propres sessions et celles des enfants, les enfants uniquement les leurs. QR réservé à la création de sessions enfants, pas admin. Les comptes parents restent administrateurs globaux dans cette version (pas encore les permissions par foyer). Les invitations ne sont pas incluses dans les sauvegardes téléchargées depuis l'UI. 

### 6 — Rollback (si la migration échoue)

Attention : restaure l'état pré-migration et ne conserve pas les changements effectués après la mise à jour. Arrêter le conteneur, conserver la base v2 et ses fichiers WAL/SHM dans un dossier de récupération protégé. Ne jamais copier une base active à chaud. Vérifier que la sauvegarde v1 existe et est non vide.

```sh
cd /volume1/docker/myroutine
sudo docker-compose down
sudo test -s data/pre-v0.1.1.sqlite3
sudo mkdir -m 700 rollback-v2
sudo mv data/myroutine.sqlite3 rollback-v2/
# Les deux fichiers suivants peuvent ne pas exister après arrêt propre :
sudo sh -c 'for f in data/myroutine.sqlite3-wal data/myroutine.sqlite3-shm; do [ ! -e "$f" ] || mv "$f" rollback-v2/; done'
sudo cp data/pre-v0.1.1.sqlite3 data/myroutine.sqlite3
sudo chown 10001:10001 data/myroutine.sqlite3
sudo chmod 600 data/myroutine.sqlite3
sudo cp docker-compose.v0.1.0.yml docker-compose.yml
sudo cp .env.v0.1.0 .env
sudo docker-compose up -d
curl http://127.0.0.1:8088/api/health
```

Si le dossier rollback-v2 existe, choisir un nouveau nom; ne rien écraser. Si le proxy Tailscale a été activé ensuite, vérifier séparément ses paramètres et désactiver seulement le service dédié si nécessaire (`tailscale serve --https=8443 off`, selon version). Révoquer les sessions anciennes si nécessaire. Les backups CLI contiennent les hashes des mots de passe et les métadonnées de session : les conserver avec les permissions appropriées.

## Installation neuve (alternative, pas sur la base existante)

Créer un répertoire, déposer `docker-compose.yml`, copier `.env.example` vers `.env`, créer `data` avec UID/GID 10001, mode 700, charger l'image/tag comme ci-dessus, démarrer et initialiser un admin : `sudo docker-compose exec kidontrack python -m kidontrack.cli init-admin --username admin --name Parent`. HTTPS et contrôle réseau comme indiqué précédemment.

## Validation / limites

Tests API et migration dans l'environnement de développement (`python -m pytest -q`) : 11 tests réussis, avec dépendances locales disponibles, pas les versions exactes de test-nas. Node : syntaxe JavaScript vérifiée. Le test Chromium HTTP réel a échoué avant affichage à cause de `ERR_BLOCKED_BY_ADMINISTRATOR`. Pas de compilation Docker/Podman dans cet environnement; les tests NAS, HTTPS, QR caméra et installation Android/iOS restent nécessaires. `qrcode==8.2` est une nouvelle dépendance pure Python (SVG sans Pillow); elle doit être validée sur le NAS. PWA : cache de ressources statiques seulement, pas de synchronisation des données hors ligne. Notifications push, agenda, calendrier de garde, vacances, catalogue, OCR, APK natif et widgets restent à développer. Les textes saisis par la famille, y compris les routines existantes, ne sont pas traduits automatiquement. Les traductions de l'interface sont à relire; les erreurs de validation Pydantic sont résumées localement. Pas de licence publique choisie ni de vérification juridique du nom.

Voir `docs/SPECIFICATION.md` pour le cahier des charges et `docs/ROADMAP.md` pour la suite. Les anciens noms de stockage sont maintenus jusqu'à une migration dédiée.
