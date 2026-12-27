# KidOnTrack sur Synology

## Installation guidée pour les familles

**Recette uniquement.** Le paquet de développement `.spk` vise DSM 7 sur processeur Intel ou AMD 64 bits. Il n’est pas signé. Il n’a pas encore été essayé sur un NAS physique. Les essais utilisent exclusivement des données fictives. Les étapes ci-dessous ne constituent pas une autorisation d’installation en production.

**Téléchargement de test.** Connecte-toi à GitHub, ouvre [KidOnTrack checks](https://github.com/Cheetah350/KidOnTrack/actions/workflows/ci.yml) et sélectionne l’exécution réussie du commit RC1 à tester. Dans **Artifacts**, télécharge `kidontrack-rc1-synology-dsm7-x64-build2-test` sous sept jours. Extrais le ZIP sur ton ordinateur. Vérifie le SHA-256 du fichier `.spk` avec `SHA256SUMS`. Cette somme détecte une erreur de transfert et ne remplace pas une signature. Dans DSM, sélectionne uniquement le fichier `.spk`.

**Si DSM affiche « runs with root privileges »**, ferme l’assistant du premier paquet. Si le refus est apparu dès le choix du fichier, il n’y a rien à désinstaller. Vérifie que le nouveau fichier s’appelle `KidOnTrack-RC1-DSM7-x64-build2-test.spk` (version `0.9.0-2`). Il utilise le compte limité créé par DSM et fonctionne sans Docker. Si DSM refuse encore les droits ou la signature, arrête l’essai et garde les protections activées.

1. Demande à la personne qui gère ton NAS de préparer une adresse HTTPS privée avec un certificat reconnu sur tous les appareils. Dans DSM 7, le proxy inversé se trouve généralement sous **Panneau de configuration → Portail de connexion → Avancé → Proxy inversé**. La source est l’adresse HTTPS privée. La destination est **HTTP** sur **127.0.0.1**, port **8088**. Conserve le nom d’hôte et le port d’origine. N’ouvre aucun port sur Internet. Si le port local est déjà utilisé, laisse le service existant en place et suspends cet essai.
2. Sur un NAS de test autorisé, vérifie la provenance et l’empreinte du paquet avant de l’ouvrir dans **Centre de paquets → Installation manuelle**.
3. Pour une nouvelle famille, laisse la case de reprise décochée. Saisis l’adresse HTTPS exacte en minuscules, sans barre finale, chemin ni port 443 explicite. Choisis avec un gestionnaire de mots de passe un **code temporaire unique** de 20 à 128 caractères ASCII imprimables, sans espace. Confirme-le. Utilise un code différent du mot de passe du NAS et de ton futur mot de passe parent.
4. Démarre KidOnTrack dans le Centre de paquets. Dans les 24 heures suivant la création du code, ouvre ton adresse privée suivie de `/#setup` ou choisis **Première installation**. Saisis le code dans le formulaire et crée le premier compte parent. Ne mets jamais le code dans une adresse ou une capture.
5. Connecte-toi avec ton nouveau compte. Ouvre **Configurer ma famille**. Ajoute un enfant fictif et une tâche. Vérifie que cette tâche est toujours là après arrêt et redémarrage du paquet. Pour associer un appareil, utilise le lien ou le QR à usage unique depuis **Appareils**.

**Avant une mise à jour ou une désinstallation**, exporte une sauvegarde et vérifie-la hors du NAS. DSM peut effacer les données du paquet à la désinstallation. La case de reprise fonctionne uniquement si DSM a conservé les données du paquet natif avec les mêmes droits, sur le même volume et avec la même adresse. Le code saisi en reprise est ignoré. Une installation Docker reste indépendante. En cas de doute, n’initialise pas une seconde famille.

## Guided installation for families

**Test use only.** The unsigned development SPK targets DSM 7 on Intel/AMD x86-64. Physical acceptance is pending. Use a disposable NAS and synthetic data.

**Test download.** Sign in to GitHub and open the successful [KidOnTrack checks](https://github.com/Cheetah350/KidOnTrack/actions/workflows/ci.yml) run for the RC1 commit under test. Under **Artifacts**, download `kidontrack-rc1-synology-dsm7-x64-build2-test` within seven days. Extract the ZIP on your computer. Compare the SPK digest with `SHA256SUMS` to detect transfer errors. This does not establish signing trust. Select only the `.spk` in DSM.

1. Use build 2 (`0.9.0-2`) if DSM rejected build 1 for requesting root. The new package uses a dedicated DSM account and needs no Docker. Have the administrator prepare a private, trusted HTTPS reverse proxy. Forward the original Host to the free local endpoint `127.0.0.1:8088`. Keep WAN ports closed.
2. Verify provenance and package hash independently, then use **Package Center → Manual Install**. Stop if DSM rejects the package or privileges. Keep all DSM protections enabled.
3. Leave reuse unchecked for a new family. Enter the exact lowercase HTTPS address without a path, trailing slash or explicit port 443. Generate and confirm a unique 20–128 character printable ASCII code without spaces. Keep it separate from NAS and parent passwords.
4. Start KidOnTrack. Within 24 hours open the private address followed by `/#setup`. Enter the code in the form, create the first parent account and sign in. Never put the code in the URL. Use family setup to create a test child and task, restart the package and verify the task. Pair a child device using a one-time invitation.
5. Export and verify an off-device backup before upgrading or removing the package. DSM can delete package data during removal. Only if the native data was retained, use the same volume and origin and explicitly select reuse. The wizard’s new code is ignored. Existing accounts remain unchanged.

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
  --kit-sha256 "$APPROVED_KIT_SHA256" --build 2 --output "$OUT/KidOnTrack-dev.spk"
python3 -m pytest -q tests/test_synology_spk.py tests/test_first_installation.py
```

Use a new output file. Increment the DSM build number for an upgrade. To verify reproducibility, build twice to different filenames with identical inputs and toolchain, then compare the reported hashes. The Linux kit validator checks the image identity, exact revision and kit contents. At build time, the SPK builder extracts the server, interpreter, libraries, certificates and time zone data from this AMD64 image. It includes the source archive, notices, license records and checksums. No container engine or system Python is needed on the NAS.

The AMD64 acceptance job runs the packaged scripts and interpreter under an unprivileged user in read-only, network-isolated Linux with a 256 MiB Docker limit. It tests enrollment, restart and migration with synthetic data. This limit applies to the test environment only. Before distribution, qualify real Package Center acceptance and signing, wizard fields and confidentiality, filesystem ACLs, NAS reboot, low-space and interrupted upgrades, restore, LAN isolation, memory, CPU and mobile HTTPS. DS1513+ with legacy kernel, Docker 20.10.3, AUFS and an Atom without SSE4/AVX remains unverified. For DSM 6 or unsupported SPK privileges, see the manual route and [legacy image transfer](INSTALL-RC1.md#legacy-nas-image-transfer).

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
