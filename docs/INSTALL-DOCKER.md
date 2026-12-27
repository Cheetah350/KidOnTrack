# Docker — ready-made RC1 installation kit

## Assistant Debian et Ubuntu · Debian and Ubuntu installer

Voir [l’assistant de configuration FR/EN](INSTALL-LINUX.md) pour les paquets .deb AMD64 et ARM64 de test, y compris Raspberry Pi OS 64 bits. Docker Engine système 28+ est requis pour cet assistant. Le mode terminal fonctionne sans bureau. Les paquets ne sont pas annoncés comme disponibles. La procédure ZIP ci-dessous reste distincte.

See the [desktop and terminal setup guide](INSTALL-LINUX.md) for the candidate AMD64 and ARM64 Debian packages, including Raspberry Pi OS 64-bit. This route requires system Docker Engine 28+. Test packages remain subject to authentication and physical acceptance. The ZIP route below is separate.


**Optional LAN discovery (development):** a separate, temporary host utility is documented in [Local HTTPS](LOCAL-HTTPS.md). It requires compatible host Python/zeroconf; manual address entry works without it. No main-container changes or physical validation. **FR :** utilitaire facultatif côté hôte, hors conteneur, décrit dans [HTTPS local](LOCAL-HTTPS.md) ; saisie manuelle en l'absence de compatibilité.

[Installation overview](INSTALL.md) · [Home](../README.md)

## English

For a fresh, separate test installation on a compatible AMD64 Linux machine with Docker and Compose installed.

1. [Download the kit](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip) and extract it on the machine that will host KidOnTrack.
2. Arrange a private HTTPS reverse proxy or private VPN HTTPS endpoint forwarding to 127.0.0.1:8088 on the same host. Use a valid, trusted certificate and restrict access to your family. Do not expose the backend directly.
3. In the extracted directory, run:

```bash
sudo bash setup.sh
```

Enter the exact HTTPS origin (for example, https://kidontrack.example.net — replace with your actual address), then choose the first administrator password. The helper verifies the checksums, loads the image, prepares a fresh local data directory, initializes the parent account and starts the service. It refuses to overwrite an existing data folder, .env or KidOnTrack container.

4. Open your actual private HTTPS address. Sign in as admin with your chosen password. Create children and invitations from the parent interface.

The helper does not configure your router, proxy or VPN. If something fails, preserve the data folder and follow [manual installation](INSTALL-RC1.md); don't rerun against an existing installation. For updates, use the migration/rollback guide.

## Français

Pour une nouvelle installation de test sur une machine Linux AMD64 compatible disposant de Docker et Compose.

1. [Télécharger le kit](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip) et le décompresser sur la machine qui hébergera KidOnTrack.
2. Préparer un proxy HTTPS privé ou un accès HTTPS via VPN redirigeant vers 127.0.0.1:8088 sur la même machine, avec certificat de confiance et accès limité à la famille. Ne pas exposer directement le serveur.
3. Depuis le dossier décompressé, exécuter :

```bash
sudo bash setup.sh
```

Saisir l'adresse HTTPS exacte, puis choisir le mot de passe du premier parent. L'assistant vérifie les empreintes, importe l'image, prépare un dossier de données neuf, crée le compte parent et démarre l'application. Il refuse d'écraser un dossier data, un fichier .env ou un conteneur KidOnTrack existant.

4. Ouvrir votre adresse HTTPS privée. Se connecter avec admin et le mot de passe choisi. Créer les comptes enfants et leurs invitations.

L'assistant ne modifie ni routeur, ni proxy, ni VPN. En cas d'échec, conserver les données et consulter le [guide manuel](INSTALL-RC1.md). Pour une mise à jour, suivre le guide de migration et de retour arrière.

[Docker: load a saved image](https://docs.docker.com/reference/cli/docker/image/load/) · [Advanced instructions](INSTALL-RC1.md)
