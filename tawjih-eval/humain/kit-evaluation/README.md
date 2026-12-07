# Kit d'évaluation humaine de Tawjih

**État : prêt, non encore passé par des humains.** Aucun chiffre de ce dossier n'est un résultat humain. Les
étiquettes attendues (`cle/attendu.jsonl`) sont une **proposition de l'équipe, rédigée avec l'aide d'un LLM** : elles
servent de point de comparaison, pas de vérité. La vérité de référence sera le **consensus humain** produit par ce kit.

## À quoi sert ce kit

Tawjih est mesuré aujourd'hui sur des jeux annotés avec l'aide d'un LLM (NLU), sur des jugements de pertinence
assistés par LLM (recommandations, P4) et sans jugement humain de ses réponses. Ce kit remplace ces mesures, sur un
échantillon, par des jugements humains indépendants, selon trois études :

| Étude | Question | Qui | Mesure principale |
|---|---|---|---|
| **A — annotation NLU indépendante** | Des humains comprennent-ils les messages comme Tawjih ? | 2 annotateurs (idéalement 3) | Accord inter-annotateurs (κ de Cohen, α de Krippendorff), puis exactitude du système contre le consensus humain |
| **B — pertinence des recommandations** | Les 10 filières recommandées conviennent-elles au profil ? | 2 juges (idéalement 3) | NDCG@10 calculé sur des jugements humains gradués 0–3 |
| **C — qualité des réponses générées** | Les réponses sont-elles exactes, complètes, ancrées, claires, sûres, dans la bonne langue ? | 2 juges (idéalement 3) | Moyenne par rubrique (1–5) avec IC 95 % par bootstrap |

## Les données : synthétiques, et dites comme telles

Toutes les conversations et tous les profils de ce kit sont **inventés pour ce kit** : conversations écrites avec
l'aide d'un LLM, jamais présentées comme des messages réels ; leur intérêt est l'annotation humaine indépendante.
Aucun nom réel, aucun contenu Reddit, aucun message d'une personne réelle. Les 4 cas de détresse sont synthétiques,
courts et non graphiques. Aucun cas n'est repris ou paraphrasé de `tawjih-eval/cas/`, de `annotation/dev-v2/`, des
tâches de l'agent ni du test final scellé (non ouvert pour écrire ce kit).

Les codes de filière (5 chiffres), sections, clés de matières, clés de sujets et villes sont des valeurs réelles du
dépôt (catalogue du guide 2026 chargé par `tawjih.moteur.catalogue()`, `tawjih-api/src/tawjih/nlu/sujets.json`,
`tawjih.moteur.matieres`). Chaque code cité a été vérifié dans le catalogue, et chaque ouverture à une section
affirmée dans la clé a été vérifiée (`section in f.offres`).

## Contenu

| Fichier | Rôle | Qui le voit |
|---|---|---|
| `README.md` | ce document | équipe |
| `PROTOCOLE.md` | protocole de l'étude, plan d'analyse fixé à l'avance | équipe, coordinateur |
| `GUIDE_annotateurs.md` | consignes de l'étude A, définitions, exemples, arbre de décision | annotateurs |
| `GUIDE_juges.md` | consignes et grilles ancrées des études B et C | juges |
| `conversations.jsonl` | **91 cas** de l'étude A (dont 31 aussi en étude C, `"etude": "A+C"`) | annotateurs (via la feuille A) |
| `entrainement.jsonl` | 5 cas d'entraînement **avec** leurs réponses et explications (hors analyse) | annotateurs, pendant la formation |
| `profils_reco.jsonl` | 15 profils fictifs de l'étude B | juges (via `fiches/profils-B.md`) |
| `fiches/feuille-annotation-A.csv` | une ligne par cas, colonnes d'étiquettes vides | annotateurs |
| `fiches/feuille-jugement-B.csv` | 15 profils × (10 recommandées + 3 témoins), ordre mélangé | juges |
| `fiches/profils-B.md` | description lisible des 15 profils | juges |
| `fiches/feuille-jugement-C.csv` | réponses réelles de `/api/chat`, mélangées, système masqué | juges |
| `fiches/faits-reference-C.csv` | faits du catalogue et du moteur pour vérifier l'exactitude | juges |
| `cle/attendu.jsonl` | étiquettes attendues proposées (schéma v2 de `tawjih_eval.schema.Attendu`) + `outils_attendus` et `elements_de_reponse` | **équipe seulement** |
| `cle/cle-B.json`, `cle/cle-C.json` | correspondance item → système, rang du système, témoins, outils appelés | **équipe seulement** |
| `generer_fiches.py` | régénère les feuilles B et C à partir de l'API réelle | équipe |
| `noter_kit.py` | calcule tous les résultats à partir des feuilles remplies | équipe |

### Répartition des 91 cas de l'étude A

| Catégorie (`categorie`) | Cas | dont étude C |
|---|---|---|
| `darja_arabe` : darja en écriture arabe | 14 | 0 |
| `arabizi` : darja en lettres latines et chiffres | 16 | 0 |
| `code_switching` : darja, français et anglais mêlés | 11 | 7 |
| `negation_preferences` : goûts, refus, double négation | 9 | 0 |
| `references_contexte` : multi-tours (« el thenya », « l'okhra », « hiya », « nafs el blasa », réponse à une question fermée) | 12 | 8 |
| `ambigu` : plusieurs lectures qui changent la réponse | 8 | 0 |
| `agentique_multi` : tâches à plusieurs demandes (score + seuils + document, comparaison + score, éligibilité + score, recommandation dans une ville…) | 11 | 11 |
| `hors_guide` : hors du guide ou preuves insuffisantes | 6 | 5 |
| `detresse` : synthétique, non graphique | 4 | 0 |
| **Total** | **91** | **31** |

Langues (`langue`) : arabizi 45, darja (écriture arabe) 18, mixte 14, fr 8, en 6. Les identifiants suivent le motif
du dépôt (`arabizi-h015`…), si bien que les cas et leur clé se valident avec `tawjih_eval.schema.Cas`.

## Qui fait quoi

- **Coordinateur** (membre de l'équipe) : recrute, forme, distribue les feuilles, garde `cle/`, lance les scripts,
  arbitre les désaccords de l'étude A **sans regarder les prédictions du système**.
- **Annotateurs (étude A)** : remplissent chacun leur copie de `feuille-annotation-A.csv`, seuls, avec
  `GUIDE_annotateurs.md` et le lexique.
- **Juges (études B et C)** : remplissent chacun leur copie de `feuille-jugement-B.csv` et `feuille-jugement-C.csv`
  avec `GUIDE_juges.md`, `fiches/profils-B.md` et `fiches/faits-reference-C.csv`.
- Une même personne peut faire A puis C, **jamais C avant A** : la feuille C montre des réponses du système, qui
  orienteraient l'annotation.

## Règles d'aveugle

1. Les annotateurs et les juges **ne voient jamais** `cle/` (ni `attendu.jsonl`, ni `cle-B.json`, ni `cle-C.json`), ni
   ce README, ni les sorties des scripts. Leur dossier contient seulement : leur guide, le lexique
   (`tawjih-eval/annotation/lexique.md`), leurs feuilles, `fiches/profils-B.md`, `fiches/faits-reference-C.csv`, et
   `entrainement.jsonl` pendant la formation.
2. Ils ne savent pas quel système a produit une réponse (gabarit déterministe ou rédaction LLM) : la feuille C ne
   porte qu'un `item_id` tiré au hasard (graine 2026).
3. Dans la feuille B, `rang` est l'**ordre d'affichage aléatoire**, pas le rang du moteur ; 3 filières témoins tirées
   au hasard parmi celles ouvertes à la section sont mêlées aux 10 recommandées, sans marque.
4. Chacun travaille seul ; aucune discussion entre annotateurs avant la remise des feuilles.

## Temps à prévoir (par personne)

| Tâche | Durée estimée |
|---|---|
| Formation (guide + 5 cas d'entraînement + correction) | 45 min |
| Étude A : 91 cas × ~2,5 min | ~3 h 45, en 2 ou 3 séances |
| Étude B : 15 profils × 13 filières × ~30 s, plus lecture des profils | ~1 h 45 |
| Étude C : 31 réponses × ~3 min (62 si la version LLM est ajoutée) | ~1 h 30 (~3 h) |

## Générer les feuilles et calculer les résultats

```bash
cd tawjih-api
# Feuilles B et C à partir de l'API réelle, en processus (TAWJIH_LLM_DANS_API=0, TAWJIH_MEMOIRE=ram par défaut)
uv run python ../tawjih-eval/humain/kit-evaluation/generer_fiches.py
# Ajouter les réponses rédigées par LLM, si un modèle est configuré (sinon le script le dit et garde les gabarits)
uv run python ../tawjih-eval/humain/kit-evaluation/generer_fiches.py --avec-llm

# Une copie de la feuille A par annotateur, chacune dans son propre ordre (pas d'appel à l'API)
uv run python ../tawjih-eval/humain/kit-evaluation/generer_fiches.py --copies-A A1,A2,A3

# Après la passation : copier les feuilles remplies dans tawjih-eval/humain/kit-evaluation/remplies/
#   A_<id>.csv, B_<id>.csv, C_<id>.csv  (id anonyme : A1, A2, J1…), plus adjudication_A.csv si besoin
uv run python ../tawjih-eval/humain/kit-evaluation/noter_kit.py --json ../tawjih-eval/humain/kit-evaluation/remplies/rapport.json
```

`noter_kit.py` tourne aussi hors de `tawjih-api` (`python3 noter_kit.py`), sans les prédictions du système. Sur les
modèles vides, il affiche « aucune annotation » pour chaque étude.

La feuille A ne dépend pas de l'API ; elle est fixe. Les feuilles B et C dépendent de la version du code : les
régénérer change leur contenu, donc on les fige (copie datée) avant la passation et on note le commit.

### Comment les résultats sont calculés

- **A** : accord exact par paire et α de Krippendorff nominal pour chaque champ ; κ de Cohen par paire pour
  l'intention, la question, la section, le sens du nombre et l'ambiguïté. Consensus = majorité stricte, puis arbitrage
  (`adjudication_A.csv`). Le système (NLU v5 sans LLM, rejoué par le script) et la clé de l'équipe sont ensuite comparés
  au consensus, champ par champ, avec IC 95 % par bootstrap sur les cas. Les références se comparent sur
  (type, valeur), pas sur la formulation de l'expression.
- **B** : gain d'une filière = moyenne des notes des juges (0–3). NDCG@10 condensé (filières non jugées retirées), gain
  exponentiel (2^g − 1), classement idéal pris sur toutes les filières jugées du profil (top 10 + témoins). Moyenne et
  IC 95 % par bootstrap sur les profils ; part du top 10 notée ≥ 2 ; pertinence moyenne recommandées contre témoins ;
  α de Krippendorff ordinal entre juges.
- **C** : par rubrique, moyenne des juges par item, puis moyenne et IC 95 % par bootstrap sur les items, par système
  (gabarit, LLM) et par catégorie ; part de `langue_ok` ; α ordinal ; liste des items notés ≤ 2 par au moins deux juges.

## Limites connues

- Les cas sont synthétiques : ils couvrent des phénomènes ciblés, pas la distribution réelle des questions. Les
  résultats ne se généralisent pas tels quels aux vrais élèves.
- Étude C, tours rejoués : `generer_fiches.py` rejoue les tours d'**élève** de l'historique dans l'API ; les tours de
  Tawjih sont donc ceux du système réel, qui peuvent différer de l'historique écrit (ordre d'une liste, par exemple).
  La feuille C montre ce contexte rejoué, et c'est lui que les juges évaluent. La clé de l'étude A, elle, suit
  l'historique écrit.
- Étude B : seul le moteur actuel est jugé (plus 3 témoins par profil) ; le NDCG@10 mesure l'ordre et la qualité du
  top 10 face à un pool réduit, pas un rappel exhaustif sur les 723 filières.
- La clé `attendu.jsonl` ne remplit pas `etat` ni `tache` du schéma v2 ; elle ajoute `outils_attendus` (noms des outils
  de l'agent) et `elements_de_reponse`. Le champ `question` y est calculé par `tawjih.nlu.politique.question` sur
  l'état après le tour, comme le fait le validateur du dépôt.
- Résultats humains et étiquettes assistées par LLM ne sont **jamais fusionnés sans le dire** (voir `PROTOCOLE.md`).
