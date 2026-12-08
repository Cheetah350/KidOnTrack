# RC1 — architecture offline-first et clients Windows

**Décision propriétaire du 08/12/2026 — périmètre de publication RC1.** Le client natif iOS/iPadOS (WKWebView, Keychain, migration native, App Group, widgets, rappels natifs et distribution Apple) est reporté en RC2, sans suppression du code, des tests ni des preuves et échecs historiques. La PWA iPhone/iPad demeure obligatoire en RC1 : installation Safari sur écran d'accueil, HTTPS de confiance, association, isolation/révocation, cold-start hors ligne, file et rejeu, Web Push compatible et recette physique. Les exigences communes et celles des autres plateformes restent inchangées. Ce report ne constitue ni une validation iOS native, ni une autorisation de développer RC2, ni une autorisation de publication. Les passages historiques contradictoires ci-dessous sont conservés comme historique.

**Pre-release CI preparation (2026-12-03):** the owner excludes previous distributed server-release rollback only. Independently verified web-shell recovery, controlled local generation selection and queue retention remain mandatory. Manual CI now includes persistent Chromium shell lifecycle, exact Gradle BouncyCastle 1.87 Java package/TLS contracts, Swift CryptoKit/grammar contracts and Windows signed-store console contracts. No CI or native activation executed; device/transport/signing gates remain open.

## Windows verified generation store candidate — 2026-12-03

`windows/Verification/VerifiedShellStore.cs` ports the independent signed package format with bounded reads, exact inventory, redirected-path rejection, explicit staging/selection, re-verification and retained generations. Private ACL-protected local root and independently authenticated key/release pins are caller obligations. No link to the client, no WebView2 origin/transport/session change and no claim of OS or power-loss durability. Run `dotnet run --project tests/WindowsShellVerifier/WindowsShellVerifier.csproj` and `dotnet run --project tests/WindowsShellVerifier/WindowsShellVerifier.csproj -- --reparse` on an authorized .NET 10 Windows test host; the latter requires symlink privileges. Two synthetic public-only signature vectors were independently verified in Python; C# compile/runtime tests were not run here. All physical acceptance rows remain pending.

## Android Ed25519 compatibility checkpoint

Lightweight Ed25519 verification is wired into the existing Android shell verifier without changing TLS or activating a local WebView shell. 18 verifier + 19 store JVM contracts passed with BC 1.80 on OpenJDK; Gradle pins 1.87, which was not restored or built here. API 26–32 and 33+ acceptance, production pin distribution and activation remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).


## Updated worker suites

Both complete Node shell suites passed on exact commit 42d6c8f blobs (see [audit](AUDIT-RC1.md)); browser and native acceptance remain open.

### Exact-generation reuse and read-only confirmation

Verified complete cache can be reused before network on reinstall; cache audit consumes a single stream. Exact no-op reviewed custody confirmations do not change history or request device sync. No administrative offline draft/replay, native activation or change to HTTPS. See [audit](AUDIT-RC1.md).

### Targeted cache and native-store continuation

Bound cache selection marker to exact UTF-8 length/format and require HTTP 200 for complete shell resources. Updated Node fragment contracts pass; full lifecycle rerun and physical browser/device acceptance pending. Swift metadata decoder and candidate iOS store added; no native activation or change to HTTPS/authentication. See [AUDIT-RC1.md](AUDIT-RC1.md).

### Verified package preparation

Shared signed-shell export and Java verified generation store are now available, with strict bounded decoding, staging, explicit atomic selection and independent pin checks. They do not execute the shell or migrate sessions; Windows/iOS stores and native transport remain open. See [WEB-SHELL-SIGNING.md](WEB-SHELL-SIGNING.md). Full isolated shell suites passed; a real persistent-profile Chromium test could not navigate under the environment's administrator policy.

### Eleven-priority continuation

See [NATIVE-COLD-START-ACCEPTANCE.md](NATIVE-COLD-START-ACCEPTANCE.md). Bound manifest and asset streams; do not erase the queue on malformed content. A fresh-document offline test was added, not run. Windows navigation-ID guards, explicit TLS retry, Swift and standalone .NET verifier candidates, Android isolated CA probe; none establishes a verified native shell bootloader or arbitrary private-origin iOS support. No change to native trust policy, production keys or offline permissions.

### Native Java shell verification checkpoint

Native Java shell-verification primitive added, not yet invoked by WebView. Reconstructs the ordered protocol-1 identity, validates Ed25519 against independently supplied key and bundle pins, checks every asset and raw worker using bounded streams. 15 actual JVM contracts passed (OpenJDK 21.0.12.1, javac --release 17), including a Python cryptography public-only test vector. Exact source/test blobs c8ac474c877cfee0263d6f287ab6073350583489 / 1c0e96f145df261d036311535246e063bd64f7df. Android platform Signature Ed25519 is documented from API 33; API 26–32 compatible provider still needed. No minSdk increase, fallback to unsigned shell, production pin, native activation, runtime policy or TLS change. Trusted staging, strict JSON envelope decoding, atomic activation, queue-compatible rollback, Apple/Windows verifiers and real device tests remain open.

### Independent web-shell signature checkpoint

Offline detached Ed25519 release tooling can reconstruct and verify a candidate's web-shell identity with externally authenticated key and bundle pins. This is a prerequisite for native cold-start trust, not a change to the installed service worker. Production root distribution, verification before execution, compatibility-aware authorized rollback and native implementation remain required. See WEB-SHELL-SIGNING.md.

### Packing draft library and iOS architecture checkpoint

Packing template administration is online-only and independent of existing event material/checks; explicit copy into the event editor uses the current authenticated write path. No new replay capability or admin snapshot. The existing child packing protocol is unchanged, with integrated regression pending. WKWebView's app-bound-domain service-worker restriction prevents declaring arbitrary private-origin cold start validated. A fixed-domain private build is not a universal solution. See https://webkit.org/blog/10882/app-bound-domains/ and https://bugs.webkit.org/show_bug.cgi?id=206741 . Review a separate local verified shell/native transport and origin/account-bound storage migration before considering it. Never bypass TLS or use private entitlements.

### Cold-start selection recovery checkpoint

When the activation marker or selected shell cache is lost, only a fresh root navigation without a previous document or another same-origin window may recover the exact pinned shell. A surviving rollback pointer takes precedence; otherwise the active worker's own identity is required. Complete cache verification precedes restoring the marker. Network recovery needs the exact trusted bundle; no cache means no offline start until repair, and loss of service-worker registration or other OS storage is a separate problem. No change to native trust, IndexedDB, localStorage or unsynchronized operations. Node contract with doubles passed; actual browser/Android/iOS/Windows lifecycle acceptance pending.

### Locale and gateway recovery checkpoint

Load English independently from the preferred language and preserve the preference on temporary fallback. If neither language pack is available, show a non-destructive retry screen. Read-only 502/503/504 responses can enter offline recovery; authentication/authorization errors and mutation failures are not reclassified. A missing first-association invitation may need reopening. Isolated JavaScript contract passed; native cold start on physical devices remains pending.

### Android private overlay verification checkpoint

Private builds require an explicit host, CA hash and read-only overlay verification. Standard builds remain system-only. Dynamic exact-family CA enrollment cannot be implemented by accepting WebView SSL errors; native transport/storage/session design remains open.

### Runtime shell integrity checkpoint

Recheck pinned manifest and shell asset hashes when serving cached content. Repair only exact same-version bytes over trusted HTTPS, preserve an existing cache on failed reinstall, refuse different versions. Native cold start and independent signature acceptance remain distinct.

### iOS local snooze checkpoint

One bounded one-minute repeat, persistent unique notification plan, stale callback/foreground checks and shortened-window cancellation. iOS controls delivery during suspension; no instant background expiry guarantee. Foundation Swift contracts passed; actual SDK and notification acceptance pending.

### Android local snooze checkpoint

One explicit one-minute repeat before a valid departure and summary expiry, local-only and one-shot. The server snooze remains online, iOS native snooze is not implemented here, and actual Android scheduling/permissions remain pending.

### Native renderer recovery checkpoint

Android reconstructs a dead WebView on explicit retry, iOS separates TLS/HTTP/renderer errors and guards stale callbacks, and Windows distinguishes renderer failure from a browser process that requires restart. Persistent origin/account storage is not deliberately erased. Full offline cold start and physical platform acceptance remain pending.

### Independent installer recipe checkpoint

Per-user Server and Client installer recipes separate programs from data, refuse in-place mixing and retain profiles. The explicit local build helper checks each publish tree without network access. See [INSTALL-WINDOWS.md](INSTALL-WINDOWS.md) and RC1-REMAINING-WORK.md. Actual Windows compilation, install/uninstall and signatures remain pending.

### Native summary lifetime checkpoint

Daily widget/reminder summaries now carry a household-day expiry bounded by the offline window. Android expiry/resume and iOS timeline/foreground checks reject older or stale summaries. Native OS delivery is best effort; cold-start web operation remains unproven. See RC1-REMAINING-WORK.md.

### Non-Windows host discovery checkpoint

The existing opt-in DNS-SD publisher has a foreground host CLI with explicit private IPv4 selection and bounded lifetime. Optional compatible Python/zeroconf outside the server container; no added runtime dependency or network changes. See LOCAL-HTTPS.md for host-specific limitations.

### Android private trust checkpoint

An opt-in private build uses a fingerprint-verified public CA limited to one exact local DNS hostname. Normal builds retain system anchors; WebView SSL failures are cancelled. Generic enrollment, builds and physical trust remain open. See LOCAL-HTTPS.md and RC1-REMAINING-WORK.md.

### Daily local tools checkpoint

Child offline focus, visual countdown and account-scoped device-local appearance overrides are implemented without any server replay. Server snooze remains online-only; native local reminder behavior requires separate acceptance. See RC1-REMAINING-WORK.md.

### Replay compatibility checkpoint

Status and child windows advertise safe-v1; the current client uses only the corresponding distinct replay endpoint. Unsupported servers leave pending work intact. Incomplete authenticated legacy payloads do not consume terminal receipts; stale concurrent snapshots cannot overwrite a more recent local revision. See RC1-REMAINING-WORK.md for exact evidence and mixed-version limits.

### Individual conflict review checkpoint

Review signed-window and legacy conflicts one by one. Rejected grants are quarantined; no automatic retry with changed authorization. Expired snapshots expose counts rather than stale planning details. Confirm local clearing when unsynchronized work would be lost. See RC1-REMAINING-WORK.md for evidence and rollback limitations.

### Rotation undo checkpoint

Signed current-day undo supports the child's own rotation completion only while the normal planning engine still selects that child. Participant selection is shared with materialization; no history rewrite or change in administrative offline restrictions. See RC1-REMAINING-WORK.md for isolated evidence and remaining gates.

### Custody and reward projection checkpoint

Server-provided continuous custody grouping and provisional local reward progress are implemented. A child can request a milestone achieved offline; the server validates actual progress after replaying task operations. No administrative writes, automatic reward grant, or trust in the client clock. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) for precise evidence and limits.

### Personal-task completion checkpoint

A new personal task can be marked complete in the persistent child queue before its first server receipt. Creation and completion are atomic with a distinct version-11 grant and current-day server validation. No backdated creation, no administrative writes, no dependency change. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) for precise evidence and limits.

### Latest implementation checkpoint

Current-day undo of the child's own synchronized individual/shared tasks, including applicable custody/checklist tasks, is implemented in development source using a distinct signed grant and a per-occurrence undo nonce. No retroactive correction or administrative replay. A new snapshot is needed to receive a grant and after accepting undo. Rotation and mixed-version acceptance remain open. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) for precise isolated evidence and remaining gates.

> **Evidence scope:** results from earlier internal development stages are historical and were not transferred with the Git history. They do not establish validation of the current RC1 commit. CI remains paused pending owner approval.

Décision propriétaire du 2 décembre 2026. RC1 est la première version destinée aux utilisateurs. Ce document est une spécification technique et un état de réalisation, non une annonce publique.

## Objectif fonctionnel

- Une seule interface web responsive HTML/CSS/JavaScript, pour parent et enfant, sur PWA, clients hybrides Windows (C# WebView2), Android (Java WebView existante) et iOS (Swift WKWebView). Conserver le serveur FastAPI/SQLite identique sur Windows, Docker, Synology, QNAP, Pi sur le réseau familial. Ne pas réécrire les applications existantes.
- Windows Server : application discrète en zone de notification, premier compte parent et configuration/association initiale, démarrage/arrêt et accès navigateur. Administration familiale uniquement dans l'interface web, pas de duplication native. Distribuer un installateur autonome x64 sans Python, Docker ou WSL à installer séparément. Démarrage avec Windows facultatif.
- Windows Client : application indépendante pour le laptop des enfants comme pour les parents. Association par adresse/lien d'invitation (QR avec appareil adapté). Interface commune, stockage local par utilisateur Windows et origine, notifications/rappels natifs si autorisés. Ne pas héberger le serveur sur chaque client.
- Fonctionnement autonome : copie locale de l'interface, traductions et ressources, données strictement autorisées. Consultation parent/enfant ; seules les actions quotidiennes autorisées peuvent être mises en file hors ligne. Administration : serveur accessible obligatoire pour toute écriture ; aucun brouillon persistant, aucune file de mutations administratives, aucun enregistrement automatique à la reconnexion. Ne jamais copier la base SQLite serveur entière sur un client.
- Réserve glissante de 30 jours civils de planning à chaque synchronisation complète. Pas de fréquence à choisir. Tentative automatique à l'ouverture, reprise, changement réseau, et périodiquement si le système autorise l'arrière-plan ; reconnexion même si le Wi-Fi n'a pas changé. Après 30 jours message clair, conserver les opérations non envoyées, ne pas afficher de données privées au-delà d'une autorisation locale expirée. La révocation ne peut pas être immédiate sur un appareil déconnecté. Ne jamais prétendre qu'un iPhone verrouillé se synchronisera à coup sûr.
- Synchronisation bidirectionnelle : file persistante, identifiants immuables, révisions et reçus idempotents, politique de conflits explicite. Pour chaque famille/compte/appareil, vérifier les droits et la révocation au serveur à chaque échange. Ne pas faire du last-write-wins silencieux pour données sensibles, garde, récompenses, historique ou tâches partagées. Ne pas prendre l'heure client pour preuve. Gestion des actions quotidiennes des enfants ; les parents ne modifient les données administratives que par les API en ligne.
- Le serveur peut demander une synchronisation, mais le statut doit rester en attente tant qu'aucun accusé de réception n'a été reçu. Les clients connectés réagissent rapidement ; Android/iOS restent best-effort en arrière-plan. Aucun service cloud obligatoire pour les opérations sur le LAN.
- Mise à jour du client : paquet web versionné, intégrité, origine authentifiée, compatibilité protocole, activation atomique et retour à la dernière version fonctionnelle en cas d'échec. Ne pas distribuer de code natif non signé ni contourner les règles des stores. Conserver les données et opérations non synchronisées lors d'une mise à jour.

## Tranche A — noyau de synchronisation enfant (implémenté, CI verte au commit 87cbbdf)

API POST /api/offline/v1/window : appareil enfant associé uniquement. Réserve de 30 jours (jour courant + 29), occurrences matérialisées par le moteur existant, agenda filtré, caps de tâches/événements/taille. Chaque tâche éligible reçoit un jeton HMAC lié à la session, occurrence, jour, révision, expiration. Le jeton ne remplace jamais l'authentification.

API POST /api/offline/v1/replay : vérifie authentification active, session, jeton, échéance, appartenance et révision. Rejet futur, conflit sur tâche modifiée/archivée, reçu idempotent. Les validations différées ordinaires écrivent la date de réception serveur ; le jour de l'occurrence reste distinct. Il est impossible de prouver l'instant réel d'une action hors connexion sans dispositif de confiance. Journalisation de la réception. Annulation historique, tâches une fois par garde, sous-listes non terminées et opérations complexes non prises en charge ; ne pas élargir aveuglément le protocole. Schéma V15 inchangé.

Client : IndexedDB pour fenêtre et file, marqueur d'invalidation de compte, cache shell versionné, tentative de recharge après retour du serveur. L'interface hors ligne actuelle permet agenda, matériel et validation ordinaire du jour dans la fenêtre. Une validation en attente ne peut pas être annulée dans cette tranche ; conflit affichable, pas de suppression silencieuse. Les anciens paramètres de cache sont conservés comme mécanisme de compatibilité pour l'instant et devront être unifiés. Les accès délégués et les clients enfants non associés restent en ligne uniquement pour ce protocole ; les parents disposent de la consultation décrite ci-dessous. Les nouveaux avis sensibles utilisent les quatre langues principales et le repli anglais explicite pour les 30 bêta.

## Tranche B — prototypes Windows (code committé, compilation et smoke HTTPS réussis au commit 6d607bb)

- Serveur : windows/Server, interface WinForms en zone de notification, premier compte, start/stop, ouverture navigateur. windows/server_backend.py empaquette le serveur existant via PyInstaller, un worker, profil local Windows, HTTPS et cookies Secure. Mot de passe transmis via stdin, jamais dans les arguments. Refus de réinitialiser un profil existant ; refus d'écoute publique/wildcard.
- Client : windows/Client, WinForms/WebView2, adresse HTTPS ou invitation, profil local persistant, restrictions de navigation à l'origine choisie, certificat invalide refusé, effacement explicite du profil. Réutilise l'interface web et le Service Worker. Ce n'est pas encore une copie native garantie hors ligne si le cache du moteur est supprimé.
- CI Windows : build x64 non signé, Python embarqué, .NET self-contained, test du backend réellement empaqueté via HTTPS synthétique avec validation de certificat, aucun déploiement. WebView2 Evergreen Runtime reste une dépendance système. Il n'existe pas encore d'installateur signé ni de preuve d'installation GUI réelle.
- Blocage majeur : HTTPS LAN sans configuration technique. Prototype exige un certificat PEM approuvé par tous les clients, une IP privée choisie et un accès réseau autorisé. Ne pas désactiver TLS, ouvrir des ports WAN, installer une racine CA ou modifier pare-feu/routeur sans décision explicite et acceptation utilisateur. Étudier une association locale authentifiée (preuve de possession, ancrage de confiance, changement IP, protection MITM, accès PWA). L'appairage du premier parent par QR et le démarrage automatique Windows restent à réaliser.

## Décision propriétaire — administration en ligne uniquement

Aucun système de brouillon : les champs d'un formulaire déjà ouvert peuvent rester modifiables dans le DOM courant, mais ne sont pas sauvegardés localement. Fermeture, navigation ou rechargement abandonnent les modifications non enregistrées. Les boutons Enregistrer du formulaire commun, des réglages et de l'ordre des tâches restent désactivés tant que l'API authentifiée du serveur n'a pas confirmé sa disponibilité. Vérification automatique toutes les 5 secondes lorsque la page est visible, et au retour au premier plan ou au changement réseau ; délai de vérification borné. Les écritures administratives via le client API passent par un contrôle authentifié avant envoi. L'autorisation et la validation métier restent côté serveur. Un retour en ligne réactive les boutons sans enregistrer le contenu du formulaire ; l'utilisateur doit cliquer explicitement. Les actions quotidiennes de l'enfant conservent leur protocole distinct.

Le commit b013f15 ajoute la garde d'interface commune, le cache shell versionné et un scénario Chromium de coupure du serveur avec Wi-Fi simulé actif, envoi clavier/programmatique bloqué, reconnexion sans écriture et sauvegarde explicite. CI de ce commit et du suivi documentaire ad770aa réussie avant la pause. Cette tranche initiale est complétée par les instantanés parentaux décrits ci-dessous. Les écrans déjà ouverts restent disponibles en mémoire, dans les limites de la session ; une nouvelle vue nécessitant des données serveur peut rester indisponible. Les formulaires existants ne sont pas dotés d'un protocole universel de révision administrative ; le serveur reste source de vérité et contrôle droits et règles métier.

Windows : build x64 et smoke HTTPS (historical evidence, not transferred) réussis. Binaires non signés, tests physiques et installation utilisateur non validés.

## Tranches restantes et portes de qualité

| Tranche | Critères d'acceptation |
|---|---|
| C. Synchronisation générale | Snapshot différentiel autorisé par rôle/foyer ; consultation parent hors ligne et sauvegardes administratives uniquement en ligne ; sous-listes, devoirs, activités, matériel, récompenses et tâches personnelles selon droits ; conflits, annulations, opérations quotidiennes concurrentes et changement de garde effectué en ligne ; reconnexion après 1/7/29/30 jours, révocation, doublons et coupures pendant accusé. |
| D. Clients natifs | Interface embarquée et cache versionné avec sauvegarde atomique ; données et secrets dans espace protégé ; Android/iOS/Windows ouverture à froid sans serveur, reprise, widgets, rappels locaux et demandes de sync best-effort ; aucun contournement TLS ou store. |
| E. Demande de sync et mise à jour | État par appareil (dernière sync, opérations en attente, version/protocole, demande/accusé) ; mise à jour web signée/intègre compatible, coupure, rollback et file conservée. |
| F. Windows prêt utilisateurs | Assistant initial sans connaissances réseau, accès HTTPS LAN authentifié, association premier parent, découverte stable, installateurs distincts signés, lancement au démarrage facultatif, désinstallation/sauvegarde sûres, validation GUI sur Windows et laptop enfant. |
| G. Validation finale | Tests indépendants, 34 langues avec repli vérifié, CI navigateur et mobile, preuve 30 jours simulés et appareils physiques, latence/mémoire sous 256 Mio sur cible NAS, version/tag et artefacts uniquement après accord humain. |

La matérialisation de 30 jours augmente potentiellement le coût des recalculs sur NAS. Mesurer un foyer réaliste, stockage et charge CPU ; optimiser avant acceptation. Les données synthétiques seules sont autorisées. Les anciens tags et archives ne sont pas modifiés.

## Campagne de développement sans CI — 2 décembre 2026

Décision propriétaire : tous les workflows RC1 sont manuels depuis 0626805 ; pas de déclenchement avant la validation finale. Dernière référence complète testée : ad770aa (Windows sur b013f15). Les modifications suivantes sont du code de développement non encore validé par la suite intégrale.

- a2ba0d9 / f1ef5de : instantané parent complet dans le périmètre autorisé (comptes publics, routines, définitions de tâches, occurrences, agenda, récompenses), consultation et formulaires existants pour comptes/routines/tâches ; aucune écriture administrative hors ligne, aucun brouillon. Une session parent classique ne conserve l'accès hors ligne que jusqu'à son expiration normale (24 h maximum). Association explicite de son propre appareil parent avec confirmation du mot de passe, invitation à usage unique de dix minutes ; fenêtre glissante de 30 jours pour cette session associée. Les accès délégués restent exclus de l'instantané complet. Les appareils déclarent un accusé de réception après persistance locale ; une demande plus récente reste en attente. Interrogation automatique au premier plan, sans garantie de réveil par le système.
- f0ad542 : manifeste public des ressources web, empreinte SHA-256 et taille pour chaque fichier ; identifiant dérivé des ressources et du worker. Installation dans un nouveau cache, échec = suppression du nouveau cache, ancien cache intact ; activation selon le cycle normal des service workers, sans rechargement forcé des formulaires. L'origine HTTPS authentifiée est la racine de confiance. Pas de signature de distribution indépendante ni de rollback automatique d'un défaut applicatif après activation. OCR lourd non inclus dans les ressources essentielles.
- ee426af : matériel d'événement aujourd'hui/demain modifiable hors ligne avec autorisation signée par session, révision de l'occurrence, contrôle de l'état attendu et reçu idempotent. Consultation des récompenses et transmission du prochain départ au pont natif existant. Les anciens réglages de durée ne sont plus exposés ; la compatibilité des anciennes files est conservée. Les sous-listes complexes, l'annulation d'une validation en attente, les tâches dépendantes de la garde, les créations personnelles et d'autres actions quotidiennes restent à étendre.
- 2fa8e4e : invalidation automatique des instantanés après écritures administratives concernées ; la demande est conservée jusqu'au reçu. Table additive device_sync sous V15, FK vers sessions et suppression en cascade à révocation. Le changement de jour ou l'expiration du cache enfant sont contrôlés même quand le client reste ouvert.

Vérifications sans Actions : analyse syntaxique V8 de six scripts exacts, inventaire de 116 ressources avec toutes les références de la page présentes ; simulation avec doubles de test du service worker (installation valide et empreinte incorrecte avec conservation de l'ancien cache) ; test SQLite isolé de la sélection des sessions autorisées, du remplacement de demande et de la suppression en cascade. Ces vérifications ne remplacent ni pytest ni Chromium ni les builds natifs. Les nouveaux tests API et navigateur sont committés et en attente d'exécution. Aucun accès aux machines du propriétaire.

Restent notamment : garantie du démarrage hors ligne des WebViews physiques (iOS en particulier), politique de stockage natif et notifications, couverture des actions quotidiennes restantes, association LAN HTTPS réellement simple, découverte serveur, démarrage Windows optionnel, installateurs finaux signés et validation physique. Ne pas annoncer RC1 comme prête à publier sur cette base.

## Hébergement local uniquement — décision propriétaire

Fly.io et le déploiement cloud sont retirés du périmètre RC1. Un serveur familial sur Windows, NAS ou Linux/Pi, données SQLite locales, HTTPS authentifié sur LAN et découverte locale constituent la cible. Aucune connexion Internet obligatoire pour le noyau fonctionnel. Les intégrations météo, calendriers externes et push Internet restent optionnelles ; leur disponibilité dépend du réseau. Le VPN privé est facultatif et hors périmètre du déploiement KidOnTrack. La configuration automatique du certificat et la confiance sur les clients restent à développer et valider. Aucun contournement de TLS. CI maintenue en mode manuel ; hébergement du dépôt GitHub distinct de l'hébergement de l'application.

## Priority 1 follow-up

Standard routine identity, unsent action cancellation, atomic offline sub-checklists, Windows TLS setup checks and autostart, native retry/purge hardening, and verified pre-activation shell rollback are implemented in development commits. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) for precise evidence and limitations. These changes supersede the earlier blanket statement that unsent completions cannot be undone and that incomplete checklists cannot be replayed. Server-issued grants, online-only administration, private HTTPS and physical acceptance remain mandatory. No CI was run.

## Deferred daily-action continuation

The new child protocol supports personal-task creation and reward requests, ordinary and custody-period sub-checklists, and historical custody completion only when the signed policy and original occurrence are still valid, including explicit carry-forward archive provenance. Reconciliation retains conflicts; acknowledged mutations flag peer devices. No administrative writes are deferred. See RC1-REMAINING-WORK.md for exact restrictions and evidence. Full API, browser and physical validation pending.

## Local HTTPS / onboarding continuation

Windows local identity generation, public issuer export and explicit replacement, same-PC origin suggestion, and trusted HTTPS preflight before first Android/iOS/Windows association are implemented in development source. Existing device origins are preserved. No trust store is modified automatically. True cross-device LAN discovery, Android private-CA enrollment, native cold-start and physical acceptance remain open. See LOCAL-HTTPS.md and RC1-REMAINING-WORK.md.

## Opt-in LAN discovery continuation

Windows tray temporary DNS-SD advertisement and Android, iOS and Windows client discovery are now in development source; candidates are untrusted hints and are selected before normal HTTPS verification. The 30-day offline authorization, online-only administration and existing association boundaries remain unchanged. Actual device discovery, NAS/Linux/Pi advertisement and Android private-CA enrollment remain acceptance gates. No CI. See LOCAL-HTTPS.md and RC1-REMAINING-WORK.md.

## Readiness and legacy-cache follow-up

Child preparation/departure confirmations are deferred with signed event/anchor revisions and current visibility checks. New snapshots use only the 30-day IndexedDB protocol; the old cache is retained only for read-only recovery and acknowledged legacy replay. See RC1-REMAINING-WORK.md for isolated tests, expiry behavior and pending browser/device acceptance.
