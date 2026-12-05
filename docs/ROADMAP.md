# KidOnTrack — roadmap de campagne autonome

**P1.7 Release OCR preflight (2026-12-05).** Previously all three native Release recipes could accept an independently signed empty OCR index. Release now requires a nonempty complete canonical OCR inventory, exact staged core/worker/pack bytes and repository dependency lock, independent Ed25519 verification and no redirected or unexpected files in those trees. Android checks before Release build; iOS additionally checks the built resource tree, Windows checks the publish tree. Debug-only fixtures retain their empty-index path; Windows manual Release-configuration fixture now prepares actual locked OCR in a temporary copy. Python 3.13 local pytest: 19 passed with actual ephemeral Ed25519 signatures and filesystem fixtures (18 rejection cases). Exact verifier/test blobs `b87567ad509c75716f95e19333b3c9c9f5f1fcca` / `f4daca99e194389f638bce19058c73bbf87ccd15`; all four unchanged signer/export/manifest/prepare dependency blobs matched HEAD. No actual npm restore, SDK build, APK contents check, production keys, OCR runtime or CI executed. Build-time staging is operator-controlled; runtime verification remains mandatory. This is a gate, not evidence that the actual vendor pack meets the existing limits. See [WEB-SHELL-SIGNING.md](WEB-SHELL-SIGNING.md).

**Post-Astra checkpoint (2026-12-05).** Five independent findings (A1/A3/A4 P1; A2/A5 P2) have correction candidates in four commits through `cdcd13c80b0d0ddff750eafa8ad78e2e6228318d`. 160 targeted local assertions pass (112 added); real npm vendoring, native SDK/physical acceptance and remaining RC1 gates still open. See [independent audit](ASTRA-AUDIT-RC1.md) and [resolution/evidence](ASTRA-AUDIT-RC1-RESOLUTION.md). No CI or release authorized.

**V21 continuation (2026-12-03):** reconstructible recorded custody configuration, explicit shared-trip reservations and immutable material-usage classification, 34 dictionary updates. Four isolated Python tests and 12,944 V8 assertions passed; full integration, migration/restore, physical and native acceptance remain open. See [the priority tracker](RC1-PRIORITY-TRACKER.md).

**V20 continuation (2026-12-03):** stable-ID offline activity/transfer checks and read-only parent projection, recurring directional transfer policies/reminders, persistent annual holiday proposals with explicit confirmation, bounded pinned-generation recovery discovery on three native stores, and localized help. Additive migration and new integration contracts; actual isolated 3 Python tests and 12 V8 assertions passed. Integrated, native, physical and migration/restore acceptance pending. See [the eleven-priority tracker](RC1-PRIORITY-TRACKER.md).

**Cross-priority continuation (2026-12-03):** native verified-generation reads and CA record candidate; recurring checklist policies, activity reminders and stable-ID summary; explicit named-holiday batch and account-based transport overlap. Four additional draft-language fallback corrections. See [the eleven-priority tracker](RC1-PRIORITY-TRACKER.md) for precise evidence and remaining gates. No integrated release acceptance.

**Archive quota and bounded catalogue browsing — 2026-12-03.** B12/P1.9: limits of 500 active material IDs and 100 active structured models apply to creation and restoration, not historical archived identities. Preserve archived records and all snapshot references; no automatic deletion or reuse of IDs. Indexed active-only views and separate archived ID-cursor pages (20 default, maximum 50); legacy combined endpoints return explicit HTTP 413 before sorting an oversized archive, not silent truncation. Archive sections lazy-load, replace pages, permit explicit restore and preview of archived models; existing labels reused. Additive indexes only, schema V19 retained. Actual isolated FastAPI/SQLite pytest: 34 passed in 2.55 s; expanded catalogue quota regression traversed 499 archived materials and 100 archived models, checked active-only bounds, role restrictions, creation and restoration at limits and reactivation after a slot is freed. Exact tested catalogue module `763d8d2c7329dd5a40aca1155718e0ee318f8572` and test `e52839a34999a0099d0dfb8e5e271556fcab0790`. 28 V8 assertions on the complete structured-packing and archive page helper test via adapters (16 existing + 12 new); complete candidate JS syntax checked, no DOM/browser execution. Full integrated API, concurrent archive paging, NAS CPU/RAM, disk growth, native and CI acceptance remain open. No schema downgrade, offline grant, native trust or release change.

## First-release audit corrections — V19 (2026-12-03)

**Pre-release audit correction — first public release (2026-12-03).** Owner explicitly excludes rollback to older distributed server releases. CI no longer fetches unavailable historic V5/V14 Git commits. Synthetic schema migration and current-version backup/restore remain mandatory; local verified-shell recovery/controlled generation rollback and preservation of queues are distinct requirements and remain. The optional historical utility now expects V19 but is not a release gate. Release metadata test now checks the content-addressed cache and exact injected bundle ID, not an obsolete fixed cache label. Browser job independent of backend tests, Chromium path configurable, real shell lifecycle and locale runtime contracts scheduled; Android exact Gradle BC 1.87 Java package/TLS contracts, Swift CryptoKit/grammar and Windows signed-store console contracts added to manual workflows. No CI triggered; hosted dependencies, SDKs and all runner executions remain pending.

V19 adds a nullable transfer context-history watermark plus child/entity/history index. New confirmations store the watermark; a later recorded custody/event/options edit invalidates the snapshot even after edit/revert. Existing V17/V18 snapshots with unknown watermark remain readable and cancelable before departure, never silently reauthorized. This is deliberately conservative per child, may invalidate otherwise unaffected lists, and is not exhaustive historical reconstruction; changes outside tracked history still require additional coverage. Event-options changes now append distinct history and bind activity revision; integrated route and history display not run. New /page endpoints on both checklist types use child/date-bound exclusive (at,id) keyset cursor, default 20 max 50; legacy bounded list unchanged for compatibility. UI renders one page, first/next navigation, avoids old form responses closing/replacing a newer form, refreshes Tomorrow's civil range from server day and polls when open. Exact immediately preceding identical child check can be retried without additional mutation/history, only while still authorized and future; older, changed, or ambiguous operations remain conflicts. Not a general offline operation receipt/grant. 34 isolated pytest passed in 2.26s (3 new), real FastAPI/SQLite and synthetic auth/plan fixtures; exact module/test hashes verified. 23 V8 page/editor lifetime assertions on actual source with DOM adapters, full JS syntax checked; not a real browser. 68 localized labels added across all 34 active dictionaries, structural verification only. V18→V19 populated fixture/current restore and event-options integration source pending full CI. B10 actual performance, B12 catalogue archive quota, robust midnight/device/browser acceptance, stable offline ID grants, recurrence, reminder aggregation and native P1s remain open. No schema downgrade, deployment, release, tag or public change.

## Structured checklist history (2026-12-03)

Detailed event/transfer history now has bounded read-only APIs and lazy paginated UI, owner/parent access, cancellation history, immutable revision cursor, no actor account IDs in responses. 31 isolated FastAPI/SQLite tests passed (2 new), 14 V8 assertions, six existing locale labels present in all 34 dictionaries. No schema change; V18 remains current. Integrated API/browser and native acceptance remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Structured activity checklists — V18 (2026-12-03)

Parents can explicitly assign structured equipment models to selected visible upcoming one-off activities for multiple children, with a revision-bound preview and atomic confirmation. Stable material IDs, quantities, independent snapshots, child-only online check/uncheck, cancellation and retained history. Edited events become read-only even after edit/revert; a rescheduled occurrence requires a fresh review. Existing name-based event material and offline operations are unchanged. Seven new isolated FastAPI/SQLite tests passed alongside the 22 catalogue/transfer tests; 23 V8 selection/timezone assertions passed (13 activity, 10 transfer). Three new and three revised localized fields across all 34 active dictionaries. Full app/migration/restore, browser and device acceptance remain pending; recurring assignment, cross-occurrence ID deduplication, relative reminders, detailed history UI and offline grants remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Household transfer checklists — V17 (2026-12-03)

Parents can select real upcoming direct household transitions and explicitly confirm per-child snapshots from structured packing models. Revision-bound preview, atomic writes, distinct material IDs, quantities, child-only online check/uncheck, cancellation and retained history. Stale or past transfers cannot be checked. The Tomorrow view shows progress and stored historical snapshots; no automatic recurrence, relative reminders, structured event assignment, detailed action-log UI or offline grants yet. Seven new isolated FastAPI/SQLite tests and all 15 catalogue tests passed (22 total); 10 V8 helper assertions passed. All 34 dictionaries updated. V17 init/restore and migration regression source updated; full application, real planner/auth, DOM, migration/restore and physical acceptance remain unexecuted. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Structured equipment catalogue — V16 (2026-12-03)

Stable material IDs independent of names, categories and quantities in reusable structured draft models, optimistic revisions and reversible archive/restore. Existing legacy templates, material labels, event checks and queued child operations remain untouched. Separate admin UI and API, no assignment to events/transfers yet. 15 actual isolated FastAPI/SQLite tests passed; 16 V8 helper assertions; nine new keys in all 34 active dictionaries, English fallback for unreviewed beta notices. Migration/restore source updated to V16; integrated app/migration/browser and physical acceptance pending. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Windows store and family household filter — 2026-12-03

Standalone Windows signed generation store and tests added; no .NET SDK, so compilation and execution remain pending. The production client is unchanged. Family agenda now filters effective start-of-event custody by child/home ID and preserves overlap flags, with separate conflict/unassigned statuses. 11,131 V8 assertions and three isolated SQLite fixture tests passed; all six reused labels exist in all 34 active dictionaries. Full API/browser/native acceptance, transport responsibility, historical custody reconstruction and authorized shell activation remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Vacation split review checkpoint — 2026-12-03

Mandatory preview revision, effective household and complete interval validation in family timezone, preserved linked rule IDs and read-only exact no-op confirmation. Eight SQLite fixture tests pass; integrated API/DOM acceptance remains pending. Named annual holidays and transfer checklists remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Android Ed25519 compatibility checkpoint

Lightweight Ed25519 verification is wired into the existing Android shell verifier without changing TLS or activating a local WebView shell. 18 verifier + 19 store JVM contracts passed with BC 1.80 on OpenJDK; Gradle pins 1.87, which was not restored or built here. API 26–32 and 33+ acceptance, production pin distribution and activation remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).


## Calendar grid and exact-source validation — 2026-12-03

Family calendar now displays a bounded graphical civil-day grid (one day, rolling seven days, actual calendar month), month aligned to locale week start when available, selected-day detail and activity-type checkboxes. Multi-day events appear on every overlapping family civil day, with exclusive end and DST-safe timezone projection. Only two preview chips per day; full cards only for selected day. Existing per-child conflict and sibling simultaneity flags are retained even if an activity filter hides another event. No new locale keys or server writes. This is a day-grid, not an hourly time-axis/transport solver; home filtering and physical browser/DOM/layout acceptance remain open. See [the audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md). All native, integrated, language and physical acceptance gates remain open.

## Follow-up audit — 2026-12-03

Cache audits now consume a single response stream, cancel retained invalid bodies, enforce exact protocol-1 manifest fields/types and permit offline reinstall only after verifying the entire exact generation. Packing batch confirmation binds event history and displayed child name. Custody review binds target-rule history and treats exact no-op confirmation as read-only, without history or device refresh. All legacy protocols and the eleven-priority scope remain unchanged. See [the audit](AUDIT-RC1.md) and [the retained priority tracker](RC1-PRIORITY-TRACKER.md). Targeted isolated evidence only; full acceptance remains open.

Audit ciblé RC1 : [rapport](AUDIT-RC1.md) et [onze priorités](RC1-PRIORITY-TRACKER.md). Corrections du cache, de la prévisualisation, du coût de l'agenda et du formulaire de garde ; stockage iOS candidat. Validation intégrée et native toujours ouverte.

Continuation des onze priorités : [suivi détaillé](RC1-PRIORITY-TRACKER.md). Export et stockage Java vérifié du paquet signé, application groupée de matériel, prévisualisation/copie de garde, agenda multi-enfants et nouvelle passe linguistique. Contrats isolés réussis; Chromium bloqué par la politique de l'environnement. Enrôlement dynamique, activation native, tests intégrés et validation humaine restent ouverts.

Campagne onze priorités : [suivi principal inchangé](RC1-PRIORITY-TRACKER.md). Bornage du cache, sécurité CA native Android, candidats Swift/.NET, navigation Windows, test de réouverture hors ligne, agenda superposé, progression matériel, garde avec révision et 109 libellés bêta corrigés. Contrats isolés réussis; tests intégrés et validation native en attente.

Tranche vérification native : primitive Java indépendante Ed25519/SHA-256, 15 contrats JVM réussis avec signature synthétique interopérable Python. Intégration dans le cycle d'activation, compatibilité Android 8–12, vérificateurs iOS/Windows et validation appareils restent ouverts.

Tranche signature du paquet web : outil indépendant Ed25519 de signature/vérification hors ligne, recalcul des empreintes à partir du candidat et épinglage externe de la clé et de la version. 12 tests isolés réussis. Signature de publication, intégration native obligatoire, rotation des clés et validation de la chaîne de distribution restent ouvertes.

Tranche P1 matériel : modèles de listes modifiables, copie explicite dans le formulaire d'activité et fusion sans doublon exact, CRUD admin avec révisions. 13 tests API/SQLite isolés et 7 assertions Node réussis; 34 dictionnaires complétés. Tests intégrés, quantités, catégories, identifiants stables, transferts et rappels de modèle restent à traiter. Le cold-start iOS générique reste une porte d'architecture WebKit, non contournée.

Tranche cold-start du 3 décembre : récupération limitée de la sélection du shell après perte du marqueur/cache, sans changement de version sous une page active, restauration des seuls octets vérifiés. Contrat Node réel avec doubles réussi. Éviction complète sans réseau, support WKWebView, cycle de vie navigateur/appareils et confiance Android dynamique restent des portes distinctes.

Tranche localisation du 3 décembre : 300 libellés de jours, départ et report de rappel examinés dans les 30 langues bêta, 266 corrigés; contrôles structurels ciblés réussis, tests intégrés et validation sémantique humaine encore nécessaires. Aucun changement de la confiance Android ni du périmètre des langues.

Tranche localisation/cold-start : 390 libellés quotidiens examinés dans les 30 langues bêta, 360 corrigés; contrôle structurel des 34 dictionnaires et des ressources natives/catalogue/tables intégrées. Repli de langue résilient et traitement des réponses passerelle 502/503/504 en lecture. Contrats JavaScript isolés réussis; validation humaine intégrale, mises en page et appareils réels en attente.

Tranche confiance Android : contrôle en lecture seule du dossier privé, empreinte et domaine explicites au build; 27 tests réussis. Enrôlement arbitraire sans recompilation exige une architecture distincte; SDK et appareils restent à valider.

Tranche cold-start : vérification à l'utilisation du cache, réparation exacte et protection de la réinstallation d'une ancienne version. Contrat Node réussi; démarrage physique, éviction totale du stockage et coût client restent à examiner.

Tranche rappel local iOS : report unique d'une minute, identité persistante, annulation des rappels incompatibles et garde des réponses asynchrones. Contrats Foundation Swift réussis; SDK, notification réelle, cold-start et revue linguistique complète restent ouverts.

Tranche rappel local Android : report unique d'une minute borné par départ/expiration, action locale non exportée et état persistant. 22 assertions Java SDK-free réussies; iOS et notifications physiques restent à valider.

Tranche reprise native : récupération du renderer Android, diagnostics TLS/HTTP iOS, gestion des processus WebView2. Contrats Foundation Swift réussis; builds et essais de crash réels, démarrage hors connexion complet, rappels locaux et enrôlement générique restent ouverts.

Tranche installateurs Windows : recettes distinctes x64 par utilisateur, préflight des dossiers publiés, préservation prévue des profils et suppression conditionnelle de l'autostart. 16 tests Python réels réussis; compilation Inno, signature, installation/désinstallation et sauvegarde physique restent à valider.

Tranche widgets/rappels natifs : date d'expiration explicite, changements d'heure, reprise Android et timeline iOS. Contrats JS, Java et Swift réussis; builds mobiles, notifications physiques, démarrage hors connexion complet et installateurs restent ouverts.

Tranche LAN : utilitaire d'annonce temporaire partagé Windows/Linux/NAS/Pi, indépendant du serveur et des données. 18 tests Python réels avec doubles réseau; intégration matérielle, packaging et diffusion multicast restent à valider.

Tranche HTTPS Android : générateur d'une configuration de confiance limitée à un hôte DNS, variante privée facultative et diagnostic TLS distinct. 15 tests Python réels réussis; build Android et association/renouvellement physiques, enrôlement générique restent ouverts.

Tranche offline RC1 : focus, minuteur visuel local, préférences d'accessibilité et thème sur l'appareil. Contrats JS réussis. Report des rappels serveur en ligne; clients natifs, HTTPS et notifications locales restent à poursuivre.

Tranche offline RC1 : négociation de compatibilité et rejeu isolé, protection des reçus incomplets et des fenêtres concurrentes. 22 tests Python isolés et contrats JS réussis. Validation interversions réelle, inventaire des actions quotidiennes et clients natifs restent ouverts.

Tranche offline RC1 : revue et abandon individuel des conflits, neutralisation des capacités rejetées, récupération des anciennes files expirées. Contrats JS avec doubles réussis; tests navigateur réel, concurrence, compatibilité et protections de mise à jour restent à poursuivre.

Tranche offline RC1 : annulation des validations du jour en rotation, avec vérification du participant effectif partagée avec le moteur de planning. Tests isolés réussis; conflits explicites et validation intégrée restent à poursuivre.

Tranche offline RC1 : projection des périodes de garde et des objectifs de récompense sur la fenêtre locale; demande différée après les validations, contrôle réel serveur. Tests isolés réussis; validation intégrée, résolution des conflits et rotation à poursuivre.

Deuxième tranche offline RC1 : création et complétion atomiques d'une nouvelle tâche personnelle du jour, avant son premier reçu. Tests isolés réussis; validation API/navigateur, projection de garde et récompenses hors connexion restent à terminer.

Dernière tranche offline RC1 : annulation signée des validations du jour, sous-checklists et garde encore applicable, avec révision anti-rejeu. Tests isolés réussis ; validation intégrée, rotation et autonomie des nouvelles tâches personnelles restent à terminer. Voir `RC1-REMAINING-WORK.md`.

Dernière version candidate : v0.9RC1 (schéma V15, déploiement non confirmé). La branche active `release/v0.9RC1` couvre les travaux restants de FINAL-RC-COVERAGE.md et les portes de validation de PHYSICAL-ACCEPTANCE.md. RC2 reste inactive jusqu'à autorisation explicite du propriétaire. Les anciennes étapes ci-dessous restent historiques. V0.1.1 : démarrage et API validés sur NAS, 34,25 Mio, CPU ponctuel 0,27 %. V0.1.0 : déploiement validé. Tailscale/HTTPS et PWA réelle restent à valider. Les jalons sont internes; pas d'installation NAS requise entre eux. `SPECIFICATION.md` contient les exigences détaillées, ce fichier fixe l'ordre de la campagne selon la dernière discussion.

| Jalon | Périmètre | Porte de qualité |
|---|---|---|
| 0.1.2 baseline | Audit code existant, catalogue, association durable, 4 langues, CI | Suite existante, navigateur, build, migration; noter les échecs réels |
| 0.2.0 Planning Engine | Foyers et permissions, garde horaire, cycles N jours, hebdomadaire/mensuel/ordinal, semaines A/B, exceptions, agenda scolaire/extrascolaire et familial, jour/semaine/mois/année, préparation/départ/transport par contexte, tâches relatives, conflits, duplication | Cas garde lundi à lundi, week-ends 1/3 et alternés, mercredi-samedi, jours sans école, DST, chevauchements, isolation et historique |
| 0.2.1 Holidays & Travel | Vacances par enfant/pays/autorité, OpenHolidays et adaptateurs officiels, cache, règles garde vacances, journées pédagogiques, séjours/camps/stages/voyages, bagages et routines temporaires | Sources idempotentes, données indisponibles, Noël, garde/reprise, stage de jour et camp nuitées, multi-fuseaux |
| 0.2.2 Design & Library | Catalogue éditable tâches/matières/activités/matériel, couleurs/icônes/avatars, thèmes, glisser-déposer, sous-listes, focus, accessibilité et UI enfant/admin | CRUD et historique, UI mobile/desktop quatre langues, contrôle clavier et contraste |
| 0.3.0 Smart Reminders | Web Push conditionnel, X min/jours avant préparation/départ/activité/échéance, report, silence, son et animations, compte à rebours, minuteur | Simulateur et tests de planification, déduplication et reprise; push réels sur appareils à valider séparément |
| 0.4.0 School Intelligence | OCR navigateur, Excel/Word/PDF/CSV/ICS, validation et conflits import, catalogue matériel, cartable/sport, journal de classe, devoirs/examens, IA locale facultative | Fixtures synthétiques variées, doublons, erreurs, checklist fiable, aucune IA obligatoire |
| 0.5.0 Mobile Apps | PWA hors ligne, file d'attente et synchronisation, conflits, QR/lien durable, Capacitor Android APK, widgets/notifications locales, iOS selon faisabilité | Tests hors ligne et reconnexion, build Android si outils présents, signatures/installation physique et iOS explicitement conditionnels |
| 0.6.0 Family Experience | Statistiques non compétitives, transports et conflits, notes/aide, calendriers externes facultatifs, modèles, API/webhooks/Home Assistant, langues supplémentaires selon relecture, gamification facultative non punitive | Droits, intégrations simulées, export/import, absence de comparaison imposée |
| 0.9.0 Public Beta candidate | Audit sécurité, confidentialité/RGPD, sauvegardes, upgrades, docs, AMD64/ARM64 si validés, licences, tests externes | Rapport de sécurité, migration et rollback, build reproductible, aucun blocage critique; validations externes à obtenir |
| 1.0.0 Public Release | Stable après essais familiaux, validation NAS, appareils et licences, décision publication humaine | Ne pas déclarer atteint sans preuves physiques et feu vert humain |

Objectif de campagne : candidat intégré 0.9.0 (ou meilleur état vérifié) qui couvre le maximum du périmètre 1.0, rapport de couverture traçable, tests, documentation et image exportable. Aucun déploiement automatique. Les jalons 0.2 à 0.6 doivent conserver les fonctionnalités déjà existantes. Les dépendances de calendrier et de données précèdent les notifications, l'import et les interfaces natives. Les tests de sécurité/migration/i18n sont transversaux.


Ajout utilisateur du 2 décembre 2026 : météo facultative par foyer, commune configurée par adulte, garde et cache partagé, icône/température, min/max et conseils facultatifs. Validation dans la RC (schéma 15), sans déploiement.


RC1 documentation/packaging: bilingual family-facing homepage, detailed gallery and installation kit from exact verified RC1 image. RC1 continuation: guided setup improvements and ARM64 evaluation; native SPK/QPKG only after platform validation and maintenance review. No store availability claimed.


RC1 continuation (owner decision, December 2, 2026): approved child/checklist identity (large logo plus square mobile icon); native ARM64 Pi 4/5 image and compatible fresh-install helper. Prepare eventual public distribution only; verify license, dependency attribution, repository history/secrets and public documentation before owner approval. Do not publish or deploy automatically.

Décision propriétaire : RC1 conserve 34 langues (4 principales + 30 bêta) ; seuls les huit packs mis en quarantaine sont retirés. Aucune réintroduction sans autorisation explicite et revue linguistique.

**Nouvelle campagne RC1 prioritaire :** [Offline-first et Windows](OFFLINE-FIRST-WINDOWS.md), tranches A à G. Le noyau enfant et les prototypes Windows ne valent pas validation de l'administration hors ligne, des appareils natifs ni de l'installateur final.

Clarification : supprimer du périmètre le CRUD administratif hors ligne et tout mécanisme de brouillons persistants. Consultation parent hors ligne, formulaire courant seulement, sauvegarde explicite sur serveur connecté. La synchronisation différée est réservée aux actions quotidiennes autorisées.

Campagne offline-first/Windows : progression et validations isolées dans [OFFLINE-FIRST-WINDOWS.md](OFFLINE-FIRST-WINDOWS.md). Pause CI sur instruction propriétaire ; préserver les tests et réserver la campagne complète à la fin, sans déclarer les nouveaux commits validés avant leur exécution.

Décision propriétaire : supprimer Fly.io et le déploiement cloud du périmètre actif ; concentrer les efforts sur Windows, NAS, Pi, HTTPS local et fonctionnement autonome. Ne pas réintroduire de cible cloud sans accord explicite. CI manuelle jusqu'à validation finale autorisée.
