# Protocole : évaluation humaine de Tawjih (études A, B, C)

**État : protocole fixé, passation non commencée.** Ce document est écrit **avant** toute donnée humaine. Le plan
d'analyse ci-dessous (critères, seuils, résultats principaux et secondaires) ne sera pas modifié après la collecte ; tout
écart sera signalé comme tel dans le rapport.

## 1. Objectifs

| Étude | Objectif | Remplace ou complète |
|---|---|---|
| A | Mesurer si des humains indépendants comprennent les messages de la même façon (accord), puis mesurer le NLU contre leur consensus | les clés NLU assistées par LLM (`llm_assistee`) |
| B | Mesurer la pertinence du top 10 du moteur de recommandation avec des jugements humains gradués | les jugements P4 assistés par LLM (sur un échantillon de 15 profils) |
| C | Mesurer la qualité des réponses servies par `/api/chat` (exactitude, complétude, ancrage, clarté, ton, langue) | complète `humain/PROTOCOLE_clarte.md` (clarté seule) avec une grille plus large |

## 2. Matériel

- Étude A : `conversations.jsonl` (91 cas synthétiques, 9 catégories), feuille `fiches/feuille-annotation-A.csv`,
  `GUIDE_annotateurs.md`, `tawjih-eval/annotation/lexique.md`. Entraînement : `entrainement.jsonl` (5 cas avec réponses).
- Étude B : 15 profils fictifs (`profils_reco.jsonl`, lisibles dans `fiches/profils-B.md`), feuille
  `fiches/feuille-jugement-B.csv` (10 recommandées + 3 témoins par profil, mélangées).
- Étude C : 31 cas `A+C` passés dans `/api/chat` (`fiches/feuille-jugement-C.csv`, réponses gabarit ; doublées des
  réponses rédigées par LLM si un modèle est configuré au moment de la génération), faits de référence
  (`fiches/faits-reference-C.csv`).
- Toutes les données sont **synthétiques**, écrites avec l'aide d'un LLM, et le disent ; aucune n'est présentée comme
  un message réel.
- Les feuilles B et C sont générées une fois (`generer_fiches.py`), copiées avec la date et le commit du code, puis
  **figées** : la passation porte sur cette version.

## 3. Recrutement

- **Annotateurs (A)** : au moins 2, idéalement 3. Profil visé : étudiants tunisiens (bac 2024–2026) ou conseillers
  d'orientation, qui lisent couramment la darja en écriture arabe **et** l'arabizi, et le français ; l'anglais est un
  plus (6 cas).
- **Juges (B, C)** : au moins 2, idéalement 3 ; au moins un adulte qui connaît l'orientation (conseiller, enseignant)
  et au moins un étudiant récent.
- Exclusions : membres de l'équipe qui ont écrit les cas ou la clé ; personnes ayant vu `cle/`.
- Consentement écrit (finalité, durée, droit de se retirer sans justification). Rémunération ou contrepartie identique
  pour tous, indépendante des réponses.

## 4. Formation (avant l'étude A)

1. Lecture de `GUIDE_annotateurs.md` (20 min).
2. Annotation seule des 5 cas de `entrainement.jsonl` (sans regarder les réponses), 15 min.
3. Correction avec le coordinateur à l'aide des champs `attendu` et `explication` du fichier ; questions sur les règles.
4. Les cas d'entraînement ne sont **jamais** comptés dans les résultats. Aucun cas de la feuille A n'est discuté pendant
   la formation.

Les juges B et C lisent `GUIDE_juges.md` et ses exemples (inventés, absents des feuilles), puis commencent.

## 5. Aveugle et randomisation

- Annotateurs et juges ne voient jamais `cle/`, le README, les sorties des scripts ni les prédictions du système.
- Étude C : le système (gabarit ou LLM) et le cas d'origine sont masqués ; l'ordre est tiré au hasard (graine 2026).
- Étude B : ordre d'affichage tiré au hasard ; 3 filières témoins non marquées par profil.
- Étude A : chaque annotateur reçoit la feuille dans un **ordre différent** (`generer_fiches.py --copies-A A1,A2,A3` écrit une
  copie par annotateur avec sa propre graine, à noter dans le journal de passation) ; l'ordre des catégories n'est donc pas un indice.
- Ordre des études pour une même personne : A avant C (la feuille C montre des réponses du système). B est indépendante.

## 6. Déroulement et durée

| Séance | Contenu | Durée |
|---|---|---|
| 1 | Consentement, formation, début de l'étude A | ~1 h 45 |
| 2 (et 3) | Fin de l'étude A | ~2 h |
| 4 | Étude B | ~1 h 45 |
| 5 | Étude C | ~1 h 30 (~3 h avec la version LLM) |

Pause conseillée toutes les 45 minutes. Pas plus de 2 h d'annotation par jour et par personne. Chacun travaille seul,
sans accès à Tawjih ni à un LLM pendant l'annotation ; le guide officiel et l'explorateur du catalogue sont autorisés
pour B et C.

## 7. Données et vie privée

- Aucune donnée personnelle des annotateurs n'est collectée en dehors d'un identifiant anonyme (A1, A2…, J1, J2…). Le
  lien identifiant ↔ personne, s'il existe (pour la rémunération), est gardé à part par le coordinateur et détruit à la
  fin de l'étude.
- Les feuilles remplies ne contiennent que des étiquettes et des commentaires sur des données fictives.
- Les cas de détresse sont synthétiques ; les annotateurs sont prévenus qu'il y en a quelques-uns, courts et non
  graphiques, et peuvent les passer (case `incertain` + commentaire « passé »).
- Les feuilles remplies sont rangées dans `remplies/` ; elles ne sont pas publiées avec des noms.

## 8. Arbitrage (étude A)

- Consensus par champ : **majorité stricte** des annotateurs. À deux annotateurs, tout désaccord va à l'arbitrage.
- L'arbitre (coordinateur, ou un troisième annotateur formé) tranche les champs non résolus et relit tous les cas
  marqués `incertain`, **sans voir la clé de l'équipe ni les prédictions du système**, en s'appuyant sur le guide. Il
  remplit `remplies/adjudication_A.csv` (mêmes colonnes ; une case remplie remplace le consensus) et écrit sa raison en
  commentaire.
- Un cas dont l'arbitre juge les règles insuffisantes est marqué `exclu_regle` dans son commentaire : il est retiré de
  l'analyse principale et rapporté à part.
- L'accord inter-annotateurs se calcule **avant** l'arbitrage.

## 9. Plan d'analyse (fixé à l'avance)

Tous les IC sont des IC 95 % par bootstrap percentile (2 000 tirages, graine 2026), sur les cas (A, C) ou sur les profils
(B). Le calcul est fait par `noter_kit.py`, tel qu'il est dans ce dossier au moment du gel du protocole.

### Résultats principaux

| # | Résultat | Seuil de succès |
|---|---|---|
| A1 | Accord sur l'**intention** : κ de Cohen moyen sur les paires (et α de Krippendorff nominal si ≥ 3 annotateurs) | κ ≥ 0,60 acceptable ; ≥ 0,80 bon. Sous 0,60 : on révise le guide avant toute conclusion sur le système |
| A2 | Exactitude de l'**intention** du système (NLU v5 sans LLM) contre le consensus humain | rapportée avec IC ; pas de seuil de succès fixé (première mesure humaine) |
| B1 | **NDCG@10** humain (gain 2^g − 1, condensé, idéal sur le pool jugé) | rapporté avec IC ; comparé au 0,793 de P4 (jugements assistés par LLM), sans les fusionner |
| C1 | **Complétude** moyenne (1–5) des réponses gabarit | borne basse de l'IC ≥ 3,5 = acceptable ; moyenne ≥ 3,5 mais borne basse < 3,5 = non concluant |

### Résultats secondaires

- A : accord exact et α par champ (section, notes, sujets, codes, ville, intérêts, nombre, sens du nombre, préférences,
  références, ambiguïté, question, hors guide) ; κ par paire pour la question, la section, le sens du nombre et
  l'ambiguïté ; exactitude du système par champ et par catégorie ; exactitude de la **clé de l'équipe (LLM)** contre le
  consensus (mesure de la fiabilité des clés assistées par LLM).
- B : part du top 10 notée ≥ 2 ; pertinence moyenne recommandées contre témoins (les recommandées doivent être nettement
  au-dessus) ; α ordinal entre juges (< 0,4 : grille revue avant conclusion).
- C : exactitude, ancrage, clarté, ton/sécurité (1–5) avec IC ; part `langue_ok` ; comparaison gabarit / LLM appariée par
  cas si les deux existent ; résultats par catégorie ; α ordinal par rubrique ; liste des réponses notées ≤ 2 par au
  moins deux juges.
- Mesure automatique, rapportée à part et jamais comme humaine : rappel des `outils_attendus` dans les outils
  réellement appelés (`cle/cle-C.json`).

### Règles d'interprétation

- Avec 2 annotateurs, κ et α sont fragiles ; on rapporte toujours le nombre d'items et les IC.
- Les comparaisons système / consensus ne portent que sur les champs où le consensus existe ; le nombre de cas utilisés
  est rapporté pour chaque champ.
- Les sous-groupes (catégories, langues) sont descriptifs : aucun test par sous-groupe n'est une conclusion.
- Aucun seuil n'est ajusté après avoir vu les résultats.

## 10. Rapport

- Chaque chiffre est étiqueté selon son origine : **humain** (ce kit), **assisté par LLM** (clés existantes, jugements
  P4), **automatique** (métriques calculées). Les étiquettes humaines ne sont **jamais fusionnées** avec des étiquettes
  assistées par LLM sans le dire explicitement, ni présentées sous le même nom.
- On rapporte : nombre et profil (anonyme) des annotateurs, dates, commit du code, version figée des feuilles, accord
  avant arbitrage, nombre de champs arbitrés, cas exclus et pourquoi, tous les résultats principaux (y compris ceux qui
  ne passent pas leur seuil).
- On rappelle que les cas sont synthétiques et ciblés : les résultats décrivent ces phénomènes, pas la distribution des
  vraies questions d'élèves.
- Les cas annotés pourront rejoindre `tawjih-eval/cas/` avec `annotation: "double_humaine"` (ou `"humaine"`), seulement
  après arbitrage, et jamais dans le test final scellé.
