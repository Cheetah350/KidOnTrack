# KidOnTrack — Cahier des charges évolutif

**Décisions d'implémentation V20 (03/12/2026).** Autorisations hors ligne signées par ligne de matériel (versions 12/13), modification enfant de ses propres listes actives aujourd'hui/demain et rejeu avant le début; parent en lecture seule. Maximum 100 instantanés, 800 lignes et enveloppe 2 Mo, omission signalée pour préserver le planning essentiel. Transferts récurrents directionnels explicitement autorisés (20 règles actives, sept jours, rappel facultatif 1–1440 minutes); suspension sur changement de contexte/modèle, jamais de recréation d'une liste annulée. Politique annuelle persistante (20 actives, recherche bornée à 100 événements candidats), correspondance exacte du titre et de l'identité de la source, proposition des périodes publiées seulement; nouvelle confirmation obligatoire. Migration additive V20; validations intégrées et matérielles ouvertes. Voir le [suivi RC1](RC1-PRIORITY-TRACKER.md).

**Décisions d'implémentation RC1 (03/12/2026).** Politique de série explicitement autorisée par le parent, horizon glissant de sept jours, 20 règles actives maximum, aucune recréation d'instantané annulé, suspension sur révision modifiée. Rappel d'activité incomplet facultatif (1–1440 minutes); agrégation par ID stable des besoins distincts, sans déduire le nombre d'objets physiques. Vacances nommées : sélection explicite de cinq années maximum, même source/titre, révision et confirmation atomiques; pas de dates futures inventées. Transport : comptes parent complets actifs et signalement de chevauchements de réservations, pas de preuve d'impossibilité de trajet. Voir le [suivi RC1](RC1-PRIORITY-TRACKER.md) pour les limites et preuves.

**Décision d'implémentation RC1 — archives de matériel (03/12/2026).** Limites de 500 articles et 100 modèles actifs, appliquées aussi à la restauration ; les identifiants archivés et leurs références historiques ne sont pas supprimés. Consultation séparée, paginée (20 par défaut, 50 au maximum), prévisualisation des modèles archivés et restauration explicite. Les anciennes lectures combinées trop volumineuses sont refusées sans troncature silencieuse. Les index sont additifs, V19 conservé. Validation intégrée et mesures NAS en attente.

**Clarification propriétaire — première release (03/12/2026).** Aucun retour vers une ancienne release serveur distribuée n'est requis. Conserver les migrations de développement et la restauration cohérente de la version courante, ainsi que le retour contrôlé au paquet web vérifié et les files d'attente. V19 : l'historique de garde/événement/options enregistré invalide les instantanés de transfert même après modification puis retour; anciennes révisions inconnues en lecture seule. Pagination bornée par enfant et période, validation répétée exacte de la dernière action uniquement si encore autorisée. Pas de nouveau droit hors ligne.

**Décision d'implémentation RC1 — journal des checklists structurées :** lecture seule, historique détaillé de création et validation/dévalidation/annulation, quantité et identifiant instantanés, pagination par révision exclusive (20 par défaut, 50 au maximum). Parent complet et enfant propriétaire actif uniquement, sans identifiant de compte auteur exposé. Chargement à la demande dans les écrans de checklists d'activités et de transferts. Aucune modification du schéma V18 ni nouvelle autorisation hors ligne; intégration navigateur en attente.

**Décision d'implémentation RC1 — activités V18 :** attribution explicite d'un modèle structuré à des activités ponctuelles futures visibles, dans une fenêtre de 31 jours civils du foyer, au maximum 20 enfants et 20 activités par confirmation. Un instantané par événement, enfant et date locale de série; aucun rapprochement implicite avec les anciens libellés de matériel. Les activités récurrentes, modifiées par exception, exclues, masquées, passées ou archivées et les vacances sont exclues de cette première tranche. La révision inclut les données de l'événement et son historique. Toute modification ultérieure invalide l'instantané, même en cas de retour aux données précédentes. Seul l'enfant concerné peut valider en ligne; l'annulation conserve l'historique. Une activité déplacée le même jour après son horaire initial peut faire l'objet d'une annulation explicite de la checklist obsolète et d'une nouvelle confirmation. Les changements de date conservent les anciens instantanés. Récurrence, déduplication inter-événements, rappels, journal détaillé, droits hors ligne et validation intégrée restent ouverts.

**Décision d'implémentation RC1 — transferts V17 :** le parent prévisualise puis confirme explicitement les changements de foyer effectifs, contigus, entre deux foyers attribués distincts. Limites : horizon de 1–31 jours civils dans le fuseau familial, 20 enfants, 500 candidats et 20 transferts confirmés à la fois. Instantané des articles, identifiants et quantités par enfant/transfert; révision obligatoire, confirmation atomique, annulation conservant l'historique. Seul l'enfant concerné peut cocher/décocher en ligne une occurrence future encore valide. Les transferts passés, modifiés ou annulés restent consultables sans modification. Pas de reconstruction de la garde historique, d'affectation automatique récurrente, de rappels relatifs, de matériel structuré par événement ni de nouvelle autorisation hors ligne à ce stade. Validation intégrée et affichage détaillé du journal en attente.

**Décision d'implémentation RC1 — matériel structuré V16 :** les identifiants numériques du catalogue sont stables, distincts même pour deux libellés identiques; les catégories sont du texte familial local et les quantités des entiers 1–999. Les modèles structurés sont des brouillons autonomes avec instantané de libellés et révisions; archivage réversible, sans propagation implicite. Plafonds : 500 articles et 100 modèles (archives comprises), 80 lignes par modèle. Aucune conversion automatique des anciennes clés de validation par libellé et aucun nouveau droit hors ligne. Affectation aux événements/transferts et suivi des occurrences restent à réaliser.

**Décision d'implémentation RC1 :** le filtre de foyer de l'agenda familial représente la garde effective au début de l'activité selon les règles actuelles, pas le foyer de préparation ni une reconstruction historique. Les identifiants restent propres à chaque enfant; aucun regroupement par nom. Conflit et absence d'affectation distincts. Stockage Windows signé candidat, isolé du client et sans changement de confiance; compilation et activation à valider.

**Décision d'implémentation RC1 — partage de vacances :** révision de prévisualisation obligatoire dès la première confirmation (409 sinon), contrôle de couverture intégrale dans le fuseau familial, blocage des affectations effectives au mauvais foyer et des vacances ponctuelles exclues/modifiées par exception. Conservation des identifiants de règles et de l'historique, confirmation identique sans écriture ni demande de synchronisation. Les vacances annuelles nommées, transferts et validations intégrées restent à terminer.

**Décision d'implémentation RC1 :** vérifier Ed25519 via l'API légère Bouncy Castle afin de ne pas dépendre de l'algorithme JCA Android API 33+. Pas de changement de confiance TLS, d'activation WebView ou de minSdk. Dépendance 1.87 déclarée, validation exacte et appareils en attente; voir l'audit.


**Décisions d'implémentation RC1 — revue ciblée :** une prévisualisation ou confirmation sans changement ne déclenche pas de demande de synchronisation ; lecture cohérente de l'agenda familial et des modèles, projection bornée sans données de matériel inutiles, affichage dans le fuseau familial. Formulaire de garde structuré avec conservation de la précision existante et confirmation liée à la révision. Contrôle du statut HTTP complet et de la taille/format du marqueur de cache. Le stockage signé iOS est préparatoire, pas un chargeur WebView actif.

**Décisions d'implémentation RC1 — continuation :** application explicite d'un modèle de matériel à plusieurs événements futurs ponctuels, prévisualisation liée aux révisions et confirmation atomique; les validations existantes ne sont pas modifiées. Prévisualisation transactionnelle de la garde avant confirmation et copie explicite vers les foyers des enfants sélectionnés (nouvelle référence de récurrence, horizon de contrôle 93 jours). Agenda familial avec sélection multiple et période bornée à 31 jours; distinguer simultanéité et conflit de transport. Export signé et stockage local vérifié préparatoires, sans activation native ni changement de confiance. Voir [le suivi](RC1-PRIORITY-TRACKER.md) pour les limites et validations restantes.

**Décisions d'implémentation RC1 — campagne des onze priorités :** borner les réponses du paquet et du manifeste avant hachage/lecture; ne jamais confondre intégrité et signature indépendante. L'agenda familial propose une chronologie commune et un filtre par enfant; un chevauchement entre enfants signale une simultanéité, pas une impossibilité de transport démontrée. La progression du matériel affiche les cases validées ou projetées hors ligne sans élargir les droits. Les modifications de garde depuis la nouvelle UI utilisent une révision liée à l'historique pour refuser une écriture obsolète; l'ancien endpoint demeure pour compatibilité. L'enrôlement natif CA est limité à une origine DNS locale exacte et à un contrôle natif de santé, sans modifier la confiance WebView. Les exigences de démarrage, signature, garde avancée et checklists structurées demeurent complètes et ouvertes jusqu'à acceptation.

**Décision d'implémentation RC1 — vérificateur natif Java :** vérifier l'identité ordonnée du paquet, la signature Ed25519 et chaque ressource depuis un stockage de préparation immuable avec des épingles de confiance indépendantes. Une erreur de fournisseur cryptographique est un refus, jamais un retour à un paquet non signé. Conserver minSdk 26; un fournisseur compatible pour API 26–32 reste à étudier avant activation obligatoire. Aucune modification du transport, de TLS ou des droits hors connexion.

**Décision d'implémentation RC1 — signature indépendante du paquet web, première tranche :** une signature Ed25519 détachée authentifie l'identité protocole 1 du paquet, calculée depuis les octets et le manifeste ordonné. La vérification hors ligne exige une clé publique de confiance, son empreinte et une identité de paquet attendue obtenues indépendamment du serveur familial. L'outil ne remplace ni TLS ni la signature des exécutables. La distribution de la racine de confiance, la vérification avant activation native, la rotation et l'autorisation de retour arrière restent à implémenter; ne jamais assimiler une vérification par code fourni par le serveur à une chaîne de confiance indépendante.

**Décision d'implémentation RC1 — modèles de matériel, première tranche :** le modèle réutilisable est un brouillon indépendant réservé aux administrateurs complets. Sa liste peut être fusionnée explicitement dans le formulaire d'événement avant l'enregistrement normal en ligne. L'édition ou la suppression du modèle ne change aucune liste déjà enregistrée ni aucune validation. Révisions optimistes et limites de taille obligatoires; pas de lien dynamique, de partage automatique ni d'écriture admin hors connexion. Les catégories/quantités structurées, identifiants de matériel, transferts et rappels de préparation réutilisables restent des exigences ouvertes.

**Décision d'implémentation RC1 — récupération cold-start :** après perte de la sélection du shell, seule une nouvelle navigation racine sans document actif concurrent peut reconstruire la sélection. Respecter un pointeur de retour arrière encore présent, sinon utiliser exclusivement l'identité du worker actif. Vérifier tout le paquet avant de rétablir le marqueur. Ne pas effacer les données ni contourner HTTPS; après éviction totale la récupération nécessite les octets exacts sur le serveur. Le démarrage physique natif et la persistance du stockage restent à valider.

**Décision d'implémentation RC1 — localisation et démarrage :** conserver la préférence de langue lors d'un échec de chargement, utiliser le dictionnaire anglais disponible et présenter une récupération sans effacement si aucun dictionnaire n'est accessible. Les 34 langues restent sélectionnables; 30 restent bêta avec repli anglais explicite pour les textes sensibles non relus. L'inventaire structurel couvre aussi les tables de messages intégrées au JavaScript. Le démarrage physique natif et la validation sémantique humaine complète restent des conditions d'acceptation.

**Décision d'implémentation RC1 — confiance Android :** la variante privée vérifie son dossier de ressources, le nom exact et l'empreinte attendue de l'autorité à chaque configuration du build. L'application standard conserve la confiance système. Un contrôle TLS Java séparé ne suffit pas pour autoriser la WebView; l'enrôlement dynamique d'une CA familiale reste ouvert sans affaiblissement de la validation.

**Décision d'implémentation RC1 — intégrité du cache actif :** vérifier l'empreinte du manifeste et de chaque ressource utilisée; une réparation ne peut restituer que les octets de la version sélectionnée. Ne jamais mélanger des versions, effacer la file ni supprimer un cache préexistant après une réinstallation échouée. Le démarrage natif complet reste à démontrer.

**Décision d'implémentation RC1 — rappel local iOS :** comme sur Android, report unique d'une minute tant que le départ et le résumé sont valides. Une fenêtre raccourcie annule le rappel devenu incompatible; les actions et la présentation au premier plan sont revérifiées. En arrière-plan iOS peut délivrer tardivement un rappel déjà programmé; aucune garantie de suppression immédiate ou de réveil de l'application.

**Décision d'implémentation RC1 — rappel local Android :** le rappel de départ natif peut être reporté une seule fois d'une minute, si le départ et le résumé restent encore valides. Le report 5/10/15 min des rappels serveur reste une action en ligne. Aucun rejeu serveur d'un rappel local et aucune garantie de livraison exacte par l'OS.

**Décision d'implémentation RC1 — reprise native :** un arrêt du processus de rendu doit permettre une reprise sur la même origine HTTPS, sans effacement de la file ni nouvelle association automatique. Une erreur de confiance TLS ne peut être ignorée; le client explique l'échec et conserve une possibilité de réessai. Un processus navigateur Windows irrécupérable nécessite une fermeture/réouverture. Le démarrage hors connexion complet reste une exigence distincte.

**Décision d'implémentation RC1 — installateurs Windows :** serveur et client disposent de recettes x64 distinctes par utilisateur, sans écrasement du dossier de profil ni suppression des données lors de la désinstallation des binaires. L'installation refuse un dossier de programme existant; la mise à niveau reste une opération contrôlée avec sauvegarde. Aucun démarrage automatique, accès WAN ou changement de confiance TLS imposé. La compilation, les signatures et les essais Windows réels sont des portes séparées.

**Décision d'implémentation RC1 — résumé natif :** les compteurs quotidiens et rappels locaux utilisent une échéance maximale correspondant à la fin du jour civil familial, à 24 heures et, hors connexion, à l'expiration du planning. Un résumé expiré ne doit pas autoriser un rappel. L'OS peut différer ses mises à jour; validation physique distincte.

**Décision d'implémentation RC1 — découverte LAN côté hôte :** annonce DNS-SD temporaire sur demande explicite, au plus 120 secondes après enregistrement, sur une adresse IPv4 privée sélectionnée. L'utilitaire facultatif reste extérieur au conteneur principal; aucun port WAN, aucune modification réseau et aucune confiance TLS automatique. Saisie manuelle toujours possible.

**Décision d'implémentation RC1 — confiance Android de développement :** une variante privée peut intégrer une autorité familiale vérifiée par empreinte, limitée à un nom DNS local exact. L'application standard conserve la confiance système, sans approbation globale des autorités utilisateur. Cette étape ne remplace pas l'objectif d'association générique et sécurisée sans recompilation.

**Décision d'implémentation RC1 — outils quotidiens locaux :** focus et minuteur visuel utilisables hors connexion, réglages d'accessibilité locaux propres à l'appareil enfant, sans modification automatique des préférences serveur. Les rappels serveur et leur report restent en ligne; les notifications locales natives nécessitent une validation distincte.

**Décision d'implémentation RC1 — compatibilité de synchronisation :** un client récent transmet ses opérations seulement à un point de rejeu explicitement compatible. Une version incompatible conserve les données et identifiants d'opération en attente; aucun basculement automatique vers un ancien point de rejeu ambigu. Un planning reçu après une modification locale concurrente ne remplace pas l'état plus récent et n'est pas acquitté. Les droits, l'expiration et les validations serveur restent inchangés.

**Décision d'implémentation RC1 — conflits de synchronisation :** chaque rejet enfant est conservé individuellement, avec l'action tentée et sa date, puis abandonné uniquement après décision explicite. Une autorisation rejetée n'est jamais réutilisée automatiquement. Une nouvelle action exige les droits du planning actuel. Les données de planning expirées restent masquées; les compteurs d'opérations en attente et de conflits restent visibles.

**Décision d'implémentation RC1 — rotation et annulation :** la validation du jour d'une tâche en rotation peut être annulée hors connexion sous autorisation signée si l'enfant qui l'a validée reste le participant désigné par le moteur de planning actuel. Un changement de garde, d'affectation ou de disponibilité qui modifie ce choix provoque un conflit. Les phases et l'historique ne sont pas recalculés rétroactivement.

**Décision d'implémentation RC1 (2 décembre 2026) — projection hors connexion :** les tâches uniques par période de garde suivent des groupes opaques calculés par le serveur, sans fusionner deux séjours séparés au même foyer. Les validations locales complètes masquent les occurrences ultérieures correspondantes; l'annulation ou le rejet rétablit la projection. La progression des récompenses tient compte provisoirement des validations et annulations locales; le serveur vérifie la progression réelle avant d'accepter une demande. Attribution parentale exclusivement en ligne.

**Décision d'implémentation RC1 (2 décembre 2026) — tâche personnelle hors connexion :** l'enfant peut cocher ou décocher une nouvelle tâche personnelle locale avant son premier envoi. Le serveur accepte création et complétion ensemble, en une transaction, uniquement si la date correspond encore au jour civil courant du serveur et si la routine est valide. Aucun report ni création rétroactive implicite; un conflit reste visible.

**Décision d'implémentation RC1 (2 décembre 2026) — annulation hors connexion :** l'enfant peut demander l'annulation d'une validation personnelle déjà acceptée uniquement pour le jour civil courant du serveur, sous autorisation signée, révision exacte et droits encore valides. Une annulation conserve les cases de sous-checklist comme l'action en ligne et fait évoluer la révision pour empêcher un rejeu ancien. Une tâche de garde doit encore correspondre à la période applicable. Aucun droit administratif hors connexion ni modification rétroactive. La rotation et la validation intégrée restent à finaliser ; voir `RC1-REMAINING-WORK.md`.

Révision 0.4.1 du 1er décembre 2026 · proposition de conception à intégrer après V0.1.0

Nom officiel KidOnTrack (anciennement MyRoutine), slogan Plan. Prepare. Remember. Évolution 0.4 du cahier des charges : internationalisation dès les fondations, en complément des calendriers scolaires synchronisés, vacances de garde, stages, camps et voyages. La version du document est indépendante de la version logicielle.

## 1. Contexte et périmètre

Application universelle d’organisation du quotidien des enfants, adolescents et familles, sans spécialisation TDAH, multi-enfants et administrable sans modification du code. V0.1.0 déployée sur test-nas : API et démarrage validés, RAM observée 42,94 Mio, limite 256 Mio, image 139 Mo. La mesure CPU de 78,56 % est ponctuelle et doit être répétée au repos. V0.1.0 reste inchangée par ce document.

Hébergement initial sur le Synology DS1513+ (Atom D2701, 2 Gio, noyau 3.10.108, Docker 20.10.3, Compose 1.28.5). Construction rootless Podman sur development-workstation, export docker-archive. Un seul conteneur, SQLite local, frontend léger, pas de traitement OCR permanent sur NAS, aucune modification de unrelated private services. Accès distant privé à étudier via Tailscale Serve avec politique d'accès restrictive et HTTPS; pas de Funnel ni d'ouverture de ports WAN. Hébergement applicatif local uniquement ; aucun déploiement cloud pris en charge.

## 2. Modèle familial et contextes de vie

- Une famille par instance dans V0.1; chaque enfant a son compte et son calendrier indépendant. Une instance locale par famille ; pas d'hébergement partagé prévu.
- Un ou plusieurs adultes, avec accès défini par enfant et contexte (chez papa, chez maman, autre lieu). Le nom des contextes est libre. L'ajout d'un contexte ne nécessite pas que l'autre parent crée un compte.
- Agenda commun de l'enfant (école, activité qui le suit partout), agendas propres à un contexte, horaires et matériel adaptés au lieu. Un événement commun peut avoir un départ différent selon le contexte.
- Aucun partage automatique des tâches privées, lieux, coordonnées ou historiques d'un foyer à l'autre; habilitations explicites, côté serveur. Un enfant ne voit jamais les données de son frère ou de sa sœur sauf partage voulu. Pas de suivi GPS.

## 3. Moteur de garde

Règles par enfant ou copiables à plusieurs enfants. Chaque intervalle a une date de référence, un début inclus et une fin exclue, le contexte, un fuseau horaire IANA et une règle de répétition. Un éditeur visuel permet les cas suivants :

- Une semaine sur deux, à partir d'une date de référence; pas de dépendance exclusive à la parité ISO des semaines.
- Tous les mercredis à une heure donnée jusqu'au samedi à une heure donnée; contexte complémentaire pour le reste.
- Premier et troisième week-ends du mois, ou deux week-ends alternés selon une règle explicite; ne pas assimiler ces deux modèles.
- Jours précis de la semaine ou du mois, nième jour de semaine du mois, dernière occurrence, période fixe de dates, cycles de N jours ou semaines, dates manuelles.
- Heures fixes ou bornes relatives au début/à la fin des cours. Les bornes relatives suivent les changements d'emploi du temps; une heure de secours est obligatoire en absence de cours.
- Exceptions datées pour vacances, jours fériés, échange ponctuel, changement temporaire. Pas d'écrasement de l'historique.

Priorité proposée : exception explicite > règle spéciale (p. ex. vacances) > cycle habituel > contexte par défaut explicite ou non attribué. Chevauchements de même priorité et trous doivent être signalés à l'administrateur avant activation. Pas de choix silencieux du parent. Prévisualisation sur au moins 3 mois, édition d'une occurrence ou des occurrences futures. Cas de test : passage à minuit, mois de cinq week-ends, 53e semaine, changement d'heure, vacances et jours sans école.

Exemple utilisateur : chez papa lundi fin des cours jusqu'au lundi suivant début des cours, toutes les deux semaines; autre contexte le reste. Les heures ne sont pas connues et doivent être configurées. Les tâches du lundi matin sont affectées au contexte correct, celles du retour de l'école au nouveau contexte. Les transitions peuvent aussi déclencher une checklist « affaires à emporter ».

## 4. Agenda

Vues jour/semaine/mois, filtres par enfant et contexte. Événements : cours, activité extrascolaire, rendez-vous, devoirs, examens, événements personnels. Création individuelle ou série, durée, couleur, icône, lieu facultatif, matériel, notes, récurrence, exclusions et exceptions.

Chaque série peut utiliser un sous-ensemble des récurrences iCalendar RFC 5545 (quotidien, hebdomadaire, mensuel, annuel, intervalle, jours, positions ordinales, dates de fin, nombre d'occurrences). Toute règle importée non prise en charge est signalée; ne pas l'ignorer silencieusement. Stockage des événements datés en UTC avec fuseau et règles locales; gestion des changements d'heure, plages sur plusieurs jours. Agenda A/B scolaire indépendant du cycle de garde, dates de validité par trimestre/année.

Départ = début activité moins délai départ (temps de trajet + marge si configurée), ou heure explicite. Préparation = départ moins durée de préparation, ou heure explicite. Configuration par activité, par enfant et possibilité de surcharger par contexte/occurrence. Si l'événement commence à 18:30, délai départ 20 min et préparation 20 min, départ 18:10 et préparation 17:50. Détection des conflits avec d'autres événements, tâches et trajets. Les modifications recalculent les occurrences futures et les rappels non envoyés.

Import OCR d'images/PDF et fichiers XLSX/DOCX/CSV/ICS, côté navigateur autant que possible, bibliothèques chargées à la demande et hébergées localement. Prévisualisation, validation humaine, association des matières et du matériel, détection des doublons, pas d'envoi obligatoire vers une IA externe. Import ne doit pas écraser les événements existants sans confirmation.

## 4 bis. Calendriers officiels et périodes exceptionnelles

### Sources et configuration par enfant

- Profil scolaire individuel : pays, autorité scolaire (communauté linguistique, zone, canton, Land, etc.), établissement facultatif, fuseau horaire et dates de validité. Ne pas déduire le calendrier scolaire du domicile. En Belgique, distinguer Fédération Wallonie-Bruxelles, Communauté flamande et Communauté germanophone, y compris à Bruxelles.
- Premier connecteur proposé : OpenHolidays API, découverte dynamique des pays, subdivisions et groupes scolaires pris en charge. La Belgique utilise des groupes de communautés linguistiques, pas simplement les subdivisions administratives. Les jours fériés et les vacances scolaires sont des catégories distinctes. Respecter attribution et licence ODbL des données; vérifier les conditions des sources alternatives avant redistribution.
- Sources officielles en complément : calendrier ICS de la Fédération Wallonie-Bruxelles, calendrier flamand, calendrier germanophone, API du ministère français. Prévoir des adaptateurs distincts selon les formats réellement disponibles; ne pas présumer que toutes les autorités publient un flux automatisable. Import ICS manuel et saisie manuelle toujours disponibles pour les écoles ou pays non couverts.
- Télécharger les années scolaires courante et suivante lorsque publiées; horizon futur explicitement indiqué. Synchronisation à la configuration, chaque semaine par défaut, et sur demande; cache partagé par profil scolaire (pas par enfant), stockage SQLite local et requêtes sortantes uniquement. Aucune donnée nominative, adresse privée ou règle de garde envoyée au fournisseur.
- Conserver provenance, identifiant externe, dates de récupération, intervalle couvert, statut et dernière synchronisation réussie. Mise à jour idempotente, comparaison des changements, journal et alerte admin si les dates déjà utilisées par une garde ou un séjour changent. Préserver la dernière version valide en cas d'erreur, absence de réseau, réponse vide ou calendrier non publié. Une couverture inconnue n'est pas assimilée à une journée de cours ou de vacances certaine. Ne jamais inventer des dates futures.
- Distinguer dates civiles inclusives des fournisseurs et intervalles internes à fin exclue; gérer les vacances qui traversent l'année civile, les fuseaux et changements d'heure. Les exceptions propres à l'école (journée pédagogique, congé local, horaire d'examens, rentrée décalée, cours annulé) priment sur le calendrier général et ne sont pas écrasées par une synchronisation.

### Garde durant les vacances

- L'import d'une période de vacances signale une absence de cours; il ne change jamais à lui seul l'attribution de la garde. Le parent configure et valide les règles spécifiques.
- Modèles : maintien du cycle normal, partage en deux parties avec heure de transfert explicite, alternance annuelle (année de référence et règle claire pour Noël à cheval sur deux années), attribution de vacances nommées à un parent, blocs de N jours ou semaines, dates et heures libres. Pour les durées impaires, le jour restant et l'heure de transition sont configurables. Possibilité de rattacher le début/fin au dernier/premier cours effectif ou à une heure fixe de secours.
- Prévisualiser sur l'année scolaire et signaler trous, chevauchements, changements de source et différences entre fratries avant activation. Retour automatique au cycle habituel à la fin de l'exception sans décaler sa phase, sauf règle explicite contraire. Historique préservé.

### Séjours et activités exceptionnels

- Types initiaux configurables : stage de jour, camp avec nuitées, voyage familial, séjour chez un proche, excursion scolaire, compétition, week-end exceptionnel, journée pédagogique, absence personnelle. Un événement peut concerner un ou plusieurs enfants avec dates, heures, lieu facultatif, fuseau, transport, organisateur, notes et documents facultatifs accessibles selon permissions.
- Deux axes distincts : garde/responsabilité (parent ou contexte familial) et présence/routine effective (domicile, stage, camp, voyage). Un camp n'attribue pas automatiquement la garde à un autre parent; un stage de jour ne supprime pas les routines du matin et du soir. Aucune déduction juridique de garde ou d'autorisation de voyage.
- Stage de jour : série d'événements avec heures de début/fin, jours et exceptions, préparation, départ, récupération, éventuellement contexte de transport distinct. Camp ou voyage avec nuitées : intervalle continu avec départ et retour, sous-événements facultatifs; possibilité de profil temporaire de routine (allégée, personnalisée ou suspendue). Les événements concurrents restent visibles à l'admin; annulations de cours ou activités uniquement selon règle explicite, sans présenter une absence personnelle comme congé scolaire officiel.
- Pour chaque tâche ou activité habituelle : conserver, suspendre, décaler après confirmation ou remplacer pendant la période; modèles de routines « vacances », « stage », « camp », « voyage » configurables. Pas de report automatique de tâches devenues inutiles. Les tâches terminées restent dans l'historique et les rappels obsolètes sont annulés avant envoi.
- Catalogue matériel et checklists réutilisables par type de séjour; quantités et sous-tâches facultatives. Exemples : sac, vêtements, gourde, pique-nique, chaussures sport, chargeur, documents de voyage à vérifier par le parent. Génération de rappels relatifs au départ (J-7, J-1, H-1), à la préparation quotidienne, au retour et à la reprise de l'école. Attribuer une tâche au parent ou à l'enfant selon autorisation; ne pas révéler d'informations sensibles dans les notifications sur écran verrouillé.
- Aucune géolocalisation ni partage public de l'itinéraire. En déplacement sans Internet/VPN, affichage hors ligne et synchronisation différée lorsque le module sera disponible; ne pas promettre la réception des push hors connexion.
- UI enfant : bandeau du contexte du jour, compte à rebours avant le départ, matériel à préparer, agenda simplifié, couleur/icône et routine adaptée. UI admin : vues calendrier annuel/mensuel, filtres multi-enfants, superposition des calendriers officiels, gardes, séjours, activités et conflits, duplication entre enfants, import et export ICS selon droits.

### Règles de combinaison

Le calendrier officiel détermine l'état scolaire; les règles de garde déterminent séparément le contexte familial (exception explicite > règle de vacances validée > cycle habituel); les séjours déterminent les routines effectives pendant leurs plages horaires. Les règles de préparation et de départ utilisent le contexte pertinent au moment de la préparation et du trajet, non uniquement celui du début de l'activité. En cas de chevauchement ambigu, demander une résolution à l'admin au lieu de choisir silencieusement. À la fin d'un séjour, réactiver les routines applicables au contexte et aux dates réels, sans effacer l'historique ni recréer les tâches passées.

## 5. Catalogue de tâches et matériel

Bibliothèque modifiable par l'admin (ajout, édition, archivage, catégories, icône, couleur, durée indicative, sous-checklist, valeurs de rappel par défaut). Catégories initiales : école, maison, hygiène, animaux, sport, autonomie, changement de foyer. Exemples : vider le lave-vaisselle, mettre la table, ranger la chambre, faire le lit, vider la boîte à tartines, vider/préparer le cartable, charger la tablette, signer le journal de classe, préparer vêtements/sac de sport, nourrir un animal, emporter les affaires pour l'autre foyer.

Le modèle du catalogue n'est pas une tâche active : lors de l'attribution, choisir un modèle ou créer librement, puis régler enfant(s), contexte(s), routine, règle de répétition, date de début/fin, heure ou ancre relative, rappel, sous-tâches. Mode individuel, partagé, rotation. Une tâche peut être unique, chaque jour, tous les N jours/semaines, certains jours, certains week-ends, nième jour du mois, pendant la garde d'un parent, jours scolaires ou vacances, relative à une activité ou un transfert. Possibilité « à faire une fois par période de garde ». Pour les rotations, utiliser des occurrences et participants stables; ne pas recalculer arbitrairement l'historique.

Séparer modèle, affectation, occurrence datée, validation et historique. Les tâches terminées conservent leurs données historiques. Les changements de contexte ne doivent pas effacer une validation. Par défaut, pour une tâche avec échéance, le contexte est déterminé à l'instant de l'échéance ou à son ancre explicite, non au début de la journée. Les tâches sans heure nécessitent une règle d'attribution explicite (p. ex. début de routine). Les tâches liées à un événement peuvent avoir un contexte spécifique de préparation différent de celui de l'activité (préparer la veille chez l'autre parent).

Matériel par matière/activité, checklist du lendemain et des transferts; déduplication sur un identifiant matériel commun, sans fusionner des besoins réellement différents. Les sous-tâches obligatoires doivent être terminées pour valider la tâche principale, sauf correction manuelle explicite.

## 6. Notifications et appareils

- Web Push Android et iOS/iPadOS compatibles, après installation PWA et consentement selon appareil. HTTPS obligatoire en usage familial; iOS/iPadOS 16.4+ pour les web apps ajoutées à l'écran d'accueil. Les push passent par le service du navigateur/système; accès NAS entrant public non nécessaire, connexion sortante et Internet nécessaires. Tailscale requis pour ouvrir/synchroniser l'application privée hors LAN, pas nécessairement pour recevoir un push.
- Rappels indépendants et multiples : X minutes avant préparation, départ, début de cours/activité, échéance d'une tâche, ou à heure fixe. X=0 permis. Paramètres par tâche/événement/enfant/appareil, plages de silence et choix du destinataire; option de rappel parent explicitement configurée.
- Préparation/départ peuvent être marqués « prêt »/« parti » pour supprimer les rappels associés, si activé. Les rappels conditionnels d'une tâche terminée ne partent plus; le rappel déjà livré ne peut pas toujours être retiré. Option « me rappeler dans 5/10/15 min » avec interface de repli quand les actions système ne sont pas disponibles.
- Envoi serveur persistant, déduplication par occurrence/règle/abonnement, expiration des rappels devenus inutiles, reprise après redémarrage, renouvellement/suppression des abonnements invalides. Pas de promesse de livraison à la seconde : réseau, système, modes concentration ou batterie peuvent retarder les push. Contenu discret par défaut sur écran verrouillé, sans adresse ou détails de garde.
- Association par QR à usage unique, expiration proposée 10 minutes, aucune donnée d'authentification permanente dans le code. Installation PWA confirmée par l'utilisateur, association sécurisée après ouverture de l'app installée (code court de secours si le navigateur et la PWA ne partagent pas la session). Liste d'appareils, révocation individuelle des sessions et des push, test de notification. Aucun VPN installé/configuré silencieusement par QR.
- Sons courts et animations facultatifs dans l'interface, respect du mode silencieux, réduction des animations. Sons personnalisés de notifications système et widgets à étudier côté app native; pas de garantie PWA. Android APK signé via Capacitor à terme; iOS natif conditionné à Xcode/macOS et distribution Apple. PWA reste disponible sur les deux plateformes.

## 7. Interface enfant et administration

Enfant : Aujourd'hui (contexte, prochaine activité, heure préparation/départ, progression, tâches), Agenda, Demain (matériel/checklists), Profil. Mode focus une tâche à la fois, grands boutons tactiles, couleurs et icônes avec texte, thème clair/sombre et palettes, avatar, taille du texte, contraste, sons/animations réglables; aucun classement entre enfants ni sanction automatique. Temps libre affiché comme information, pas comme blocage technique. Ajout de tâches personnelles, estimation de durée facultative, signalement d'une difficulté ou d'un conflit. Alertes sobres, regroupées si possible. Historique individuel et valorisation positive sans perte de points.

Admin : Enfants et permissions, calendriers, garde, catalogue, routines/tâches, rappels, appareils, imports, paramètres et sauvegardes. Édition de série ou occurrence; aperçu de la semaine prochaine et des conflits avant activation; copie de modèles entre enfants avec possibilité de surcharges. Pas de données codées en dur.

## 7 bis. Internationalisation (i18n) et localisation (l10n)

- Langues initiales proposées : français (fr), néerlandais (nl), anglais (en), allemand (de). Extension envisagée : espagnol, italien, portugais et polonais; autres langues via contributions. Identifiants BCP 47, avec variantes régionales si nécessaires (fr-BE, fr-FR, nl-BE, nl-NL, etc.). Les langues incomplètes ne sont pas annoncées comme entièrement prises en charge.
- Préférence persistante par utilisateur, administrateur comme enfant, modifiable sans reconnexion. Langue de famille par défaut; détection de la langue du navigateur au premier accès si aucune préférence n'existe; repli explicite vers une langue disponible (anglais comme référence technique, français possible comme défaut familial). Langue de l'interface, autorité scolaire, pays, fuseau et formats régionaux indépendants. Aucun changement de garde ou d'agenda lors d'un changement linguistique.
- Couverture : connexion et association QR, interface admin/enfant, aide intégrée, erreurs et confirmations, catalogue initial de tâches, catégories, matériel et types d'événements, checklists générées, notifications push et exports destinés à l'utilisateur. Les libellés système utilisent des identifiants stables, jamais des chaînes traduites comme clés métier. Les modèles et occurrences existants conservent leurs identifiants et historiques.
- Catalogue initial traduit avec clés stables. Un modèle personnalisé garde son texte original et peut disposer de variantes linguistiques ajoutées par l'administrateur (titre, description, sous-tâches); repli vers son texte original si aucune variante n'existe. Même comportement pour événements et notes libres, sans traduction automatique obligatoire ni transmission de données personnelles à un service externe. Les libellés officiels importés conservent leur provenance et leurs variantes disponibles; ne pas inventer une traduction officielle.
- Architecture légère : fichiers de ressources JSON UTF-8 séparés par langue et partagés autant que possible entre frontend et backend; chargement de la seule langue nécessaire et repli par clé; ressources hébergées localement, cache PWA versionné. API : codes d'erreur stables et paramètres structurés, traduction côté client. Rappels serveur : traduction dans la langue du destinataire au moment de l'envoi, y compris si plusieurs destinataires ont des langues différentes. Pas de service de traduction permanent ni de conteneur supplémentaire.
- Messages paramétrés avec gestion des pluriels et de l'ordre des mots; pas de concaténation de fragments traduits. Formats locaux via Intl côté navigateur et mécanisme équivalent côté serveur : heures 12/24 h, dates, premier jour de semaine, nombres. Stockage des dates et règles indépendant de leur présentation; les heures et fuseaux existants ne sont pas modifiés. Interface flexible pour textes longs, accents et caractères Unicode; anticiper le support futur RTL (arabe, hébreu) sans le déclarer validé. Icônes toujours accompagnées d'un libellé accessible.
- OCR : sélection de la ou des langues du document indépendante de la langue de l'interface, chargement des modèles linguistiques uniquement à la demande; validation humaine des documents importés.
- Documentation contributeurs : langue de référence anglaise, glossaire des termes métier et enfant, instructions pour ajouter une langue, contrôle automatique des clés manquantes, variables et pluriels. Une nouvelle langue complète ne doit pas nécessiter de modifier le moteur. Relecture humaine des traductions avant publication; tests sur formats mobiles et notifications. Plateforme collaborative de traduction facultative à terme (aucune dépendance en production).
- Migration V0.1 : conserver les données existantes en français telles quelles, affecter une préférence initiale non destructive, ne pas dédupliquer ou renommer les tâches d'après leur traduction. Aucun changement des permissions, identifiants, horaires ni historiques.

## 8. Développement et ordre des versions proposé

| Version | Périmètre | Critère de sortie |
|---|---|---|
| 0.1.1 | Accès privé HTTPS, amélioration sécurité, QR PWA, gestion appareils, socle i18n et traduction des écrans existants FR/NL/EN/DE | Connexion/installation Android et iOS testées, révocation testée, NAS non exposé publiquement; changement de langue individuel et ressources validées |
| 0.2.0 | Contextes de vie, garde et exceptions, moteur de récurrences, agenda et horaires relatifs, synchronisation des vacances scolaires et séjours temporaires | Trois modèles de garde validés, calendriers par enfant, stage de jour et camp avec nuitées, passages de foyer et conflits corrects |
| 0.2.1 | Catalogue de tâches et matériel de séjour, règles contextuelles, agenda enfant, refonte visuelle | Tâches correctes pour chaque enfant, chaque foyer et chaque transition; historique préservé |
| 0.3.0 | Web Push conditionnel, préférences, rappels et appareils | Push sur Android/iOS réels, annulation après validation, pas de doublons, reprise après reboot |
| 0.4.0 | École, matériel, imports OCR/Excel/Word/PDF/ICS, règles avancées | Checklist cartable et sports fiable; validation imports et exceptions |
| 0.5.0 | Android natif, widgets, cache hors connexion et synchronisation | APK signé installable, gestion des conflits, tests sur tablette et téléphone |
| 0.6.0 | Statistiques non compétitives, langues supplémentaires selon relecture, iOS natif si faisable | Fonctionnalités validées en famille |
| 1.0.0 | Audit, sécurité, sauvegardes/restauration, documentation, décision licence | Validation de production et migration testée |

Versions indicatives, pas des dates promises. Le moteur de garde et de récurrence précède les notifications et les imports avancés afin d'éviter une réécriture du moteur de planification. La sécurité des sessions, l'isolation des foyers et les migrations sont transversales dès la première version. Toute nouvelle fonctionnalité après le socle i18n doit fournir les ressources linguistiques correspondantes et respecter les tests de localisation.

## 9. Critères techniques transversaux

Sauvegarde SQLite cohérente avant migration, migrations versionnées et testées sur copie V0.1, restauration/rollback documentés, pas de réinitialisation de la base réelle. Conserver un seul worker serveur et un planificateur léger; calcul des occurrences sur horizon borné et persistant, réévaluation incrémentale après édition, index SQLite, aucun polling agressif. Objectif RAM max 256 Mio, CPU repos à mesurer, déploiement sur NAS réel avant validation. Pas de nouveau service ni d'installation Docker sur development-workstation. Pas de dépendance à un LLM, télémétrie, service externe obligatoire pour fonctions de base. Web Push nécessite en revanche les services push des navigateurs.

## 10. Cas d'acceptation fonctionnels minimaux

1. Garde alternée lundi fin école → lundi début école : les tâches du matin et du soir du lundi de transfert proviennent des deux contextes corrects.
2. Premier et troisième week-end du mois : correct même en présence d'un cinquième week-end; règle « un sur deux » testée séparément.
3. Mercredi → samedi chaque semaine : heures de transition respectées.
4. Vacances/échange exceptionnel : priorité appliquée uniquement aux dates concernées; conflits visibles; retour automatique au cycle normal.
5. Football 18:30, départ -20 min, préparation -20 min : heures 18:10 et 17:50, rappels corrects; changement du début à 19:00 recalcule tout.
6. Deux enfants avec des calendriers différents et un lave-vaisselle commun : pas de duplication ni accès non autorisé.
7. École demain chez l'autre parent : matériel et tâche de préparation ce soir dans le contexte correct, uniquement selon partages autorisés.
8. Tâche terminée : rappel futur supprimé; après modification ou annulation d'une série, pas de rappels obsolètes; redémarrage sans double envoi normal.
9. Jour sans cours et changement d'heure : ancre de secours et heures locales correctement traitées.
10. Migration de V0.1 avec comptes, tâches, historique : données et droits conservés; restauration de la sauvegarde vérifiée.

11. Deux enfants inscrits dans des communautés scolaires différentes : vacances correctes par profil, cache commun sans transmission de données personnelles, aucune modification automatique de garde.
12. Synchronisation répétée, source indisponible, calendrier suivant non publié et dates officielles modifiées : aucun doublon ni perte des données valides; signalement des impacts et conservation des exceptions manuelles.
13. Noël sur deux années civiles, vacances de durée impaire et alternance annuelle : heure de transfert et année de référence respectées; reprise du cycle normal sans décalage implicite.
14. Stage de jour 09:00–16:00 : préparation, départ et retour corrects; routines du matin et du soir conservées selon configuration. Camp avec nuitées : tâches domestiques suspendues selon règle, garde juridique non modifiée, reprise automatique des routines.
15. Voyage multi-enfants et multi-fuseaux : checklists et rappels relatifs corrects, conflits signalés, droits respectés, annulation du séjour sans rappels obsolètes. Les rappels J-1 fonctionnent même si le contexte de préparation est différent de celui du départ.

16. Parent en français, enfant en néerlandais : même tâche standard affichée dans les deux langues, même identifiant et même validation; changement de langue sans modifier garde, agenda ni historique.
17. Tâche personnalisée sans traduction : texte original affiché; ajout d'une variante par l'admin sans perte des données. Repli sûr si une clé système manque, sans afficher un identifiant technique à l'enfant.
18. Notification à deux destinataires de langues différentes : rendu dans chaque langue, pluriels et horaires corrects, même instant de déclenchement; aucune fuite d'information entre foyers.
19. Enfant avec interface anglaise et calendrier scolaire francophone : dates officielles inchangées; import OCR néerlandais possible sans changer la langue de l'application.
20. Tests mobiles FR/NL/EN/DE, textes longs, accents, formats de dates et heures, préférences persistantes et ressources hors connexion; contrôle des clés et variables manquantes; ajout d'une langue par ressources sans changement du moteur.

## Références techniques

- OpenHolidays API et couverture : https://www.openholidaysapi.org/en/
- Documentation API : https://openholidaysapi.org/swagger/index.html
- Licence ODbL et FAQ : https://www.openholidaysapi.org/en/faq/
- Évolution des groupes scolaires et couverture : https://www.openholidaysapi.org/en/change-log-data/
- Fédération Wallonie-Bruxelles, calendrier officiel et ICS : https://www.enseignement.be/calendrier-scolaire
- Communauté flamande : https://www.vlaanderen.be/onderwijs-en-vorming/wat-mag-en-moet-op-school/schoolvakanties-vrije-dagen-en-afwezigheden/schoolvakanties
- Communauté germanophone : https://ostbelgienbildung.be/desktopdefault.aspx/tabid-2212/4397_read-31727/8336read-47405
- France, API officielle : https://www.data.gouv.fr/dataservices/api-calendrier-scolaire
- RFC 5545 iCalendar : https://www.rfc-editor.org/rfc/rfc5545.html
- WebKit, Web Push iOS/iPadOS : https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/
- MDN Push API, contexte HTTPS : https://developer.mozilla.org/en-US/docs/Web/API/ServiceWorkerGlobalScope/push_event

Ce document formalise les besoins et des choix de conception proposés; aucune de ces nouvelles fonctions n'a été implémentée ni testée sur test-nas dans cette révision. Les exemples d'horaires, valeurs par défaut et numéros de versions restent configurables ou révisables.

## Addendum 0.4.2 — KidOnTrack, associations et bibliothèque

Décision du 1er décembre 2026 : comptes enfants liés à un appareil par invitation QR ou lien partageable; aucun mot de passe nécessaire, association durable révocable et données côté serveur. Les parents conservent leur authentification. Invitations à usage unique et temporaires; navigateur et réinstallation peuvent supprimer le cookie. Révocation par parent, réassociation sans perdre données; absence d'expiration serveur pour les associations, renouvellement sécurisé du cookie à l'ouverture. Compatibilité PWA iOS à tester. Invitation par lien partageable via messagerie, sans transport SMTP obligatoire. Catalogue initial de tâches et matières, illustré et multilingue. Les tâches personnalisées restent possibles; l'édition de la bibliothèque et l'agenda avancé restent à développer. La position d'affichage est distincte de l'heure limite; réorganisation visuelle prévue ultérieurement. Ces précisions remplacent la durée de session QR de 30 jours évoquée précédemment.


## Météo facultative par foyer — décision du 2 décembre 2026

Le parent administrateur choisit une commune ou un code postal dans Paramètres, puis confirme un résultat de recherche. Désactivé par défaut. Coordonnées arrondies à deux décimales; aucun GPS, aucune adresse requise, aucun suivi. Les enfants ne peuvent pas configurer ou rechercher un lieu. La garde détermine le foyer actuel; foyer unique en absence de garde, aucun résultat si conflit ou plusieurs foyers non attribués. Icône et température actuelle en °C dans l'en-tête enfant, min/max et conseils de tenue facultatifs; ces derniers portent sur 07–18h locales et restent indicatifs. Source Open-Meteo avec attribution. Cache partagé 30 min, repli daté 6h max sans conseils, aucune requête de fond. Hors ligne appareil: uniquement snapshot enfant déjà autorisé, même jour, daté et sans conseils. Défaillance météo ne bloque jamais les tâches. FR/NL/EN/DE, fallback anglais explicite pour 30 langues beta. Critères: droits, isolation, choix de garde, cache, panne, validation fournisseur, migration et UI automatisés; validation fournisseur réel et appareils à faire séparément.


## Addendum — présentation familiale et installation simplifiée (02/12/2026)

Accueil GitHub EN/FR centré sur les parents, captures réelles de données synthétiques, détails techniques séparés. Kit AMD64 préconstruit importable sur NAS compatibles et Docker, avec guide EN/FR, configuration sécurisée existante, aide à première installation sans écrasement et empreinte SHA256. Pas de paquet natif SPK/QPKG ni de publication publique à ce stade. Validation du kit en environnement isolé et validation physique distincte. Tag RC1 immuable.


## Addendum — identité visuelle et nouveaux hébergements (02/12/2026)

Logo enfant/cartable/checklist/calendrier et icône carrée approuvés, sans référence météo dominante. Accueil GitHub EN/FR avec grand logo; intégrer PWA et applications mobiles dans RC1 (branche active `release/v0.9RC1` jusqu'à autorisation explicite du propriétaire). Prévoir serveur Pi 64 bits (ARM64, image native, même limite mémoire visée et SQLite local). Tests CI sur architecture réelle et test du kit; validation Pi physique séparée. Tag RC1 et kit AMD64 existants intacts. Publication publique future seulement sur décision humaine, après revue licences et historique.

## Décision propriétaire — langues RC1 (2 décembre 2026)

Conserver 34 langues : FR/NL/EN/DE et les 30 packs bêta non mis en quarantaine. Retirer uniquement les huit packs problématiques (is, ga, be, hy, ka, az, cy, gd) des ressources web, catalogue et applications natives. Les préférences des huit langues retirées passent à EN sans modifier les contenus personnels ou historiques ; les autres préférences restent intactes. Toute réintroduction des huit exige une décision explicite et une validation linguistique. Les anciennes preuves CI et le tag initial restent historiques.

## Décision propriétaire — offline-first et Windows (2 décembre 2026)

Le périmètre RC1 inclut un serveur Windows discret, un client Windows pour enfants/parents, une interface web commune sur PWA et applications hybrides, des données locales autorisées, une autonomie glissante de 30 jours avec avertissement et synchronisation automatique bidirectionnelle, une demande de sync serveur confirmée par appareil et des mises à jour web sécurisées. Voir [spécification et critères d'acceptation](OFFLINE-FIRST-WINDOWS.md). Cette décision supersède le plafond historique de sept jours, sans supprimer les protections de révocation ni autoriser la modification arbitraire de l'historique.

## Clarification propriétaire — administration en ligne uniquement (2 décembre 2026)

Les parents consultent les données autorisées hors ligne mais tout enregistrement administratif requiert une connexion au serveur KidOnTrack. Les champs du formulaire courant peuvent être préparés en mémoire ; aucune persistance de brouillon, aucun enregistrement automatique ni rejeu de mutations administratives. Enregistrer désactivé si serveur indisponible, réactivé lorsque la session et la connexion sont confirmées. La validation métier et les droits restent côté serveur. Les actions quotidiennes enfants sont distinctes et peuvent être synchronisées ultérieurement. Voir OFFLINE-FIRST-WINDOWS.md pour l'état réel et les critères.

## Clarification propriétaire — hébergement local

Cibles serveur : Windows, NAS Synology/QNAP, Linux Docker et Raspberry Pi ARM64 sur réseau local. Aucun support de déploiement cloud ni compte cloud obligatoire. Préserver les intégrations Internet facultatives. HTTPS local authentifié et découverte locale à valider sur chaque client ; ne pas désactiver la vérification TLS. L'hébergement du code sur GitHub n'est pas un déploiement applicatif.

## Licence du projet

GNU AGPL-3.0-only approuvée pour le code KidOnTrack. Les licences et attributions tierces demeurent applicables ; les preuves de conformité des distributions et la validation finale sont des prérequis à la publication.
