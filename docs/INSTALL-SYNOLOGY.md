# KidOnTrack sur Synology

## Installation guidée pour les familles

**Recette uniquement.** Le paquet de développement `.spk` vise DSM 7 sur processeur Intel ou AMD 64 bits. Il n’est pas signé. Il n’a pas encore été essayé sur un NAS physique. Les essais utilisent exclusivement des données fictives. Les étapes ci-dessous ne constituent pas une autorisation d’installation en production.

**[Télécharger le paquet de test sur GitHub](https://github.com/Cheetah350/KidOnTrack/actions/workflows/ci.yml)**. Connectez-vous et choisissez le contrôle réussi du commit RC1 souhaité. Sous **Artifacts**, téléchargez `kidontrack-rc1-synology-dsm7-x64-build3-test` dans les sept jours. Extrayez le ZIP et comparez la somme SHA-256 du SPK avec `SHA256SUMS`. Cette vérification détecte les erreurs de transfert. Le paquet reste non signé.

### Sur le NAS

1. Si vous êtes encore dans l’assistant du paquet précédent, annulez. Ne désinstallez rien. Sur une **nouvelle installation**, le paquet prépare lui-même HTTPS sur une adresse privée du NAS. Vous n’avez besoin ni de Docker ni d’un proxy. N’ouvrez aucun port sur Internet.
2. Dans **Centre de paquets → Installation manuelle**, sélectionnez `KidOnTrack-RC1-DSM7-x64-build3-test.spk` (0.9.0-3). Si DSM refuse, conservez ses protections et arrêtez l’essai. Le dossier partagé **KidOnTrack-Connect** est réservé à la carte de connexion et au certificat public. Si ce nom existe déjà pour un autre usage, arrêtez-vous avant l’installation.
3. Laissez la reprise décochée. Choisissez et confirmez un code temporaire unique de 20 à 128 caractères ASCII sans espace. Utilisez par exemple 24 lettres et chiffres générés par votre gestionnaire de mots de passe. Effacez tout remplissage automatique. N’utilisez ni le mot de passe du NAS ni celui du futur compte parent.
4. Démarrez KidOnTrack. Dans **File Station → KidOnTrack-Connect**, téléchargez **KidOnTrack.html** depuis une session DSM dont le certificat est vérifié. Ouvrez-le sur l’ordinateur. Seul le paquet et les administrateurs autorisés doivent pouvoir modifier cette carte. Vérifiez les permissions avant de lui faire confiance. Si le dossier manque ou est modifiable par un tiers, arrêtez l’essai.

### Sur le téléphone

1. Connectez-le au Wi-Fi de la maison. Dans l’application native KidOnTrack de test équipée du lecteur QR, scannez la carte et confirmez l’adresse. Cette carte identifie uniquement le serveur, sans ouvrir de compte. Ne scannez pas une carte envoyée par un tiers. La disponibilité d’une application signée sur appareil physique reste à valider.
2. Choisissez **Première installation** et saisissez le code sous 24 h. Créez le compte parent, puis un enfant fictif.
3. Dans **Appareils**, sélectionnez cet enfant, générez son invitation et scannez-la dans l’application du deuxième appareil. Chaque invitation est privée, temporaire et à usage unique. Ne partagez jamais sa capture.
4. En solution de secours, téléchargez aussi `trust.cer` depuis le même dossier vérifié. L’installation de ce certificat sur le système est facultative pour les applications mobiles avec QR, mais nécessaire pour le navigateur. Vérifiez l’empreinte SHA-256 de la carte par ce canal de confiance avant l’import explicite. Ouvrez ensuite l’adresse indiquée suivie de `/#setup`. Utilisez un profil de navigateur distinct de DSM si les deux services partagent le même hôte. Ne passez jamais outre une alerte HTTPS.

**Anciennes installations**. Une mise à jour conserve le mode du serveur existant. Les installations du paquet 2 gardent leur proxy. Les données Docker restent séparées. Avant toute mise à jour ou désinstallation, exportez et vérifiez une sauvegarde hors du NAS. DSM peut effacer les données du paquet à la désinstallation. La reprise suppose que le dossier privé complet, son identité et ses droits ont été conservés. Le code saisi en reprise est ignoré.

## Guided installation for families

**Testing only.** Use synthetic data on an authorized test NAS running DSM 7 x64. No physical acceptance or distribution signature yet. No Docker or reverse proxy needed for a fresh install. Keep router ports closed.

1. Sign in to GitHub. Under **Artifacts** on the successful [KidOnTrack checks](https://github.com/Cheetah350/KidOnTrack/actions/workflows/ci.yml) run for your commit, download `kidontrack-rc1-synology-dsm7-x64-build3-test` within seven days. Extract the ZIP and check the SPK against `SHA256SUMS`. This checks transfer integrity only.
2. Cancel any previous unfinished wizard. Do not remove installed packages. Check that the **KidOnTrack-Connect** share name is unused. Open **Package Center → Manual Install** and select `KidOnTrack-RC1-DSM7-x64-build3-test.spk`. Stop if refused. Leave reuse unchecked. Set a unique temporary code of 20–128 printable ASCII characters without spaces. Avoid saved NAS credentials.
3. Start the server. In a verified DSM session, check that only administrators and the package can write to **File Station → KidOnTrack-Connect**. Download **KidOnTrack.html** and open it locally. On home Wi-Fi, scan this card in the QR-enabled native test app, confirm and choose **First setup**. Enter the code within 24 hours. Physical app distribution is pending. For a child use a separate single-use invitation under **Devices**.
4. Browser fallback requires explicit trust. Download `trust.cer` alongside the card via verified DSM, compare the SHA-256 fingerprint, and only then import it if authorized. Use a separate browser profile from DSM and the displayed HTTPS address with `/#setup`. Never bypass a TLS warning. Back up before any upgrade or removal. Existing proxy installations keep their proxy. Reuse requires intact native data including the TLS identity.

## Opérations réservées à l’administrateur du NAS de test

Le serveur utilise le compte du paquet, un seul processus et le stockage privé `/var/packages/KidOnTrack/var/family`. Le nouveau parcours sélectionne une adresse IPv4 RFC 1918 sur l’interface de la route par défaut, ou l’unique interface privée admissible. Les ports 8443 à 8452 sont essayés à la première installation. L’adresse et le port sont ensuite fixes. Une ambiguïté ou un conflit au redémarrage bloque le service. Conservez une réservation DHCP. Aucune modification du routeur, du pare-feu, du DNS ou de la confiance système. Vérifiez les ACL, l’isolation réseau et la consommation réelle. Il n’y a pas de plafond Docker dans ce mode.

Le certificat d’autorité est limité à une adresse. La clé de signature ne quitte pas la mémoire. Huit certificats serveur de 360 jours, avec clés distinctes et chevauchement de 60 jours, assurent la rotation automatique pendant environ 6 ans et 9 mois. L’autorité ne se renouvelle pas toute seule. Un changement d’adresse ou d’autorité exige une nouvelle association de confiance. Ne copiez jamais le dossier privé dans le partage. Pour un serveur existant avec proxy, conservez le transfert vers `127.0.0.1:8088` et le nom d’hôte HTTPS d’origine.

Avant toute mise à jour ou désinstallation, exportez et vérifiez une sauvegarde hors du NAS. DSM peut effacer les données du paquet à la désinstallation. La reprise suppose que le dossier privé complet, son identité et ses droits ont été conservés. Le code saisi en reprise est ignoré.

## Guided installation for families

**Testing only.** Use synthetic data on an authorized test NAS running DSM 7 x64. No physical acceptance or distribution signature yet. No Docker or reverse proxy needed for a fresh install. Keep router ports closed.

1. Sign in to GitHub. Under **Artifacts** on the successful [KidOnTrack checks](https://github.com/Cheetah350/KidOnTrack/actions/workflows/ci.yml) run for your commit, download `kidontrack-rc1-synology-dsm7-x64-build3-test` within seven days. Extract the ZIP and check the SPK against `SHA256SUMS`. This checks transfer integrity only.
2. Cancel any previous unfinished wizard. Do not remove installed packages. Check that the **KidOnTrack-Connect** share name is unused. Open **Package Center → Manual Install** and select `KidOnTrack-RC1-DSM7-x64-build3-test.spk`. Stop if refused. Leave reuse unchecked. Set a unique temporary code of 20–128 printable ASCII characters without spaces. Avoid saved NAS credentials.
3. Start the server. In a verified DSM session, check that only administrators and the package can write to **File Station → KidOnTrack-Connect**. Download **KidOnTrack.html** and open it locally. On home Wi-Fi, scan this card in the QR-enabled native test app, confirm and choose **First setup**. Enter the code within 24 hours. Physical app distribution is pending. For a child use a separate single-use invitation under **Devices**.
4. Browser fallback requires explicit trust. Download `trust.cer` alongside the card via verified DSM, compare the SHA-256 fingerprint, and only then import it if authorized. Use a separate browser profile from DSM and the displayed HTTPS address with `/#setup`. Never bypass a TLS warning. Back up before any upgrade or removal. Existing proxy installations keep their proxy. Reuse requires intact native data including the TLS identity.

## Opérations réservées à l’administrateur du NAS de test

DSM 7 exécute les scripts et le serveur sous le compte du paquet, sans accès au moteur Docker. Vérifie les droits réels du compte, les ACL et le stockage privé sous `/var/packages/KidOnTrack/var/family`. Un seul processus serveur écoute sur la boucle locale. Il n’y a pas de limite mémoire Docker en mode natif. Mesure la consommation sur le NAS. Vérifie depuis une deuxième machine de test que le port HTTP est inaccessible avant de saisir le code. Le SPK ne configure aucun proxy, certificat ou pare-feu.

Avant toute mise à jour ou restauration, télécharge une sauvegarde depuis les paramètres du parent complet. Garde-la chiffrée hors du NAS, avec le SPK correspondant et son empreinte. Le fichier SQLite exporté peut contenir des informations confidentielles. Teste sa lisibilité sur une copie isolée. Assure-toi que le volume dispose de place pour conserver les deux versions de la base, les paquets et les copies de travail.

**Code expiré.** Arrête le paquet dans DSM. Depuis un terminal local autorisé du NAS de test, exécute la commande sous le compte du paquet. Vérifie son nom dans DSM avant d’utiliser cet exemple. La saisie se fait sans affichage. Le renouvellement exige le marqueur d’installation et une base sans utilisateur. Redémarre le paquet.

```bash
sudo -u KidOnTrack /var/packages/KidOnTrack/target/maintenance setup-code
```

**Mise à jour.** Arrête le paquet avant d’installer un SPK de numéro supérieur sur le même volume. Le script conserve l’ancien dossier et migre une copie. Il contrôle l’intégrité SQLite et les clés étrangères avant de changer le pointeur `/var/packages/KidOnTrack/var/family/active.json`. Redémarre depuis DSM et vérifie les comptes, l’historique, les paramètres et la réponse HTTPS de `/api/health`. En cas d’échec, laisse le service arrêté. Ne lance jamais un ancien programme sur une base migrée. Reconstitue un environnement isolé avec la sauvegarde et la version correspondante. Aucun retour automatique à un binaire historique n’est promis.

**Restauration assistée.** Arrête le paquet. Remplace le chemin ci-dessous par celui de la copie de sauvegarde privée vérifiée, lisible par le compte du paquet. Le dernier argument `RESTORE` confirme le remplacement logique de la famille active. Sans cette confirmation, la commande s’arrête. La sauvegarde est copiée et validée sans réseau dans un dossier neuf via la CLI officielle. L’ancien dossier reste intact. La restauration invalide les sessions et jetons. Redémarre le paquet, reconnecte le parent puis associe les appareils à nouveau. Les anciennes copies et les dossiers de récupération restent confidentiels et nécessitent une politique de conservation.

```bash
sudo -u KidOnTrack /var/packages/KidOnTrack/target/maintenance restore /volume1/private/backup.sqlite3 RESTORE
```

## Build and qualification

Use a trusted checkout of the exact source revision and Python 3.13 on the build host. Authenticate the AMD64 kit **before** packaging according to [the signed-kit procedure](INSTALL-RC1.md#authenticate-a-distribution-kit-before-extraction-or-execution). Obtain the approved digest independently. Internal checksums do not prove authorship.

```bash
python3 packaging/synology/build_spk.py --kit "$AMD64_KIT" --commit "$APPROVED_COMMIT" \
  --kit-sha256 "$APPROVED_KIT_SHA256" --build 3 --output "$OUT/KidOnTrack-dev.spk"
python3 -m pytest -q tests/test_synology_spk.py tests/test_first_installation.py
```

Use a new output file. Increment the DSM build number for an upgrade. To verify reproducibility, build twice to different filenames with identical inputs and toolchain, then compare the reported hashes. The Linux kit validator checks the image identity, exact revision and kit contents. At build time, the SPK builder extracts the server, interpreter, libraries, certificates and time zone data from this AMD64 image. It includes the source archive, notices, license records and checksums. No container engine or system Python is needed on the NAS.

The AMD64 acceptance job runs the packaged scripts and interpreter under an unprivileged user in read-only, externally isolated Linux on a temporary internal bridge with a 256 MiB Docker limit. It tests enrollment, restart and migration with synthetic data. This limit applies to the test environment only. Before distribution, qualify real Package Center acceptance and signing, wizard fields and confidentiality, filesystem ACLs, NAS reboot, low-space and interrupted upgrades, restore, LAN isolation, memory, CPU and mobile HTTPS. DS1513+ with legacy kernel, Docker 20.10.3, AUFS and an Atom without SSE4/AVX remains unverified. For DSM 6 or unsupported SPK privileges, see the manual route and [legacy image transfer](INSTALL-RC1.md#legacy-nas-image-transfer).

## Manual Docker alternative

**Optional LAN discovery (development):** a separate, temporary host utility is documented in [Local HTTPS](LOCAL-HTTPS.md). It requires compatible host Python/zeroconf; manual address entry works without it. No main-container changes or physical validation. **FR :** utilitaire facultatif côté hôte, hors conteneur, décrit dans [HTTPS local](LOCAL-HTTPS.md) ; saisie manuelle en l'absence de compatibilité.

[Installation overview](INSTALL.md) · [Home](../README.md)

## English

You need an Intel/AMD x86-64 Synology model that supports Container Manager (or the older Docker package) and a private HTTPS endpoint. The ready-made image avoids building anything on the NAS.

### Import the image and use a project

1. [Verify the exact test kit](INSTALL-RC1.md) before extraction.
2. In DSM, open Package Center and check that Container Manager is available for your model. Install it if appropriate on your **test NAS**.
3. In **Container Manager → Image → Action → Import → Add from file**, select the extracted **kidontrack-v0.9RC1-amd64.tar**. This is a Docker image, not a container settings export. The resulting tag should be **kidontrack:0.9.0-rc1**.
4. Copy docker-compose.yml and .env.example into a new private project folder. Copy the example to .env and set MYROUTINE_ORIGIN to your actual private HTTPS address. Create a new data folder, writable only by container UID/GID 10001. In a terminal, from that folder: `sudo chown 10001:10001 data && sudo chmod 700 data`. Do not change permissions of existing folders.
5. In **Project → Create**, choose the project folder and supplied Compose file. If your DSM version does not read the .env file, use the terminal route below. Keep the loopback binding and secure cookies. Confirm the local image is selected; do not pull an unverified image from a public registry.
6. Arrange your private HTTPS reverse proxy or private VPN HTTPS endpoint to the local backend on port 8088. Configure the parent account from the NAS terminal once the container runs:

```bash
sudo docker exec -it kidontrack python -m kidontrack.cli init-admin --username admin --name Parent
```

7. Open the private HTTPS address, sign in, and invite the children.

**Terminal alternative:** if Compose is available, copy the extracted kit to a fresh folder and run `sudo bash setup.sh` there after arranging HTTPS. No GUI import is needed; see the [Docker guide](INSTALL-DOCKER.md). Older DSM Docker packages may not have the Project interface. DS1513+ physical compatibility is still pending.

## Français

Il faut un NAS Synology Intel/AMD x86-64 compatible Container Manager (ou l'ancien paquet Docker) et un accès HTTPS privé.

1. [Vérifiez le kit d’essai correspondant au commit](INSTALL-RC1.md) avant extraction.
2. Vérifier la disponibilité de Container Manager dans le Centre de paquets de DSM sur le NAS de test.
3. Dans **Container Manager → Image → Action → Importer → Ajouter depuis un fichier**, sélectionner **kidontrack-v0.9RC1-amd64.tar**. Il s'agit d'une image Docker, pas d'un export de paramètres de conteneur. Vérifier le nom **kidontrack:0.9.0-rc1**.
4. Copier docker-compose.yml et .env.example dans un nouveau dossier de projet privé. Copier l'exemple en .env et renseigner l'adresse HTTPS privée exacte dans MYROUTINE_ORIGIN. Créer un dossier data neuf, accessible à l'UID/GID 10001 du conteneur. Depuis le dossier du projet, en terminal : `sudo chown 10001:10001 data && sudo chmod 700 data`. Ne pas modifier les permissions d'un dossier existant.
5. Dans **Projet → Créer**, sélectionner le dossier et le fichier Compose fourni. Si DSM ne lit pas le fichier .env, utiliser plutôt la procédure en terminal. Conserver l'écoute locale et les cookies sécurisés. Utiliser l'image locale importée.
6. Préparer un proxy HTTPS privé ou un accès HTTPS via VPN vers le port local 8088. Depuis le terminal NAS, lorsque le conteneur est démarré :

```bash
sudo docker exec -it kidontrack python -m kidontrack.cli init-admin --username admin --name Parent
```

7. Ouvrir l'adresse HTTPS privée, se connecter et inviter les enfants.

**Alternative en terminal :** si Compose est disponible, copier le kit dans un dossier neuf, configurer HTTPS puis lancer `sudo bash setup.sh`. Le guide [Docker](INSTALL-DOCKER.md#français) explique la suite. Les anciens paquets Docker DSM peuvent ne pas proposer l'interface Projet. Le DS1513+ reste à valider physiquement.

Official references: [Synology — Images](https://kb.synology.com/en-global/DSM/help/ContainerManager/docker_image?version=7), [Synology — Projects](https://kb.synology.com/en-global/DSM/help/ContainerManager/docker_project). Menu labels vary with DSM and language. The manual route above is separate from the DSM package.

[Advanced installation and updates](INSTALL-RC1.md)
