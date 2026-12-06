# 06 — Moteur de score déterministe : FG, T, bonus géographique, position

> Code : [`moteur/score.py`](../../tawjih-api/src/tawjih/moteur/score.py),
> [`moteur/matieres.py`](../../tawjih-api/src/tawjih/moteur/matieres.py),
> [`moteur/donnees.py`](../../tawjih-api/src/tawjih/moteur/donnees.py),
> [`moteur/formules.py`](../../tawjih-api/src/tawjih/moteur/formules.py), endpoints dans
> [`api/app.py`](../../tawjih-api/src/tawjih/api/app.py) et [`api/schemas.py`](../../tawjih-api/src/tawjih/api/schemas.py).
> Règles : [`tawjih-data/data/clean/regles_2026.json`](../../tawjih-data/data/clean/regles_2026.json).

## Problème scientifique

Le score d'orientation tunisien se calcule en deux temps : une formule globale (FG) propre à la section du bac, puis
un score T propre à chaque filière et chaque type de bac (formule écrite dans le guide officiel), éventuellement
majoré de 7 % (bonus géographique) ; on le compare ensuite au score du dernier orienté des années passées. Une erreur
de calcul induit l'élève en erreur sur ses chances. Exigences :

1. **aucun chiffre ne vient du modèle de langage** : tout nombre servi sort de ce moteur ou de la base ;
2. formules du guide lues telles quelles, sans `eval` ;
3. une note mal rangée (matière d'une autre section, hors 0–20) est **refusée et dite**, jamais ignorée ;
4. le bonus n'est appliqué que s'il est décidable ; sinon on le dit ;
5. chaque résultat garde son détail ligne à ligne, pour être montré (voir [09](09-explicabilite.md)).

## Algorithme et fondements

### Formule globale par section

$\mathrm{FG} = \sum_{m} c_{s,m}\, n_m$, coefficients $c_{s,m}$ lus dans `regles_2026.json` (guide 2026, p. 16-18,
transcrit à la main, « à revérifier par une seconde personne ») :

| section | FG |
|---|---|
| lettres | $4\,MG + 1{,}5\,A + 1{,}5\,PH + 1\,HG + 1\,F + 1\,Ang$ |
| mathématiques | $4\,MG + 2\,M + 1{,}5\,SP + 0{,}5\,SVT + 1\,F + 1\,Ang$ |
| sciences expérimentales | $4\,MG + 1\,M + 1{,}5\,SP + 1{,}5\,SVT + 1\,F + 1\,Ang$ |
| économie et gestion | $4\,MG + 1{,}5\,Ec + 1{,}5\,Ge + 0{,}5\,M + 0{,}5\,HG + 1\,F + 1\,Ang$ |
| sciences techniques | $4\,MG + 1{,}5\,TE + 1{,}5\,M + 1\,SP + 1\,F + 1\,Ang$ |
| sciences de l'informatique | $4\,MG + 1{,}5\,M + 1{,}5\,Algo + 0{,}5\,SP + 0{,}5\,STI + 1\,F + 1\,Ang$ |
| sport | $4\,MG + 1{,}5\,SB + 1\,SpSport + 0{,}5\,EP + 0{,}5\,SP + 0{,}5\,PH + 1\,F + 1\,Ang$ |

Session de contrôle : note retenue $= (2\,n_{\text{principale}} + n_{\text{contrôle}})/3$ (`note_apres_controle`).

### Score T par filière

$T = f_{\text{filière},\text{bac}}(\mathrm{FG}, \mathbf{n})$, où $f$ est la chaîne du guide, par exemple
`FG+(SP+SVT)/2`, `FG+(M+Info)/2`, `FG+PH`, `FG+(2AR+ANG+F)/4`. `formules.lire` est un analyseur à descente
récursive (grammaire `expr := terme (('+'|'-') terme)*`, `terme := facteur (('*'|'/') facteur)*`, coefficient
implicite « 2AR » = 2 × AR, fonctions `Max`/`Min`, matières canonisées par `canonique`) ; tout autre caractère lève
`FormuleInvalide`. Une formule illisible dans le document officiel est stockée `formule = None`
(`formule_a_verifier`) : **aucun score approximatif** n'est calculé. Dans le catalogue local : 3 276 offres, dont 5
à vérifier (exécution de `catalogue()`).

### Bonus géographique ×1,07

$T_{\text{bonus}} = T \times 1{,}07$, ajouté comme une ligne `Bonus géographique (7 %)` de valeur $0{,}07\,T$
(`calculer_t(..., bonus_geographique=True)`). Décision par `Catalogue.bonus(code, gouvernorat_eleve)` :

| cas | résultat | raison rendue |
|---|---|---|
| code national (3 derniers chiffres) dans la liste officielle sans bonus (guide p. 68 ; 160 filières) | `False` | « filière de la liste officielle sans bonus géographique (guide p. 68) » |
| gouvernorat de l'établissement inconnu | `None` | « gouvernorat de l'établissement pas encore vérifié » |
| même gouvernorat | `True` | « établissement situé dans ton gouvernorat (…) » |
| la même formation existe dans le gouvernorat de l'élève | `False` | « la même formation existe dans ton gouvernorat (code …) » |
| formation absente du gouvernorat de l'élève | `None` (**indécidable**) | « le bonus va à l'établissement le plus proche du chef-lieu, que Tawjih ne calcule pas encore » |

La règle de l'établissement le plus proche n'est pas calculée faute de distances officielles : l'API répond
`bonus_applique = null` et calcule T **sans** bonus. Dans l'API, si `gouvernorat` est absent, c'est la case
`bonus_geographique` envoyée par le client qui décide (`_bonus`).

### Position face aux derniers orientés

Pour les années $a \in \{2023, 2024, 2025\}$ avec un score publié $S_a$ : $\delta_a = T - S_a$ ;
position = `au-dessus` si $\delta_a \ge 0$ pour toutes les années connues, `en-dessous` si pour aucune,
`certaines-annees` sinon ; `None` sans aucune année ; les années sans score sont listées à part
(`annees_sans_score`), jamais remplacées par 0. Ce n'est **pas** une probabilité (la probabilité est calculée par le
recommandeur, [07](07-recommandation.md)).

### Validation des clés de notes

`valider_notes(notes, section)` : code canonique (`ALIAS` : AR → A, ANG → Ang, Inf → Info…), sinon
`matiere_inconnue` ; matière permise pour la section = matières du FG + `MG` + toutes les matières des formules T
officielles de cette section (options comprises) ; sinon `hors_section` ; note convertible et dans $[0, 20]$, sinon
`note_invalide` / `hors_bornes`. **Toutes** les erreurs sont levées ensemble (`NotesInvalides.erreurs`). La même
règle sert à l'API (validateur Pydantic `Notes.matieres_de_la_section`), au chat, aux cartes et aux outils.
Pour la section sciences expérimentales, les matières permises sont : A, All, Ang, Esp, F, IT, Info, M, MG, PH, SP,
SVT, SpSport.

### Endpoints

| endpoint | entrée | sortie | erreurs |
|---|---|---|---|
| `POST /api/fg` | `FgRequete` (section, notes) | `fg`, `lignes`, source p. 16 | 422 `notes_manquantes` ; 422 validation Pydantic |
| `POST /api/score` | `ScoreRequete` (code 5 chiffres, section, notes, `bonus_geographique`, `gouvernorat?`) | FG + `fg_lignes`, `formule`, `t` + `t_lignes`, `capacite`, `seuils`, `position`, `ecarts`, `annees_sans_score`, `bonus_applique`, `bonus_raison`, `avertissement`, sources | 404 `filiere_inconnue`, 409 `non_ouverte_a_la_section`, 409 `formule_a_verifier`, 422 |
| `POST /api/scores` | `ScoresRequete` (codes optionnels : toutes les filières de la section sinon) | FG une fois ; par filière : `t`, `position`, `ecarts`, `moyenne_seuils`, `erreur`, `manquantes`, `bonus_applique` | erreur par filière, sans bloquer les autres |
| `POST /api/comparer` | `ComparerRequete` (code, section, T donné, $0 \le T \le 300$) | position et écarts **sans recalcul** | 404, 409 |

## Schéma

```mermaid
flowchart LR
    N["notes et section"] --> V{"valider_notes"}
    V -->|"matiere inconnue, hors section, hors 0-20"| E422["422 : erreur dite"]
    V -->|ok| FG["calculer_fg : somme ponderee"]
    FG -->|"note du FG absente"| NM["422 notes_manquantes"]
    FG --> T["calculer_t : formule du guide"]
    C[("catalogue : offres, formules, seuils")] --> T
    T --> B{"Catalogue.bonus"}
    B -->|True| TB["T x 1,07 : ligne bonus"]
    B -->|"False ou None"| T0["T sans bonus"]
    TB --> P["comparer : seuils 2023-2025"]
    T0 --> P
    P --> R["position, ecarts, lignes, sources"]
```

## Pipeline d'exécution

1. `ScoreRequete` est validé par Pydantic : code `^\d{5}$`, section dans la liste, `Notes.verifier` (canonisation,
   bornes) puis `Notes.matieres_de_la_section` → `valider_notes`.
2. `score()` récupère la filière dans `catalogue()` (fichiers de `tawjih-data` ou PostgreSQL si `TAWJIH_PG_URL`),
   puis l'offre de la section ; sinon 404 / 409.
3. `_bonus(code, gouvernorat, coche)` → `Catalogue.bonus` si le gouvernorat est donné.
4. `calculer_fg(section, notes, regles)` → `Resultat(valeur, lignes)` ; `NotesManquantes` → 422.
5. `calculer_t(offre.formule, fg, notes, bonus_geographique=bool(bonus))` → lignes « FG », « Formule de la
   filière », éventuellement « Bonus géographique (7 %) ».
6. `comparer(t, offre.seuils)` → position, écarts, années sans score.
7. `ScoreReponse` arrondit chaque valeur à 4 décimales et joint les sources (guide p. 16, guide de capacité page de la
   filière, tableau des derniers orientés).

## Exemples entrée / sortie

Élève fictif, sciences expérimentales, notes MG 15, F 13, Ang 15, M 14, SP 15, SVT 17, A 12, PH 12 ; exécuté avec
`TestClient(app)`, `TAWJIH_MEMOIRE=ram TAWJIH_LLM_DANS_API=0`.

**`POST /api/fg`** → 200, `fg = 150.0` :

| libellé | détail | valeur |
|---|---|---|
| Moyenne générale | 4 × 15 | 60.0 |
| Mathématiques | 1 × 14 | 14.0 |
| Sciences physiques | 1,5 × 15 | 22.5 |
| Sciences de la vie et de la terre | 1,5 × 17 | 25.5 |
| Français | 1 × 13 | 13.0 |
| Anglais | 1 × 15 | 15.0 |

A et PH sont acceptées (matières de formules T de la section) mais n'entrent pas dans le FG.

**`POST /api/score`, code 34701** (pharmacie, Monastir) → 200 :

```json
{"code": "34701", "formule": "FG+(SP+SVT)/2", "fg": 150.0, "t": 166.0,
 "t_lignes": [{"libelle": "FG (formule globale)", "detail": "150", "valeur": 150.0},
              {"libelle": "Formule de la filière", "detail": "FG+(SP+SVT)/2", "valeur": 16.0}],
 "capacite": 128, "seuils": {"2023": 175.51, "2024": 172.19, "2025": 176.37},
 "position": "en-dessous", "ecarts": {"2023": -9.51, "2024": -6.19, "2025": -10.37},
 "annees_sans_score": [], "bonus_applique": false, "bonus_raison": null}
```

Avec `"gouvernorat": "Monastir"` (ou `"Sfax"`) : même T 166.0, `bonus_applique: false`, `bonus_raison` « filière
de la liste officielle sans bonus géographique (guide p. 68) » (la pharmacie est exclue du bonus).

**Bonus appliqué et bonus indécidable**, code 10101 (`T = FG+AR`, établissement à Tunis) :

```text
gouvernorat "Tunis"     → t 173.34, bonus_applique true,
                          ligne « Bonus géographique (7 %) » détail « 162 × 0,07 » valeur 11.34
gouvernorat "Tataouine" → t 162.0, bonus_applique null, « formation absente de ton gouvernorat : le bonus va à
                          l'établissement le plus proche du chef-lieu, que Tawjih ne calcule pas encore »
```

**`POST /api/scores`**, codes `[34701, 10101, 99999, 10101]` → `fg 150.0` ; 34701 : t 166.0, `en-dessous`,
`moyenne_seuils` 174.69 ; 10101 : t 162.0, `au-dessus`, écarts 32.8831 / 31.0587 / 39.895 ; 99999 :
`erreur: filiere_inconnue`. (Le doublon 10101 est calculé deux fois.)

**`POST /api/comparer`**, 34701, T donné 170 → `en-dessous`, écarts −5.51 / −2.19 / −6.37.

**Erreurs** :

```text
/api/fg avec Ec=12 en sciences expérimentales → 422 {"detail":[{"msg":"Value error, Économie (Ec) n'est pas une
                                                   matière de la section Sciences expérimentales", ...}]}
/api/fg avec Chimie=12                         → 422 « matière inconnue : Chimie »
/api/fg avec MG et M seulement                 → 422 {"erreur":"notes_manquantes","message":"notes manquantes :
                                                   Sciences physiques, Sciences de la vie et de la terre, Français,
                                                   Anglais", "details":{"manquantes":[{"code":"SP",...}]}}
/api/score 34701 en économie et gestion        → 409 non_ouverte_a_la_section, types_bac_acceptes :
                                                   [lettres, mathematiques, sciences_experimentales, sport]
```

## Choix technologiques et justification

- **Calcul déterministe en Python pur** : reproductible, testable sur les exemples chiffrés officiels du guide
  (p. 19 : FG 94,405 et 104,055, T 115,115 et 123,1731 avec bonus, contrôlés par `valider.py` et les tests).
- **Analyseur de formules dédié** plutôt que `eval` : surface d'attaque nulle, matières inconnues détectées au
  chargement du catalogue.
- **Détail ligne à ligne** (`Ligne(libelle, detail, valeur)`) : l'explication est produite par le calcul lui-même,
  pas reconstruite après coup.
- **Indécidable plutôt que supposé** pour le bonus : un bonus supposé à tort gonfle T de 7 %.

## Alternatives envisagées

| alternative | raison du rejet |
|---|---|
| laisser le LLM calculer ou recopier les scores | aucun nombre ne doit venir du LLM (principe du projet) ; le validateur de 08 vérifie ce point |
| `eval` des formules du guide | risque d'exécution de code ; erreurs de matière silencieuses |
| ignorer une note hors section | « une note mal rangée donnerait un score faux sans que personne ne le voie » : bug des clés de matières corrigé à l'intégration (README) |
| bonus « établissement le plus proche » estimé à vol d'oiseau | pas de distances officielles ; risque de bonus faux |
| calcul côté front (ancien `data/logique.ts`) | supprimé en P2 : le front n'a plus de logique métier (README P2) |

## Références au code

- [score.py](../../tawjih-api/src/tawjih/moteur/score.py) : `TAUX_BONUS_GEO`, `NotesManquantes`, `Ligne`,
  `Resultat`, `Regles`, `regles`, `note_apres_controle`, `calculer_fg`, `calculer_t`, `Comparaison`, `comparer`.
- [matieres.py](../../tawjih-api/src/tawjih/moteur/matieres.py) : `LIBELLES`, `ALIAS`, `SECTIONS`, `canonique`,
  `NotesInvalides`, `matieres_de_section`, `valider_notes`.
- [donnees.py](../../tawjih-api/src/tawjih/moteur/donnees.py) : `Offre`, `Filiere.code_national`,
  `Catalogue.bonus`, `catalogue`, `_depuis_postgres`, `_depuis_fichiers`.
- [formules.py](../../tawjih-api/src/tawjih/moteur/formules.py) : `lire`, `Formule.matieres`, `Formule.evaluer`.
- [app.py](../../tawjih-api/src/tawjih/api/app.py) : `fg`, `score`, `scores`, `comparer_score`, `_bonus`,
  `_lignes`, `_manquantes` ; [schemas.py](../../tawjih-api/src/tawjih/api/schemas.py) : `Notes`, `ScoreRequete`,
  `ScoreReponse`, `ScoresRequete`, `ComparerRequete`.
- Tests : [test_moteur.py](../../tawjih-api/tests/test_moteur.py), [test_api.py](../../tawjih-api/tests/test_api.py),
  [test_catalogue_reel.py](../../tawjih-api/tests/test_catalogue_reel.py).

## Résultats expérimentaux

Le moteur n'a pas de métrique statistique propre dans les trois documents de résultats : c'est un calcul exact,
vérifié par tests unitaires. Mesures indirectes publiées :

- les **faits attendus** du banc d'agent (40 + 40 tâches) sont calculés directement par ce moteur, pas par l'agent
  (rapport § 4) ;
- « 0 nombre non justifié servi » sans LLM et avec GLM-4.5-flash (rapport § 6, DEV) repose sur ce moteur comme seule
  source de nombres ;
- intégration : le bug des clés de matières (matière inconnue ou d'une autre section ignorée) est corrigé et
  `valider_notes` appliqué à `/api/fg`, `/api/score`, `/api/scores`, au chat, aux outils et aux corrections de profil
  (README, Intégration).

## Limites

- **Case du bonus** : sans `gouvernorat`, `_bonus` rendait la case cochée sans consulter la liste d'exclusion
  (`POST /api/score` 34701 avec la case : `t = 177.62`, bonus appliqué alors que la pharmacie est exclue, guide p. 68).
  Corrigé le 6 décembre : une filière de la liste p. 68 n'a jamais le bonus (test
  `test_case_bonus_ne_passe_pas_outre_la_liste_d_exclusion`). Hors liste, la case cochée reste crue sur parole.
- Les erreurs de validation des notes sortent au format FastAPI (`{"detail": [...]}`, 422) et non au format `Erreur`
  documenté dans `responses=` ; un client doit gérer deux formats de 422.
- Règle de l'établissement le plus proche non calculée : bonus indécidable pour une formation absente du gouvernorat
  de l'élève. 7 filières ont un établissement sans gouvernorat vérifié (catalogue local).
- Coefficients FG transcrits à la main ; 5 offres ont une formule illisible (pas de calcul).
- Les seuils publiés ne sont qu'un repère : la position ne dit rien des places ni des candidats de l'année.
- `/api/scores` ne dédoublonne pas les codes demandés.
