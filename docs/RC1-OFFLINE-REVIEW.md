# RC1 — Conservation des actions et effacement sur appareil partagé

Revue différentielle par rapport à `79129b2`, après la correction de contention H02. Données synthétiques uniquement. Les résultats décrivent les sources de travail de cette tranche. La qualification du candidat final et les essais sur appareils restent distincts.

## Défauts constatés et corrections

| Réf. | Gravité | Reproduction avant correction | Comportement vérifié après correction |
|---|---|---|---|
| OFF-1 | P1 | Après effacement explicite, le marqueur de compte changeait avant la transaction. L’éditeur ordinaire voyait deux valeurs nulles et laissait la ligne privée dans IndexedDB. Chromium comptait encore une ligne. | La barrière immédiate empêche la lecture. Une transaction vérifie le marqueur et supprime l’ancienne ligne. Chromium compte zéro ligne. Un autre compte qui intervient entre-temps reste protégé. Une révocation seule garde les intentions verrouillées pour leur réexamen. |
| OFF-2 | P1 | Deux confirmations de préparation issues du même état annulaient silencieusement la première. La demande de récompense utilisait également une bascule. | L’action d’annulation vise uniquement l’identifiant affiché. Deux confirmations laissent une intention, deux annulations laissent la file vide et une annulation tardive préserve le nouvel identifiant. Le verrou des opérations déjà transmises reste en place. |
| OFF-3 | P2 | Une intention ancienne avec `occurrence` et `completed=false`, conservée après révocation, apparaissait comme une validation. | Le libellé décrit l’annulation. Le bouton de retrait annonce aussi la tâche, la date et l’action. Les quatre langues principales invitent à vérifier le planning avec un parent et précisent les conséquences du retrait. Repli anglais pour les langues bêta. |
| OFF-4 | P2 | La connexion IndexedDB conservée bloquait une suppression demandée par le navigateur. Un effacement global de localStorage dans un autre onglet ne passait pas par le gestionnaire de changement de profil. | La connexion se ferme sur changement de version et la vue hors ligne se ferme à la suppression. La base peut rouvrir dans la même page. Un effacement global dans un autre onglet provoque un rechargement. |
| OFF-5 | P2 | Sans opération en attente, l’effacement local se faisait en un clic. Le parent perdait également son planning local sans confirmation. | Les commandes parent et enfant exigent une confirmation. Le message précise la nécessité de télécharger à nouveau le planning ou la perte des opérations en attente et rejetées. |

La suppression est logique dans IndexedDB. Si le navigateur refuse l’écriture, l’interface signale une erreur de stockage. Une transaction annulée peut laisser une copie sur disque. Le test d’annulation vérifie que la génération déjà remplacée reste inaccessible au redémarrage. La perte ou la suppression volontaire des données de site peut détruire une intention jamais reçue par le serveur.

## Couverture exécutée

| Contrôle | Portée et limites |
|---|---|
| `python tests/browser_offline_storage.py` | Chromium et IndexedDB réels, horloge fixe, origine HTTPS simulée par Playwright, transaction concurrente, décompte des lignes, révocation, suppression, réouverture et second onglet. Le test appelle les méthodes de production. Il simule le retour à l’écran de connexion. |
| `node tests/offline_queue_contracts.cjs`, `node tests/revoked_profile_contracts.cjs` | Doubles réseau et stockage. Cas rouges reproduits pour OFF-1, OFF-2 et OFF-3. Vérification des décisions de confirmation avec et sans opérations en attente, y compris anciennes, et des changements de génération. |
| Dix autres suites Node | `secondary_revocation_contracts`, `api_session_guard`, `backup_session_contracts`, `direct_backup_contracts`, `native_backup_chunks`, `native_transport_contracts`, `offline_structured`, `web_shell`, `web_shell_bounds`, `shell_inventory_contracts`. Doubles du stockage, des ponts natifs, des réponses et du cycle du service worker. |
| `python -m pytest -q tests/test_{q2_offline_lifecycle,offline_window,offline_readiness,backup_*,windows_*,android_*}.py` sous Bash | 230 réussites. API ASGI et SQLite, échéances simulées aux jours 1, 7, 29 et 30, idempotence, révocation et refus du rejeu parent. Contrats et bancs portables Windows et Android. |
| `python -m pytest -q tests/test_app.py tests/test_release.py -k 'restore or backup'` | 18 réussites. Restauration et réouverture, rejet d’une base incompatible, préservation de l’historique, nettoyage et droits d’export. Les deux commandes pytest signalent la dépréciation du transport httpx de TestClient. |

## Périmètre complémentaire

- Service worker examiné pour la restauration du paquet exact, la sélection après interruption et la liaison d’une révocation à la génération active. Le modèle de signature et le protocole de rejeu restent inchangés.
- Android, lecture ciblée de `MainActivity.java` et `NativeState.java` pour la fermeture des transports, les résumés limités dans le temps et la suppression des rappels. Windows, lecture de `Client/Program.cs` pour distinguer la mise à jour du cache et l’effacement intégral avec reprise sur marqueur. Ces lectures ne qualifient aucune compilation native.
- La restauration dans `cli.py` appelle `db.invalidate_credentials` sur la copie intermédiaire. Les sessions, associations temporaires, abonnements push, connexions calendrier et jetons d’intégration sont invalidés. Protéger les sauvegardes contenant des données familiales.
- Revue statique des sept fichiers de workflows pour les permissions de lecture, les références d’actions épinglées et l’absence de déclencheur `pull_request_target`. Le résultat des exécutions du SHA final doit être attesté séparément.
- À vérifier sur matériel selon [la recette physique](PHYSICAL-ACCEPTANCE.md), notamment les coupures pendant la synchronisation, les quotas et évictions par le système, la PWA Safari installée, les widgets Android, le redémarrage WebView2 et les notifications réelles. Aucune migration SQLite liée à cette tranche.
