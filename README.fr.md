<p align="center"><img src="docs/branding/kidontrack-logo.jpg" width="520" alt="KidOnTrack — Planifier. Préparer. Ne rien oublier."></p>
<p align="center">Plus d'autonomie pour les enfants. Un peu moins de choses à penser pour les parents.</p>
<p align="center"><a href="README.md">English</a> · <b>Français</b></p>
<p align="center"><a href="#une-journée-avec-kidontrack">Découvrir</a> · <a href="#pour-les-parents">Pour les parents</a> · <a href="#comment-commencer">Installer</a></p>

**KidOnTrack v0.9RC1 — première version candidate** · Organisateur familial local

> Version candidate en préparation. Les paquets d'installation définitifs et la validation des plateformes sont en attente. Utilisez des données fictives pour les essais jusqu'à la validation de la version.

État du développement : agenda familial borné dans le fuseau familial avec filtre par foyer effectif au début de l'activité, modèles de matériel réutilisables, catalogue structuré et modèles avec quantités et checklists explicites des activités ponctuelles et futurs changements de foyer avec journal en lecture seule (validation en ligne uniquement), et règles de garde structurées avec prévisualisation/confirmation. Export et stockage du paquet signé préparatoires uniquement. Voir [les onze priorités et les validations restantes](docs/RC1-PRIORITY-TRACKER.md).

Langues : 34 langues sélectionnables (4 de référence, 30 bêta). Les libellés quotidiens bêta ont bénéficié d'une nouvelle relecture; les textes sensibles non relus restent en anglais. La validation linguistique et sur appareils reste en attente.

## Un petit coup de pouce au quotidien

S'habiller, préparer son cartable, penser à son sac de piscine, partir à l'heure… Les enfants ont beaucoup de choses à retenir. KidOnTrack réunit leurs routines, leurs horaires scolaires et leurs activités dans une interface simple pour les aider à s'organiser à leur rythme.

L'application s'adresse aux enfants, aux adolescents et à leurs parents, y compris les familles en garde alternée.

<p align="center">
  <img src="docs/screenshots/child-today-fr.png" width="30%" alt="Accueil enfant en français">
  <img src="docs/screenshots/child-weather.png" width="30%" alt="Météo et prochain départ">
  <img src="docs/screenshots/child-rewards.png" width="30%" alt="Objectifs et récompenses">
</p>
<p align="center"><em>Les tâches du jour, le prochain départ et les petits objectifs personnels.</em></p>

## Une journée avec KidOnTrack

### Des matins plus sereins
Au réveil, l'enfant ouvre KidOnTrack et retrouve ce qu'il doit faire : prendre son petit-déjeuner, s'habiller, se brosser les dents, préparer son cartable. Il coche ses tâches au fur et à mesure. La météo, si elle est activée, l'aide à choisir ses vêtements.

| Savoir ce qui vient ensuite | Préparer le lendemain |
|:---:|:---:|
| <img src="docs/screenshots/child-weather.png" width="260" alt="Météo et prochain départ"> | <img src="docs/screenshots/child-offline.png" width="260" alt="Tâches, cours et matériel hors connexion"> |
| Voir la prochaine activité et l'heure de départ. | Penser aux cours, au matériel et aux affaires à emporter. |

### Grandir en autonomie
Le mode concentration, le minuteur et les objectifs personnels aident l'enfant à avancer à son rythme. Les récompenses sont facultatives et chaque enfant suit ses propres progrès, sans classement entre frères et sœurs.

| Des objectifs personnels | Une interface adaptée |
|:---:|:---:|
| <img src="docs/screenshots/child-rewards.png" width="250" alt="Objectif personnel et progression"> | <img src="docs/screenshots/parent-mobile-dark.png" width="250" alt="Tableau de bord mobile en thème sombre"> |
| Valoriser ses propres réussites. | Thèmes clair et sombre sur téléphone, tablette ou ordinateur. |

## Pour les parents

### Tout organiser au même endroit
Créer des routines, programmer des tâches récurrentes, répartir les tâches ménagères, ajouter des activités et suivre le déroulement de la journée. Chaque enfant dispose de son propre espace.

<img src="docs/screenshots/parent-dashboard-fr.png" alt="Tableau de bord parent en français" width="100%">

### École, sport, vacances et garde alternée
Les horaires scolaires, rendez-vous, activités et vacances sont regroupés dans un agenda. Pour les enfants qui vivent dans plusieurs foyers, les parents peuvent définir les périodes de garde et adapter les routines à chaque maison.

| Agenda familial | Horaire scolaire |
|:---:|:---:|
| <a href="docs/screenshots/parent-calendar.png"><img src="docs/screenshots/parent-calendar.png" width="440" alt="Agenda familial"></a> | <a href="docs/screenshots/parent-timetable.png"><img src="docs/screenshots/parent-timetable.png" width="440" alt="Aperçu de l'import d'horaire scolaire"></a> |
| Visualiser les prochains jours et activités. | Importer un horaire et le vérifier avant de l'enregistrer. |

[Découvrir d'autres captures](docs/GALLERY.md#français) · [Toutes les fonctionnalités](docs/FEATURES.md#français)

## Pensé pour la vie de famille

- **Routines du quotidien :** listes de tâches, tâches personnelles et responsabilités partagées.
- **École et loisirs :** horaires, devoirs, matériel, vacances et rappels de départ.
- **Listes de matériel réutilisables :** préparez des modèles et copiez-les dans une activité avant de l’enregistrer ; les checklists existantes restent indépendantes (validation de la version candidate en attente).
- **Agenda familial :** chronologie commune, filtre par enfant et indication des chevauchements ; progression du matériel (code de développement, validation intégrée en attente).
- **Garde alternée :** routines adaptées au foyer de l'enfant.
- **Motivation :** concentration, objectifs et récompenses facultatifs.
- **Sur vos appareils :** une interface web responsive commune aux parents et aux enfants, sur smartphone, tablette et ordinateur ; installation possible comme application web (PWA). Les clients natifs Android, iOS et Windows utilisent la même interface.
- **Un espace familial :** vos données sont hébergées chez vous, sans compte cloud obligatoire, publicité ni suivi GPS. Connexion HTTPS de confiance sur le réseau familial.
- **Votre langue :** 34 langues d'interface sélectionnables, dont quatre langues principales et 30 en bêta.

## Votre famille, vos appareils, vos données

KidOnTrack repose sur un serveur local qui gère les routines, les comptes et l'agenda familial. Les clients conservent une copie locale autorisée du planning et peuvent se synchroniser lorsque le serveur redevient accessible. Les actions quotidiennes sont distinctes de l'administration : les parents doivent être connectés au serveur pour enregistrer les modifications administratives. Aucun brouillon administratif n'est conservé ni envoyé automatiquement.

Le mode hors connexion à fenêtre glissante de 30 jours, les validations différées des tâches et du matériel, les confirmations de préparation et de départ, la création de tâches personnelles, les demandes de récompense, la consultation parentale en lecture seule et la synchronisation automatique sont implémentés dans le code de développement et attendent leur validation intégrée. Les actions différées sont vérifiées selon les autorisations et révisions du serveur ; les conflits nécessitent une vérification. Le code de développement permet également l'annulation des tâches individuelles, partagées ou en rotation que l'enfant a lui-même validées le jour courant, si un planning actualisé l'autorise, y compris les tâches de garde et sous-checklists applicables. Une nouvelle tâche personnelle peut être cochée avant sa première synchronisation, avec création et validation atomiques si elle correspond encore au jour courant du serveur ; validation intégrée en attente. Le planning hors connexion projette également les tâches uniques par période de garde et la progression provisoire des objectifs personnels ; les demandes de récompense sont vérifiées selon les résultats réels du serveur à la synchronisation. Les modifications rejetées peuvent être examinées et abandonnées individuellement ; l'expiration du planning ne masque pas les opérations en attente. Un serveur compatible est nécessaire à la synchronisation différée ; les modifications restent en attente si le serveur ne prend pas en charge le contrat de rejeu actuel. Le focus, le minuteur à l’écran et les réglages d’apparence locaux sont disponibles hors connexion, sans modification différée du compte ; le report des rappels serveur exige une connexion. La configuration de confiance Android pour un build privé facultatif est documentée dans [HTTPS local](docs/LOCAL-HTTPS.md) ; l’association générique reste à valider. La découverte LAN temporaire facultative sur les hôtes compatibles est décrite dans le guide HTTPS local ; la connexion manuelle reste disponible. Les résumés des widgets natifs expirent à la fin du jour civil familial ; les notifications et le démarrage natif complet hors connexion nécessitent encore une validation physique. Le serveur doit être accessible pour renouveler le planning ; une autorisation hors ligne expirée exige une reconnexion. La synchronisation à distance n'est pas garantie lorsque l'appareil est en veille. Le démarrage natif hors connexion et la configuration HTTPS locale simplifiée restent à développer et à valider. Les clients natifs disposent de mécanismes de reprise après un arrêt du moteur de rendu sans effacement volontaire de l'état local ; les essais sur appareils restent en attente. Les rappels de départ locaux Android et iOS incluent un report unique et borné d'une minute dans les sources de développement ; la livraison réelle reste à valider. L'interface web vérifiée contrôle les ressources mises en cache et ne répare que les octets de la version attendue ; le démarrage hors connexion sur les appareils cibles reste à valider. Les ressources du build privé Android sont contrôlées selon le nom exact et l'empreinte attendue de l'autorité publique avant compilation ; l'application standard conserve la confiance système.

L'accès Internet n'est pas destiné à être nécessaire pour l'utilisation quotidienne locale. La météo, les calendriers externes et les notifications push distantes sont facultatifs et dépendent de leurs services en ligne. Les rappels locaux dépendent des autorisations et de la planification du système d'exploitation.

## Langues disponibles

**Langues principales (4) :** français (`fr`), anglais (`en`), néerlandais (`nl`), allemand (`de`).

**Langues supplémentaires en bêta (30) :** Română (`ro`), Slovenčina (`sk`), Slovenščina (`sl`), Svenska (`sv`), Eesti (`et`), Suomi (`fi`), Hrvatski (`hr`), Magyar (`hu`), Italiano (`it`), Latviešu (`lv`), Lietuvių (`lt`), Polski (`pl`), Português (`pt`), Malti (`mt`), Български (`bg`), Čeština (`cs`), Dansk (`da`), Ελληνικά (`el`), Español (`es`), Bosanski (`bs`), Català (`ca`), Lëtzebuergesch (`lb`), Македонски (`mk`), Українська (`uk`), Galego (`gl`), Norsk (`no`), Русский (`ru`), Shqip (`sq`), Српски (`sr`), Türkçe (`tr`).

L'interface contient 34 langues sélectionnables. Les 30 langues bêta ont fait l'objet de relectures partielles : les textes manquants ou peu fiables peuvent être affichés en anglais. La validation intégrale par des locuteurs natifs reste à effectuer. Les contrôles structurels automatisés couvrent l'interface web, le catalogue intégré et les ressources mobiles, mais ne garantissent pas la justesse des traductions.

[Registre des langues](kidontrack/static/locales/manifest.json) · [État des traductions](docs/EUROPEAN-LOCALIZATION.md)

## Comment commencer

Recettes sources des installateurs Windows indépendants : [guide Windows](docs/INSTALL-WINDOWS.md). Les installateurs compilés et signés restent en attente.

Choisissez un serveur local pour votre famille. Les appareils s'y connectent via votre réseau local. Aucun service d'hébergement cloud ne fait partie des installations prises en charge.

| Plateforme serveur | Installation et état |
|---|---|
| NAS Synology | [Guide Docker / Container Manager](docs/INSTALL-SYNOLOGY.md#français). Validation des anciens modèles en attente. |
| NAS QNAP | [Guide Container Station](docs/INSTALL-QNAP.md#français). Validation sur appareil en attente. |
| Linux / Docker | [Guide AMD64](docs/INSTALL-DOCKER.md#français). Validation du kit définitif en attente. |
| Raspberry Pi 64 bits | [Guide ARM64](docs/INSTALL-PI.md#français). Validation sur Pi physique en attente. |
| Windows | Serveur léger en zone de notification, assistant de création du premier parent. Génération/remplacement guidés du certificat et découverte LAN facultative dans le code de développement ; confiance sur les appareils, découverte physique et installateur final à valider. |

| Client | Accès |
|---|---|
| Navigateur / PWA | Adresse HTTPS de confiance ; ajout à l'écran d'accueil avec un navigateur compatible. |
| Android et iOS | Applications natives hybrides avec interface web commune, widgets et rappels locaux. Versions de développement ; distribution publique signée en attente. |
| Laptop / PC Windows | Client WebView2 indépendant pour parents et enfants. Version de développement ; installateur définitif en attente. |

Les guides décrivent l'installation cible. Les archives de développement et les exécutables non signés ne constituent pas les paquets définitifs. Les fichiers d'installation seront indiqués sur la [page des versions](https://github.com/Cheetah350/KidOnTrack/releases) après validation.

<p align="center"><img src="docs/branding/kidontrack-app-icon.jpg" width="100" alt="Icône mobile KidOnTrack"><br>Icône de l’application KidOnTrack</p>

Après l’installation, créez les comptes des enfants, envoyez une invitation depuis l'espace parent et ouvrez KidOnTrack sur leurs appareils. Chacun pourra ensuite l'utiliser comme une application habituelle.

[Choisir son installation](docs/INSTALL.md#français) · [Code source RC1](https://github.com/Cheetah350/KidOnTrack/tree/release/v0.9RC1) · [Informations sur les clients natifs](mobile/README.md)

<sub>RC1 est une version candidate, pas une version stable. Les captures illustrent l'interface avec des données d'exemple ; certains écrans sont en anglais. La distribution publique attend la validation finale.</sub>

## Licence

KidOnTrack est sous licence [GNU Affero General Public License, version 3 (AGPL-3.0-only)](LICENSE). Vous pouvez utiliser, étudier, modifier et redistribuer le logiciel selon ses conditions. Lorsqu'une version modifiée est utilisée à travers un réseau, l'AGPL impose de proposer son code source correspondant aux utilisateurs selon les conditions de l'article 13. Les composants tiers conservent leurs licences respectives ; voir les [mentions relatives aux composants tiers](THIRD-PARTY-NOTICES.md).

[Configuration HTTPS locale et confiance des certificats (développement)](docs/LOCAL-HTTPS.md#français).
