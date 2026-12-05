# Démarrage Codex / GitHub

> **Historical development record — not an active instruction.** This document describes a previous internal development stage. Old branches, pull requests, commits, CI runs and artifacts were not transferred to this repository. Historical results are not validation of the current RC1 snapshot. Follow `AGENTS.md` and the current RC1 specification; The owner has lifted the CI pause for free validation on the public RC1 branch; follow the current CI policy in `AGENTS.md`. Historical instructions below do not override it.

1. Décompresser le dossier dans un emplacement de développement dédié. Créer un dépôt GitHub privé vide, avec accès limité au seul dépôt KidOnTrack. N'importer aucune base de données, clé, archive de sauvegarde, configuration .env ni code unrelated private services. Les fixtures sont synthétiques. Vérifier le contenu avec `git status --short --untracked-files=all` après `git add .` et avant commit/push. Ne pas publier ce dépôt sans revue des noms, données, licences et secrets.
2. Depuis le dossier extrait (si Git est installé) :
   ```bash
   git init -b main
   git add .
   git status --short
   git commit -m "KidOnTrack 0.1.2 baseline and development harness"
   git remote add origin https://github.com/VOTRE_COMPTE/KidOnTrack.git
   git push -u origin main
   ```
3. Connecter ce seul dépôt à Codex Cloud (https://chatgpt.com/codex) si disponible sur le compte. Créer et publier un environnement de développement dédié, sans secrets de production, sans accès NAS ni réseau unrelated private services. Python 3.13, Node 22, Chromium Playwright, Git; installer les dépendances depuis les fichiers requirements. GitHub Actions exécute la construction conteneur même si Docker n'est pas accessible dans Codex. Lancer `bash scripts/check.sh`, installer Chromium via `python -m playwright install --with-deps chromium` puis exporter son chemin (voir `.github/workflows/ci.yml`). Adapter la configuration de l'environnement si nécessaire. Examiner d'abord les résultats de la CI baseline.
4. Démarrer sur une branche dédiée, pas sur main. Fournir le prompt `docs/GOAL.md`; si le mode Goal est disponible dans l'environnement choisi, utiliser `/goal` avec son contenu ou une référence explicite au fichier. Sinon utiliser une tâche longue et reprendre depuis le journal/commits lorsque la tâche ou le budget s'arrête. Les fonctionnalités Goal/Cloud dépendent du compte et de la version. Vérifier le budget d'utilisation; l'autonomie n'est pas illimitée. Si une permission ou un secret manque, ne pas élargir automatiquement les accès.
5. Les workflows de ce dépôt sont proposés pour une CI hébergée par GitHub. Aucune connexion au NAS, aucun runner auto-hébergé sur development-workstation, aucun déploiement, aucun registre public. La CI nouvellement ajoutée n'a pas encore été exécutée sur GitHub; sa configuration et les versions de dépendances devront être vérifiées. Les logs et captures sont à examiner, même si les tests sont verts. Les actions sont référencées par tags majeurs; prévoir pinning SHA et revue des dépendances avant publication.
6. À la fin : PR intégrée avec preuves, changelog, version candidate, image et guide de migration/rollback. Examiner avant merge. Tester seulement ensuite sur test-nas, sur une copie de la base sauvegardée et avec des appareils réels. Ne pas donner à Codex un accès production pour les tests. Les versions et signatures mobiles nécessitent des environnements spécifiques et une décision de distribution.

Docs : https://help.openai.com/en/articles/20001545-using-codex-cloud ; https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex ; https://docs.github.com/en/actions
