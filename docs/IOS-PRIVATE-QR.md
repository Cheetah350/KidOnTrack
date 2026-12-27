# iPhone et iPad · Connexion privée RC1

Cette procédure concerne le client natif avec interface signée. La validation sur appareil Apple et la distribution restent en attente. Safari et l’application web conservent leurs propres réglages HTTPS.

## Premier accès

1. Sur le Wi-Fi familial, ouvrez la carte de connexion fournie par le serveur vérifié. Pour un enfant, créez son invitation personnelle depuis **Appareils** sur le compte parent.
2. Sur l’écran d’accueil de KidOnTrack, choisissez **Scanner un QR code**. La caméra est facultative. Pour utiliser un seul appareil, choisissez **Texte du QR code**, collez le texte complet puis **Vérifier le QR code**. Gardez les invitations confidentielles.
3. Vérifiez la provenance du code, l’adresse HTTPS et, pour une autorité privée, l’empreinte SHA-256 affichée. Comparez-la avec celle fournie directement par le serveur de confiance. En cas de doute, fermez la fenêtre. Un QR code reçu d’un inconnu peut désigner son propre serveur.
4. Appuyez sur **Se connecter**. Avec la carte du serveur, choisissez **Première installation** si elle est disponible et suivez les indications du serveur, ou utilisez votre compte. Avec une invitation personnelle, vérifiez l’appareil puis confirmez l’association à usage unique.

L’autorité privée est limitée à l’application et à cette adresse, port compris. Aucun profil de confiance système à installer. En cas de refus, vérifiez l’heure, l’adresse et l’identité du serveur. Un renouvellement du certificat serveur pour la même autorité et la même adresse est pris en charge. Un changement d’autorité ou d’adresse nécessite une nouvelle vérification. Synchronisez d’abord les changements hors ligne. **Oublier le serveur** efface la session, les données locales et l’autorité enregistrée. Les modifications non synchronisées peuvent être perdues.

## Acceptance checks

Run `PYTHONPATH=. python tests/ios_private_ca.py` on macOS with the project requirements installed. It creates two disposable server identities using the real provisioning code. It checks QR grammar, DER constraints, signatures, IP SAN, SSL chain, origin and leaf rotation. It makes no network connections and does not change the Keychain. A Linux Swift build covers only the portable grammar and DER checks.

On a dedicated test device, use synthetic accounts and a private test LAN.

- Test manual entry with camera access denied, scan in portrait and landscape, cancel before confirmation, and confirm no health request before consent.
- Verify the signed app reaches first setup and login. Pair a child, reject reuse, relaunch offline, synchronize, revoke, and verify isolation. Capture no QR codes, setup codes or account data in test evidence.
- Check authenticated API reads and writes, backup download and final authorization. Refuse redirects, wrong IP or port, wrong or expired chain, changed authority, and missing private Keychain data. Verify that even an otherwise system-trusted replacement is refused.
- Verify **Forget server** removes the private association and local data. Recheck a normal system-trusted HTTPS connection separately. The app must leave system trust unchanged.
