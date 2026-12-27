# Getting started · Installer KidOnTrack

[English home](../README.md) · [Accueil français](../README.fr.md) · [Guide en français](#français)

## English

**Testing only.** These guides describe the new installers under evaluation. Wait for a verified release before entering family information. Use fictional names and tasks for trials.

### Which device stays at home?

Choose one computer to hold your family’s schedule. You’ll need it running whenever you sign in, change settings or sync. If someone has set it up already, ask them for an invitation and skip to [Add a device](#add-a-device).

| I have… | Where to start |
|---|---|
| A Windows PC | [Windows setup](INSTALL-WINDOWS.md#first-family-pc) · Choose **Server and client** for your first PC, or **Client only** to join. |
| A Synology NAS | [Synology Package Center](INSTALL-SYNOLOGY.md#guided-installation-for-families) · For a fresh installation, DSM 7 x64 sets up private HTTPS and a QR connection card. |
| A Linux computer or Raspberry Pi | [Debian, Ubuntu or Raspberry Pi OS](INSTALL-LINUX.md#english) · Open **KidOnTrack** after installing the package. |
| Another Docker host or QNAP | [Docker](INSTALL-DOCKER.md) · [QNAP](INSTALL-QNAP.md) · Ask the person managing the server to prepare the installation. |

### Create a parent account

On Windows, create the account in **KidOnTrack Server** and sign in. With guided setup on Linux, Synology or Docker, open the secure address shown by the installer and choose **First setup**. On a PC set up for local use only, use the address on that computer.

<img align="right" width="220" src="screenshots/install/parent-en.png" alt="The first parent form asks for a temporary code, name, username and password">

1. Enter the one-time setup code. It expires after 24 hours. If it’s lost, use the host guide above to replace it. Keep it private.
2. Enter your name and choose a username, for example *camille*. Pick a different password with at least 12 characters. Save it in your password manager.
3. Choose **Create my parent account**. Follow the family guide to add a child and a morning task. You can resume the guide later from Settings.
4. Sign in again if asked. To check the server, open **Settings → KidOnTrack status**. Use **Backup** to save a protected copy on another device.

If you already have accounts, sign in as usual. Keep existing folders if setup stops. Ask the administrator for help before starting over.

<br clear="right">

### Add a device

Connect both devices to home Wi-Fi. Use the QR scanner in the native Android or iOS test client for a compatible server. The web app remains a fallback. Only after [checking certificate trust](LOCAL-HTTPS.md), open the HTTPS address in the browser. On iOS use Safari → Share → Add to Home Screen.

In **Devices**, choose the child and generate a one-time invitation. Use the link or QR on the intended device and check the child’s name. On iPhone and iPad, complete pairing inside the installed app. A parent uses a separate parent invitation. Finish the first sync online.

**To disconnect a device**, open **Devices → Connected devices** while online. Choose **Revoke** on the correct row. Check the name and device, then confirm. The row should disappear. If no prompt opens, assume access is still active. Use a browser that already trusts the server certificate. The server blocks further requests from that session. An offline tablet may still display saved information until it reconnects.

## Français

**Essais uniquement.** Ces guides présentent les installateurs en cours de validation. Attendez la version vérifiée avant de saisir les données de vos enfants. Pour essayer, choisissez des prénoms et des tâches fictifs.

### Quel appareil reste à la maison ?

Choisissez un seul appareil pour garder le planning familial. Il doit être allumé pour vous connecter, modifier les réglages ou synchroniser les tâches. Si une personne a déjà installé KidOnTrack chez vous, demandez-lui une invitation et passez à [Ajouter un appareil](#ajouter-un-appareil).

| Vous avez… | Par où commencer |
|---|---|
| Un PC Windows | [Assistant Windows](INSTALL-WINDOWS.md) · Choisissez **Serveur et client sur ce PC** pour commencer ou **Client uniquement** pour rejoindre la famille. |
| Un NAS Synology | [Centre de paquets Synology](INSTALL-SYNOLOGY.md) · En installation neuve, le paquet DSM 7 x64 prépare HTTPS et une carte de connexion avec QR code. |
| Un ordinateur Linux ou un Raspberry Pi | [Debian, Ubuntu ou Raspberry Pi OS](INSTALL-LINUX.md) · Ouvrez **KidOnTrack** après avoir installé le paquet. |
| Un autre serveur Docker ou QNAP | [Docker](INSTALL-DOCKER.md) · [QNAP](INSTALL-QNAP.md) · Confiez la préparation à la personne qui gère le serveur. |

### Créer votre compte parent

Sur Windows, créez votre compte dans **KidOnTrack Server** puis connectez-vous. Avec l’installation guidée Linux, Synology ou Docker, ouvrez l’adresse sécurisée indiquée et choisissez **Première installation**. Pour un PC configuré en usage individuel, ouvrez l’adresse sur ce même ordinateur.

<img align="right" width="220" src="screenshots/install/parent-fr.png" alt="Le formulaire du premier parent demande un code temporaire, un nom, un identifiant et un mot de passe">

1. Saisissez le code temporaire. Il sert une seule fois et expire au bout de 24 heures. Si vous l’avez perdu, suivez le guide de votre appareil pour le remplacer. Gardez-le confidentiel.
2. Entrez votre nom et choisissez un identifiant, par exemple *camille*. Choisissez un mot de passe différent du code, avec au moins 12 caractères. Gardez-le dans votre gestionnaire de mots de passe.
3. Cliquez sur **Créer mon compte parent**. L’assistant vous accompagne pour ajouter un enfant et une tâche du matin. Vous pourrez le reprendre dans les paramètres.
4. Si l’application vous le demande, reconnectez-vous. Ouvrez **Paramètres → État de KidOnTrack** pour vérifier le serveur. La section **Sauvegarde** permet de conserver une copie à protéger sur un autre appareil.

Si vous avez déjà des comptes, connectez-vous comme d’habitude. En cas d’interruption, conservez vos dossiers et demandez de l’aide avant de recommencer.

<br clear="right">

[![État du serveur, appareils associés, espace disponible et sauvegarde dans les paramètres](screenshots/install/status-fr.png)](screenshots/install/status-fr.png)

### Ajouter un appareil

Connectez les deux appareils au Wi-Fi familial. Utilisez le lecteur QR du client natif Android ou iOS de test sur un serveur compatible. En dépannage, après [vérification du certificat](LOCAL-HTTPS.md), ouvrez l’adresse HTTPS dans le navigateur. Sur iOS, utilisez Safari puis **Partager → Sur l’écran d’accueil**.

Dans **Appareils**, sélectionnez l’enfant puis générez une invitation à usage unique. Utilisez le lien ou le QR sur l’appareil prévu. Vérifiez le prénom affiché. Sur iPhone et iPad, terminez l’association dans l’application installée. Pour un parent, utilisez l’invitation parent distincte. Laissez la première synchronisation se terminer en ligne.

**Pour déconnecter une tablette**, ouvrez **Appareils → Appareils connectés** en ligne. Touchez **Révoquer** sur la ligne voulue. Vérifiez le prénom et l’appareil, puis confirmez. La ligne doit disparaître. Si aucune confirmation ne s’ouvre, considérez que l’accès reste actif. Utilisez un navigateur qui reconnaît déjà le certificat du serveur. Le serveur bloque les nouvelles requêtes de cette session. Une tablette hors ligne peut encore afficher des informations enregistrées jusqu’à sa reconnexion.
