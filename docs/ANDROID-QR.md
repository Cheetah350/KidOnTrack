# Connecter Android au serveur familial

Utilisez l’application KidOnTrack avec interface signée et le Wi-Fi de la maison. Le serveur doit être accessible à son adresse IPv4 privée en HTTPS. Aucune installation de certificat Android n’est nécessaire.

1. Pour le premier parent, affichez la carte de connexion fournie par le serveur. Pour un enfant, créez une invitation dans **Appareils** depuis le compte parent.
2. Sur un appareil non associé, choisissez **Scanner un QR code**. L’autorisation de la caméra est demandée à ce moment seulement. Cadrez le code entier. En cas de refus, ou sur le même appareil, copiez le texte complet fourni avec le QR puis choisissez **Coller le texte du QR code**. Effacez ensuite le texte de l’invitation du presse-papiers.
3. Vérifiez avec le parent l’adresse et l’empreinte SHA-256 depuis la carte d’origine. Refusez toute source inconnue. Appuyez sur **Valider et se connecter** uniquement si les deux correspondent.
4. Le premier parent choisit la première installation, saisit le code de configuration séparé puis se connecte. Une invitation ouvre l’association de l’enfant. La carte du serveur seule ne donne accès à aucun compte.

En cas d’erreur, vérifiez le Wi-Fi, l’heure, l’adresse et l’empreinte. Une nouvelle adresse ou autorité exige une nouvelle association. Synchronisez d’abord les changements, puis choisissez **Paramètres de l’appareil → Oublier le serveur**. Cela supprime la confiance, la session et les données locales. L’inscription manuelle par certificat PEM reste limitée aux noms exacts en .local ou .home.arpa.

## Contrôles techniques

- Décodage ZXing Core 3.5.3 sur l’appareil, sans enregistrement des images. Lecture du texte du presse-papiers uniquement sur demande. Aucun accès réseau pour lire le QR ou afficher la confirmation.
- Format ASCII KOT1 avec origine HTTPS canonique RFC 1918 et port explicite de 1024 à 65535. Autorité DER publique autosignée P-256, chemin de longueur zéro et contrainte critique sur une seule IPv4. La validation TLS de la plateforme est complétée par la vérification de la signature directe du certificat serveur et de son adresse IP dans le SAN. Aucun changement de confiance global.
- Après accord, contrôle de santé sans invitation ni redirection. Seuls l’origine, le certificat public et son empreinte sont conservés pour cette association. L’invitation est transmise par fragment à l’interface signée. Le transport privé applique les règles existantes aux requêtes d’installation.
- Contrôles reproductibles avec un JDK 17 et les dépendances Python du projet via `python tests/native_private_ca_contract.py`. Avec le SDK Android, lancer `gradle :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest` dans `mobile/android`.
- Recette physique en attente sur Android 8 et version récente. Vérifier la lisibilité et la mise au point, les quatre orientations, le refus de permission, le collage, l’annulation sans confiance enregistrée, le retour en arrière-plan, les deux parcours de connexion, la réouverture hors ligne et l’oubli. Ne pas archiver de capture contenant une invitation.
