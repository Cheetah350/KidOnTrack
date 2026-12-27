# Raspberry Pi — KidOnTrack server (RC1 update)

## Assistant Debian et Ubuntu · Debian and Ubuntu installer

Voir [l’assistant de configuration FR/EN](INSTALL-LINUX.md) pour les paquets .deb AMD64 et ARM64 de test, y compris Raspberry Pi OS 64 bits. Docker Engine système 28+ est requis pour cet assistant. Le mode terminal fonctionne sans bureau. Les paquets ne sont pas annoncés comme disponibles. La procédure ZIP ci-dessous reste distincte.

See the [desktop and terminal setup guide](INSTALL-LINUX.md) for the candidate AMD64 and ARM64 Debian packages, including Raspberry Pi OS 64-bit. This route requires system Docker Engine 28+. Test packages remain subject to authentication and physical acceptance. The ZIP route below is separate.


**Optional LAN discovery (development):** a separate, temporary host utility is documented in [Local HTTPS](LOCAL-HTTPS.md). It requires compatible host Python/zeroconf; manual address entry works without it. No main-container changes or physical validation. **FR :** utilitaire facultatif côté hôte, hors conteneur, décrit dans [HTTPS local](LOCAL-HTTPS.md) ; saisie manuelle en l'absence de compatibilité.

[English home](../README.md) · [Accueil français](../README.fr.md) · [Installation](INSTALL.md)

## English

A Raspberry Pi 4 or 5 with 2 GB RAM or more is a good starting point for a family server. A Pi 3 with 64-bit OS is a possible lower-end target, not a certified device. Use Raspberry Pi OS Lite **64-bit**, Ethernet where possible, and preferably a USB SSD for the database and backups. No screen needs to remain attached.

RC1's available archive is AMD64 and cannot run natively on the Pi. The RC1 update targets an ARM64 container with the same lightweight one-worker SQLite design. A dedicated native ARM64 CI run and physical Pi tests are required before promising compatibility. No 32-bit ARM package is planned at this stage.

1. Install [Raspberry Pi OS Lite 64-bit](https://www.raspberrypi.com/software/operating-systems/) with Raspberry Pi Imager.
2. Install Docker Engine and Compose using [Docker's Debian arm64 instructions](https://docs.docker.com/engine/install/debian/), as recommended in [Docker's Raspberry Pi guidance](https://docs.docker.com/engine/install/raspberry-pi-os/).
3. Use the ARM64 RC1 update test kit after CI passes. The intended process is the same as the AMD64 kit: extract, run the fresh-install helper, choose your private HTTPS address and parent password.
4. Configure private HTTPS (for example via a trusted private reverse proxy/VPN) and open the address on your family's devices.

For contributors, the release/v0.9RC1 branch includes native ARM64 build/acceptance preparation. No package is declared available until its build and tests pass. Do not use the AMD64 image under emulation on a Pi for everyday service.

## Français

Un Raspberry Pi 4 ou 5 avec au moins 2 Go de RAM constitue une bonne cible pour héberger l'application familiale. Le Pi 3 en 64 bits est une cible potentielle à tester. Choisir Raspberry Pi OS Lite **64 bits**, Ethernet de préférence et un SSD USB pour les données et sauvegardes. Aucun écran n'est nécessaire en permanence.

L'archive RC1 disponible est AMD64 : elle ne fonctionne pas nativement sur le Pi. La mise à jour RC1 prévoit un conteneur ARM64, léger et avec une seule base SQLite locale. Un test CI ARM64 et une validation physique restent nécessaires. Pas de paquet 32 bits prévu à ce stade.

1. Installer [Raspberry Pi OS Lite 64 bits](https://www.raspberrypi.com/software/operating-systems/) avec Raspberry Pi Imager.
2. Installer Docker et Compose en suivant [la procédure Debian arm64](https://docs.docker.com/engine/install/debian/), recommandée par Docker pour les Pi 64 bits.
3. Utiliser le kit de test ARM64 de la mise à jour RC1 après validation CI : décompresser, lancer l'assistant, choisir l'adresse HTTPS privée et le mot de passe parent.
4. Préparer l'accès HTTPS privé (proxy de confiance ou VPN) et ouvrir cette adresse sur les appareils de la famille.

Les tests réels sur Raspberry Pi restent à faire. Ne pas utiliser l'image AMD64 émulée comme serveur quotidien.

[Technical reference](TECHNICAL-OVERVIEW.md)

## Developer / RC1 update test kit

On `release/v0.9RC1`, native ARM64 CI builds the image and packages the first-time setup workflow adapted to detect the host architecture. For controlled CI testing only, obtain the artifact from a successful [RC1 hosting workflow](https://github.com/Cheetah350/KidOnTrack/actions/workflows/rc1-hosting.yml) for the exact commit only. It is a test kit, not the original published RC1 package. For a distribution kit [verify its detached signature before extraction](INSTALL-RC1.md). Extract the authenticated kit to a new directory and use `sudo bash setup.sh` after preparing private HTTPS; the installer refuses incorrect architecture and existing data. The original AMD64 release archive remains unchanged. Physical Pi acceptance remains pending.
