# P4 — moteur de recommandation, profils de test (50 profils jugés)

| Système | NDCG@10 | IC 95 % | violations de contraintes (top-10) |
|---|---|---|---|
| moteur | 0.793 | [0.726, 0.857] | 0 |
| marge | 0.307 | [0.240, 0.376] | 0 |
| alignement | 0.750 | [0.683, 0.817] | 0 |
| aleatoire | 0.303 | [0.245, 0.366] | 0 |
| front | 0.340 | [0.265, 0.422] | 124 |

Moteur − meilleure baseline (alignement) : +0.043 [IC 95 % -0.005, +0.096] (bootstrap apparié, 50 profils).
Raisons vérifiables par un champ calculé : 1683/1683.
