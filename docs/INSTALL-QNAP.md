# QNAP — install KidOnTrack

**Optional LAN discovery (development):** a separate, temporary host utility is documented in [Local HTTPS](LOCAL-HTTPS.md). It requires compatible host Python/zeroconf; manual address entry works without it. No main-container changes or physical validation. **FR :** utilitaire facultatif côté hôte, hors conteneur, décrit dans [HTTPS local](LOCAL-HTTPS.md) ; saisie manuelle en l'absence de compatibilité.

[Installation overview](INSTALL.md) · [Home](../README.md)

## English

You need a compatible QNAP Intel/AMD x86-64 NAS with Container Station, plus private HTTPS access. This kit is not a QPKG package.

1. [Download and extract the RC1 kit](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip).
2. Open **App Center → Container Station**. Under **Images → Import**, choose the extracted **kidontrack-v0.9RC1-amd64.tar** and confirm the image tag **kidontrack:0.9.0-rc1**. If the UI rejects the Docker archive, use `sudo docker load -i kidontrack-v0.9RC1-amd64.tar` in an authorized terminal.
3. Place the supplied Compose file in a fresh private project directory. Make a data folder writable by UID/GID 10001 (`sudo chown 10001:10001 data && sudo chmod 700 data` from the directory). Copy .env.example to .env and set the exact private HTTPS origin.
4. In Container Station, **Applications → Create** uses Compose YAML. The GUI may resolve relative paths and environment variables differently from Compose on a terminal. If you cannot choose the correct working directory and .env, use the [Docker terminal helper](INSTALL-DOCKER.md) instead. If using the GUI, set the bind mount to the absolute path of the new private data folder and supply the exact origin in the service environment. Retain all other settings including the local-only port and secure cookies. Use the existing imported image.
5. Set up private HTTPS forwarding to local port 8088; initialize the first parent from an authorized terminal after starting the container:

```bash
sudo docker exec -it kidontrack python -m kidontrack.cli init-admin --username admin --name Parent
```

6. Sign in from the private HTTPS address, create the children and send invitations.

For a fresh installation with Compose available, the alternative is to copy the extracted kit into a new folder and run `sudo bash setup.sh` after configuring private HTTPS. The helper loads the image itself. The QNAP-specific UI procedure has not yet been tested on physical hardware.

## Français

Il faut un NAS QNAP Intel/AMD x86-64 compatible Container Station et un accès HTTPS privé. Le kit n'est pas un paquet QPKG.

1. [Télécharger et décompresser le kit RC1](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip).
2. Ouvrir **App Center → Container Station**, puis **Images → Importer**. Sélectionner **kidontrack-v0.9RC1-amd64.tar** et vérifier le tag **kidontrack:0.9.0-rc1**. Si l'interface refuse l'archive, utiliser `sudo docker load -i kidontrack-v0.9RC1-amd64.tar` dans un terminal autorisé.
3. Placer le fichier Compose dans un dossier de projet privé neuf. Créer data, accessible à l'UID/GID 10001 (`sudo chown 10001:10001 data && sudo chmod 700 data` depuis le dossier). Copier .env.example en .env et renseigner l'adresse HTTPS privée exacte.
4. Dans Container Station, **Applications → Créer** permet d'utiliser le YAML Compose. L'interface peut interpréter différemment les chemins et variables ; si le dossier de travail et le .env ne peuvent pas être sélectionnés, utiliser plutôt [l'assistant en terminal](INSTALL-DOCKER.md#français). Avec l'interface, remplacer le chemin relatif du dossier data par son chemin absolu et renseigner l'origine exacte dans l'environnement du service, en conservant les autres réglages (port local, cookies sécurisés).
5. Configurer l'accès HTTPS privé vers le port local 8088. Après démarrage, créer le premier parent depuis un terminal autorisé :

```bash
sudo docker exec -it kidontrack python -m kidontrack.cli init-admin --username admin --name Parent
```

6. Ouvrir l'adresse HTTPS privée, se connecter, créer les enfants et envoyer leurs invitations.

**Alternative :** si Compose est disponible, copier le kit dans un dossier neuf et lancer `sudo bash setup.sh` après configuration HTTPS. L'image est importée automatiquement. La procédure graphique QNAP reste à valider physiquement.

[Official QNAP Container Station 3 guide](https://www.qnap.com/en/how-to/tutorial/article/how-to-use-container-station-3) · [Guide officiel en français](https://www.qnap.com/fr-fr/how-to/tutorial/article/comment-utiliser-container-station-3) · [Advanced installation and updates](INSTALL-RC1.md)
