# Journal de qualification RC1

## Point de départ

Branche publique release/v0.9RC1 contrôlée par git ls-remote, HEAD 79129b2aa7fa99a44d4b3c74f3fb92880cb0c983. Un commit après f6328e2, arbre de référence af0a45903ff804639fe018e50be87a835213fc8a confirmé. Préserver la correction [H02](RC1-H02-CONTENTION.md). Les cinq workflows push de cette base sont verts selon GitHub Actions ([principal](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415156), [Windows](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415121), [ARM64](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415095), [sécurité](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415125), [archive](https://github.com/Cheetah350/KidOnTrack/actions/runs/49174415061)). Résultats limités à cette base.

## Référence visuelle et technique

Python 3.13, dépendances contraintes, Node 24, npm ci, Chromium système et Playwright 1.57. Scénario smoke parent/enfant réussi. Captures Chromium de référence dans le dossier de preuves de la campagne, données synthétiques. Sur 390 px, la première case de la journée enfant commence à environ 810 px, derrière le bloc de départ sans événement. Six tâches non terminées déclenchent 30 GET de détail sur cinq ouvertures. Médiane navigation à résumé prêt 1 244 ms, mesure indicative avec compilation Docker concurrente. Ne pas extrapoler au NAS.

Reprise prévue par les tests de rejeu et effacement, revue linguistique, tableau de bord, audit navigateur, suite scripts/check.sh, image et qualification du SHA exact. H02 physique, distribution et validations humaines restent ouverts.
