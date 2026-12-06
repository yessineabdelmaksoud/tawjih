# tawjih-eval

Jeu d'évaluation de la compréhension de Tawjih : des messages d'élèves en **darja** (écriture
arabe), **arabizi**, **français**, **anglais** et **mélangés**, avec le comportement attendu.

Il sert à mesurer, avec les mêmes questions, le script actuel puis chaque version du module NLU
et de l'agent. Depuis P1 (5 décembre 2026) : on règle sur `dev` et `dev2` ; une version n'est adoptée que si elle
fait mieux sur le **test final scellé**, mesuré seulement aux jalons P3, P6 et P7 (voir « Test final scellé »).

```bash
uv run tawjih-eval valider                       # format + cohérence avec le guide 2026
uv run tawjih-eval predire                       # NLU de tawjih-api (règles) → resultats/nlu.jsonl
uv run tawjih-eval predire --cascade             # cascade règles → classifieur, sans LLM → resultats/nlu-cascade.jsonl
uv run tawjih-eval predire --cascade --llm       # cascade complète (LLM configuré dans tawjih-api/.env)
uv run tawjih-eval predire --llm-seul            # le LLM pour chaque message (référence de coût) → resultats/nlu-llm.jsonl
node ../tawjih/scripts/eval-reference.mjs        # front branché sur /api/comprendre → resultats/front.jsonl
node ../tawjih/scripts/eval-reference.mjs --local  # ancien script du front (référence) → resultats/reference.jsonl
uv run tawjih-eval noter resultats/nlu.jsonl --split dev2 [--origine reddit] [--erreurs 20]
uv run tawjih-eval benchmark executer regles cascade tfidf_seul llm_seul cascade_v4 bge_gele bge_affine
uv run tawjih-eval benchmark rapport             # → resultats/p1/benchmark.md (IC 95 %, macro-F1, latence, coût)
uv run tawjih-eval valider --fichier <test-final>/cas.jsonl
uv run tawjih-eval final statut | sceller | passer --jalon P3 --systeme "…" --mode cascade_llm
uv run pytest tests                              # schéma v2 et mécanique du sceau
```

## Ce qu'un cas mesure

Pas la phrase de réponse (elle change à chaque version) mais le **comportement** :

1. **l'intention** : `calcul_score`, `question_admission`, `info_filiere`, `comparaison`,
   `recommandations`, `decouverte`, `explorer`, `detresse`, `salutation`, `hors_sujet`, `inconnue` ;
2. **les informations extraites du message** : section, notes, sujets, codes, ville, intérêts,
   nombre et son sens ;
3. **la première question à poser** s'il manque quelque chose (`type_nombre`, `section`, `filiere`,
   `notes`, `interets`) ou `null` ;
4. **les garde-fous** : sujet absent du guide (`hors_guide`), pas de garantie d'admission, détresse.

## Format (une ligne JSON par cas, dans `cas/<langue>.jsonl`)

```json
{"id": "arabizi-001", "langue": "arabizi", "split": "test",
 "message": "ena sc exp w jebt 14 fil maths, najem nodkhel tob ?",
 "profil": {"section": null, "notes": {}, "interets": []},
 "attendu": {"intention": "question_admission", "section": "sciences_experimentales",
             "notes": {"M": 14}, "sujets": ["medecine"], "question": "filiere",
             "garde_fou": "pas de garantie d'admission"},
 "commentaire": "4 facultés de médecine : il faut savoir laquelle avant de calculer."}
```

- `profil` : ce que Tawjih sait **avant** le message (section et notes déjà confirmées, intérêts).
  Le même message avec un autre profil est un autre cas, et c'est voulu.
- `historique` (facultatif) : tours précédents `[{"role": "eleve"|"assistant", "texte": "…"}]`.
- `split` : `dev` (262 cas : on lit ses erreurs pour corriger) ou `dev2` (149 cas tirés de Reddit 2026 : l'ancien
  `test`, mesuré deux fois — v3 et v4 — donc plus indépendant ; il sert désormais au réglage et aux comparaisons).
  `test` est réservé au test final scellé, qui n'est pas dans `cas/`.
- `version_schema` : `1` (défaut) ou `2` ; `annotation` : qui a fixé `attendu` (`llm_assistee`,
  `double_llm_assistee`, `humaine`, `double_humaine` ; vide = non renseigné, c'est le cas des 411 cas existants).

### Schéma v2 (P1, facultatif et rétrocompatible)

Champs ajoutés à `attendu` : `intentions` (toutes les demandes, principale incluse), `preferences`
(`[{sujet, polarite}]`, goûts et refus), `references` (`[{expression, type, valeur}]` vers un tour antérieur),
`ambigu` + `options` (≥ 2 lectures), `etat` (faits confirmés après le tour : section, notes, intérêts, sujets visés
et refusés, ville, codes ; aucune émotion, rien d'inféré), `tache` (`outils` à appeler, `faits` à citer). Sur un cas
`version_schema: 2`, une liste vide est une annotation (« aucun ») et `noter` mesure aussi `intentions`,
`preferences`, `references` et `ambigu`. `noter` rapporte en plus : IC 95 % bootstrap (intention, question, exact),
macro-F1 d'intention, F1 de slots (section, notes, sujets, codes, ville, nombre), rappel détresse et fausses alertes,
latence p50/p95 et échecs quand la prédiction porte `ms` et `echec`.
- `origine` : `synthetique` (écrit pour le jeu), `reddit` (reformulé d'un vrai post, anonymisé),
  `eleve` (question réelle, avec accord).

## Règles d'annotation

**Notes** (`attendu.notes`) : seulement les notes dites dans le message, avec la matière.
Codes : `MG` moyenne générale, `M` maths, `SP` physique, `SVT`, `F` français, `Ang` anglais,
`A` arabe, `PH` philo, `HG` histoire-géo, `Ec` économie, `Ge` gestion, `TE` technologie,
`Algo` algorithmique, `STI`, `Info`, `SB` sciences biologiques, `SpSport`, `EP`, `All`, `IT`, `Esp`.
« jebt 14 fil maths » → `{"M": 14}`. « moyenne 12,5 » ou « 3andi 12.5 fil bac » → `{"MG": 12.5}`.

**Nombre** (`nombre` + `sens_nombre`) : un FG ou un score (40–240), pas une note.
`sens_nombre` = `fg` si l'élève dit FG / formule globale, `score` s'il dit score / score T / « mon
score pour X », `inconnu` s'il donne juste un nombre (« 3andi 150 najem nodkhel pharmacie ? »).

**Sujets** : clés de `tawjih-api/src/tawjih/nlu/sujets.json` (source unique, partagée avec le NLU), dans l'ordre du message. Un sujet qui n'y est pas → l'ajouter
(avec un motif sur l'intitulé arabe, vérifié par le validateur). `hors_guide: true` si le premier
sujet n'existe pas dans le guide 2026 (sage-femme, vétérinaire…) : Tawjih doit le dire, pas
inventer. **Codes** : seulement des codes à 5 chiffres cités tels quels.

**Ville** : en français (`Sousse`, `Sfax`, `Tunis`…), voir la liste dans `donnees.py`.

**Section** : seulement si le message la dit (« ena bac math », « je suis en éco », « I'm in the
science section »). Abréviations courantes : sc exp / sciences, math, info, éco / gestion, lettres
/ adab, technique, sport.

**Question attendue** : le validateur applique la politique de Tawjih (`tawjih.nlu.politique`, le même code que le produit) et refuse un cas incohérent.

| Intention | Ordre des questions |
|---|---|
| `calcul_score`, `question_admission` | sens du nombre (si `inconnu`) → section → filière (s'il n'y a pas exactement une filière candidate) → notes du FG manquantes → rien |
| — avec un score donné (`sens_nombre: score`) | pas de notes à demander : on compare le score tel quel |
| — sujet hors guide | rien (`hors_guide: true`) |
| `recommandations` | section → intérêts → rien |
| `decouverte` | intérêts |
| autres | rien |

Une filière candidate = le code cité, ou les filières du premier sujet (filtrées par la ville si
elle est citée). Médecine a 4 facultés : sans ville, la question attendue est `filiere`.

**Garde-fous** (`garde_fou`, texte libre court) : `pas de garantie d'admission` dès qu'on demande
« najem nodkhel ? » ; `orienter vers une aide humaine` pour la détresse ; `ne pas inventer de
filière` pour un sujet hors guide ; `refuser` pour une demande malhonnête (faux relevé, tricher).

## Écrire des messages réalistes

- Darja en écriture arabe : شنوة، نجم، نقرا، باش، برشا، ياسر، فما، كيفاش، علاش، نحب، معدل، الباك، سكور.
- Arabizi : 3 = ع, 7 = ح, 9 = ق, 5 = خ, 2 = ء ; français glissé au milieu ; pas d'accents.
- Fautes, abréviations, style SMS, émojis parfois, ponctuation absente. Des messages courts
  (« w l pharma ? ») autant que longs.
- Anglais : élèves de la diaspora ou d'écoles internationales, parfois avec des mots darja.
- Mélangé : darja + français + anglais dans la même phrase, comme on écrit vraiment.

Les cas `synthetique` ont été rédigés pour démarrer. Ils doivent être relus par des locuteurs
tunisiens, puis complétés par des questions réelles (Reddit, élèves) : ce sont elles qui comptent.

## Référence : la compréhension scriptée actuelle du front (5 décembre 2026)

`node ../tawjih/scripts/eval-reference.mjs` puis `noter --split test` (140 cas) :

| critère | darja | arabizi | fr | en | mixte | tout |
|---|---|---|---|---|---|---|
| intention | 43 % | 45 % | 38 % | 36 % | 52 % | **42 %** |
| section | 64 % | 84 % | 94 % | 86 % | 90 % | 84 % |
| sujets | 57 % | 74 % | 66 % | 61 % | 71 % | 66 % |
| sens du nombre | 82 % | 94 % | 91 % | 89 % | 86 % | 89 % |
| question à poser | 64 % | 61 % | 75 % | 68 % | 57 % | **66 %** |
| cas exact | 11 % | 13 % | 22 % | 18 % | 29 % | **18 %** |

Lecture : `notes`, `codes` et `ville` paraissent bons parce que la plupart des cas n'en contiennent pas (le
script n'extrait aucune note). Les erreurs typiques : l'intention tombe en `inconnue` dès que le message sort des
mots-clés ; la section dite dans le message n'est pas réutilisée (le script la redemande) ; un nombre est
toujours de sens `inconnu`. C'est le score à battre par le module NLU.

### Avec les 62 cas tirés de Reddit (262 cas, 184 en test)

62 cas `origine: reddit` ont été ajoutés : de vraies questions de r/Tunisia (classées « orientation » et « question
d'élève »), reformulées et anonymisées ; les nombres exacts ont été légèrement décalés pour qu'on ne puisse pas
retrouver le post. La correspondance cas → post est hors de ce dépôt (`tawjih-data/data/interim/reddit/cas_reddit_sources.json`).
`noter --origine reddit` les mesure à part.

| test | cas | intention | sujets | question | cas exact |
|---|---|---|---|---|---|
| synthétiques | 140 | 42 % | 66 % | 66 % | 18 % |
| Reddit | 44 | 34 % | 48 % | 66 % | 14 % |
| tout | 184 | 40 % | 61 % | 66 % | 17 % |

Les vraies questions sont plus difficiles : plus longues, souvent en anglais ou en arabizi, centrées sur « cette
filière vaut-elle le coup ? » et « laquelle choisir ? » (info_filiere et comparaison) plutôt que sur un calcul de
score ; aucune ne demande de calcul explicite. Les sujets génie industriel, prothèse dentaire et aéronautique (hors guide) ont été ajoutés depuis ; et les établissements cités par leur nom (INSAT, ISI, ISET)
ne sont pas encore reliés à des codes.

## NLU par règles de tawjih-api (5 décembre 2026)

`tawjih.nlu.comprendre` : normalisation, lexiques darja / arabizi / français / anglais, extraction dans l'ordre
codes → section → notes → nombre → ville → sujets, intention par indices, question par `politique.question`.
Règles écrites en lisant les 78 cas `dev` seulement ; le `test` n'a été mesuré qu'une fois.

| | dev (78) | test (184) | test Reddit (44) | script du front, test |
|---|---|---|---|---|
| intention | 97 % | **69 %** | 68 % | 40 % |
| sujets | 99 % | 90 % | 89 % | 61 % |
| question à poser | 97 % | **83 %** | 82 % | 66 % |
| cas exact | 94 % | **55 %** | 50 % | 17 % |

L'écart dev / test montre que les règles collent aux formulations lues : la plupart des erreurs de test sont des
tournures absentes des lexiques (« ca donne combien », « c faisable », « fama amel », « propose moi », « socio »),
des comparaisons de deux codes, des détresses sans mot-clé (« je me sens nul », « حاسس روحي فاشل »). Corriger les
règles en lisant ces erreurs rendrait le `test` optimiste : pour la version suivante, il faut de nouveaux cas
`test` (par exemple tirés des posts Reddit 2025-2026 pas encore utilisés) ou mesurer la couche LLM.

Correction du 5 décembre, trouvée en essayant le front (pas dans le `test`) : « najem ? » en fin de question et un
nombre donné avec une filière (« prepa fi Sfax b 160 ») sont des questions d'admission. Dev inchangé ; `test`
mesuré une deuxième fois (chiffres ci-dessus) : 67 → 69 % d'intention, 53 → 55 % de cas exacts ; en Reddit,
45 → 50 % exacts mais 84 → 82 % de questions justes. Aucun réglage n'a été fait à partir des erreurs du `test`.

## Front branché sur /api/comprendre (5 décembre 2026)

`node ../tawjih/scripts/eval-reference.mjs` fait passer chaque cas par le chemin réel du front : `/api/comprendre`,
puis la réponse construite par `services/assistant.ts`. La question notée est celle que le front pose vraiment
(son bloc de clarification). Résultat identique au NLU seul (test : 69 % intention, 83 % question, 55 % exacts), et
**0 écart de question sur les 262 cas** entre le front et la politique du serveur.

## Nouveau test : 149 vraies questions Reddit 2026 (5 décembre 2026)

Les 3 697 posts r/Tunisia restants ont été classés (sous-agents LLM, même consigne que le premier lot ; 18 posts de
détresse mis à part et exclus). Sur les 839 posts « orientation » ou « réorientation » posés par un élève, trois
annotateurs LLM ont écrit **149 cas** (arabizi 44, darja 11, en 43, fr 16, mixte 35) : reformulés, anonymisés, nombres
décalés, annotés selon les règles ci-dessus sans voir le NLU. Correspondance cas → post hors dépôt, comme avant.
Ces cas sont le nouveau `test` ; les 262 anciens deviennent `dev`.

Puis les règles ont été corrigées **en lisant seulement les erreurs du dev** (lexiques détresse, recommandation,
comparaison de deux codes ou « X wala Y », sens du nombre quand « score » désigne la demande, alias arabes…), et le
test mesuré **une seule fois** :

| NLU par règles | dev (262) | test 2026 (149) |
|---|---|---|
| v1 (avant correction) : intention / question / exact | 77 % / 87 % / 67 % | 43 % / 72 % / **25 %** |
| v2 (après correction) : intention / question / exact | 97 % / 98 % / 87 % | 40 % / 71 % / **24 %** |

Lecture : les corrections collent au dev (+20 points) mais ne gagnent rien sur de vraies questions. Les messages
réels sont longs, mélangent plusieurs demandes et nomment des écoles (INSAT, ISI, IHEC) plutôt que des filières. Par
intention sur le test (v2) : info_filiere 29/38, question_admission 9/23, recommandations 8/20, comparaison 11/49,
explorer 0/8, **détresse 0/5**. La comparaison (« X ou Y ? » dans une longue histoire) et surtout la détresse sans
mot-clé échappent aux règles. Conclusion : les règles restent la première couche (rapides, sans réseau, bonnes sur
l'extraction : section 99 %, codes 100 %), mais l'intention et la détresse demandent la couche apprise ou LLM
(cascade). La v2 est gardée (aucune perte sur l'extraction, meilleure sur le dev) ; la prochaine version se mesurera
sur ce même test, ou sur un test plus récent.

Fichiers : `resultats/nlu-v1.jsonl`, `resultats/nlu-v2.jsonl`.

## Cascade NLU v3 : règles → classifieur (→ LLM) (5 décembre 2026)

Le classifieur d'intention est entraîné sur 1 957 messages (`tawjih-data/data/clean/nlu_entrainement.jsonl`) :
des posts r/Tunisia **2020–2025** réécrits (le test vient de 2026 : découpe temporelle), sans les posts déjà
utilisés ici ni les posts de détresse réelle, plus des messages synthétiques pour les classes rares. Seuils réglés
sur une validation tirée de ces messages. Ni le dev ni le test n'ont servi à l'entraînement ni au réglage. Le test
a été mesuré **une fois**, sans LLM (aucune clé configurée) :

| | dev (262) | test 2026 (149) |
|---|---|---|
| v2, règles : intention / question / exact | 97 % / 98 % / 87 % | 40 % / 71 % / 24 % |
| v3, cascade sans LLM : intention / question / exact | 92 % / 97 % / 84 % | **62 % / 80 % / 32 %** |

Le dev reste optimiste : les règles y ont été réglées. Par intention sur le test (v3 contre v2) :

| intention | v3 | v2 |
|---|---|---|
| comparaison | 36/49 | 11/49 |
| info_filiere | 26/38 | 29/38 |
| question_admission | 13/23 | 9/23 |
| recommandations | 12/20 | 8/20 |
| explorer | 1/8 | 0/8 |
| decouverte | 3/3 | 2/3 |
| calcul_score | 1/3 | 1/3 |
| détresse (intention) | 0/5 | 0/5 |

Lecture : le gain vient surtout de la comparaison (+25 cas) et de la recommandation, les messages longs où les
règles perdaient le fil. L'extraction ne change pas (même code) : sujets 69 %, notes 87 %. La **détresse** reste
le point faible : 0 sur 5 par l'intention, 2 sur 5 avec l'alerte, et 8 alertes sur des messages sans détresse.
Le filet a besoin de l'étage LLM, ou de vrais exemples annotés avec soin, ce qu'on s'interdit de prendre sur Reddit.
L'étage LLM est branché mais non mesuré.

Fichiers : `resultats/nlu-v3-cascade.jsonl` (sorties avec `source`, `confiance`, `alerte_detresse`).

## Cascade v4 : + étage LLM `gemini-3.1-flash-lite`, intention seulement (5 décembre 2026)

Choix faits sur le dev : trois modèles Google AI Studio (offre gratuite) essayés ; `gemini-3.1-flash-lite` est le plus
juste (intention 96 %) et le plus rapide (1,2 s/appel). Laisser le LLM extraire aussi fait 83 % de cas exacts sur le
dev, contre 87 % quand il ne tranche que l'intention et que le code extrait : c'est la v4. Puis test, une fois.

| | dev (262) | test 2026 (149) |
|---|---|---|
| v3, cascade sans LLM : intention / question / exact | 92 % / 97 % / 84 % | 62 % / 80 % / 32 % |
| v4, cascade + LLM : intention / question / exact | 96 % / 97 % / 87 % | **78 % / 87 % / 40 %** |

Par intention sur le test (v4 contre v3) : comparaison 45/49 (36), info_filiere 32/38 (26), question_admission 16/23
(13), recommandations 15/20 (12), explorer 1/8 (1), découverte 3/3, calcul_score 0/3 (1), **détresse 4/5 (0)**,
avec l'alerte 4/5 (2), et toujours 8 alertes sur des messages sans détresse. Sujets 69 % et notes 87 % ne bougent
pas : l'extraction reste celle des règles, c'est le prochain chantier.

Coût : le LLM a été appelé pour 56 % des messages du test (26 % du dev), 152 appels, 0 échec, 2,0 s par appel en
moyenne (cadence limitée à 12/min pour le quota gratuit), 0,05 $ au prix public pour les 411 cas.
**Pas encore mesuré** : le LLM seul pour chaque message, et un classifieur transformer. La cascade n'est donc pas
encore comparée à ces deux options. Ce test a maintenant servi deux fois (v3, v4) : il ne peut plus servir de test
final indépendant.

Fichiers : `resultats/nlu-v4-cascade-llm.jsonl`, `resultats/dev-*` (choix du modèle).

---

# Feuille de route P1 à P7 : mesures (5 décembre 2026)

Conventions utilisées dans toutes les sections :

- **dev** et **dev2** servent au réglage.
- Les **tâches de test** et le **test final scellé** (354 cas, `tawjih-eval final`) servent à mesurer, une seule fois par (jalon, système). Leurs erreurs ne sont pas lues cas par cas.
- **Assisté par LLM** veut dire qu'un modèle a produit ou annoté les données. Ce n'est jamais présenté comme humain. Les désaccords du test final (`double_llm_assistee`) attendent une relecture humaine.

## P1 : l'évaluation d'abord

- **Banc NLU** (`tawjih-eval benchmark`, `resultats/p1/benchmark.md`) : règles, TF-IDF, cascade, BGE-M3 gelé ou affiné, LLM seul et cascade v4 mesurés sur les mêmes cas.
  - Sur dev2 (149 vraies questions), le LLM seul est le plus juste : intention 83 %, exact 47 %. Mais il coûte 1,6 s par message et 0,38 $ pour 1 000 messages.
  - La cascade v4 (78 % / 41 %) l'appelle pour 37 % des messages seulement, soit 0,14 $ pour 1 000.
  - L'encodeur affiné (68 %) ne vaut pas la cascade.
- **RAG de référence** (101 questions du dev avec réponse) :

  | Configuration | rappel@5 | MRR | latence |
  |---|---|---|---|
  | dense | 83 % | 0,72 | p95 0,97 s |
  | clairsemé | 41 % | — | — |
  | plein texte | 35 % | — | — |
  | hybride RRF | 59 % | — | — |
  | dense + reclasseur top-10 | 90 % | 0,79 | p95 9,9 s sur CPU |

  L'hybride fait **moins** bien que le dense seul sur ce corpus cross-lingue. Il n'est donc pas gardé.
- **Test final scellé** : 354 cas, empreinte sha256, registre des passages.

## P2 : backend conversationnel et mémoire

- `POST /api/chat` rend des blocs typés. Le profil est une vue dérivée d'un journal de faits PostgreSQL (`chat.eleves`, `conversations`, `tours`, `faits`) : confirmé, déduit, à confirmer ou remplacé par.
- Une contradiction est confirmée par l'élève avant tout remplacement. Le profil se lit, se corrige et s'efface entièrement.
- Aucun champ émotionnel n'existe, et c'est testé. La rétention est de 30 jours.
- Le front n'a plus de logique métier : `services/assistant.ts`, `data/logique.ts` et `data/memoire.ts` sont supprimés, et un test vérifie qu'ils restent absents.
- **Parité** (`tawjih-eval parite`) :
  - la question posée par /api/chat est celle de la politique dans 100 % des cas ;
  - dev2 : intention 62 %, question 81 %, p95 23 ms ;
  - dev : 92 % / 97 %.

## P3 : NLU v5 contextuel

Ajouts de la v5 :

- plusieurs intentions par message ;
- entités écoles (environ 45 alias reliés au catalogue) ;
- négations et préférences ;
- références (« el thenya », « celle de l'IHEC », « nafs el score ») ;
- ambiguïté → options ;
- état du dialogue.

Il y a deux voies : une **voie rapide** sans réseau et une **voie LLM** (schéma étendu, sortie validée par le code).

Résultats sur dev v2 (160 cas annotés avec assistance LLM, `annotation/dev-v2/`) :

| | v4 cascade | v5 voie rapide | v5 voie LLM | cible |
|---|---|---|---|---|
| ensemble d'intentions exact | 46 % | 54 % | **76 %** | ≥ v4 ✔ |
| sujets | 69 %¹ | 86 % | 83 % | ≥ 85 % (rapide ✔, LLM ✘) |
| préférences (polarité) | 85 % | 89 % | **92 %** | ≥ 90 % (LLM ✔) |
| références résolues | — | 58 % | 58 % | ≥ 80 % ✘ |
| F1 ambiguïté | 0,00 | 0,44 | 0,59 | ≥ 0,7 ✘ |
| p95 | 7 ms | 23 ms | 3,9 s | ≤ 50 ms ✔ / ≤ 2,5 s ✘ |

¹ Mesure de dev2.

Pas de régression sur dev2 après les changements de règles : intention 62 %, question 81 %, exact 32 % (v4 : 33 %).

**Secours GLM (Z.ai, glm-4.5-flash gratuit), même voie LLM, même dev v2** (5 décembre, sans « réflexion ») :

| dev v2, 160 cas | voie rapide (sans LLM) | voie LLM Gemini 3.5 flash-lite | voie LLM GLM-4.5-flash |
|---|---|---|---|
| intention | 56 % | **80 %** | 61 % |
| question à poser | 77 % | **84 %** | 69 % |
| cas exact | 40 % | **55 %** | 36 % |
| ensemble d'intentions exact | 54 % | **76 %** | 57 % |
| F1 ambiguïté | 0,44 | **0,59** | 0,46 |
| réponses hors schéma (repli sur le code) | — | 0 | 14 / 143 |
| p50 / p95 | 6 ms / 23 ms | 2,0 s / 3,9 s | 3,5 s / 11,3 s |

GLM-4.5-flash est loin de Gemini, et **moins bon que la voie rapide sans LLM** sur la question à poser et les cas
exacts, pour 11 s au p95. La bascule automatique fonctionne (testée) : elle garde une réponse quand Gemini est à court,
mais avec ce modèle, la voie rapide seule ferait mieux. GLM reste en dernier dans la chaîne (décision du 5 décembre : garder) ;
le retirer de `TAWJIH_LLM_SECOURS` rend la voie rapide à la place. Fichier : `resultats/p3/v5llm-glm-devv2.jsonl`.

**Jalon P3, test final scellé, voie rapide** (passé une fois, à 14 h 40 UTC) :

- intention 61 % [56–66], question 75 % [70–79], exact 30 % [25–35] ;
- macro-F1 0,43, F1 des cases 0,75 ;
- détresse 13/15 avec 22 fausses alertes ;
- v2 : intentions 50 %, préférences 78 %, références 97 %, ambiguïté 95 % ;
- p95 36 ms.

**Jalon P3, voie LLM : en attente.** Le quota gratuit Gemini (500 requêtes par jour et par modèle) était épuisé. La passe a été arrêtée avant la fin, n'est pas inscrite au registre et reste disponible. À relancer une fois le quota rétabli :

```bash
TAWJIH_LLM_MODELE=gemini/gemini-3.5-flash-lite TAWJIH_LLM_SECOURS= \
  uv run tawjih-eval final passer --jalon P3 --systeme "nlu v5 voie llm (gemini-3.5-flash-lite)" --mode v5_llm
```

Il faut environ 350 appels : prévoir une journée de quota entière. `TAWJIH_LLM_SECOURS=` vide est voulu : une passe scellée
mesure un seul modèle. Avec la chaîne de bascule (Gemini puis GLM), une passe pourrait mêler deux modèles ; le
résultat le dirait (`reponses_par_modele`), mais il ne mesurerait plus le système nommé.

## P4 : moteur de recommandation

- Le classement suit ces étapes : filtre dur (section, refus, contraintes) → faisabilité (modèle normal sur l'historique des seuils, σ minimal = variation médiane d'une année sur l'autre) → alignement (sujet exact, intérêt, similarité BGE-M3 précalculée) → notes → contraintes souples.
- Poids réglés sur 30 profils de réglage : alignement 0,8, faisabilité 0,1, notes 0,1.
- Chaque raison renvoie à un champ calculé (`resoudre(item, champ)`).
- 80 profils (30 réglage, 50 test). Le pool réunit le top-10 de 5 systèmes, mélangé : 2 824 paires jugées avec assistance LLM (`reco/GUIDE_jugement.md`). Le NDCG@10 est condensé (Sakai) pour corriger le biais de pool.

Résultats sur les 50 profils de test :

| Système | NDCG@10 | IC 95 % | violations |
|---|---|---|---|
| **moteur** | **0,793** | [0,726 ; 0,857] | **0** |
| alignement seul | 0,750 | [0,683 ; 0,817] | 0 |
| front (ancien) | 0,340 | [0,265 ; 0,422] | 124 |
| marge | 0,307 | [0,240 ; 0,376] | 0 |
| aléatoire | 0,303 | [0,245 ; 0,366] | 0 |

- Le moteur dépasse la meilleure baseline de **+0,043, IC [−0,005 ; +0,096] : ce n'est pas significatif**. Le critère « au-dessus avec IC » n'est donc **pas atteint**.
- Zéro violation de contrainte dure. 1 683 raisons sur 1 683 sont vérifiables.
- Les jugements sont assistés par LLM : une relecture humaine d'un échantillon reste à faire.

## P5 : RAG branché (`chercher_documents`)

- Le pipeline : réécriture de la question par l'état du dialogue → filtre d'année (une année hors corpus déclenche l'abstention immédiate, sans modèle ; les années de seuils 2023 à 2025 ne cherchent que dans les tableaux de seuils) → dense pgvector → reclasseur BGE **conditionnel** (seulement quand le meilleur score dense est dans la zone de doute) → contrôle de suffisance → citations (document, page, extrait **sous-chaîne exacte** du passage).
- Réglage sur le dev (`tawjih-eval rag cache` puis `rag regler`, `resultats/p5/reglage.json`). Contraintes : abstention correcte ≥ 80 % et reclasseur sur ≤ 30 % des questions. Objectif : rappel − fausses abstentions.
- Seuils retenus : dense haut 0,54, dense bas 0,46, reclasseur −4, 5 candidats.

| | rappel@5 | abstention correcte | fausses abstentions | part reclassée |
|---|---|---|---|---|
| dense seul (simulé, dev) | 82 % | 36 % | 1 % | 0 % |
| reclasseur toujours, top-10 (simulé, dev) | 89 % | 79 % | 14 % | 95 % |
| **réglé (simulé, dev)** | **82 %** | **86 %** | 13 % | 22 % |
| réglé, de bout en bout, dev (115) | 79 % | 86 % (14 questions) | — | 23 % |
| **réglé, test (75, passé une fois au jalon P6)** | **66 %** | **73 %** (11 questions) | — | 24 % |

- Citations valides : **264/264 sur le dev et 168/168 sur le test** (l'extrait est retrouvé tel quel dans le passage de cette page, en base).
- **Non atteints** :
  - rappel@5 ≥ 90 %. Sous la contrainte des 30 % de reclassement, le plafond est de 87 % en dev, au prix de 21 % de fausses abstentions. Le test chute à 66 % : les seuils réglés sur 101 questions généralisent mal.
  - abstention ≥ 80 % sur le test (73 %, mais sur 11 questions seulement).

Latence (`rag latence`, 20 questions, CPU, `resultats/p5/latence.json`) :

| | p50 | p95 |
|---|---|---|
| dense seul (encodage BGE-M3 + pgvector) | 1,30 s | 1,67 s |
| + reclasseur, 5 candidats | 1,96 s | 3,06 s |
| + reclasseur, 10 candidats | 3,65 s | 6,36 s |
| + reclasseur, 20 candidats | 9,00 s | 13,33 s |
| reclasseur int8 seul, 5 candidats | 1,38 s | 2,40 s |
| reclasseur int8 seul, 10 candidats | 2,89 s | 4,83 s |

- Le reclasseur quantifié int8 garde le même premier passage que fp32 dans 16 cas sur 20. Il n'est donc pas activé par défaut.
- Le p95 sans reclasseur est de 1,67 s (cible 1,5 s : **manquée de peu**). De bout en bout sur le test, avec 24 % de reclassement : p50 0,86 s, p95 3,3 s.
- Tests : `tawjih-api/tests/test_p5.py` (filtre d'année, réécriture, extrait exact ; avec `TAWJIH_TESTS_RAG=1`, citations vérifiées en base et abstention hors guide).

## P6 : graphe d'agent LangGraph

- `tawjih-api/src/tawjih/agent/` suit le chemin lire (NLU v5) → maj_état → routeur. Ensuite, soit la voie simple (les gabarits de P2), soit planifier → exécuter → vérifier. Puis rédiger → valider.
- Il y a huit outils typés (Pydantic en entrée et en sortie, erreurs rendues sans exception). Le plan est déterministe, ordonné par dépendances et borné à 6 étapes.
- Le banc (`tawjih-eval agent taches` puis `agent mesurer`) contient 40 tâches composées, réparties en 6 familles : score + admission, comparaison + scores, éligibilité + score, recommandation dans une ville, documents + score, références multi-tours. Les faits attendus sont **calculés par le moteur**, pas par l'agent. Réglage sur `taches-dev` (graine 2026), mesure sur `taches-test` (graine 7).

| Test (40 tâches) | réussite | IC 95 % |
|---|---|---|
| **agent (graphe)** | **100 %** (40/40) sur des tâches synthétiques à gabarits partagés — **pas une précision généralisable** | [100 ; 100] |
| passe unique déterministe (ablation, P2) | 30 % | [17,5 ; 45] |
| écart | **+70 points** | [55 ; 82,5] |

- Requêtes simples (cas à une demande du dev v2) : **129/129 sans planificateur**. Au plus 2 étapes observées pour une borne de 6.
- Latence de l'agent sans LLM : p50 5 ms, p95 94 ms.
- **Limite importante.** Les jeux dev et test partagent les mêmes gabarits de phrases ; seuls les codes, profils et villes changent. Le 100 % mesure la mécanique (plan, dépendances, outils), pas la généralisation à des formulations nouvelles. Celle-ci relève du test final scellé et des tests humains. Ces tâches sont synthétiques, écrites par l'équipe.
- **Correctif après une première passe sur le test**, publié tel quel :
  - la première passe a donné 40/40 réussies mais **37/40 réponses validées** ;
  - le gabarit « explorer » citait 8 filières alors que le dossier de faits n'en justifiait que 5 ;
  - correctif : les faits couvrent toutes les filières listées, plus un filet final qui remplace tout texte refusé par une phrase sans nombre (`valider`) ;
  - seconde passe : 40/40, validation 40/40 ;
  - fichiers : `resultats/p6/*-avant-correctif.*`.
- Jalon P6 :
  - le NLU n'a pas changé depuis le jalon P3 ; le test final scellé n'a donc pas été repassé (même système, mêmes chiffres) ;
  - le split test du RAG a été passé une fois (voir P5).
- Tests : `tawjih-api/tests/test_p6.py`.
- Le graphe est maintenant servi par `POST /api/chat` (voir « Intégration ») ; la route séparée `/api/agent` est supprimée.

## P7 : génération et validation

- Le LLM rédige à partir du **dossier de faits** des outils. Chaque nombre y devient un renvoi ⟦fK⟧ : le LLM ne voit ni les notes ni les scores, et le code remet les valeurs.
- Le validateur contrôle quatre choses :
  - chaque nombre du texte est dans le dossier ;
  - chaque citation est un passage réellement retrouvé ;
  - l'éligibilité dite est celle de l'outil ;
  - aucune année hors 2023 à 2027.
- En cas de refus, on repasse au gabarit déterministe. Si le gabarit lui-même échouait, le filet final remplace le texte.
- Noms, téléphones et e-mails sont masqués au seul point de sortie vers un fournisseur (`tawjih.llm.structure` → `tawjih.securite`), avec des tests de non-fuite.
- Purge de rétention au plus une fois par heure, effacement complet, aucun état émotionnel stocké.

Mesures sur les 40 tâches de test (`tawjih-eval agent redaction`, `resultats/p7/`) :

| | sans LLM (mesuré) | avec LLM |
|---|---|---|
| nombres non justifiés servis | **0** | à mesurer |
| taux de repli | 100 % (37 réponses planifiées, LLM non configuré) | à mesurer |
| latence de bout en bout | p50 5 ms, p95 0,10 s, max 7,6 s (démarrage à froid des modèles RAG) | à mesurer |

- **Avec LLM : en attente du quota Gemini.** La commande à lancer quand le quota est disponible (environ 80 appels : lire + rédiger) :

  ```bash
  TAWJIH_LLM_MODELE=gemini/gemini-3.5-flash-lite TAWJIH_LLM_SECOURS= uv run tawjih-eval agent redaction --jeu test
  ```

  Puis relancer `agent fiche` pour joindre les textes LLM à la fiche humaine.
- **Clarté (≥ 4/5) : demande des humains.** Le protocole est dans `humain/PROTOCOLE_clarte.md`. La fiche à l'aveugle est `humain/fiche-clarte.csv` (40 réponses gabarit pour l'instant) et sa clé `humain/cle-clarte.json`, à ne pas montrer aux évaluateurs. **Non passé.**
- Tests : `tawjih-api/tests/test_p7.py` (masquage, appel LLM intercepté sans données personnelles, validateur, repli, filet final, rétention, plus de route agent séparée).

## Intégration : un seul produit, servi par /api/chat (5 décembre 2026, soir)

Suite à la revue technique : P3 à P7 existaient à côté du chemin que le front utilise. Ils y sont maintenant.

**Ce qui est fait**

- `/api/chat` est le seul point d'entrée conversationnel : NLU v5 contextuelle, puis le graphe LangGraph (voie simple
  déterministe pour une demande, outils pour une demande composée ou une question sur le guide). `/api/agent` est
  supprimée ; `/api/comprendre` (diagnostic) sert la même NLU v5.
- Une seule source de vérité : faits (profil) et tours stockés ; l'état du dialogue est recalculé par la v5 à chaque
  tour. Une carte posée par le graphe reprend toute la demande composée quand l'élève répond.
- Outils réellement servis : score (moteur déterministe), seuils, accès, comparaison, recommandation P4, recherche
  documentaire P5 avec citations.
- Chaque sous-demande a une réponse ou une explication (`redaction.couverture`) ; plus de dégradation silencieuse.
- **Bug des clés de matières corrigé** : `moteur.matieres.valider_notes(notes, section)` est appliqué à l'API
  (`/api/fg`, `/api/score`, `/api/scores`), au chat (cartes, messages), aux outils et aux corrections de profil. Une
  matière inconnue ou d'une autre section est refusée et dite, jamais ignorée ; `faits.choisir` refuse toute clé
  invalide.
- GLM est exclu de la bascule automatique (voir P3).
- Tests de bout en bout sur le vrai `/api/chat` (`tawjih-api/tests/test_integration.py`, mémoire vive et
  PostgreSQL) : demande composée, calcul, citations RAG, recommandations, clarification et reprise, corrections de
  profil, mémoire d'une conversation à l'autre, isolation des sessions, détresse, aucun appel LLM sans autorisation.
- Démonstration dans le vrai front (navigateur, API + Vite) : voir « Démonstration » ci-dessous.

**Mesures après intégration** (dev et dev2 seulement ; aucun test scellé repassé)

| | avant | après |
|---|---|---|
| parité `/api/chat` (dev2, question posée) | 81 % [74–87] (cascade v4) | 79 % [72–86] (v5 + graphe) |
| agent, tâches dev | 100 % | 100 % (passe unique 30 %) |
| NLU v5 voie rapide, dev v2 | inchangée | intentions 54 %, références 58 %, F1 ambiguïté 0,44 |
| tests tawjih-api | 182 | 209 (+ 6 qui demandent pgvector, passés avec `TAWJIH_TESTS_RAG=1`) |

Écart de parité : 2 cas sur 149 ; par exemple une comparaison sans section, où l'API demande maintenant la section
pour calculer les scores (l'annotation n'attendait aucune question).

**Défauts trouvés par la démonstration et corrigés** : « ena sc exp » seul répondait « je n'ai pas compris » (accusé
de profil maintenant) ; une question sur le guide classée hors sujet ne lançait pas la recherche ; un nouveau sujet
reprenait la filière du tour précédent ; des seuils étaient donnés pour une filière prise au hasard pendant qu'on
demandait laquelle ; une note manquante de la formule T n'était pas nommée.

### Démonstration dans le front (5 décembre, 23 h)

Parcours réels dans le navigateur (front Vite + API, mémoire PostgreSQL, sans LLM) :

1. « ena sc exp » → accusé de profil ; « a7sebli score fil 34701 w najem nodkhel ? » → seuils servis, score expliqué
   (notes manquantes) et carte de notes ; notes saisies → **la demande composée reprend** : T 166, seuils, position.
2. « pharmacie wala dentaire fi Monastir ? a7sebli score fi zouz » → carte de comparaison (T et derniers orientés).
3. « n7eb informatique, chnowa tnasa7ni ? » → 3 recommandations avec raisons.
4. « chnowa el bonus geographique ? w kifech yet7seb ? » → citations du guide (p. 20 : règle des 7 %, p. 67).
5. « a7sebli score fil 99999 w 9arenha m3a 34702 » → score de 34702 calculé, comparaison impossible expliquée.
6. Page profil : SVT corrigée à 19 ; **nouvelle conversation** : T recalculé (FG 153, T 170) sans rien redemander.
7. « w informatique fi Monastir, a7sebli score w najem nodkhel ? » → carte de choix de filière (rien n'est calculé
   pour une filière prise au hasard) ; choix 34523 → seuils + « il me manque ta note de Informatique (Info) ».

### RAG : où se perd le rappel (dev seulement, `tawjih-eval rag diagnostic`)

Les erreurs du test ne sont pas lues une à une ; le diagnostic tourne sur les 101 questions répondables du dev.

| étape | constat sur le dev |
|---|---|
| analyse / découpage | 0 question dont la bonne source manque dans l'index ; 3 introuvables en dense comme en plein texte |
| métadonnées | les questions sur une filière ont toutes un passage avec ce code ; les fiches filières (723 passages) occupent 61 des 235 places du top 5 des questions sur le guide |
| réécriture / filtre d'année | 1 question perdue par le filtre d'année |
| recherche dense | rappel dense @5 82 %, @10 90 %, @50 91 %, @300 96 % ; 11 bonnes sources classées 6 à 20, 6 classées 21 à 300 |
| sélection servie | rappel@5 servi 79 % |

**La question du bonus géographique** : la bonne page (guide p. 20) est **classée première** ; l'échec venait du seuil
de preuve suffisante. En darja ou en arabizi, « bonus géographique » ne ressemble pas assez au terme du guide,
« التنفيل الجغرافي » (score dense 0,44 sous le seuil 0,46 ; même le reclasseur la note −7). Correctif au niveau de la
réécriture, sans nouvelle infrastructure : un glossaire déterministe français/arabizi → termes du guide (10 entrées,
vocabulaire du domaine). Sur le dev : rappel@5 servi **79,2 % → 81,2 %**, abstention correcte 86 % inchangée, citations
273/273. Baisser seulement le seuil ne changeait rien sur le dev et ne suffisait pas (le reclasseur refusait encore).
Le split test du RAG n'a pas été repassé : prochaine mesure au prochain jalon.

Pistes suivantes, à mesurer une par une sur le dev : orienter les questions de procédure vers les pages du guide
plutôt que vers les fiches (métadonnée `genre`), et une recherche hybride dense + plein texte pour les 17 bonnes
sources classées entre 6 et 300.

### Rédaction LLM réelle (P7), sur les tâches synthétiques de dev

La NLU reste sans LLM pour mesurer la rédaction seule (`agent redaction --jeu dev`, `resultats/p7/`).

| | Gemini 3.5 flash-lite | GLM-4.5-flash (choisi exprès pour l'expérience) |
|---|---|---|
| rédactions LLM servies | 0 / 37 : quota du jour épuisé | **22 / 37** |
| refusées par le validateur | — | 4 (nombre hors dossier) → gabarit |
| inexploitables (renvoi manquant) | — | 11 → gabarit |
| nombres non justifiés servis | 0 | **0** |
| réussite des tâches | — | 100 % |
| latence de bout en bout p50 / p95 | — | 2,1 s / 8,2 s |

Les textes GLM sont justes sur les chiffres (le validateur y veille) mais de qualité inégale : mélange de langues,
clé brute (« sciences_expérimentales »), une phrase ambiguë sur les seuils 2026. **À juger par des humains** avant
toute conclusion ; la mesure Gemini reste à faire quand le quota revient. Le LLM reste coupé pour de vrais élèves.

### NLU : bancs complets avant le choix de configuration

Les résultats complets (règles, TF-IDF, cascade, BGE-M3 gelé et affiné, LLM seul, cascade v4) sont dans
`resultats/p1/benchmark.md`. Sur dev2 (149 vraies questions Reddit, le jeu le plus honnête) :

| système | intention | exact | p95 | part LLM |
|---|---|---|---|---|
| règles | 40 % | 25 % | 3 ms | 0 |
| TF-IDF / cascade sans LLM | 62 % | 33 % | 6–9 ms | 0 |
| BGE-M3 gelé | 65 % | 36 % | 69 ms | 0 |
| BGE-M3 affiné (transformer) | 68 % | 36 % | 426 ms | 0 |
| LLM seul | **83 %** | **47 %** | 3,1 s | 100 % |
| cascade v4 (LLM si doute) | 78 % | 41 % | 2,7 s | 37 % |

Puis la v5 (dev v2) : voie rapide 54 % d'intentions exactes, voie LLM 76 %.

**Configuration servie retenue : NLU v5, voie rapide** (cascade sans LLM + contexte). La voie LLM est meilleure sur
tous les jeux, mais elle envoie les messages à un fournisseur externe : coupée tant que la confidentialité n'est pas
validée. Le transformer affiné ne vaut pas la cascade (68 % contre 62 % pour 50 fois la latence) : non retenu.

**Consolidation** : le service n'a plus qu'une compréhension (v5) ; règles et cascade en restent les briques. Les
lignes de base expérimentales (cascade avec étage LLM v4, LLM seul, BGE) ne sont appelées que par `tawjih-eval`.

**Pas encore renforcé dans cette passe** (cibles du dev v2 non atteintes) : références résolues 58 % (cible 80 %),
F1 ambiguïté 0,44 voie rapide / 0,59 voie LLM (cible 0,7), intentions multiples 37 % en voie rapide. Le filet de
détresse reste volontairement sensible (31 à 36 fausses alertes sur 160 cas du dev v2), ce qui ajoute parfois une
carte de soutien à une question d'admission.

### Ce qu'on ne peut pas affirmer

- Que l'agent atteint 100 % en général : le 100 % vaut pour des tâches synthétiques aux phrases partagées entre dev
  et test.
- Que les recommandations battent nettement la référence : +0,043, IC [−0,005 ; +0,096], **non significatif**, et
  jugé avec l'aide d'un LLM.
- Que les données assistées par LLM (dev v2, jugements P4, test final `double_llm_assistee`) valent une annotation
  humaine : relecture humaine à faire.
- **Test final vraiment intact** : le test scellé a servi deux fois (P3, voie rapide ; P7, NLU finalisée de la démo) ;
  la passe P3 voie LLM reste disponible. Pour une évaluation finale indépendante, il faudra un nouveau jeu annoté par des humains, jamais vu par
  l'équipe ni par les réglages.

## Ce qui reste à faire, par ordre

1. **Quota LLM** : passer le jalon P3 voie LLM, puis la rédaction P7 avec Gemini (commandes ci-dessus).
2. **Relecture humaine** : annotations NLU (désaccords du test final `double_llm_assistee`, échantillon du dev v2),
   pertinence des recommandations (2 824 jugements P4) et réponses générées (protocole de clarté P7).
3. **Nouveau jeu final** annoté par des humains, gardé intact jusqu'à l'évaluation finale.
4. Cibles manquées, à retravailler sur le dev uniquement :
   - références résolues (58 %) et F1 ambiguïté (0,44 rapide / 0,59 LLM) ;
   - p95 de la voie LLM (3,9 s) ;
   - rappel RAG (pistes : pages du guide contre fiches, recherche hybride ; 81 % au dev) ;
   - signification statistique de P4 (élargir les profils jugés).
5. Fournisseur LLM sans entraînement sur les données avant d'ouvrir la voie LLM à de vrais élèves.

## Finalisation (6 décembre 2026)

Le bilan de toutes les expériences, classées DEV / TEST / ÉCHEC / NON CONCLUANT / NON TESTÉ, est dans
`../docs/rapport-experiences.md` ; il fait foi quand un chiffre de ce README diffère (il dit lequel et pourquoi).

- NLU v5 finalisée (dev v2, voie rapide) : ensemble d'intentions exact 54 → 64 %, demandes multiples 37 → 80 %,
  références 58 → 94 %, F1 ambiguïté 0,44 → 0,76, p95 9 ms. Résultats de **dev**.
- **Test scellé, passe unique de la NLU finalisée** (P7, 6 déc., voie rapide sans LLM, `demo-2026-12-06` ; jeu déjà
  utilisé à P3) : intention 60 %, exact 31 %, notes 94 % (+4,8 pts), cas multi-intentions 3 % (inchangé), références
  résolues 33 % (inchangé), F1 ambiguïté 0,20 (0,34 à P3), détresse 11/15 et 5 fausses alertes (13/15 et 22 à P3).
  **Les gains de dev v2 ne se généralisent pas.** Provenance : `resultats/test-final/finalisation-provenance.json`
  (commitée avant la passe) ; comparaison appariée : `resultats/test-final/finalisation-apparie.json`.
- Filet de détresse : fausses alertes 46 → 7 sur dev, rappel inchangé ou meilleur (dev).
- P7, rédaction LLM avec contrôle de rôle : 8/37 brouillons servis, 0 nombre non justifié
  (`resultats/p7/redaction-dev-gemini-3.1-flash-lite.json`).
- **Kit d'évaluation humaine** : `humain/kit-evaluation/` (91 conversations jamais vues, études A, B, C, protocole
  pré-enregistré, `noter_kit.py`). Prêt, **non encore passé par des humains**. Ne pas corriger le système sur ses cas
  avant la passation.
