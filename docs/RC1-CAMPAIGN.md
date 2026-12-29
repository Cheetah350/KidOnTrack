# Journal de qualification RC1

## UX-FAM-09 · Le sac illustré des 5–7 ans

La liste du prochain départ associe un dessin, le libellé du parent et une case de 44 × 44 pixels. L’enfant peut toucher toute la ligne. Les quantités restent visibles. Chaque ligne expose une seule case avec son libellé aux lecteurs d’écran. La présentation des autres profils reste compacte.

Les dessins vectoriels sont créés pour KidOnTrack et intégrés à l’application. Le choix du dessin utilise un vocabulaire local multilingue et tient compte de la piscine pour quelques termes français ambigus. La couverture dépend des mots employés. Un sac apparaît par défaut. Aucun libellé familial ne quitte l’appareil pour cette recherche et aucune donnée enregistrée ne change de format.

**Contrôle reproductible.** `python -m tests.browser_departure_bag` parcourt les quatre tranches d’âge et le profil par défaut. Il vérifie la taille des cases, les gestes sur le dessin et sur le texte, les quantités, le clavier, les libellés inconnus, la reconnexion et l’absence de dessins supplémentaires dans les autres profils. Les essais physiques sur tablette restent en attente.

## UX-FAM-08 · Préparer mon sac

Depuis **Aujourd’hui**, l’enfant ouvre **Préparer mon sac** sous **Prochain départ**. La liste regroupe les affaires de l’agenda et celles du modèle lié à cette sortie. Deux serviettes correspondent à une case indiquant la quantité. Deux lignes provenant de listes différentes restent indépendantes, même si elles ont le même nom. L’enfant garde la main sur **Tout est prêt** et **Je pars**.

La sélection utilise l’enfant, l’identifiant de la série et la date de l’occurrence. Le jour du calendrier familial sert à chercher la liste, même quand les fuseaux diffèrent. Un départ déjà confirmé est écarté pour cette date et cette heure. Les anciennes copies hors connexion nécessitent une nouvelle synchronisation avec le serveur mis à jour pour relier les modèles à leur activité.

**Vérifications reproductibles**

- `python -m tests.browser_departure_bag` simule une tablette 8–11 ans avec deux sorties de même nom. Il vérifie le clavier, les gestes tactiles, les échecs de lecture et d’écriture, la reprise après reconnexion, une sortie sans matériel et la lecture seule au-delà de demain. Les captures utilisent une famille fictive.
- `tests/test_event_checklists.py` vérifie le périmètre enfant, la date et l’annulation de la liste. `tests/test_offline_structured_core.py` et `tests/test_offline_window.py` vérifient le lien entre la copie et l’occurrence. `node tests/offline_queue_contracts.cjs` simule une coche pendant une actualisation.
- Les libellés sont présents dans les 34 langues. Les 30 langues bêta gardent leur statut de brouillon. Les essais sur appareil physique restent à faire après la prochaine compilation autorisée.

## UX-FAM-07 · Confirmations visibles dans les navigateurs intégrés

L’audit a relevé 23 appels directs à `confirm()` après les deux correctifs précédents. Le nombre correspond à des emplacements de code, plusieurs boutons pouvant partager un gestionnaire. Les opérations suivantes passent par le dialogue commun, y compris les demandes ouvertes au-dessus d’un formulaire.

| Fichier | Appels remplacés | Parcours |
| --- | ---: | --- |
| app.js | 2 | Données locales à la reconnexion, archivage de tâche ou routine |
| calendar_sync.js | 2 | Déconnexion et synchronisation d’un calendrier |
| extended.js | 10 | Checklists, matériel, règles de transfert, modèles, événements du foyer, accès d’un parent, modifications scolaires et import de documents |
| family_experience.js | 3 | Récompenses, répartition de vacances et règle annuelle |
| manual_holidays.js | 1 | Suppression de vacances saisies |
| offline-window.js | 2 | Conflits et effacement local, y compris les écrans parent et les anciennes copies |
| planner.js | 3 | Annulation ou rétablissement d’une date et suppression d’une série ou d’une règle |

La confirmation place le focus sur **Annuler**. Le texte est rendu sans interpréter le HTML, le contenu long défile et une fermeture sans validation ne vaut jamais accord. Le remplacement du formulaire, de la page ou de la session invalide le choix. Les aperçus du calendrier et des vacances deviennent caducs si les champs changent pendant le chargement. Les formulaires affichent leurs messages directement. Les liens scolaires donnent accès à une adresse sélectionnable dans les clients signés et la licence des icônes se lit sur place.

Le client Android signé utilise le sélecteur de documents local pour les imports ICS, CSV et documents. Le résultat doit correspondre à la requête et à la page d’origine. Un seul document avec droit de lecture est accepté. Le profil, les autorisations générales de fichiers et le filtrage de navigation restent inchangés.

**Contrôles reproductibles**

- `tests/test_visible_dialogs.py` surveille les appels directs au navigateur et les oublis d’attente d’une confirmation.
- `python tests/browser_smoke.py` simule les dialogues du navigateur désactivés et contrôle le premier plan à 320, 800 et 1 280 px, le clavier, la déconnexion, les saisies, la disparition du formulaire et les liens intégrés.
- `python -m tests.browser_release` couvre les récompenses, l’agenda et l’annulation de l’effacement d’une copie hors ligne contenant une action en attente. Le nom accessible de la case hors ligne comprend le repère du matin depuis UX-FAM-06.
- `python -m tests.browser_audit` contrôle notamment l’annulation puis la suppression effective d’une période scolaire. `python -m tests.browser_setup_guide` contrôle la garde.
- Un essai local complémentaire avec réponses simulées a contrôlé un aperçu de vacances devenu périmé, l’annulation, la protection de la validation en cours et l’application d’une synchronisation d’agenda sans contacter de fournisseur.
- Compilation Java locale et 12 essais JUnit sur la JVM avec classes Android, dont deux pour les demandes de sélection et les réponses invalides. Ces essais ne lancent pas le sélecteur système sur un appareil.

**Résultats locaux**. La suite finale a réussi avec 1 209 tests Python et les contrôles JavaScript. L’audit Chromium a réalisé 81 contrôles de langue, 205 navigations, 51 sélections de rubrique et 415 clics explicites. Les parcours Chromium de base, d’installation, d’assistant et de qualification ont réussi. L’inventaire des appels est exhaustif pour les appels directs du code partagé. La couverture dynamique porte sur les parcours testés.

**Recette physique en attente**. Refaire les confirmations sur téléphone et tablette Android, ainsi que sur iPhone et iPad. Sur Android, ouvrir et annuler les trois sélecteurs, choisir un document de test, vérifier son aperçu et interrompre un choix par changement de session. Les vérifications locales ne constituent pas une recette exhaustive de tous les modèles et versions du système.

## UX-FAM-06 · Distinguer les tâches du matin et du soir

La vue par étapes des 5–7 et 8–11 ans et le mode focus indiquent la routine au-dessus du titre. Le premier groupe s’appelle « Prochaine tâche » pour éviter de présenter une tâche du soir comme immédiatement exigible. La progression, l’ordre et les droits restent identiques. Les autres vues conservent leurs titres de groupe.

Chaque occurrence de la copie hors ligne conserve la clé de sa routine standard ou son nom personnalisé. Une copie antérieure sans cette information reste utilisable sans repère jusqu’à la synchronisation. Aucune heure limite ne sert à déduire une routine. Les trois libellés standards sont présents dans les 34 langues, sans changement du statut des traductions bêta.

Recette sur famille fictive avec `python -m tests.browser_profiles`. Afficher deux brossages sans heure en mode 8–11 ans à 800 × 1 280 et 1 280 × 800, puis à 320 px. Vérifier les libellés accessibles, le mode focus, la consultation hors connexion et la validation indépendante du matin. Vérifier aussi les tâches personnelles ajoutées hors ligne. Les tests de `tests/test_routine_localization.py` contrôlent les trois routines et un nom personnalisé dans la copie hors ligne.

Les essais Chromium des profils et du parcours de base ont réussi, ainsi que les 1 208 tests Python et les contrôles JavaScript. Le thème sombre et un nom personnalisé long avec caractères spéciaux ont aussi été vérifiés à 100 % et 200 % de 320 à 1 280 px. Essai sur tablette physique en attente.

## UX-FAM-05 · Enregistrer après l’aperçu de garde

Sur le parcours de l’assistant, lorsque le navigateur intégré refuse les demandes de confirmation JavaScript, l’ancienne version restait sur l’aperçu sans envoyer la confirmation. Le scénario navigateur précédent acceptait systématiquement cette fenêtre. L’avertissement traduit dans les 34 langues fait désormais partie de l’aperçu. Le titre reçoit le focus et **Enregistrer** confirme précisément la règle affichée. Le serveur vérifie toujours la version du planning. L’éditeur signale une perte de connexion au serveur, sans sauvegarde automatique à la reconnexion. La fermeture est suspendue pendant l’envoi confirmé, comme pour la révocation.

Essais sur famille fictive avec `python -m tests.browser_setup_guide`. Annuler le séjour hebdomadaire, puis vérifier deux lundis de semaines alternées à 16 h, départ le lundi suivant à 8 h, y compris au changement d’heure. Couper l’accès au serveur pendant l’aperçu et le rétablir. Vérifier la confirmation explicite, l’unicité de la règle et ses dates relues depuis le serveur. Une coupure réseau signalée par le système ferme le guide conformément à la politique hors ligne. Un autre scénario force un rafraîchissement de la page pendant le chargement du guide pour vérifier la reprise au premier réglage incomplet.

Les tests Chromium de l’assistant et de la révocation ont réussi. L’audit navigateur a couvert 81 contrôles de langue, 205 navigations et 51 sélections de rubrique. Vérifications complémentaires en local sur famille fictive réussies pour l’annulation, la modification, la copie vers un deuxième enfant, le refus d’une confirmation périmée après modification concurrente et la protection pendant l’envoi. La suite locale exécutée pendant le développement a terminé avec 1 207 tests Python réussis et les contrôles JavaScript réussis. Les autres actions qui utilisent encore des confirmations JavaScript ont un périmètre distinct. Vérification sur téléphone Android à la prochaine compilation autorisée.

## UX-FAM-04 · Déconnexion d’un appareil

Le bouton de la version Android en essai pouvait rester sans effet. Dans Chromium, avec `window.confirm` qui renvoie faux comme en l’absence de gestionnaire de dialogue dans une vue intégrée, aucun envoi ne partait. Le nouveau dialogue commun reprend les libellés existants, sélectionne « Annuler » par défaut et conserve les contrôles de session et de connexion du formulaire. Le serveur reste seul responsable des droits. Les autres actions utilisant encore `window.confirm` restent à vérifier séparément.

Recette sur données fictives avec `python tests/browser_smoke.py`. Vérifier l’annulation avant envoi, le refus simulé et la nouvelle tentative, la révocation d’une seule session enfant parmi deux du même nom, puis celle du parent lui-même. Les essais Chromium à 360 px et le contrôle complémentaire à 320 px ont réussi, y compris le retour à l’écran de connexion au rechargement. Le contrôle complémentaire simule l’identification du navigateur Android, une perte de connexion du parent et deux dates identiques. La suite locale a réussi pendant le développement (1 207 tests Python et contrôles JavaScript). Les 45 contrôles ciblés et les essais navigateur ont été rejoués après les ajustements visuels. Une révocation ne garantit pas l’effacement à distance sur un appareil hors ligne. À reprendre sur Android physique à la prochaine compilation autorisée.

## Suivi du contrôle de `c1cabbf`

Le test isolé de la vue Demain ne chargeait pas le formatage de date utilisé dans l’application. Celui de la durée de vie du formulaire isolait le formulaire de ses aides de saisie. Les deux tests chargent désormais ces fonctions réelles et vérifient en plus la date traduite et le branchement de la validation. Le parcours dans Chromium et WebKit et la recette du paquet extrait ont réussi sur ce premier commit. Le contrôle Android API 35 a échoué pendant l’association synthétique de l’enfant. La seconde campagne conserve les exigences et ajoute les statuts HTTP d’une liste fixe de routes, sans corps, paramètres ni identifiants. Le résultat Android doit être vérifié sur cette nouvelle révision.

## Configuration sans codes techniques

Essais avec famille fictive dans Chromium en français de Belgique. Les parcours parent et enfant couvrent les 16 rubriques, les 22 outils des deux rôles et les sept étapes du guide. Les profils d’âge, l’affichage standard et la navigation en petit écran sont inclus. Un dialogue avec plusieurs états peut produire plusieurs captures.

- Garde. Tester une première arrivée un lundi à 16 h, départ le lundi suivant à 8 h et répétition toutes les deux semaines pendant le changement d’heure. Vérifier également le vendredi au dimanche chaque semaine. Aucune règle complémentaire n’est créée pour le deuxième foyer. L’enregistrement reste soumis à la revue du serveur.
- Vacances. Le parcours en ligne est facultatif. En Belgique, on choisit la communauté. En France métropolitaine, on choisit l’académie. Les autres choix dépendent de la couverture d’OpenHolidays. Le serveur utilise un cache des données publiques et ne communique aucun nom ni identifiant familial aux fournisseurs. Vérifier la prévisualisation sans création, l’annulation, la détection des doublons et le retour aux copies belges en cas de panne. Les modifications de dates suivies restent soumises à la revue existante.
- Ergonomie. À 320 px lors de la revue, la hauteur du formulaire initial d’une activité ponctuelle est passée de 2 349 à 911 px avec les mêmes données fictives. Le catalogue personnalisé passe de 3 283 à 569 px. L’ouverture des options révèle les réglages supplémentaires. La fin de l’activité est conservée à l’enregistrement. Les rappels liés à une tâche exigent une heure limite dans le sélecteur. Les formulaires de répétitions et de trajets n’exposent plus de JSON.
- Limites. Les réponses des calendriers scolaires ont été simulées. Les requêtes directes aux sources ont été refusées par le réseau de test. Vérifier les réponses réelles et la couverture par pays, les deux appareils mobiles et DSM avant toute conclusion sur une version installable. Les 30 langues bêta demandent une relecture. La revue des interfaces ne constitue pas une qualification de distribution.

## SPK 5 après `8ead133`

Dans le SPK 4, le bouton d’annulation visible appartenait à l’en-tête externe. Le contrôle automatisé ciblant le formulaire ne pouvait plus l’atteindre. Le SPK 5 intègre l’en-tête au formulaire. Essai local avec Chromium sur le code corrigé, dont annulation après reconnexion, non-restitution du brouillon, 81 vérifications de langue et 205 changements de page. La recette Android indique maintenant la phase associée en échec sans publier sa sortie brute.

## Reconnexion iOS

Sur `ac06a0a`, le simulateur a terminé le parcours enfant et le premier parcours parent. Après reconnexion le formulaire vide restait ouvert après le geste « Annuler ». Le bouton rejoint le titre, le formulaire annulé est détruit et le test vérifie la fermeture effective avant toute déconnexion. Contrôle du point de contact et du retrait de l’éditeur à 320 × 520 dans `browser_smoke.py`. Les contrôles de séparation des comptes restent obligatoires.

## Lecture des QR après `ac06a0a`

Le décodeur Android a échoué sur quatre des sept images initiales, selon la largeur et les arrondis de rendu. Le SPK 4 utilise une grille de pixels entiers avec les moteurs récents et une bordure blanche opaque. Essai local sur trois identités éphémères, avec un navigateur Chromium à 320, 390 et 1280 pixels. Le décodeur de l’application a relu 21 images sur 21, dont la carte du serveur, l’invitation et le PNG des assistants Windows et Linux. La prise de vue réelle reste à vérifier. Les tests de grille, d’identité, de compatibilité et de filtrage des diagnostics complètent cet essai.

## Réseau familial après `bc2bc20`

Le test Linux du prototype couvre sélection automatique de l’interface, collision du port, vérification TLS avec la seule autorité générée, création d’un parent, invitation à usage unique, refus du rejeu et conservation de l’autorité après migration sur copie. Le test du SPK de chaque commit reprend ce scénario sur un réseau Docker interne éphémère. Vérifier séparément DSM et ses ACL, DHCP, les scans réels, la confiance sur appareils et le fonctionnement du NAS après redémarrage. Le report iOS est annulé. La campagne ajoute à nouveau le simulateur Apple, sans préjuger de la signature ni de la distribution.

## Synology après `437c835`

Le premier SPK a été refusé à l’import par DSM pour demande de droits root. Le nouveau parcours natif remplace les appels au moteur Docker dans les scripts DSM. Les tests de cycle de vie exécutent désormais le service sur une boucle locale et une base jetable, avec conflit de port, reprise, migration et restauration. La recette Docker reste séparée.

Un essai local à partir du kit `46cdf51` a exercé le serveur embarqué, la création du parent et la reconnexion après migration en environnement Linux isolé. L’émulation QEMU du processeur Conroe a couvert l’import du serveur, SQLite, les fuseaux et Argon2. Elle ne reproduit ni l’Atom exact ni le noyau du NAS. La recette AMD64 reconstruit et teste le SPK du commit contrôlé avant de le conserver. Restent à qualifier sur DSM les droits, la signature, l’assistant, la persistance, le proxy, la consommation et le redémarrage.

## Installation familiale après `7ba72aa`

| Parcours | Preuve de développement | Limites restantes |
|---|---|---|
| Windows | Deux rôles compilés en Release avec le SDK .NET 10. Cible x64 et nouvel assistant Inno testé par la recette Windows. | Avertissement de compilation WindowsBase/WebView2 observé sous Linux. Vérifier l’interface, la confiance et le démarrage sur PC réel. |
| Debian et DSM | Deux paquets AMD64 construits sur un kit réel du commit intermédiaire `69a31e0`, extraits puis vérifiés. Construction des paquets depuis les kits dans la recette CI. | DSM et le moteur système du gestionnaire Linux sont simulés dans les tests de cycle de vie. Contrôler les permissions, polkit et les mises à niveau sur matériel. |
| HTTPS | Conteneur AMD64 isolé sans réseau externe, limite demandée de 256 Mio, création d’identité et contrôle du service par TLS avec vérification IP. Le build local fournit le certificat du proxy à pip et npm par un montage temporaire BuildKit. | Ni compatibilité de l’ancien noyau ni confiance des téléphones prouvées. Le proxy DSM reste à préparer. |
| Premier parent | Base SQLite jetable, concurrence, expiration, essais limités, permissions du marqueur, création unique et refus du rejeu. Chromium atteint le guide en sept étapes avec cookie Secure sur localhost. | Windows conserve la création locale dans le serveur. Aucune invitation à saisir sur un site externe. |
| Ergonomie | Les 34 choix de langue passent à 320 px. Quatre langues principales vérifiées jusqu’à 1920 px. Axe ne relève aucune violation des règles WCAG A/AA automatisées ciblées sur le formulaire et le diagnostic des vues contrôlées. | Les nouveaux textes web se replient en anglais pour les langues bêta. Les assistants des paquets sont bilingues FR/EN. Lecteurs d’écran et compréhension par des parents à tester. |

Le diagnostic réservé au parent administrateur affiche la version, les appareils associés et l’espace disponible. La date de certificat concerne le HTTPS direct géré par Linux. Le navigateur ne redémarre jamais le serveur et ne restaure aucune base. Les invitations existantes restent à usage unique. La découverte locale demeure facultative. Les captures proviennent de Chromium sur une base fictive.

[Guide et maintenance](INSTALL.md) · [Critères INS-01 à INS-06](SPECIFICATION.md) · [Recette à exécuter](PHYSICAL-ACCEPTANCE.md)

## Campagne famille

La décision du propriétaire après `fcd11450cb37f8ab159f5fcf951f8b5af2673691` lève le gel fonctionnel. La branche de travail et les conditions de publication restent inchangées. Les mesures et résultats des campagnes précédentes sont conservés ci-dessous avec leur périmètre.

| Parcours | Correction ou ajout | Vérification locale |
|---|---|---|
| Première visite | Un seul encart pour commencer avec le guide ou ajouter directement un enfant. Plus de filtre vide ni de bilan 0 / 0. Le formulaire de création standard propose uniquement le rôle enfant accepté par le serveur. Les coparents conservent leur parcours dédié. | `tests.browser_setup_guide` sur base temporaire, navigation au clavier, deux enfants, choix et reprise, écrans d’administration et passage hors ligne. |
| Guide | Comptes, foyers et garde, école, routines, tâches, appareils et semaine. Les formulaires existants gardent la validation et la confirmation. Le bouton de reprise relit les enregistrements, sans brouillon administratif. | Compte parent avec droits complets, contrôles en ligne, remise à zéro après perte de connexion. Sur HTTP l’association sécurisée reste indisponible. |
| Présentation | Le parent peut changer la journée par enfant sans date de naissance. Les pictogrammes locaux illustrent certaines routines. Le départ d’un autre jour laisse la place à l’activité en cours dans les quatre nouvelles vues. | `tests.browser_profiles`, édition réelle en FR et EN, 5 choix, 9 largeurs, texte à 200 %, action, annulation, focus, état après rechargement, démarrage hors ligne en 8–11 et reconnexion. |
| Continuité | Respect du profil lors de l’association et dans les données locales. Le mode hors connexion adapte les repères visuels et conserve la liste des opérations autorisées. Le profil ne donne aucun droit. | `test_display_profile.py` et `test_q2_https_lifecycle.py`, sauvegarde, migration V21, compatibilité, concurrence, isolation et révocation. |
| Ergonomie | Navigation latérale sur grand écran, barre basse et menu parent sur téléphone. Aide au repérage de l’outil sélectionné et de l’étape active sur petits écrans. | Chromium, parcours quotidien et audit de 81 contrôles de langue, 205 changements d’écran, 49 sélections de section et 401 clics explicites. |
| Langues et accueil | 30 nouveaux libellés par langue et 188 corrections. [Galerie](GALLERY.md) et deux README de 14 captures chacun, générées avec une famille fictive. | `tests.browser_family_languages` à 320 px dans les 34 langues, 34 612 entrées contrôlées sans erreur structurelle. Liens et images vérifiés localement. |

### Vérifications techniques

Le contrôle Gitleaks 8.30.0 du premier envoi `af22d01` a détecté deux occurrences du même mot de passe fictif dans le test local de présentation. Vérification dans une copie isolée avec rapports expurgés. Le test génère désormais une valeur aléatoire par exécution. Seules les empreintes des deux lignes historiques du commit `ada4f51` sont classées comme faux positifs. Le chemin, la règle et tous les nouveaux changements restent analysés. Un test contrôle la portée exacte de ces deux empreintes. Les contrôles de l’historique et des fichiers locaux ont été relancés.

- Sur le poste de campagne, `bash scripts/check.sh` a validé 1 106 tests Python et 25 programmes Node. Avertissement de dépréciation de TestClient avec httpx. Les changements ultérieurs de présentation ont fait l’objet de nouvelles vérifications Node et Chromium. Le SHA final et ses cinq workflows sont consignés dans le rapport de livraison séparé.
- Exécuter depuis la racine avec les dépendances de développement et les ressources OCR locales. Définir `TZ=Europe/Brussels`, `CHROMIUM` et `SCREEN_DIR`. Utiliser `python -m tests.browser_profiles`, `python -m tests.browser_setup_guide` et `python -m tests.browser_family_languages` en complément des sept essais Chromium existants. Pour les captures, copier uniquement les vues bilingues de `browser_profiles`. Ne pas diffuser de code d’association ou de profil réel.
- axe-core 4.10.3, règles WCAG A et AA disponibles jusqu’à 2.2, 21 contrôles sur des écrans de travail, dont les présentations, le guide, la semaine, la connexion, la vue parent, la vue enfant, le mode sombre et la liste hors ligne. Aucune violation signalée. Ces contrôles ne couvrent pas la lecture vocale, les capacités motrices ni la compréhension réelle des enfants.
- Mesure locale sur deux archives Git, `fcd1145` et `831a6b0`, sans pack OCR généré. Ordre ancien, nouveau, nouveau, ancien. Deux séries de cinq ouvertures Chromium par version, même fixture de six tâches, de la navigation au résumé prêt. Médianes de 502 ms et 509 ms. Aucun GET individuel de sous-étape dans les deux cas. La dispersion dépasse la différence. Aucune extrapolation au NAS.
- Migration additive et idempotente sur les bases de développement V21. `users.display_profile` prend la valeur `default` pour les comptes existants. Un ancien éditeur qui omet ce champ conserve le choix. Pour revenir à la vue classique, modifier le compte. Pour revenir au code précédent, arrêter l’instance de test et remettre la sauvegarde cohérente d’avant migration sur un volume séparé, puis contrôler intégrité et isolation avant toute réutilisation.

Le statut de publication reste **NO-GO**. Conserver les onze priorités, H02-01 P1 sur matériel réel, la recette Safari sur iPhone et iPad, Android et Windows, les contrôles d’accessibilité et de langues par des personnes, l’audit indépendant et les obligations de distribution. Aucun accès aux appareils de la famille ni déploiement.

## Point de départ

Branche publique release/v0.9RC1 contrôlée par git ls-remote, HEAD 79129b2aa7fa99a44d4b3c74f3fb92880cb0c983. Un commit après f6328e2, arbre de référence af0a45903ff804639fe018e50be87a835213fc8a confirmé. Préserver la correction [H02](RC1-H02-CONTENTION.md). Les cinq workflows push de cette base sont verts selon GitHub Actions ([principal](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415156), [Windows](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415121), [ARM64](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415095), [sécurité](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415125), [archive](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415061)). Résultats limités à cette base.

## Référence visuelle et technique

Python 3.13, dépendances contraintes, Node 24, npm ci, Chromium système et Playwright 1.57. Scénario smoke parent/enfant réussi. Captures Chromium de référence dans le dossier de preuves de la campagne, données synthétiques. Sur 390 px, la première case de la journée enfant commence à environ 810 px, derrière le bloc de départ sans événement. Six tâches non terminées déclenchent 30 GET de détail sur cinq ouvertures. Médiane navigation à résumé prêt 1 244 ms, mesure indicative avec compilation Docker concurrente. Ne pas extrapoler au NAS.

Reprise prévue par les tests de rejeu et effacement, revue linguistique, tableau de bord, audit navigateur, suite scripts/check.sh, image et qualification du SHA exact. H02 physique, distribution et validations humaines restent ouverts.

## Intégration de la campagne

| Tranche | Constat et résultat | Preuves |
|---|---|---|
| Tâches | 3 P1 corrigés sur les intentions périmées, l’auteur d’une validation partagée et la révocation en attente de transaction. 3 P2 sur la notification du rejeu, la charge SQL et la date d’un test. | [API, SQLite et mesures avant/après](RC1-BACKEND-REVIEW.md) |
| Appareil partagé | 2 P1 et 3 P2 corrigés. Effacement IndexedDB, double action, annulation et confirmation du retrait. | [Essais hors connexion](RC1-OFFLINE-REVIEW.md) |
| Langues | Libellés de reprise, tâches, conflits et calendrier corrigés. 1 247 valeurs de dictionnaire modifiées, replis inclus. | [Matrice des 34 langues](RC1-LANGUAGE-REVIEW.md) |
| Journée | P2. La prochaine tâche était repoussée sous le premier écran mobile. La validation apparaissait disponible avant la fin de la checklist. Les étapes bloquent désormais la validation jusqu’à confirmation du serveur. | [Référence enfant](screenshots/before-child-390.png), [résultat](screenshots/child-today-fr.png), [état terminé](screenshots/child-completed-fr.png) |
| Parent | P2. Le filtre actif n’accompagnait pas la création. L’action directe présélectionne uniquement l’enfant filtré. La fermeture au clavier restitue le focus. Les confirmations d’archivage identifient l’élément. | [Référence parent](screenshots/before-parent-1280.png), [résultat](screenshots/parent-dashboard-fr.png), scénario browser_daily |
| Agenda | P2. Une fin antérieure au début ou un intervalle supérieur à 367 jours pouvait laisser la vue en erreur sans contrôles. Les champs natifs refusent la plage et restaurent la borne précédente à la sortie du champ invalide. Création d’événement en tête de page. | browser_daily, février 2028 à 29 jours, ouverture du formulaire. browser_smoke, création et affichage de l’événement |
| Accessibilité | P2. Le formulaire partagé manquait de nom accessible. Titre associé au dialogue. Un test du nouveau raccourci a aussi détecté une perte de focus au chargement, corrigée avant intégration. | Clavier, sélecteurs accessibles et analyse axe-core ci-dessous |

Aucun P0 constaté dans le périmètre revu. L’incident P1 H02-01 conserve son statut physique ouvert. Le relevé est différentiel, sans certification de toutes les lignes du dépôt.

## Matrice du cahier des charges et des essais

Complément à [FINAL-RC-COVERAGE](FINAL-RC-COVERAGE.md). Les méthodes identifiées dans les vingt lignes historiques restent les références détaillées. La campagne ajoute les vérifications suivantes sans transformer les résultats partiels en acceptation complète.

| Exigences | Exécution locale | À vérifier séparément |
|---|---|---|
| §1–3, A01–A04, A06, A09, A13 | Tests FastAPI et SQLite de répartition, garde, retour à la configuration initiale, récurrences, horaires civils et restrictions de compte. Charges synthétiques pour 1, 2, 5 et 10 enfants. | Recette des foyers et charge simultanée sur matériel cible |
| §4–4 bis, A05, A11–A12, A14–A15 | Tests des séries, séjours, vacances, exceptions, aperçu et historiques. Chromium jour, mois, année, transferts et agenda commun. Fournisseurs externes simulés. | Flux de calendrier réel et scénarios sur appareils dans plusieurs fuseaux |
| §5, A07, A16–A17 | Comparaison étapes API du jour, fenêtre hors ligne et état SQLite, titres et variantes. Modèles, historique, validation et annulation via Chromium. | Inspection familiale des textes et usages sur appareils |
| §6, A08, A18 | Tests de rappels, révocation, association, rejeu, files et contrats de confidentialité. | Livraison push réelle en arrière-plan et après redémarrage |
| §7, A19–A20 | Chromium, contrôles linguistiques, OCR local sur image et PDF scanné, grille et aperçu. | H11, lecteurs d’écran, claviers virtuels et Safari installé |
| §8–9, A10 | Migrations de développement, sauvegarde, restauration, contrôles de session, de cache et du conteneur. | Test de restauration opérateur, signatures et preuves de distribution sur les binaires retenus |

### Onze priorités

| N° | Résultat dans cette campagne | Porte restante |
|---|---|---|
| 1 | Cache et intégrité, contrats Node et Chromium persistant | Appareils et stockage réel |
| 2 | Récupération du shell, migration partielle, quarantaine, révocation et effacement | Panne et reprise sur matériel |
| 3 | Android, contrats JVM et Python portables | CI APK, émulateur et démarrage à froid réel |
| 4 | Windows, contrats portables et profils Chromium | CI Windows, WebView2 et installation réelle |
| 5 | Natif Apple reporté en RC2 par décision propriétaire | Safari PWA reste en RC1, iPhone et iPad obligatoires |
| 6 | Contrats Android d’identité et d’admission des réponses | Enrôlement HTTPS et rotation réelle |
| 7 | Shell et OCR, contrôles de paquets et signatures de test | Vérification indépendante des paquets signés de production |
| 8 | 33 592 entrées, 0 erreur structurelle ou alerte du script. Relecture assistée documentée séparément. | Contrôle indépendant H11 |
| 9 | Checklists, conservation des coches et étapes groupées | Parcours en conditions réelles |
| 10 | Garde et fraîcheur des droits collectifs, API et SQLite | Répétition physique H02 |
| 11 | Agenda, sélections et chevauchements, 6 000 comparaisons Node | Réactivité sous charge matérielle |

### Interface et accessibilité

Les deux vues « Aujourd’hui » ont été capturées avant intervention puis comparées dans Chromium. Sur la journée à deux enfants, à 390 px, la première case enfant sans départ passe d’environ 810 à 557 px du haut. Un départ réel conserve ses commandes avant la liste. Une tâche terminée garde son titre lisible, une coche et le nom de la personne ayant validé. Le parent dispose d’une synthèse compacte et de filtres par enfant. Aucun classement. Les illustrations, palettes et logos sont locaux.

- Chromium, largeurs 320, 360, 390, 430, 768, 1024, 1280, 1440 et 1920, hauteurs 844 et 360. Pas de débordement horizontal du document sur les deux tableaux de bord synthétiques. Le bandeau parent reste défilant. Thèmes clair et sombre, réduction des animations, taille racine à 200 % à 390 px. Ces tests de fenêtre et de texte ne reproduisent pas tous les effets du zoom ou d’un changement d’orientation matériel.
- axe-core 4.10.3, règles WCAG A et AA 2.0, 2.1 et 2.2 disponibles. Zéro violation remontée sur connexion, parent et enfant dans les deux thèmes, création de tâche et calendrier. Vérification clavier Entrée, Échap, retour du focus, libellés, état désactivé et checklists. Pas de certification WCAG. Lecteurs d’écran, daltonisme, zoom natif et claviers virtuels restent à examiner.
- Audit Chromium de travail, 81 contrôles de langue, 205 clics de navigation, 49 sélections de section et 401 clics explicites. Le JSON produit par browser_audit distingue contrôles présents et actions réalisées. Le scénario de connexion et les intentions sont synthétiques. Les fournisseurs externes sont simulés. Le profil de cache et IndexedDB sont réels. Quatre essais complémentaires à 320 × 650 sur origine simulée, parent FR/NL et enfant FR/DE, ont vérifié annulation et confirmation d’effacement.
- Reproduction avec `SCREEN_DIR=test-artifacts python -m tests.browser_daily`, `python tests/browser_offline_storage.py`, puis les scénarios de [CI](../.github/workflows/ci.yml). Le deuxième test utilise un navigateur réel et simule l’origine. Les deux nouveaux scénarios sont autonomes et à lancer séparément de la CI.

### Mesures et contrôles de construction

Sur deux archives Git consécutives, même fixture, six tâches, cinq ouvertures Chromium, sans OCR généré, médiane de navigation jusqu’au résumé prêt de 512 ms sur 79129b2 et 478 ms sur 4d30af7. Les GET séparés d’étapes passent de 30 à 0. Le total des fichiers statiques suivis passe de 2 577 326 à 2 598 271 octets. Les temps ne constituent pas une garantie. Voir la matrice SQL pour la charge et les contre-exemples de temps mural.

Le premier passage intégré de scripts/check.sh a réussi sur les 1 082 tests collectés pendant les travaux et les 25 scripts Node. Les tests ajoutés en cours d’exécution nécessitent une nouvelle collecte sur le SHA final. FastAPI signale la dépréciation du transport httpx de TestClient. Les cinq groupes de contrats Java 17 ont réussi en conteneur JDK (15, 17, 18, 27 et 25 cas). Aucune compilation locale APK ou Windows. WebKit et Firefox ont rencontré un refus 403 du CDN Playwright. Réserver la qualification WebKit au runner prévu par le dépôt.

Docker rootless local, image AMD64 de travail, même Dockerfile avec ajout temporaire d’un montage BuildKit de la chaîne de confiance pour npm et pip. Deux charges ont terminé chacune 432 requêtes et les assertions métier. p50/p95/max en ms de 45/484/1030 et 82/573/2292. **Échec du seuil mémoire dans les deux exécutions.** Le moteur sans pilote cgroup indique 256 Mio dans HostConfig, 32 Gio dans memory.max et impute le groupe partagé à docker stats. Le second processus serveur atteint 122 024 Kio de VmHWM, 0 redémarrage et aucun OOM. Une observation de repos de 30 s après démarrage mesure 35 ticks CPU à 100 Hz, soit environ 1,17 % d’un cœur, au-dessus de l’objectif de 1 %. Cette courte mesure inclut les travaux de démarrage. Aucun seuil matériel validé. Ne pas modifier le test pour remplacer la mémoire du conteneur par celle du processus.

Les inventaires de l’image, du code OCR et des notices ont été générés. Les contrôles npm et pip-audit locaux ne remontent pas d’avis connu sur les ensembles interrogés. Bandit n’indique aucun résultat moyen ou élevé. Gitleaks 8.30.0 sans modification des règles a contrôlé l’historique de branche et l’archive applicative. Le répertoire de travail incluant les caches générés produit un signal générique dans un .pyc de test non suivi. Conserver cette distinction et vérifier à nouveau depuis un checkout propre. Aucun résultat n’autorise la publication.

### Reprise, construction et distribution

1. Vérifier la branche et le SHA, comparer `git rev-parse HEAD^{tree}`. Exécuter `bash scripts/check.sh`, `bash scripts/vendor-ocr.sh`, `python tests/browser_smoke.py`, `python -m tests.browser_release`, `python -m tests.browser_audit` et les tests complémentaires ci-dessus avec des données synthétiques.
2. Pour Linux, `docker build --platform linux/amd64 -t kidontrack:rc1 .` puis `bash scripts/check-container-load.sh kidontrack:rc1 test-artifacts/container-load.json` sur moteur isolé à cgroups effectifs. Garder [le transfert Podman et la procédure NAS](INSTALL-RC1.md). Vérifier ARM64 séparément.
3. Android, JDK 17, Gradle 8.9, SDK 35 et build tools 35.0.0, lancer depuis mobile/android `gradle --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest`. Pour Windows, suivre [la chaîne x64](../.github/workflows/windows-rc1.yml), contraintes Python plus windows/requirements-build.txt, PyInstaller, préparation des ressources de test signées, dotnet publish Server et Client, puis contrôles WebView2 et installateur. Ne distribuer aucun paquet de développement.
4. Avant migration, sauvegarde cohérente hors volume, vérification sur copie isolée et conservation de l’original. Initialisation V21 avec index complémentaire. Vérifier intégrité, clés étrangères, identifiants, historique et réassociation après restauration. En cas d’échec arrêter le candidat, conserver la copie pour diagnostic et rétablir ensemble l’état sauvegardé et le logiciel compatible conformément au [guide](INSTALL-RC1.md). Aucun downgrade implicite ni effacement de file.
5. Contrôler les cinq [workflows push](https://github.com/Cheetah350/KidOnTrack/actions?query=branch%3Arelease%2Fv0.9RC1) et leurs artefacts sur le même SHA. Le rapport externe de fin de campagne fournit SHA, arbre et liens sans modifier le candidat après qualification. Refaire H01 et H02 et les [contrôles physiques restants](PHYSICAL-ACCEPTANCE.md), dont PWA Safari, appareils partagés, notifications, restauration et OCR. Vérifier licences et correspondance des sources pour chaque binaire, notices, Unicode et données, signatures distinctes, confidentialité et accord du propriétaire. Voir [licences](LICENSE-AUDIT.md), [OCR](OCR-SOURCE-PROVENANCE.md) et [shell](WEB-SHELL-SIGNING.md).

Gel suspendu jusqu’à résolution des portes techniques dont H02. Publication interdite sans les validations humaines, linguistiques, matérielles, juridiques et de signature. Aucun autre report vers RC2.
