# Local HTTPS / HTTPS local

**RC1 · Parcours privilégié.** [DSM 7 x64](INSTALL-SYNOLOGY.md) prépare une identité pour une seule IPv4 privée et une carte de connexion. Les nouveaux assistants [Windows](INSTALL-WINDOWS.md) et [Linux](INSTALL-LINUX.md) proposent aussi cette carte quand on choisit une IPv4 privée stable. Sur un client natif compatible, le QR KOT1 fourni par une personne de confiance associe une origine HTTPS exacte au certificat public de cette famille, dans le stockage de l’application uniquement. Un QR d’invitation ajoute un jeton à usage unique. Le QR de démarrage ne contient aucun secret. Les anciens parcours ci-dessous restent distincts. Aucune autorisation d’ignorer une erreur TLS.

## Legacy and system-trusted Android connections

For an already system-trusted, hostname-matching HTTPS certificate, the standard app needs no private overlay. One optional approach is a real registered DNS name controlled by the owner, resolved to a private LAN address by local DNS, with an independently obtained public-CA certificate via DNS-based domain validation. No inbound WAN exposure is necessary for DNS-01; certificate issuance/renewal can require Internet and a public DNS account, and the domain may be recorded in public certificate transparency logs. Do not use a private .local/.home.arpa name for public issuance. This is optional, not a compulsory cloud dependency or automated service. Existing private certificate setup remains available. The project does not request, configure or renew these certificates, change DNS or router settings, or verify a real family server.

**FR :** l'APK standard fonctionne sans variante familiale si le nom HTTPS correspond à un certificat déjà reconnu par Android. Un nom DNS réellement maîtrisé, résolu vers une adresse privée sur le LAN, et un certificat public obtenu indépendamment par validation DNS constituent une possibilité facultative sans port WAN entrant. L'émission et le renouvellement peuvent nécessiter Internet et le nom peut apparaître dans les journaux publics de transparence. Ne pas utiliser .local/.home.arpa pour un certificat public. Aucun changement de réseau ni d'abonnement n'est imposé. Le [client avec interface signée](ANDROID-QR.md) vérifie séparément le serveur par son transport natif. La confiance de Chromium reste inchangée. Ne jamais ignorer une erreur de certificat.

References: [Android network security configuration](https://developer.android.com/privacy-and-security/security-config), [WebViewClient TLS errors](https://developer.android.com/reference/android/webkit/WebViewClient), [DNS-01 challenge](https://letsencrypt.org/docs/challenge-types/#dns-01-challenge).

Windows installer source recipes keep the server certificate and client trust profile separate from installed program files. See [INSTALL-WINDOWS.md](INSTALL-WINDOWS.md); installing or uninstalling binaries does not intentionally modify system certificate trust.

## Linux, Docker, NAS and Raspberry Pi: optional host discovery

On a compatible host that owns the LAN-facing private HTTPS endpoint, use the RC1 source checkout and an operator-prepared Python environment with the optional zeroconf dependency (same version as the Windows build requirement, subject to host compatibility). This is separate from the application container. No new package, network mode or capability is added to the main image; no internet is required to run an already prepared environment. If the optional dependency cannot be installed on a legacy host, continue using the manual address or invitation link.

Example from the source checkout:

```bash
python -m windows.lan_discovery --origin https://family.home.arpa --bind 192.168.20.2 --duration 120
```

Replace the example hostname and address with the actual private HTTPS endpoint and the IPv4 interface belonging to that host. The port, if not 443, must be included in the origin. Do not select the Docker bridge address, pass a pairing link or run as root merely to make discovery work. The DNS name must already resolve to the proper HTTPS host. The command advertises only the origin/port and protocol version, for at most 120 seconds after registration; Ctrl-C or SIGTERM requests early cleanup. The advertisement does not test the actual proxy's availability or authenticate its identity. Do not modify the router/firewall or use host networking to bypass network isolation. Confirm the chosen origin and valid certificate in the client before pairing. No actual multicast, legacy host installation or physical acceptance yet.

**FR :** sur l'hôte Linux/NAS/Pi qui possède l'interface IPv4 privée du proxy HTTPS, lancer volontairement l'utilitaire ci-dessus depuis les sources RC1, dans un environnement Python compatible disposant de zeroconf facultatif. Remplacer les exemples par le nom et l'adresse réels. Ne pas utiliser l'adresse interne du conteneur ni lancer l'outil en permanence. Arrêt après 120 secondes d'annonce, ou plus tôt sur Ctrl-C/SIGTERM. La saisie manuelle reste le repli si le NAS ne dispose pas d'un environnement compatible. Aucun changement de Docker, pare-feu, routeur ou confiance TLS; aucune garantie de livraison multicast avant les essais physiques.

## Android: optional private build / variante privée facultative

**Development only; not generic in-app enrollment.** Configure an exact local DNS name (for example `family.home.arpa`), its private address, and a matching HTTPS leaf certificate. Export the public issuer as a single DER `trust.cer`; independently verify its SHA-256 fingerprint. The build operator needs the source checkout, Python with the existing cryptography development dependency, Android SDK/Gradle and signing access. Never copy a server private key or use the shared CI for a family-specific build.

From the source checkout, with a new output directory outside it:

```bash
python scripts/android_private_ca.py \
  --host family.home.arpa \
  --certificate /path/to/verified-public-trust.cer \
  --sha256 <independently-verified-sha256> \
  --output /path/to/new-private-res
```

Then on the authorized local build machine, from `mobile/android`, run the existing signed release build with the extra Gradle property:

```bash
gradle assembleRelease -PkotPrivateTrustRes=/path/to/new-private-res \
  -PkotPrivateTrustHost=family.home.arpa \
  -PkotPrivateTrustSha256=<independently-verified-sha256> \
  -PkotPrivateTrustPython=/absolute/path/to/trusted/python
```

The example paths and hash are placeholders. The private build invokes the read-only verifier with an explicitly chosen local Python interpreter (existing cryptography development dependency). Quote shell arguments as appropriate; substitute the actual fingerprint rather than typing the placeholder angle brackets. The external directory must contain exactly the generated XML and DER certificate, with no redirects or extra files, and must remain unchanged during compilation. Ordinary builds omit all private properties. The output must not already exist. Use the existing signing procedure; do not install an unsigned release or distribute the private build. The generated XML trusts the CA only for the exact host, excluding subdomains; the platform still validates the matching leaf and chain. Rules are host-level, not port-level. Other hosts retain system trust, no user-CA wildcard. If the private CA changes, generate a fresh overlay and build/update with the same authorized application signing identity. Ordinary builds omit the property. No generic APK, physical trust or renewal acceptance yet. Do not bypass an SSL error.

**FR :** cette variante est réservée au développement privé. Préparer un nom DNS local exact et un certificat HTTPS correspondant, vérifier indépendamment l'empreinte SHA-256 du certificat public de l'autorité, puis générer le dossier de ressources hors du dépôt avec la commande ci-dessus. L'application privée est construite et signée localement avec la propriété Gradle explicite. Aucun magasin de confiance système n'est modifié. La confiance est limitée à ce nom DNS (pas à ses sous-domaines ni à un port spécifique). Le renouvellement de l'autorité exige un nouveau build signé. Les builds ordinaires ne passent pas cette propriété. L'association générique d'une autorité familiale sans recompilation et les essais physiques restent à finaliser.

Platform references: [Android network security configuration](https://developer.android.com/privacy-and-security/security-config), [WebViewClient TLS errors](https://developer.android.com/reference/android/webkit/WebViewClient).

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

### Optional cross-device discovery (development)

While the Windows server is running, choose **Discoverable for 2 minutes** in the tray. The helper advertises the configured origin on the selected private IPv4 interface through `_kidontrack._tcp.local.`. It stops on request, server shutdown or expiry. A 30-second DNS record TTL helps stale records expire. In the native client setup, choose **Find local server**, select an address and then explicitly Connect. Discovery is limited to about eight seconds; the Windows client helper has a 15-second process timeout. No credentials, account names, invitation tokens or child data are advertised. There is no automatic trust or reassociation. The chosen endpoint still needs a valid certificate and the independently established trust required above. Local DNS names must already resolve correctly; the discovery service does not create permanent DNS records. An advertisement is an untrusted hint, not proof of ownership or proof that the service is currently available. Manual address and invitation entry remain available.

Windows uses a separate discovery executable on the client and a temporary backend helper on the server. Android uses platform NSD and iOS Bonjour; local network permission may be needed. No new dependency in the NAS runtime, no automatic firewall or router changes, no arbitrary subnet scanning. The Windows build uses zeroconf (LGPL-2.1-or-later); audit the frozen components and redistribution obligations before publishing. NAS/Docker/Pi announcement integration, actual multicast delivery on each OS, network isolation and IPv6 remain pending. A private IPv4 address or explicitly configured local DNS name is the current supported hint format. No physical acceptance claimed.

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

### Découverte LAN facultative (développement)

Sur le serveur Windows démarré, sélectionner **Discoverable for 2 minutes** dans le menu. L'adresse HTTPS configurée est annoncée sur l'interface IPv4 privée sélectionnée pendant deux minutes via DNS-SD/mDNS (`_kidontrack._tcp.local.`). L'annonce s'arrête sur demande, à l'arrêt du serveur ou à expiration. Sur le client Windows, Android ou iOS non associé, sélectionner la recherche du serveur local, choisir une adresse proposée, puis se connecter explicitement. La recherche dure environ huit secondes ; l'utilitaire Windows dispose d'une limite de quinze secondes. Les noms DNS locaux doivent déjà être correctement configurés ; la découverte ne crée pas d'enregistrement DNS permanent. Aucune donnée familiale, aucun nom de compte ni jeton d'invitation n'est annoncé. Une adresse détectée est une indication non vérifiée, jamais une preuve d'identité : la confiance du certificat HTTPS reste obligatoire. La saisie manuelle et les invitations restent possibles ; le serveur déjà associé ne change pas automatiquement.

La bibliothèque zeroconf (LGPL-2.1-or-later) est réservée aux builds Windows. L'annonce Windows est un processus temporaire et le client possède un utilitaire indépendant. Android et iOS utilisent les mécanismes de découverte du système. Aucun ajout au serveur NAS principal, aucune règle de pare-feu, aucune ouverture WAN, aucun scan arbitraire du réseau. L'annonce depuis NAS/Docker/Pi, IPv6, la confiance Android et la découverte physique sur chaque plateforme restent à valider ou compléter. Les obligations de distribution LGPL du paquet Windows restent ouvertes.

Voir [le suivi RC1](RC1-REMAINING-WORK.md) pour les résultats des tests isolés et les validations encore nécessaires.
