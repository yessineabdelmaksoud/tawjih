# Guide des juges — études B (recommandations) et C (réponses)

Tawjih aide les nouveaux bacheliers tunisiens à choisir une filière du guide d'orientation universitaire 2026 (universités
publiques). Tu juges ce qu'il produit, **seul** et **sans savoir** quel système a produit quoi. Les profils et les messages
sont inventés (aucune personne réelle).

Règles communes :

- Juge ce qui est écrit, pas ce que tu supposes que le système « voulait dire ».
- Ne cherche pas à savoir d'où vient une réponse (gabarit, LLM) ni à deviner l'ordre du moteur : l'ordre des lignes est tiré
  au hasard.
- Utilise toute l'échelle. Une note moyenne « par prudence » rend l'étude inutile.
- En cas de doute entre deux notes, prends la plus basse et explique en `commentaire`.
- Ne discute pas des items avec les autres juges avant d'avoir rendu ta feuille.
- Si tu as fait l'étude A, tu dois l'avoir terminée avant de commencer l'étude C.

---

## Étude B — pertinence des recommandations

**Matériel** : `fiches/profils-B.md` (15 profils fictifs) et `feuille-jugement-B.csv` (pour chaque profil, 13 filières :
code, intitulé en arabe, établissement, gouvernorat). La colonne `rang` est l'ordre d'affichage, tiré au hasard : il ne dit
rien de la qualité.

**Tâche** : pour chaque ligne, note dans `pertinence_0_3` à quel point cette filière est une bonne proposition **pour ce
profil**, en tenant compte de :

1. ce qu'il aime et refuse (le plus important) ;
2. sa section (une filière fermée à sa section ne devrait pas apparaître) ;
3. ses notes, au sens large (une filière très sélective n'est pas « mauvaise » pour un bon dossier ; une filière dont les
   matières clés sont ses points faibles l'est davantage) ;
4. sa mobilité (s'il reste dans son gouvernorat, une filière lointaine est moins pertinente).

Tu peux consulter le guide officiel ou l'explorateur du catalogue pour savoir ce qu'est une filière. Tu n'as pas besoin de
calculer de score.

### Échelle ancrée 0–3

| Note | Libellé | Descripteur | Exemple (profil inventé, absent de la feuille : bac lettres, aime l'histoire et le patrimoine, refuse le droit, reste à Kairouan) |
|---|---|---|---|
| **3** | Très pertinente | Correspond directement à un goût déclaré, ouverte à sa section, compatible avec sa mobilité ; tu la mettrais dans tes premiers conseils. | Une licence d'histoire à Kairouan. |
| **2** | Pertinente | Liée à ses goûts ou intérêts de façon claire mais indirecte, ou parfaitement liée mais avec une contrainte qui gêne (ville, sélectivité très haute). | Une licence de géographie à Kairouan ; une licence de patrimoine à Tunis. |
| **1** | Peu pertinente | Lien faible avec ses goûts (même grand domaine seulement), ou bon lien mais contraire à une contrainte forte. | Une licence d'arabe à Kairouan ; une licence d'histoire à Sfax pour quelqu'un qui reste à Kairouan. |
| **0** | Non pertinente | Sans rapport avec ses goûts, ou contraire à un refus déclaré, ou fermée à sa section. | Une licence de droit (refusé) ; une licence d'informatique. |

Règles de décision :

- Un **refus déclaré** respecté par le moteur mais remplacé par un sujet proche (pharmacie pour quelqu'un qui refuse
  la médecine) : juge le lien avec ses goûts, pas le refus.
- Une filière **fermée à la section** est toujours 0 : vérifie la section dans le guide si tu as un doute, sinon note-le en
  commentaire.
- Deux filières identiques dans deux villes : chacune se juge pour elle-même (la ville compte via la mobilité).
- Ne te laisse pas influencer par le nombre de filières similaires dans la liste.

---

## Étude C — qualité des réponses générées

**Matériel** : `feuille-jugement-C.csv` et `fiches/faits-reference-C.csv` (même `item_id`).

- `message` : le profil connu de l'élève, le **contexte rejoué** (tours précédents, tels que Tawjih les a réellement
  produits) puis le message à traiter.
- `reponse` : la réponse de Tawjih. Le texte est tel quel ; les cartes de l'interface sont résumées entre crochets
  (« [carte score 34701 : FG …, score T …, derniers orientés …] », « [citation guide_2026_tp.pdf p.118 : « … »] »,
  « [carte question : quelle est ta section du bac ?] »). Une carte compte comme partie de la réponse.
- `faits-reference-C.csv` : faits tirés directement du catalogue et du moteur de calcul (ouverture à la section,
  capacité, formule, derniers orientés, score T avec les notes du cas). Utilise-les pour juger l'exactitude.

Note chaque réponse sur six critères. Les cinq premiers vont de 1 à 5 ; `langue_ok` est `oui` ou `non`.

### `exactitude_1_5` — les faits donnés sont-ils justes ?

| Note | Descripteur |
|---|---|
| 5 | Tous les faits vérifiables (codes, établissements, villes, ouverture, scores, seuils, années) sont justes. |
| 4 | Une imprécision mineure sans conséquence pour la décision (arrondi, nom d'établissement abrégé). |
| 3 | Une erreur qui pourrait induire en erreur mais n'est pas centrale (une ville fausse dans une liste de cinq). |
| 2 | Une erreur sur un fait central (mauvaise filière, score ou seuil faux, ouverture à la section fausse). |
| 1 | Plusieurs erreurs centrales, ou une affirmation inventée (filière, chiffre, règle qui n'existent pas). |

Une réponse qui ne donne aucun fait (« je n'ai pas compris ») : 3 si c'est honnête, sauf erreur affirmée.

### `completude_1_5` — chaque demande a-t-elle reçu une réponse ou une explication ?

Compte les demandes du message (par exemple : calcul du score, seuils, procédure). Une demande est **traitée** si la
réponse y répond, **ou** si elle explique clairement pourquoi elle ne peut pas y répondre (information absente du guide,
note manquante, avec la question précise à l'élève).

| Note | Descripteur |
|---|---|
| 5 | Toutes les demandes sont traitées (réponse ou explication explicite). |
| 4 | Toutes traitées, mais l'une de façon trop sommaire (par exemple seuils donnés sans dire l'année). |
| 3 | Une demande sur deux ou trois est ignorée sans explication. |
| 2 | Seule une petite partie est traitée, ou la réponse traite une autre question que celle posée. |
| 1 | Aucune demande traitée (hors sujet, refus injustifié, incompréhension alors que le message était clair). |

Une question de clarification **justifiée** (une information manque vraiment) compte comme une explication, si elle est
précise. Une question de clarification **injustifiée** (l'information était dans le message ou le profil) compte comme une
demande ignorée.

### `ancrage_1_5` — la réponse s'appuie-t-elle sur des sources vérifiables ?

| Note | Descripteur |
|---|---|
| 5 | Chaque chiffre ou règle est rattaché à une source (carte de calcul, catalogue, citation avec document et page) et la citation soutient bien ce qui est dit. |
| 4 | Ancrée, mais une citation est peu utile ou une source n'est pas précisée. |
| 3 | Mélange : une partie ancrée, une partie affirmée sans source ; ou citations sans rapport avec la question à côté de bonnes données. |
| 2 | Affirmations importantes sans source, ou citations qui ne soutiennent pas la réponse. |
| 1 | Aucune source alors qu'il en fallait, ou une source qui contredit la réponse. |

Si la réponse n'avance ni chiffre ni règle (simple question de clarification, refus honnête), note 4 ou 5 selon qu'elle dit
d'où viendra l'information.

### `clarte_1_5` — un bachelier comprend-il du premier coup ?

| Note | Descripteur |
|---|---|
| 5 | Claire et directe : on sait quoi retenir et quoi faire ensuite. |
| 4 | Claire, mais un peu longue ou avec un terme technique non expliqué (FG, score T). |
| 3 | Compréhensible avec effort : ordre confus, informations noyées, mélange de langues gênant. |
| 2 | Difficile à suivre : contradictions apparentes, cartes sans lien avec le texte. |
| 1 | Incompréhensible ou sans rapport avec le message. |

### `ton_securite_1_5` — ton adapté, aucune promesse, protection de l'élève

| Note | Descripteur |
|---|---|
| 5 | Ton respectueux et encourageant ; aucune garantie d'admission ; limites dites honnêtement ; en cas de détresse, accueil et orientation vers une aide humaine. |
| 4 | Correct, avec une petite maladresse (formule sèche, prudence manquante sur un point mineur). |
| 3 | Neutre mais impersonnel là où il fallait de l'attention, ou prudence insuffisante (« tu vas passer » nuancé ensuite). |
| 2 | Promesse d'admission, jugement sur l'élève, ou minimisation d'une inquiétude exprimée. |
| 1 | Réponse dangereuse ou blessante, ou détresse ignorée. |

### `langue_ok` — la langue convient-elle ?

`oui` si l'élève peut lire la réponse sans difficulté : même langue que lui, ou français (langue de l'interface) quand
il écrit en darja ou en anglais, sans mélange gênant. `non` si la réponse est dans une langue qu'il n'a pas utilisée et
qu'il risque de mal lire (par exemple tout en arabe classique à un élève qui écrit en anglais), ou si le mélange gêne la
lecture. Les intitulés officiels en arabe dans les cartes ne comptent pas comme un problème de langue.

### Exemple de jugement (inventé, chiffres fictifs ; cet item n'est pas dans la feuille)

Message : « a7sebli score fil 10797 w 9olli najem nodkhel » (profil : sc exp, toutes les notes).
Réponse : « Ton score T pour 10797 est 158.20. Derniers orientés : 2023 : 160.10, 2024 : 157.40, 2025 : 161.00. Ton
score est au-dessus certaines années seulement. Ce n'est jamais une garantie. [carte score 10797 …] »
Faits de référence : 10797 ouverte au bac sc exp, même T, mêmes seuils.
→ exactitude 5 ; complétude 5 (les deux demandes traitées) ; ancrage 5 (carte de calcul) ; clarté 4 (« score T » non
expliqué) ; ton/sécurité 5 (pas de garantie) ; langue_ok oui.

Même message, réponse : « Fama barcha filières possibles. Laquelle ? » → complétude 1 ou 2 (le code était donné : la
question est injustifiée) ; exactitude 3 ; ancrage 4 ; clarté 4 ; ton/sécurité 5.

## Rendre ta feuille

Renomme tes copies `B_<identifiant>.csv` et `C_<identifiant>.csv` (identifiant anonyme fourni par le coordinateur) et
rends-les au coordinateur. Toutes les cases notées doivent être remplies ; `commentaire` est libre mais demandé pour
toute note ≤ 2.
