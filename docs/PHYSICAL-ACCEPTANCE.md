# Validation physique — à exécuter par un opérateur autorisé, jamais par un agent sur le NAS familial

**Active V21 first-release acceptance (2026-12-04):** feature freeze. Test 30 rolling days, fresh install, populated V20→V21 development fixture migration, earlier supported migration fixtures, and consistent backup/restore with the matching current binary. No rollback to a previously distributed server release is required. Native verified-generation recovery and queue retention remain mandatory. No physical results.

### Android overlay preflight addendum (pending)

Compile ordinary and private variants in an authorized isolated environment. Verify standard APK contains no family CA, private APK contains only the expected public CA and exact host policy, changed/extra resources fail configuration, correct chain/host succeeds, wrong host/CA/expiry fails, no SSL proceed, existing origin/queue retained on signed update. Exercise standard trusted certificate route separately. No Android device acceptance executed.

### Active shell cache integrity addendum (pending)

In an isolated synthetic profile, verify full cold start with server and internet disconnected after a successful verified install. Test missing/corrupt cached assets, changed server version, exact online repair, interrupted reinstall and reconnect, with queued operation IDs preserved. Do not mix bundle resources, bypass TLS or clear IndexedDB. Record latency and client memory with per-response verification. Repeat Android, iOS, Windows and PWA; no actual device run yet.

### iOS local snooze addendum (pending)

Repeat the Android local snooze scenarios with iOS, including foreground notification suppression, unique request identity, shortened window, stale scheduling completion, account reset, background action launch, duplicate actions, app suspension, clock change and denied permissions. Verify old scheduled marker upgrade does not duplicate reminders; verify no other notification requests are removed. Measure OS delivery rather than claiming exact timing or instant background expiry. No physical scenario executed.

### Android local snooze addendum (pending)

With synthetic associated child data, enable local reminders, receive a departure reminder, invoke its one-minute action and verify at most one repeat before departure and summary expiry. Verify no repeat with insufficient time, duplicate/stale action, changed departure, reset/account switch, notification disable/revocation, late alarm, clock change, process death, screen-off/Doze and reboot. Record actual delay; the OS may defer or suppress delivery. Verify no server operation is queued. Compile/run the Android SDK and JUnit tests; these physical cases are not executed.

### Native engine recovery addendum (pending)

For each associated Android/iOS/Windows client, use a synthetic account, create a queued child action, suspend/terminate the renderer using platform-supported test instrumentation (never production or a real profile), and verify the retry/restart message, same HTTPS origin, exact queued action ID/payload, no invitation replay or unintended profile deletion. Repeat without network, after restoration, during explicit local erasure and with an untrusted or expired certificate. TLS errors must remain rejected. On Windows also test browser-process exit and close/reopen; on iOS test stale callbacks from removed WKWebView and failed HTTP response/probe. Validate that cold start works from a previously installed verified shell, rather than assuming success from recovery of a previously loaded page. Record real OS/WebView version, exact commit and results; none executed yet.

Statut PENDING : aucune opération réelle n'est effectuée par cette campagne. Utiliser une instance de test indépendante et des données synthétiques. Ne pas exposer de port WAN, ne pas modifier unrelated private services ou le réseau domestique. Sauvegarder la base précédente hors de l'instance et vérifier sa restauration avant migration. Les étapes ci-dessous ne sont pas des instructions de déploiement automatique.

| ID | Matériel / essai | Preuve attendue |
|---|---|---|
| H01 | DS1513+ : vérifier architecture x86_64 et absence SSE4/AVX, kernel, Docker 20.10.3, Compose 1.28.5, cgroups v1/AUFS. Charger uniquement l'image candidate identifiée par SHA et checksum, conteneur de test isolé, données synthétiques. | Version, image digest, démarrage, health, absence SIGILL, OOM, restart. |
| H02 | Conteneur 256 Mio et un worker. 15 min repos puis 30 min lecture/écriture synthétique avec 1/2/5/10 enfants et agenda 90 jours, OCR côté client et extraction PDF bornée. | Série de mesures RAM/CPU (médiane/p95/max, préciser méthode CPU), p50/p95 latence, aucune erreur. CPU repos <1% sur NAS, mémoire <256 Mio. |
| H03 | Installation propre V21; migrer une copie synthétique V20 peuplée et les anciennes fixtures prises en charge. Redémarrer; comparer IDs, tâches réalisées, historiques, garde, checklists et classifications héritées. Sauvegarder V21 et restaurer avec le binaire candidat correspondant. | Checksum, integrity_check, foreign_key_check, invariants, restauration et invalidation des sessions. Aucun downgrade direct; aucune base familiale sans décision humaine. |
| H04 | PWA Android/iOS : HTTPS privé, installation écran d'accueil, invitation QR/lien à usage unique et expiration, session durable, révocation et réassociation. | Capture et journal sans secrets, refus replay, accès isolé, état après reconnexion. |
| H05 | Android APK signé de test : téléphone/tablette, association, widget, rappel local, permission, silence, reboot, mode avion, oubli serveur, stockage effacé. | Modèle/OS, APK checksum/signature, vidéo/captures synthétiques, widget et notification avant/après révocation. |
| H06 | iOS : Xcode et équipe Apple, signature app/extension et App Group, iPhone/iPad physiques, association HTTPS, widget, notifications locales, purge et redémarrage. | Build signé, preuves widget réel et consentement, absence de données après purge. Simulateur déjà validé mais non substitut. |
| H07 | Web Push sur deux appareils et deux langues : opt-in, silence, validation avant échéance, rappel après reboot, expiration, snooze, révocation. | Instant prévu/reçu, contenu discret, pas de doublon normal, comportement hors réseau documenté. |
| H08 | Offline-first 30 jours glissants : validation du jour, agenda/matériel, conflit de deux appareils, changement de date, révocation hors ligne et reconnexion automatique. Parent en lecture seule, sans brouillon ni rejeu administratif. | File d'attente conservée, rejeu idempotent/conflit explicite, expiration, aucun croisement d'utilisateurs ni écriture administrative hors ligne. |
| H09 | Fournisseurs publics OpenHolidays/FWB/FL/DE/FR et Open-Meteo avec profils/villes synthétiques uniquement, erreur et cache. OAuth séparément avec comptes de test consentants et secrets non journalisés. | Dates/provenance, latence, gestion erreur, attribution/licence, absence d'identité familiale envoyée; pas de secrets dans les preuves. |
| H10 | Essai d'usage familial contrôlé, avec accord préalable, sur téléphone/tablette; enfants 6–12 et adolescents, FR/NL/EN/DE, clavier et lecteur d'écran, thème sombre, texte agrandi. | Retour utilisateur, erreurs bloquantes, revue des contrastes/accessibilité; aucune comparaison entre enfants. |
| H11 | Relecture linguistique indépendante des 30 bêta et quatre principales, textes interface/catalogue/native/push/météo, sans données personnelles. | Couverture par clé et langue, nom/qualification du relecteur si autorisé, correction et tests. Ne promouvoir une langue qu'après validation. |
| H12 | Validation de licence, confidentialité, gestion de données, publication et signature par le propriétaire. | Décision humaine explicite et preuves H01–H11, aucun défaut critique non résolu. |

La RC reste en brouillon. Une mesure sur runner hébergé ne remplace jamais H01/H02. Aucun changement de réseau, secret, accès SSH/SMB/DSM/Tailscale ni action sur le NAS réel n'est autorisé à l'agent.
