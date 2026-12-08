# Getting started / Installer KidOnTrack

[English home](../README.md) · [Accueil français](../README.fr.md)

## English

**RC1 is in preparation.** The following procedure describes an AMD64 development kit. Use only synthetic data until the exact release package and platform have passed acceptance; the final public packages are not approved yet.

KidOnTrack is a family app you host on your own compatible computer or NAS. The installation kit contains an already-built AMD64 Docker image, configuration and a first-time setup helper. You do not need to install Python or Node.js or build the application.

1. [Download the installation kit](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip) and extract it.
2. Follow the [Synology](INSTALL-SYNOLOGY.md), [QNAP](INSTALL-QNAP.md) or [Docker](INSTALL-DOCKER.md) guide.
3. Create your parent account and open the private HTTPS address on your family's devices.

The kit requires a compatible Linux x86-64/AMD64 host with Docker and Compose. ARM models are not covered. It is not a native SPK or QPKG app-store package: private HTTPS and the first administrator still need setup. Older NAS hardware must be validated on the device.

### On iPhone and iPad (RC1 target)

Use Safari to open the trusted private HTTPS address, then Share → Add to Home Screen. Open the installed PWA and complete association there, not only in the browser tab. Complete initial synchronization online before relying on cached planning. Storage, Web Push permissions and background delivery must be validated on the actual device. The native iOS app and widgets are planned for RC2; no App Store installation is needed for the PWA.

### Other local server options

[Raspberry Pi (ARM64)](INSTALL-PI.md). Final ARM64 and Windows installation packages await acceptance.

## Français

**RC1 est en préparation.** La procédure ci-dessous décrit un kit de développement AMD64. Utilisez uniquement des données fictives jusqu'à la validation du paquet exact et de la plateforme ; les paquets publics définitifs ne sont pas encore approuvés.

KidOnTrack est une application familiale à héberger sur un ordinateur ou NAS compatible. Le kit inclut l'image Docker AMD64 déjà construite, la configuration et un assistant d'installation. Inutile d'installer Python ou Node.js ou de compiler l'application.

1. [Télécharger le kit](https://github.com/Cheetah350/KidOnTrack/releases/download/v0.9RC1/KidOnTrack-v0.9RC1-install-amd64.zip) et le décompresser.
2. Suivre le guide [Synology](INSTALL-SYNOLOGY.md#français), [QNAP](INSTALL-QNAP.md#français) ou [Docker](INSTALL-DOCKER.md#français).
3. Créer le compte parent et ouvrir l'adresse HTTPS privée sur les appareils de la famille.

Le kit nécessite un système Linux x86-64/AMD64 compatible avec Docker et Compose. Les modèles ARM ne sont pas couverts. Ce n'est pas un paquet natif SPK ou QPKG ; il reste à configurer HTTPS privé et le premier compte. Les anciens NAS doivent être validés physiquement.

### Sur iPhone et iPad (objectif RC1)

Dans Safari, ouvrez l'adresse HTTPS privée de confiance, puis Partager → Ajouter à l'écran d'accueil. Ouvrez la PWA installée et terminez l'association dans celle-ci, pas uniquement dans l'onglet du navigateur. Effectuez la première synchronisation en ligne avant d'utiliser le planning hors connexion. Le stockage, les autorisations Web Push et la livraison en arrière-plan doivent être validés sur l'appareil réel. L'application native iOS et ses widgets sont prévus pour RC2 ; aucun téléchargement App Store n'est requis pour la PWA.

### Autres serveurs locaux

[Raspberry Pi ARM64](INSTALL-PI.md#français). Les paquets définitifs ARM64 et Windows attendent leur validation.

[Advanced installation, migration and rollback](INSTALL-RC1.md) · [Technical overview](TECHNICAL-OVERVIEW.md)

[Local HTTPS / HTTPS local — Windows development guide](LOCAL-HTTPS.md)
