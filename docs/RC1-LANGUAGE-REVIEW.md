# Priorité 8 · Relecture linguistique RC1

**Complément famille.** 30 libellés de configuration et de présentation dans chacune des 34 langues, plus 188 corrections de textes existants. Le contrôle automatisé de 34 612 entrées ne signale ni erreur ni alerte. `tests.browser_family_languages` couvre le premier écran du guide et les cinq choix de présentation à 320 px. Les quatre langues principales et les 30 statuts bêta restent inchangés. La vérification des textes en contexte par des locuteurs indépendants reste ouverte.

Base publique `79129b2`. Exigences de localisation de [SPECIFICATION](SPECIFICATION.md) et contrôle indépendant [H11](PHYSICAL-ACCEPTANCE.md).

## Constats et changements

- **P2** · Dans les 30 brouillons, « Réessayer » évoquait notamment un retrait, un retour ou un départ. Le bouton de reprise doit relancer le chargement. Les libellés de nouvelle tentative et de prochaine tâche sont désormais vérifiés par langue. En italien, « Successivo Trattamento » devient « Prossima attività ».
- **P2** · Plusieurs formulaires mélangeaient les langues ou changeaient le sens de l’action. Exemples corrigés en espagnol (« Tareas Edit »), en russe (récurrence rendue comme une rechute) et en néerlandais (« Maak eerst een kind aan » au lieu de créer un compte enfant). Les boutons de création et les titres des formulaires utilisent le même nom. Les quatre langues principales précisent le périmètre d’une modification ou annulation individuelle et les conséquences de la restauration de la série pour cette date.
- **P2** · Le signalement de conflit ne concernait que les tâches dans son libellé, alors que le rejeu couvre aussi les préparatifs et les récompenses. Les quatre langues principales proposent une vérification avec un parent. Les messages pour les checklists hors connexion distinguent une modification du planning et une limite de stockage.
- **P3** · Harmonisation du vocabulaire des foyers et événements en néerlandais, des horaires de garde, de l’import et des traductions manuelles. Les libellés anglais révisés remplacent aussi leurs copies de repli, sans promotion de langue. Aucun changement de clé, de donnée familiale, de statut de langue ou de catalogue enregistré. Les libellés du catalogue figurent dans les instantanés participant aux révisions opérationnelles de `db.occurrence_revision`. Éviter les retouches de style qui pourraient invalider des actions en attente.

## Couverture

Relecture assistée par comparaison des chaînes. La présence d’un texte identique à l’anglais inclut les termes communs et ne suffit pas à reconnaître un repli. Le décompte des modifications inclut les mises à jour des replis anglais. Les colonnes numériques portent sur les 696 entrées de chaque dictionnaire web, comparées à la base publique.

| Langue | Statut | Clés examinées | Valeurs modifiées | Identiques à EN |
|---|---|---:|---:|---:|
| fr | principale | 696 | 52 | 25 |
| en | principale | 696 | 34 | 696 |
| nl | principale | 696 | 60 | 16 |
| de | principale | 696 | 39 | 14 |
| bg | bêta | 57 | 32 | 129 |
| bs | bêta | 57 | 40 | 132 |
| ca | bêta | 57 | 34 | 136 |
| cs | bêta | 57 | 33 | 106 |
| da | bêta | 57 | 29 | 117 |
| el | bêta | 57 | 38 | 129 |
| es | bêta | 57 | 31 | 89 |
| et | bêta | 57 | 35 | 130 |
| fi | bêta | 57 | 28 | 129 |
| gl | bêta | 57 | 35 | 134 |
| hr | bêta | 57 | 39 | 134 |
| hu | bêta | 57 | 36 | 132 |
| it | bêta | 57 | 39 | 86 |
| lb | bêta | 57 | 44 | 138 |
| lt | bêta | 57 | 37 | 129 |
| lv | bêta | 57 | 38 | 131 |
| mk | bêta | 57 | 36 | 129 |
| mt | bêta | 57 | 33 | 139 |
| no | bêta | 57 | 35 | 135 |
| pl | bêta | 57 | 35 | 91 |
| pt | bêta | 57 | 31 | 90 |
| ro | bêta | 57 | 36 | 123 |
| ru | bêta | 57 | 35 | 129 |
| sk | bêta | 57 | 31 | 132 |
| sl | bêta | 57 | 34 | 130 |
| sq | bêta | 57 | 37 | 131 |
| sr | bêta | 57 | 39 | 130 |
| sv | bêta | 57 | 28 | 109 |
| tr | bêta | 57 | 45 | 132 |
| uk | bêta | 57 | 39 | 130 |

Les 57 clés ciblées dans chaque bêta sont `Tâches`, `Lun`, `Mar`, `Mer`, `Jeu`, `Ven`, `Sam`, `Dim`, `Se connecter`, `Annuler`, `Terminer`, `Ajouter une tâche`, `Voir ses tâches`, `Bilan`, `Objectif du jour`, `tâches terminées`, `Toutes les tâches`, `Aucune tâche enregistrée à cette date.`, `Aucune tâche prévue aujourd’hui.`, `Prochaine tâche`, `Tout est terminé pour aujourd’hui.`, `Configure les obligations et leur attribution.`, `+ Nouvelle tâche`, `Tâche`, `Attribution`, `Récurrence`, `Actions`, `Modifier`, `Ajoute ta première tâche.`, `Crée des périodes adaptées à la journée.`, `+ Nouvelle routine`, `+ Nouveau compte`, `Enfant`, `Réessayer`, `Enregistrer`, `Modifier le compte`, `Nouveau compte`, `Modifier la routine`, `Nouvelle routine`, `Crée d’abord un compte enfant actif.`, `Modifier la tâche`, `Nouvelle tâche`, `Ma nouvelle tâche`, `À faire`, `Archiver cet élément ? L’historique est conservé.`, `Déconnexion`, `Révoquer`, `HTTPS requis pour l’association`, `Session expirée`, `edit_event`, `create_child_first`, `catalog_edit`, `pending_sync`, `sync_conflict`, `occ_edit`, `manual_edit`, `push_reminder_text`.

Pour FR, EN, NL et DE, comparaison supplémentaire des 93 entrées du catalogue (dont les matières), des 29 libellés météo, des 12 chaînes Android, des 11 chaînes iOS existantes, des 91 entrées Windows et des tables intégrées de démarrage, d’administration et de fonctionnement hors connexion sur la base de travail. Cette lecture porte sur les ressources. Aucun appareil ni locuteur indépendant n’est impliqué. Les 30 bêta conservent notamment les replis anglais de la météo, de Windows et des tables intégrées. Aucune langue active n’utilise une écriture de droite à gauche.

## Preuves et limites

- `scripts.audit_localization.report()` a recensé 33 558 entrées effectives sur la base de départ et 33 592 avec la confirmation supplémentaire de la tranche hors connexion en cours. Aucun défaut structurel ni alerte pour ces deux contrôles. Les entrées effectives incluent les replis. Le contrôle porte sur les clés, doublons, valeurs vides, paramètres, caractères de contrôle et fragments indésirables connus.
- `python -m pytest -q tests/test_rc1_language_review.py tests/test_localization.py tests/test_family_calendar_localization.py tests/test_ios_q2_associated.py tests/test_browser_locale_navigation.py` donne 98 succès et un avertissement Starlette sur httpx. Les essais incluent ressources, API de préférence, base synthétique et doubles de navigation. Les contrats portables iOS conservent les textes FR/EN de `pending_sync`.
- `node tests/locale_runtime.cjs` réussit avec doubles DOM et réseau. Il couvre le repli, les courses de chargement, l’original des données familiales et des comptages à 0, 1, 2 et 1 000 en quatre langues et pour le repli espagnol.
- **H11 en attente.** Poursuivre la relecture des autres clés bêta et des variantes régionales, vérifier les pluriels en contexte, le registre parfois différent des écrans d’administration et des écrans enfant, les marchés linguistiques dont plusieurs variantes sont possibles, puis les widgets, heures, dates, notifications et rendus réels. Ni qualification native, ni validation Apple, ni preuve visuelle sur appareil dans cette tranche.
