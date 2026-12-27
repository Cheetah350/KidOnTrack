# KidOnTrack pour Debian, Ubuntu et Raspberry Pi OS

[English below](#english) · [Docker](INSTALL-DOCKER.md) · [Raspberry Pi](INSTALL-PI.md) · [Vérification des signatures et migration](INSTALL-RC1.md)

## Guide famille

Cette version candidate est destinée à des essais isolés. Aucune publication, signature de production ou compatibilité physique n’est attestée. Un administrateur vérifie le paquet et sa provenance avant installation. Un fichier .deb téléchargé ne prouve pas son origine.

1. Prépare un ordinateur Linux 64 bits AMD64 ou ARM64 avec Docker Engine système 28 ou plus récent, Python 3.9 ou plus récent et de l’espace pour l’image et plusieurs copies des données. Utilise le paquet de ton architecture. Sur un PC avec bureau, installe aussi Python Tk, pkexec et un agent d’authentification polkit. En mode texte, sudo suffit pour l’autorisation. Le serveur requiert l’accès au moteur Docker système local. Aucun ajout au groupe docker n’est nécessaire.
2. Ouvre le paquet vérifié avec l’installateur de logiciels ou utilise `sudo apt install ./kidontrack.deb` en adaptant le nom. Le paquet installe les fichiers sans démarrer de serveur. L’installation des dépendances peut nécessiter un dépôt local ou Internet.
3. Depuis ton compte habituel, ouvre **KidOnTrack** dans le menu des applications ou utilise `kidontrack-install --terminal --language fr`. Choisis **Installer sur cet ordinateur**. Garde `http://localhost:8088` pour ce PC seul, ou choisis un mode HTTPS ci-dessous. Confirme et accepte la demande de l’administrateur. Attends la vérification du serveur.
4. Garde le code privé affiché pendant que tu ouvres l’adresse indiquée avec `/#setup`. Saisis le code dans la page et crée le premier compte parent. Le code est à usage unique et valable 24 heures. S’il est perdu ou expiré, choisis **Nouveau code du premier parent** avant de créer le compte. Ne transmet jamais ce code, une capture de l’assistant ou une sauvegarde à un tiers.

## Choisir l’accès

- Pour cet ordinateur seul, utilise un navigateur récent reconnaissant localhost comme origine de confiance pour les cookies Secure. N’utilise pas d’adresse HTTP du réseau local. En cas d’incompatibilité, choisis HTTPS sans désactiver les cookies sécurisés.
- Pour les appareils de la famille sur un réseau de confiance, indique l’IPv4 privée stable de cet ordinateur, par exemple `https://192.168.1.25:8443`. La liaison directe écoute seulement sur cette adresse. Le serveur crée une identité locale. Sur une nouvelle installation graphique, scanne le QR code dans [Android](ANDROID-QR.md) ou sur [iPhone et iPad](IOS-PRIVATE-QR.md), confirme l’adresse et sélectionne **Première installation**. Pour un navigateur ou une installation sans QR, choisis **Exporter le certificat public**, puis enregistre un nouveau fichier .cer. Transfère uniquement ce certificat public, vérifie son empreinte SHA-256 sur chaque appareil par comparaison directe avec l’assistant, puis approuve-le localement si tu acceptes cette confiance. Ne partage jamais la clé privée. En cas d’alerte, arrête-toi. Retire cette confiance lorsqu’elle devient inutile.
- Si un proxy HTTPS privé existe déjà sur le serveur, saisis son origine exacte sans chemin ni barre finale, par exemple `https://famille.example.net`. Le proxy doit transmettre au port local 127.0.0.1:8088 et utiliser un certificat reconnu. Un nom DNS n’active pas le serveur TLS intégré.
- Pour passer du mode local au partage après création du compte, choisis **Passer en HTTPS privé**. Une sauvegarde est faite avant le changement. Les cookies et données hors connexion dépendent de l’origine. Synchronise d’abord les appareils et reconnecte-les à la nouvelle adresse. L’assistant ne modifie ni pare-feu, ni routeur, ni certificats de confiance. Restreins l’accès à ton réseau familial, sans redirection publique.

Dans **Passer en HTTPS privé**, le menu propose les adresses privées des cartes Ethernet et Wi-Fi de cet ordinateur. Vérifie le réseau choisi. L’adresse peut aussi être saisie manuellement. Aucun autre appareil n’est interrogé.

## Sauvegarde, mise à niveau et récupération

Utilise seulement les installations gérées par cet assistant. Pour un ancien dossier Compose, conserve-le et suis le [guide manuel](INSTALL-RC1.md). Avant toute opération, termine la création du premier parent et synchronise tous les appareils. Prévois une courte interruption. Ne lance jamais un second conteneur sur les mêmes données.

- Les nouvelles identités avec QR renouvellent automatiquement le certificat du serveur pendant environ 6 ans et 9 mois si l’adresse reste stable. Un renouvellement manuel remplace l’autorité et impose de vérifier la nouvelle identité sur chaque appareil. Pour les anciennes installations HTTPS directes, consulte la date du certificat dans **Paramètres → État de KidOnTrack**. Avant son expiration, choisis **Renouveler le certificat HTTPS privé**. L’assistant sauvegarde la base et garde l’ancienne identité à part. Exporte et vérifie le nouveau certificat sur chaque appareil et retire l’ancienne confiance après vérification. Pour un proxy, contacte son administrateur.
- **Sauvegarder les données familiales** crée une copie cohérente hors ligne, vérifiée par SQLite et SHA-256. Note l’identifiant UTC, également disponible dans **Voir les sauvegardes**. L’administrateur doit garder une copie indépendante protégée des données, de la configuration et de l’identité TLS. Une sauvegarde SQLite contient des données privées non chiffrées et des empreintes de mots de passe.
- Pour mettre à niveau, installe le paquet authentifié de révision supérieure, puis choisis **Appliquer la mise à jour installée**. Le serveur est arrêté, une sauvegarde est vérifiée et la migration s’exécute sur une copie. Les identifiants et historiques sont conservés. Une erreur de démarrage déclenche une tentative de retour au dossier et au conteneur précédents.
- **Restaurer une sauvegarde** exige son identifiant exact et une confirmation explicite. L’outil vérifie d’abord la copie choisie, sauvegarde les données actuelles puis restaure sur un dossier neuf via la commande de restauration de l’image active. Les sessions sont invalidées. Reconnecte les appareils. Pour retrouver les données juste avant cette restauration, restaure l’identifiant créé lors de l’opération.
- En cas d’interruption ou d’échec, conserve tous les dossiers et demande à l’administrateur de vérifier l’état. Le retrait du paquet ne supprime ni conteneur ni données. Ne relance jamais une ancienne image sur une base migrée. Les copies précédentes restent sur disque, surveille l’espace libre.

## English

Use a verified test package on 64-bit Debian, Ubuntu or Raspberry Pi OS with system Docker Engine 28+, Python 3.9+, enough disk for the image and multiple copies of the database. A desktop requires Tk, pkexec and a working polkit agent. Headless systems can use sudo. No Docker group membership is required. Manual installation of a local .deb does not authenticate its publisher. Verify the package independently before opening it with a software installer or running `sudo apt install ./kidontrack.deb` with its actual name. Dependency installation may need a local package mirror or Internet.

As a normal user launch **KidOnTrack** or run `kidontrack-install --terminal --language en`. Choose **Set up this computer** and confirm the administrator prompt. No container starts during package installation. Use one of these addresses.

- `http://localhost:8088` is for this computer only. Use a recent browser supporting Secure cookies on localhost. If incompatible, switch to HTTPS. Never disable browser protections.
- For direct HTTPS use this server’s stable private IPv4 address, for example `https://192.168.1.25:8443`. For new graphical installations scan the displayed QR code in the Android or iOS app, confirm the address and select **First setup**. For browsers or installations without a QR code choose **Export public certificate** and save a new .cer file. Transfer only this public certificate. Verify its SHA-256 fingerprint on every device against the installer display before explicitly trusting it. Never bypass warnings or share the private key. Remove trust when no longer needed.
- For an existing private HTTPS reverse proxy on this host use the exact DNS origin without a trailing slash, e.g. `https://family.example.net`. Forward to 127.0.0.1:8088 behind a trusted certificate. Restrict access to a trusted family network. No WAN forwarding, firewall or trust changes are performed.

Open the displayed `/#setup` address, manually enter the private code and create the first parent. The code is valid once for 24 hours. **New first-parent code** replaces a pending code before creating the first parent. Keep the display private. Sync all devices before switching from local mode to private HTTPS or performing maintenance. A change of origin requires signing in again and may require re-pairing.

**Switch to private HTTPS** suggests this computer’s private Ethernet and Wi-Fi addresses without scanning other devices. Check the selected network. New QR identities rotate server certificates automatically for about six years and nine months at a fixed address. Manual renewal changes the issuer and requires re-enrollment. For legacy direct HTTPS, check the expiry date under **Settings → KidOnTrack status**. Use **Renew the private HTTPS certificate** before expiry, then export, verify and trust the new public certificate on each device. Remove the old trust after verification. Proxy operators handle their own certificates.

Use **Back up family data** and record the backup ID. **List backup IDs** shows IDs in UTC order. For an update, install the authenticated higher revision package, then select **Apply the installed update**. For recovery, select **Restore a backup**, enter its exact ID and confirm replacement. The helper stops the managed service, backs up current data and verifies SQLite integrity, foreign keys, an active administrator and the SHA-256 digest. It migrates or restores into a separate directory. Restoration invalidates credentials. A failed launch attempts to return to the previous directory and container. Keep all copies after failures or interruption. Backups are unencrypted. Store an independent protected copy of the complete state, including TLS identity and configuration. Package removal does not remove data or stop the service.

## Operator and build reference

The service uses a single non-root server container with a 256 MiB memory limit. The manager stores `current.json`, `data/` and each `<UTC-ID>/copy/backup.sqlite3` plus `snapshot.json` in root-private `/var/lib/kidontrack`. Only the one-time setup digest is stored in the marker. Docker 28 is the floor for this new installer to avoid older loopback publishing behavior. The [manual legacy NAS route](INSTALL-RC1.md) is unchanged. For Linux without dpkg, use the separate authenticated RC1 ZIP and its interactive `setup.sh` with private HTTPS and Compose. Keep that installation separate from this manager.

After an interrupted switch, inspect `docker ps -a`, state receipts, image IDs and the `previous`, `candidate` or `failed` subdirectories offline. Never manually start a retained container against the current data. Stop all writes and preserve the complete tree before operator recovery. Keep old images and backups with their matching receipts. Never downgrade a migrated database. A stopped service, storage exhaustion, host failure or loss of the server identity can require manual recovery. The manager intentionally refuses foreign containers and arbitrary restore paths.

From an independently trusted, clean checkout of the exact approved SHA on a Linux builder with OpenSSL 3, Python 3.9+ and dpkg-deb, use the [authenticated RC1 kit](INSTALL-RC1.md). Set the expected commit, architecture and key pin from independent records. Keep inputs in a protected directory without concurrent writers.

```bash
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
python3 packaging/linux/build_deb.py --kit /trusted/kit.zip \
  --signature /trusted/kit.sig.json --public-key /trusted/kit-public.pem \
  --expected-key-sha256 "$APPROVED_KEY_PIN" --commit "$APPROVED_COMMIT" \
  --arch amd64 --revision 1 --output /trusted/kidontrack.deb
dpkg-deb --info /trusted/kidontrack.deb
dpkg-deb --contents /trusted/kidontrack.deb
```

Choose `arm64` for 64-bit Pi. Increment the integer revision for each package update. Hosted CI may package its own unsigned exact-commit build with `--ci` instead of the signature arguments for isolated acceptance only. A kit signature does not sign the resulting Debian package. Independent Debian package authentication, distribution source retention, legal clearance, actual system installation, polkit prompts, real LAN trust, updates on physical hosts and owner approval remain mandatory before distribution. The project source archive is outside the runtime image. Keep corresponding sources and notices as specified in [the distribution guide](INSTALL-RC1.md).

### Image identity

The builder checks the signed kit inventory and Docker save metadata before packaging. The classic image store uses a configuration digest. For a containerd manifest or index digest, the builder verifies the referenced manifest, the configuration digest and the ordered layer digests and sizes. An engine that reports a different image identity after import must stop the installation. Keep the original kit and use a build qualified for that engine. Never edit IMAGE-ID.txt to work around an import failure.
