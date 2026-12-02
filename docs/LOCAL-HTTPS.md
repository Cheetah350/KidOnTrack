# Local HTTPS / HTTPS local

**Development guide — RC1 is not yet a validated native release.** No production use or automatic trust-store modification is authorized by this guide.

## English

### First setup on Windows

1. Choose a stable private IPv4 address, or a local DNS name you control that resolves to the selected private bind address. Loopback is suitable only when the server and client use the same machine. A LAN address must remain stable; address changes affect the browser origin and local cache.
2. Either select an existing trusted PEM certificate and matching private key, or explicitly choose **Generate local certificate**. The generated server certificate lasts 365 days; its one-use private issuer key is never written to disk. The server key is stored in the dedicated local profile. No certificate, firewall or router policy is installed or modified.
3. Review the public issuer SHA-256 fingerprint, export only the DER `trust.cer` public certificate to a new file, and transfer that certificate by an independently trusted method. Never share `server-key.pem` or the whole profile.
4. Create the first parent account. Use **Connection details** to copy the address and, for a generated identity, export its verified public issuer again. Confirm the certificate chain and the exact address on each device before trusting it. A root CA import extends system trust and is an explicit security decision, not a mere permission prompt. Root-level name constraints may not be enforced on every trust implementation.
5. Associate the parent/child using the existing invitation link or QR. The native initial preflight checks the selected HTTPS origin, with no invitation in the health request. It is not discovery of an authenticated family by itself. A wrong or unreachable address is refused; no certificate error is bypassed.

### Platform acceptance

- Windows: a same-account server on the same PC is suggested. The OS and WebView2 must trust the matching certificate. A private CA can be installed only through an operator-approved trust procedure; verify its fingerprint separately and remove it when no longer used.
- iOS/iPadOS: local network permission may be needed. Manually installed certificates are not automatically trusted for TLS; see [Apple support](https://support.apple.com/en-us/102390). Actual generated-issuer compatibility, cold-start offline operation and enrollment must be tested on devices.
- Android: applications targeting API 24+ do not automatically trust user-added CAs; see [Android network security configuration](https://developer.android.com/privacy-and-security/security-config). Generated CA support in the native client is not yet accepted. Do not select an arbitrary TLS-error override or globally enable all user CAs. Use an already trusted correctly configured endpoint for current development testing.
- PWA: secure context and certificate trust are browser/platform-specific. Do not ignore a TLS warning. Mobile native IPv6 origin support remains limited. Prefer IPv4 for current cross-platform tests.
- NAS/Docker/Pi: continue the existing private HTTPS deployment procedure. Windows-specific identity generation does not configure these hosts or their routers. No public WAN port or compulsory Internet service.

### Renewal and rollback

While the server is stopped in the tray, select **Replace TLS certificate**. Choose a valid replacement PEM certificate and matching key, or explicitly generate a replacement issuer. A replacement must match the existing origin/bind. For a new issuer, verify and establish its trust on devices before reconnecting; there is no silent trust change. The new configuration is written atomically, the previous configuration and key pair remain available, and SQLite data and client association state are not reset. To roll back, stop the server and reselect the previous still-valid certificate/key pair from the saved configuration. Removing old device trust and deleting old private keys are explicit operator tasks after recovery is no longer needed. No automatic expiry renewal is implemented; plan renewal before expiry. Concurrent CLI changes and interrupted Windows operations remain physical acceptance cases.

### Cross-device discovery gate

The current client only suggests a same-account local Windows server. A later optional LAN discovery mechanism should use standard DNS-SD/mDNS with explicit enablement, bounded discovery lifetime and user selection. Advertisements are **untrusted hints**, containing no accounts, children's data, invitations, device tokens or secrets. Do not automatically switch a previously associated origin; use the independently trusted HTTPS endpoint and explicit association. No broadcast enrollment, arbitrary network scans or new WAN listener. Docker bridge multicast and OS local-network permissions require separate acceptance. No discovery service is started by the current change.

## Français

**Guide de développement RC1 — validation sur appareils physiques en attente.**

### Installation initiale Windows

1. Choisir une adresse IPv4 privée stable ou un nom DNS local maîtrisé qui résout vers l'adresse d'écoute privée. L'adresse de boucle locale ne convient que sur le même PC.
2. Sélectionner un certificat PEM déjà approuvé et sa clé, ou choisir explicitement **Generate local certificate**. Le certificat serveur généré est valable 365 jours. La clé privée de son autorité à usage unique n'est jamais écrite sur disque ; la clé serveur est conservée dans un dossier du profil local protégé. Aucun magasin de confiance, pare-feu ou routeur n'est modifié automatiquement.
3. Vérifier l'empreinte SHA-256 de l'autorité publique et exporter uniquement `trust.cer` dans un nouveau fichier. Transférer ce certificat par un canal de confiance indépendant. Ne jamais partager `server-key.pem` ni l'ensemble du profil. L'ajout d'une autorité racine étend la confiance système : il doit rester volontaire et contrôlé. Les contraintes de nom d'une racine ne sont pas forcément appliquées par tous les systèmes.
4. Créer le premier compte parent. **Connection details** permet de copier l'adresse et de réexporter le certificat public vérifié d'une identité générée. Vérifier l'adresse exacte et la confiance du certificat sur chaque appareil.
5. Associer l'appareil par le lien ou QR existant. Avant la première association, le client natif vérifie la réponse KidOnTrack sur HTTPS, sans transmettre le fragment d'invitation dans cette requête. Ce contrôle ne prouve pas indépendamment que le serveur appartient à la famille : le choix du serveur et sa confiance restent indispensables.

### Compatibilité à valider

- Windows : proposition du serveur installé sur le même PC et sous le même compte. Le système et WebView2 doivent approuver son certificat.
- iOS/iPadOS : autoriser si nécessaire l'accès au réseau local. Un certificat installé manuellement n'est pas automatiquement approuvé pour TLS ; voir [Apple](https://support.apple.com/en-us/102390). Validation physique nécessaire.
- Android : depuis l'API 24, les applications ne font pas automatiquement confiance aux autorités ajoutées par l'utilisateur ; voir [Android](https://developer.android.com/privacy-and-security/security-config). L'acceptation d'une autorité privée générée dans le client natif reste à finaliser. Aucun contournement des erreurs TLS ni approbation globale de toutes les autorités utilisateur.
- PWA : contexte sécurisé et confiance selon le navigateur et le système. Ne pas ignorer d'erreur TLS. Privilégier IPv4 pour les tests multiplateformes actuels ; la gestion IPv6 native mobile reste limitée.
- NAS/Docker/Pi : conserver la procédure HTTPS privée existante. L'assistant Windows ne configure pas les autres serveurs. Aucun port WAN ni service Internet obligatoire.

### Renouvellement

Arrêter le serveur via son icône puis sélectionner **Replace TLS certificate**. Choisir une nouvelle paire certificat/clé valide, ou générer explicitement une nouvelle autorité. L'adresse et le port restent identiques. Si l'autorité change, vérifier et configurer sa confiance sur chaque appareil avant reconnexion. La configuration précédente est conservée avec les anciennes clés ; la base SQLite et les associations ne sont pas réinitialisées. Pour revenir en arrière, arrêter le serveur et sélectionner à nouveau la paire précédente, si encore valide. Supprimer l'ancienne confiance et les anciennes clés seulement après validation et décision de l'opérateur. Renouvellement automatique non implémenté ; anticiper l'expiration.

### Découverte LAN

La découverte inter-appareils reste à développer et tester. Les annonces DNS-SD/mDNS devront être des indications non fiables, sélectionnées explicitement et vérifiées via HTTPS de confiance, sans données personnelles, jetons, invitations ou modification automatique du serveur associé. Pas de scan arbitraire du réseau ni ouverture de port WAN. Aucun service de découverte réseau supplémentaire n'est lancé actuellement.

Voir [le suivi RC1](RC1-REMAINING-WORK.md) pour les résultats des tests isolés et les validations encore nécessaires.
