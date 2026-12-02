# Synology — install KidOnTrack

**Optional LAN discovery (development):** a separate, temporary host utility is documented in [Local HTTPS](LOCAL-HTTPS.md). It requires compatible host Python/zeroconf; manual address entry works without it. No main-container changes or physical validation. **FR :** utilitaire facultatif côté hôte, hors conteneur, décrit dans [HTTPS local](LOCAL-HTTPS.md) ; saisie manuelle en l'absence de compatibilité.

[Installation overview](INSTALL.md) · [Home](../README.md)

## English

You need an Intel/AMD x86-64 Synology model that supports Container Manager (or the older Docker package) and a private HTTPS endpoint. The ready-made image avoids building anything on the NAS.

### Import the image and use a project

1. [Download and extract the RC1 kit](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip).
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

1. [Télécharger et décompresser le kit RC1](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip).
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

Official references: [Synology — Images](https://kb.synology.com/en-global/DSM/help/ContainerManager/docker_image?version=7), [Synology — Projects](https://kb.synology.com/en-global/DSM/help/ContainerManager/docker_project). Menu labels vary with DSM and language. This is a container installation, not an SPK package.

[Advanced installation and updates](INSTALL-RC1.md)
