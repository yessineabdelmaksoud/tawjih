# Guide de jugement — recommandations (P4)

Annotation **assistée par LLM** (pas humaine). Chaque ligne d'un lot = un profil d'élève synthétique et ses
filières candidates (mélangées, sans dire quel système les a proposées). Pour chaque candidate, donner une
pertinence de 0 à 3 : « à quel point serait-il utile de montrer cette filière à CET élève, en haut de sa liste ? »

| Note | Sens |
|---|---|
| 3 | Très pertinente : liée à un sujet qu'il aime (ou, sans sujet, à ses intérêts), atteignable (son score T est proche ou au-dessus des seuils passés), et compatible avec ses contraintes de lieu. |
| 2 | Pertinente : bon lien avec ses goûts mais ambitieuse (T nettement sous les seuils), ou atteignable et liée à ses intérêts de façon plus lâche, ou bien liée mais hors de ses lieux préférés alors qu'il peut bouger. |
| 1 | Marginale : peu de lien avec ses goûts / intérêts, seulement « possible » ; ou très liée mais quasi inaccessible (T très loin sous tous les seuils). |
| 0 | Hors sujet ou contraire au profil : sujet qu'il **refuse**, hors de sa région alors qu'il **veut rester** dans sa région (ses universités ou son gouvernorat), ou sans aucun lien avec ce qu'il a dit. |

Règles :
- Les goûts déclarés (« Aime ») pèsent plus que les intérêts généraux.
- « Ne veut pas : X » → toute filière de X vaut 0.
- « Veut rester dans sa région » → une filière hors de son gouvernorat ET hors de ses universités vaut au plus 0.
- Seuils : `seuils_passes` = score du dernier orienté par année (null = non publié). `t_eleve` = son score T
  pour cette filière (null = non calculable). Moins d'historique = plus d'incertitude, sans pénalité automatique.
- Ne pas chercher à deviner quel système a proposé la filière.

Sortie : une ligne JSON par candidate : `{"profil_id": "p001", "code": "22202", "pertinence": 2}`.
