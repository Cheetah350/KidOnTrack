# RC1 — Tâches, sessions et charge SQLite

Le point de départ public est `79129b2`, après la correction candidate H02. Ce contrôle différentiel couvre les tâches, la projection quotidienne et la synchronisation. Les résultats matériels antérieurs et le P1 physique ouvert restent consignés dans [RC1-H02-CONTENTION](RC1-H02-CONTENTION.md).

## Constats et critères

| Priorité | Écart reproduit | Correction et preuve locale |
|---|---|---|
| P1 | Une tâche partagée ou en rotation pouvait accepter une intention ancienne après un changement de foyer ou d’activité du compte d’un autre participant puis un retour à l’état initial. | `63c680b` tient compte des règles de tous les affectés à la tâche collective et change la version de sa politique quand un participant est désactivé ou réactivé. Quatre combinaisons dans `test_rc1_task_replay.py` vérifient le conflit, la conservation de l’identifiant, l’absence d’écriture, le succès d’une nouvelle intention et l’indépendance d’une tâche individuelle. |
| P1 | L’ancien rejeu pouvait réattribuer une tâche partagée déjà validée. | `63c680b` exige une transition réelle et réserve l’annulation à l’auteur. Le même fichier vérifie deux livraisons, l’auteur, la date SQLite et les droits d’annulation. Les reçus identiques restent idempotents. |
| P1 | Une session révoquée entre l’authentification initiale et l’admission d’écriture pouvait encore modifier une tâche. | `f19f2f2` revérifie la session dans la transaction. Simulation déterministe de l’ordre des transactions avec deux connexions SQLite réelles, réponse 401 et état préservé sur onze chemins dans `test_rc1_task_sessions.py`. Six cas avec réponse 200 reproduits avant correction. Couverture limitée aux routes de tâches testées. |
| P2 | Une validation par l’ancien rejeu ne demandait aucune mise à jour aux autres appareils. | `f19f2f2` signale la mutation dans la même transaction, une seule fois même si le reçu est redemandé. Contrôle du statut du second appareil dans `test_rc1_task_sessions.py`. |
| P2 | Éditer une tâche réécrivait les tâches sans rapport. La liste des tâches, les étapes et la fenêtre multipliaient les lectures. L’historique utilisait un tri temporaire. | `ed08f21` ne recalcule que la définition concernée, regroupe les lectures par 128 occurrences déjà autorisées et réutilise la révision de garde par série uniquement pendant la projection. `test_rc1_task_projection.py` compare l’API du jour, les étapes, les révisions brutes, la fenêtre et les requêtes. |
| P2 | Le test du matériel scolaire attendait un cours le lendemain même pendant sa propre fermeture de décembre. | `test_extended.py` fixe le jour de référence au 13 décembre 2026, maintient les assertions de matériel et de coche le 14 et vérifie aussi le masquage de la même série le 21. |

Les étapes sont incluses sur `GET /api/occurrences` pour les tâches du jour encore ouvertes du profil enfant. Le champ reste absent pour le parent, les tâches terminées et l’historique. La lecture des données et la construction de la révision partagent le même instantané. Le serveur relit toujours les données lors du rejeu. Les intentions antérieures impossibles à confirmer restent en conflit.

## Mesures synthétiques

Commande `python -m pytest -qs tests/bench_rc1_tasks.py` sur les sources archivées de `79129b2` avec le même script puis sur les fichiers backend de `f19f2f2`. Quatre cas réussis de chaque côté, Python 3.13.5, SQLite 3.46.1, FastAPI TestClient en processus, stockage temporaire local. Chaque enfant a huit tâches quotidiennes, une série scolaire hebdomadaire sur cinq jours et 10 950 entrées de journal sur 1 095 jours. Le premier enfant porte la fenêtre de 240 tâches et la requête d’historique. Le parent édite une tâche du dernier enfant. Contrôles d’intégrité et de clés étrangères en fin de cas.

Chaque cellule indique avant → après. Les mesures sont des médianes de cinq requêtes avec trace SQL, sauf la première fenêtre de 30 jours qui est une seule requête sans trace. Le temps CPU inclut le client et le serveur dans le même processus. Les autres travaux sur le même hôte varient pendant la campagne. Les écarts de temps mural sont parfois défavorables, y compris sur l’agenda témoin inchangé. Les volumes SQL sont les résultats les plus reproductibles.

### Instructions SQLite tracées, déclencheurs inclus

| Requête | 1 enfant | 2 enfants | 5 enfants | 10 enfants |
|---|---:|---:|---:|---:|
| Édition | 5100 → 840 | 9900 → 840 | 24300 → 840 | 48300 → 840 |
| Liste des tâches | 11 → 6 | 19 → 6 | 43 → 6 | 83 → 6 |
| Historique, 300 lignes | 3 → 3 | 3 → 3 | 3 → 3 | 3 → 3 |
| Agenda, 90 jours | 7 → 7 | 11 → 11 | 23 → 23 | 43 → 43 |
| Fenêtre existante | 1510 → 158 | 1510 → 158 | 1510 → 158 | 1510 → 158 |

### Temps CPU en ms

| Requête | 1 enfant | 2 enfants | 5 enfants | 10 enfants |
|---|---:|---:|---:|---:|
| Édition | 43.03 → 28.9 | 71.15 → 29.65 | 159.26 → 27.51 | 351.61 → 25.01 |
| Liste des tâches | 7.95 → 9.12 | 8.34 → 12.38 | 12.46 → 12.63 | 14.4 → 9.91 |
| Historique, 300 lignes | 25.82 → 14.89 | 22.39 → 15.04 | 26.28 → 16.46 | 28.79 → 13.97 |
| Agenda, 90 jours | 13.73 → 9.71 | 19.04 → 23.76 | 36.79 → 40.42 | 66.37 → 65.23 |
| Fenêtre existante | 35.53 → 42.53 | 42.75 → 42.67 | 44.91 → 43.19 | 82.49 → 40.08 |
| Première fenêtre | 121.0 → 171.98 | 76.74 → 96.08 | 130.74 → 193.94 | 423.93 → 212.34 |

### Temps mural en ms

| Requête | 1 enfant | 2 enfants | 5 enfants | 10 enfants |
|---|---:|---:|---:|---:|
| Édition | 47.12 → 61.61 | 74.6 → 76.15 | 169.64 → 90.65 | 534.02 → 48.79 |
| Liste des tâches | 8.55 → 11.17 | 9.05 → 47.7 | 15.27 → 81.41 | 14.57 → 16.36 |
| Historique, 300 lignes | 25.83 → 27.02 | 26.07 → 39.76 | 31.06 → 51.14 | 34.14 → 19.71 |
| Agenda, 90 jours | 15.05 → 9.8 | 21.23 → 67.32 | 47.81 → 108.88 | 83.02 → 138.01 |
| Fenêtre existante | 41.82 → 89.34 | 50.36 → 104.09 | 50.2 → 137.71 | 131.76 → 61.58 |
| Première fenêtre | 126.45 → 387.91 | 84.16 → 398.58 | 144.92 → 571.35 | 446.72 → 271.45 |

### Plan de lecture et compatibilité

Pour `SELECT * FROM history_log WHERE child_id=? ORDER BY id DESC LIMIT 300`, `EXPLAIN QUERY PLAN` indiquait une recherche sur `idx_history_child_entity_id` suivie de `USE TEMP B-TREE FOR ORDER BY`. L’index additionnel `idx_history_child_id(child_id,id)` permet la recherche et la lecture ordonnée sans tri intermédiaire dans les quatre cas. Il coûte de l’espace et une écriture d’index par nouvel enregistrement. L’initialisation V21 le crée s’il manque, sans changement de colonne ni d’identifiant. Le test de réouverture contrôle les 300 dernières entrées sur 310 préexistantes. Conserver une sauvegarde cohérente hors du volume avant mise à jour et appliquer les consignes de [recette physique](PHYSICAL-ACCEPTANCE.md) sur une copie isolée.

## Journal de vérification

- Cinq régressions du rejeu reproduites puis passées. Le groupe de 66 contrôles a également révélé une erreur de date dans le test scolaire, corrigée et revérifiée.
- Pendant la tranche de projection, 130 contrôles ciblés passés, dont contention H02, rejeu, fraîcheur, acceptation et application. Groupe complémentaire de 50 contrôles passé, dont projections, garde, traduction des tâches, protections d’import et préparation/départ.
- Pendant la tranche de session, sept régressions reproduites puis corrigées. Le groupe de 41 contrôles tâches, appareils, H02 et fonctions étendues est passé. Le fichier des sessions élargi à douze scénarios est passé séparément. Ces groupes se recouvrent. FastAPI TestClient émet un avertissement de dépréciation lié à httpx.
- Rejouer sur le SHA intégré avec `bash scripts/check.sh` et compléter la CI. Ces tests FastAPI/SQLite et mesures sur hôte partagé ne certifient ni les latences à onze appareils ni la mémoire, le CPU au repos ou la compatibilité du DS1513+. La répétition physique H02 demeure bloquante.
