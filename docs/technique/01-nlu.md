# 01 — Compréhension des messages (NLU)

Code : [`tawjih-api/src/tawjih/nlu/`](../../tawjih-api/src/tawjih/nlu/). Configuration servie : **NLU v5, voie
rapide** (règles + classifieur + couche contextuelle, sans réseau). La voie LLM existe mais n'est appelée que si
`llm.dans_api()` est vrai (voir [02](02-securite-detresse.md)).

---

## Problème scientifique

Entrée : un message d'élève (≤ 4 000 caractères), les derniers tours de la conversation et le profil déjà confirmé
(section, notes, intérêts). Sortie : un objet `Comprehension`
([`modele.py`](../../tawjih-api/src/tawjih/nlu/modele.py)) avec :

- une **intention** principale parmi 11 (`salutation`, `calcul_score`, `question_admission`, `info_filiere`,
  `comparaison`, `recommandations`, `decouverte`, `explorer`, `detresse`, `hors_sujet`, `inconnue`) et la liste de
  **toutes** les demandes (`intentions`) ;
- des **entités** : section du bac (7 valeurs), notes sur 20 par code matière, codes de filière à 5 chiffres, sujets
  (58 clés de `sujets.json`), ville (24 gouvernorats), intérêts (8), établissements (47 entrées de `ecoles.json`),
  préférences positives / négatives, un nombre (FG ou score) et son sens ;
- les **références** à un tour précédent, l'**ambiguïté** et ses options, l'**état du dialogue** ;
- la **première question à poser** (`question`), décidée par du code.

Difficultés : quatre registres mêlés (darja en écriture arabe, arabizi où `3 7 9 5 2` sont des lettres, français,
anglais) ; orthographe libre ; nombres ambigus (une note, une moyenne, un FG, un score T, un code) ; peu de données :
1 957 messages d'entraînement, aucune détresse réelle, des jeux d'évaluation en partie annotés avec assistance LLM.

## Algorithme et fondements

### Normalisation (`texte.py`)

`normaliser` applique, dans l'ordre : NFKC ; chiffres arabes-indiens (`٠…٩`, `۰…۹`) → ASCII ; minuscules ; suppression
des signes combinants (accents latins, voyelles arabes) par NFD puis filtrage de la catégorie `Mn` ; suppression du
tatweel ; unification `أ إ آ ٱ → ا`, `ى → ي`, `ة → ه` ; apostrophes typographiques → `'` ; virgule décimale entre deux
chiffres → point ; espaces multiples réduits. `mot(*alias)` construit un motif « mot entier » qui tolère l'article
collé : `l'`, `l`, `el`, `w` en latin (« lpharma », « wl phy »), `[وفبلك]?ال`, `لل`, `[وفبل]` en arabe.
`effacer` remplace un passage reconnu par des espaces pour que les positions des autres mots ne bougent pas.

### Extraction par règles (`comprendre.py`)

Ordre fixe sur le texte normalisé, chaque passage reconnu étant **effacé** avant l'étape suivante :

1. **codes** : `(?<!\d)(\d{5})(?!\d)` ;
2. **section** (`extraire_section`, alias de `vocabulaire.ALIAS_SECTIONS`) : « bac info » est la section, pas le sujet ;
3. **notes** (`extraire_notes`) : « 15 fil maths », « maths : 15 », puis moyenne générale par cinq motifs (`MG_AVANT`,
   `MG_APRES`, `MG_BAC`, `MG_OBTENU`, `MG_B`), refusée si « trimestre / devoir » est dans une fenêtre de −30 / +40
   caractères ; bornes 0–20 ;
4. **nombre** (`extraire_nombre`) : premier nombre dans [40 ; 240], ignoré près de « seuil / last year » ; sens `fg`
   si `INDICE_FG` dans la fenêtre −35 / +20, `score` si `INDICE_SCORE`, sinon `inconnu` (le mot « score » qui
   désigne la demande, `DEMANDE_SCORE`, est d'abord blanchi) ;
5. **ville** (`extraire_ville`, première ville du texte ; « tounes » est le pays, seul « tunis » compte) ;
6. **sujets** (`mentions_sujets`) : le plus long alias l'emporte en cas de chevauchement ; une matière scolaire n'est
   un sujet d'études que si une licence est citée (`INDICE_LICENCE`) ou si elle est nommée à côté d'une autre filière
   dans un message sans chiffre.

`NOMBRE = (?<![a-z])(\d{1,3}(?:\.\d{1,2})?)(?![a-z])` : un chiffre collé à une lettre (« 3andi », « a7sebli ») n'est
pas un nombre.

**Préférences et portée de la négation** (`extraire_preferences`) : pour chaque mention de sujet, on regarde les 60
caractères avant, **coupés au dernier séparateur** (`COUPURE` : ponctuation, « ama / mais / but / however »). Le
dernier de `REFUS` (« ma n7ebch », « je n'aime pas », « anything but », « sauf »…) ou de `GOUT` (« n7eb », « j'aime »,
« je préfère »…) l'emporte ; `DOUBLE_NEG` (« manich ma n7ebch », « not that i ») inverse le refus ; sinon les 30
caractères après (`REFUS_APRES` : « el math ma n7ebhech », `GOUT_APRES`). Un goût positif ajoute les intérêts du
sujet ; un sujet refusé n'est jamais visé.

**Intention par indices** (`intention`) : cascade de motifs ordonnés `DETRESSE` > `MALHONNETE` > `SALUTATION` (sans
contenu) > comparaison (`_compare` : « fort » si un mot de choix avec deux filières, ou « X wala Y » face à face) >
`COMPARE_EXPLICITE` > `CALCUL` > `ADMISSION` (avec contenu) > `DECOUVERTE` > `RECOMMANDATION` (sauf `AVIS_SUR`) >
`EXPLORER` > … > `hors_sujet`. Une relance courte (≤ 5 mots) reprend l'intention du tour précédent de l'élève.

### Classifieur d'intention (`scripts/entrainer_nlu.py`, `traits.py`)

Représentation : concaténation (`FeatureUnion`) de trois blocs,

$$x = \big[\, e_{r} \;;\; x_{\text{car}} \;;\; x_{\text{mots}} \,\big]$$

- $e_r \in \{0,1\}^{11}$ : intention des règles en one-hot (`traits.intention_regles`) ; le classifieur apprend
  **quand** croire les règles ;
- $x_{\text{car}}$ : TF-IDF sur n-grammes de caractères 2 à 5 à l'intérieur des mots (`analyzer="char_wb"`),
  `min_df=2` ; robuste à l'arabizi et aux fautes ;
- $x_{\text{mots}}$ : TF-IDF sur mots et bigrammes (`token_pattern \b\w+\b`), `min_df=2`.

Pondération TF-IDF (scikit-learn, `sublinear_tf=True`, `smooth_idf` par défaut, normalisation L2 par bloc) :

$$w_{t,d} = \big(1 + \ln \mathrm{tf}_{t,d}\big)\cdot\Big(\ln\frac{1+n}{1+\mathrm{df}_t} + 1\Big),\qquad
x_d = \frac{w_{\cdot,d}}{\lVert w_{\cdot,d}\rVert_2}$$

avec $n$ le nombre de messages d'entraînement et $\mathrm{df}_t$ le nombre de messages contenant $t$.

Décision : régression logistique multinomiale (softmax), `class_weight="balanced"`,

$$P(y=k \mid x) = \frac{\exp(w_k^\top x + b_k)}{\sum_{j=1}^{K}\exp(w_j^\top x + b_j)},\qquad
\hat y = \arg\max_k P(y=k\mid x)$$

$$\min_{W,b}\; \tfrac12\lVert W\rVert_F^2 \;+\; C\sum_{i} s_{y_i}\,\big(-\ln P(y_i\mid x_i)\big),\qquad
s_k = \frac{n}{K\,n_k}$$

$C$ choisi par validation croisée à 5 plis sur $\{1, 3, 10, 30\}$ (critère macro-F1) : $C = 30$ dans le modèle
actuel (`cascade.json`). Découpe : 80 % entraînement / 20 % validation (392 messages), stratifiée, graine 2026. Le
modèle final est réentraîné sur les 1 957 messages avec le même $C$.

### Calibration de la cascade

Sur la validation seulement (ni dev ni test de `tawjih-eval`) :

- **confiance des règles** = précision par intention prédite, $\mathrm{conf}_r(k)=\frac{|\{i:\hat y^{r}_i=k,\,y_i=k\}|}
  {|\{i:\hat y^{r}_i=k\}|}$, gardée si au moins 5 prédictions ;
- **seuil détresse** $s_d$ : le plus haut $s \in \{0{,}50, 0{,}49, \dots\}$ tel que
  $P(p_{\text{dét}} \ge s \mid y=\text{détresse}) \ge 0{,}95$ → $s_d = 0{,}07$ ;
- **seuils** $(t_r, t_c)$ sur une grille ($t_r \in [0{,}5;1]$ pas 0,05 ; $t_c \in [0{,}3;0{,}95]$ pas 0,05) : parmi
  les couples dont l'exactitude sur les messages tranchés sans LLM est ≥ 0,90, celui qui minimise la part envoyée au
  LLM, puis maximise l'exactitude → $t_r = 0{,}85$, $t_c = 0{,}75$ ; repli sans LLM : `classifieur`.

Remarque sur le modèle actuel : la plus haute précision des règles dans `cascade.json` est 0,846 (`calcul_score`),
sous $t_r = 0{,}85$. **L'étage 1 (règles sûres) ne tranche donc jamais** ; en pratique c'est le classifieur (ou le
repli) qui décide, les règles servant à l'extraction, au trait $e_r$ et au filet de détresse.

### La cascade (`cascade.py`)

```text
fonction comprendre(m, historique, profil, avec_llm):
    r      ← règles(m)                                   # extraction + intention par indices
    conf_r ← precision_regles[r.intention]  (0 si absente)
    p      ← classifieur.predict_proba(normaliser(m))
    k*     ← argmax_k p[k]
    si k* = detresse et non alerte_detresse(m, p_det, s_d):
        k* ← argmax_{k ≠ detresse} p[k]                   # pas de détresse « par défaut »
    alerte ← r.intention ≠ detresse et alerte_detresse(m, p_det, s_d)
    lexique ← (r.intention = detresse)
    # 0. filet détresse, toujours prioritaire
    si IDEES_NOIRES(m) ou (lexique et p_det ≥ s_d):  rendre r avec intention = detresse, source = regles
    si lexique:
        alerte ← vrai ; k* ← argmax_{k ≠ detresse} p[k]
        rendre intention = LLM(m) si avec_llm et réponse, sinon k*      # extraction des règles
    # 1. règles sûres
    si conf_r ≥ 0,85 et non alerte:   rendre r, source = regles
    # 2. classifieur sûr
    si p[k*] ≥ 0,75 et non alerte:    rendre k*, source = classifieur
    # 3. doute ou alerte
    si avec_llm et LLM(m) ≠ None:     rendre intention du LLM, source = llm
    rendre k*, source = classifieur                       # repli_sans_llm
    # à chaque sortie : alerte_detresse ← alerte et intention ≠ detresse

alerte_detresse(m, p, s) = p ≥ 0,8  ou  (p ≥ s et n_emo(m) ≥ 1)  ou  n_emo(m) ≥ 2
```

Quel que soit l'étage, l'intention retenue est réinjectée dans les règles (`_avec_intention` →
`comprendre(..., intention_imposee=...)`) : **l'extraction et la question restent celles du code**.

### Étage LLM et masquage des nombres (`llm.py`)

`masquer` remplace chaque nombre par un renvoi `⟦nK⟧` et garde la table `{nK: valeur}` côté serveur. Exceptions :
les codes de filière à 5 chiffres (publics) et les chiffres-lettres de l'arabizi (`lettre_arabizi` : un seul chiffre
parmi `2 3 5 6 7 9` collé à une lettre). Le LLM reçoit le message masqué (et les 4 derniers tours, nombres remplacés
par `⟦·⟧`), un prompt système (`SYSTEME`) et un schéma Pydantic dont `sujets` et `ville` sont des `Literal` fermés.
Il répond « ⟦n2⟧ est la note de maths » ; le code remet la valeur, revalide (0–20, codes présents dans le message) et
recalcule la question par `politique.question`. Sortie hors schéma ou fournisseur en échec → `None`, la cascade
continue sans lui.

### NLU v5 contextuelle (`v5.py`, `contexte.py`)

- **Voie rapide** (`v5.rapide`, `_base`) : cascade sans LLM, corrigée de deux défauts : une détresse vue par le seul
  classifieur sur un message d'orientation clair (sujets, codes ou préférences) garde l'intention des règles avec
  l'alerte levée ; une relance courte (≤ 8 mots) qui contient une référence reprend l'intention du tour précédent.
- **Liaison d'entités** (`contexte.ecoles`) : 47 alias (INSAT, ISI, IHEC…) reliés au catalogue par un motif sur le
  nom d'établissement ; ajoute le sujet et filtre les `candidates` aux codes de l'établissement.
- **Références** (`contexte.lire_historique` puis `references`) : une `Memoire` des tours précédents (listes
  énumérées, sujets, villes, nombres, options proposées par l'assistant) ; ordinaux (« el thenya » → 2ᵉ élément de la
  dernière liste), « l'autre » (l'élément de la paire dont on ne parle pas), « celle de Sfax / de l'IHEC »,
  « nafs el score », « même ville », ellipse de ville (« w fi Sousse ? » → même sujet), pronoms ; réponse à un choix
  « X wala Y ? » de l'assistant (type `option`).
- **Ambiguïté** (`contexte.ambiguite`), dans l'ordre : délai sans étape ; nombre de sens `inconnu` (« score T » / « FG
  ») ; un seul petit nombre 8–20 sans « moyenne » (« moyenne du bac » / « note d'une matière ») ; « bac sciences » sans
  profil ; formule sans section ; établissement présent dans plusieurs villes. `ambigu` si au moins deux options.
- **Demandes multiples** (`contexte.intentions`) : indices ajoutés à l'intention principale (calcul, admission,
  éligibilité, comparaison si deux entités, seconde demande d'information, conseil, exploration par ville).
- **État du dialogue** (`contexte.etat`) : rejoue les tours de l'élève puis le message ; une valeur plus récente
  remplace l'ancienne, un refus retire un sujet visé, un nouveau sujet remplace les filières d'avant, les références
  de filière fixent `codes`.
- **Voie LLM** (`_avec_llm`, si permise et message non trivial) : schéma étendu (`ExtractionV5`), fusion réglée par
  `REGLAGES` : extraction des règles complétée par le LLM (`completer`), sujets du LLM seulement si les règles n'en
  ont pas, préférences en union, références du LLM revalidées contre les éléments `E1, E2…` réellement présents.

### Politique de clarification (`politique.py`)

Fonction pure (même entrée → même question), appliquée aussi par `tawjih-eval` pour vérifier les annotations :

```text
calcul_score, question_admission :
    hors_guide → rien ; nombre de sens inconnu → type_nombre ; pas de section → section ;
    nombre de candidates ≠ 1 → filiere ; score donné → rien ; une matière du FG manque → notes
recommandations : pas de section → section ; pas d'intérêts → interets
decouverte : interets
```

Section, notes et intérêts sont ceux du message fusionnés avec le profil. `candidates` : codes cités, sinon filières du
premier sujet visé, restreintes à la ville si elle en a.

### Mesures d'évaluation (`tawjih-eval/src/tawjih_eval/stats.py`)

- **Macro-F1** : pour chaque classe $c$ présente dans les étiquettes attendues,
  $F1_c = \frac{2\,VP_c}{2\,VP_c + FP_c + FN_c}$ ; macro-F1 $= \frac{1}{|C|}\sum_c F1_c$ (une classe seulement prédite
  ne compte pas ; à l'entraînement, `sklearn.f1_score(average="macro")` prend l'union des classes).
- **IC à 95 % par bootstrap percentile** : $B$ rééchantillonnages des cas avec remise, statistique recalculée, bornes
  aux rangs $\lfloor 0{,}025B\rfloor$ et $\lfloor 0{,}975B\rfloor - 1$ des tirages triés ; graine 2026. Dans le code,
  $B = 2\,000$ par défaut pour les taux et $B = 500$ pour le macro-F1. Comparaison de deux systèmes : bootstrap des
  différences par cas (apparié).

## Schéma

```mermaid
flowchart TD
    M["message + historique + profil"] --> N["texte.normaliser"]
    N --> R["comprendre.comprendre : codes, section, notes, nombre, ville, sujets, préférences, intention par indices"]
    N --> C["classifieur TF-IDF + régression logistique : predict_proba"]
    R --> CA{"cascade.comprendre"}
    C --> CA
    CA -->|"idées noires ou lexique confirmé"| DET["intention detresse"]
    CA -->|"conf règles ≥ 0,85"| RG["intention des règles"]
    CA -->|"p max ≥ 0,75"| CL["intention du classifieur"]
    CA -->|"doute ou alerte, LLM permis"| L["nlu/llm.py : message masqué"]
    CA -->|"doute, sans LLM"| CL
    DET --> B["v5._base : corrections, écoles, relances"]
    RG --> B
    CL --> B
    L --> B
    B --> V{"v5.comprendre : LLM permis et message non trivial ?"}
    V -->|non| FIN["v5._finir"]
    V -->|oui| VL["v5._avec_llm : schéma étendu, revalidation"] --> FIN
    FIN --> P["politique.question + candidates"]
    FIN --> X["contexte : references, ambiguite, intentions, etat"]
    P --> OUTC["Comprehension"]
    X --> OUTC
```

## Pipeline d'exécution

1. `v5.comprendre(message, historique, profil, avec_llm)` appelle `v5._base`.
2. `_base` appelle `cascade.comprendre(..., avec_llm=False)` : `comprendre.comprendre` (règles : `normaliser`, `CODE`,
   `extraire_section`, `extraire_notes`, `extraire_nombre`, `extraire_ville`, `extraire_sujets`, `extraire_interets`,
   `extraire_preferences`, `intention`, `politique.question`), puis `cascade.probabilites` et la règle de décision.
3. `_base` corrige la détresse « classifieur seul » sur un message d'orientation, ajoute les écoles (`_ecoles` →
   `contexte.ecoles`) et reprend l'intention précédente pour une relance courte avec référence.
4. Si `avec_llm and llm.disponible() and not trivial(base)`, `_avec_llm` : `contexte.lire_historique`, `_elements`,
   `_contenu_v5` (masquage), `llm.structure(SYSTEME_V5, …, _schema_v5(), tache="nlu_v5")`, fusion `REGLAGES`. Le
   drapeau `alerte_detresse` de la voie rapide est conservé.
5. `_finir` : sujets refusés retirés, `politique.question`, `politique.candidates` (filtrées par les écoles),
   `contexte.references`, `contexte.ambiguite`, `contexte.intentions`, puis `contexte.etat`.
6. Le graphe (`agent/graphe.lire`) et `/api/comprendre` consomment le même objet.

## Exemples entrée / sortie

Obtenus en exécutant le code (sans LLM), messages fictifs. Les listes de `candidates` sont tronquées ici.

Normalisation :

```text
"Bac Sc Exp, MOYENNE 14,5 — l’ÉCOLE ?"  →  "bac sc exp, moyenne 14.5 — l'ecole ?"
```

Règles seules, « ena bac math, 3andi 15 fil maths w 13 fil physique, a7sebli score fil 34701 » :

```json
{"intention": "calcul_score", "section": "mathematiques", "notes": {"M": 15.0, "SP": 13.0},
 "codes": ["34701"], "question": "notes", "candidates": ["34701"]}
```

Règles seules, « j'ai 132 de FG, est-ce que je peux entrer en prépa à Sfax ? » :

```json
{"intention": "question_admission", "sujets": ["prepa"], "ville": "Sfax", "nombre": 132.0,
 "sens_nombre": "fg", "question": "section", "candidates": ["40518", "40522", "40532", "40832", "41518", "41522", "41832"]}
```

Cascade (probabilités du classifieur, trois premières) :

| message | règles | classifieur | sortie |
|---|---|---|---|
| a7sebli score fil 34701 w najem nodkhel ? | question_admission | question_admission 0,973 | question_admission, classifieur |
| pharma wala dentaire ? | comparaison | comparaison 0,917 | comparaison, classifieur |
| w fi Sousse ? (sans historique) | hors_sujet | explorer 0,521 ; info_filiere 0,14 ; detresse 0,113 | explorer, classifieur (repli) |

Masquage avant le LLM :

```text
"a7sebli score b 15.5 fil maths w 12 fil physique, code 34701"
 → "a7sebli score b ⟦n1⟧ fil maths w ⟦n2⟧ fil physique, code 34701"   {n1: 15.5, n2: 12.0}
"9addech yjini ken 3andi 14,25 ?"  →  "9addech yjini ken 3andi ⟦n1⟧ ?"   {n1: 14.25}
```

NLU v5, `v5.comprendre('a7sebli score fil 34701 w najem nodkhel ?', avec_llm=False)` :

```json
{"intention": "question_admission", "codes": ["34701"], "question": "section", "candidates": ["34701"],
 "source": "classifieur", "confiance": 0.973, "intentions": ["question_admission", "calcul_score"]}
```

« j'ai 140, ca passe pour l'IHEC ? » (entité école, ambiguïté) :

```json
{"intention": "question_admission", "sujets": ["gestion"], "nombre": 140.0, "sens_nombre": "inconnu",
 "question": "type_nombre", "candidates": ["14311", "14318"], "ambigu": true,
 "options": ["140 = score T", "140 = FG"], "ecoles": [{"alias": "ihec", "sujet": "gestion", "codes": ["14311", "14318"]}]}
```

« n7eb informatique ama ma n7ebch el medecine, chnowa tnasa7ni ? » (préférences, portée de la négation coupée par
« ama ») : intention `recommandations` (classifieur, 0,441), `preferences` informatique positive / medecine
négative, `interets` `["tech"]`, `question` `section`.

Avec historique (élève : « informatique fi Sfax ? » ; assistant : « Deux filières : 40311 (FSS Sfax) et 40523 (ISIMS
Sfax). » ; profil : section mathématiques, MG 14) :

```json
"w el thenya, najem nodkhel ?" →
{"intention": "info_filiere", "references": [{"expression": "el thenya", "type": "filiere", "valeur": "40523"}],
 "etat": {"section": "mathematiques", "notes": {"MG": 14.0}, "sujets_vises": ["informatique"], "ville": "Sfax", "codes": ["40523"]}}
"w fi Sousse ?" →
{"intention": "explorer", "ville": "Sousse", "references": [{"expression": "w fi sousse", "type": "sujet", "valeur": "informatique"}]}
```

Réponse à un choix (assistant : « 135 hédhi FG wala score T ? ») : « el louwla » → référence `option` = `FG`.

## Choix technologiques et justification

- **Règles d'abord pour l'extraction** : section 99 %, codes 100 % (rapport § 1.1), quelques ms, explicables, et
  sans réseau ; l'intention, elle, est mal servie par les règles hors du jeu sur lequel elles ont été écrites.
- **TF-IDF de caractères + régression logistique** : n-grammes de caractères robustes aux variantes d'écriture
  (« nodkhel / nod5ol / ndkhol »), modèle linéaire rapide (p95 de quelques ms), probabilités utilisables comme
  confiance ; le trait « intention des règles » combine les deux sources sans règle de vote écrite à la main.
- **Seuils calibrés hors des jeux d'évaluation** : précision visée de 0,90 sur ce que la cascade tranche seule,
  rappel détresse visé de 0,95.
- **LLM borné** : intention seulement dans la cascade (extraction gardée par le code), schéma fermé, nombres masqués,
  revalidation ; désactivé par défaut.
- **Politique de clarification en code** : déterministe et partagée avec l'évaluation, si bien que produit et jeu
  d'annotation ne peuvent pas diverger.

## Alternatives envisagées

| alternative | résultat | décision |
|---|---|---|
| règles seules pour l'intention | 40 % [33–48] sur dev2 contre 62 % [54–70] pour le TF-IDF (DEV) ; 97 % sur le dev où elles ont été écrites | gardées pour l'extraction et comme trait |
| BGE-M3 gelé + régression logistique | 65 % [57–72], p95 69 ms (DEV) | non retenu |
| BGE-M3 affiné | 68 % [61–76], p95 426 ms ; sur le dev 82 % contre 92 % pour le TF-IDF (NON CONCLUANT) | non retenu : ×70 de latence, rien en cas exacts |
| LLM seul (gemini-3.1-flash-lite) | 83 % [77–89] d'intention, 47 % exacts, p95 3,1 s, 0,38 $ / 1 000 messages (DEV) | non servi : confidentialité |
| LLM qui extrait aussi (cascade) | 83 % de cas exacts sur le dev contre 87 % quand il ne tranche que l'intention | intention seulement |
| GLM-4.5-flash comme voie LLM | question à poser 69 % contre 77 % pour la voie rapide, 14 / 143 hors schéma, p95 11,3 s (DEV) | exclu de la bascule automatique |

## Références au code

- [texte.py](../../tawjih-api/src/tawjih/nlu/texte.py) : `normaliser`, `mot`, `effacer`.
- [comprendre.py](../../tawjih-api/src/tawjih/nlu/comprendre.py) : `comprendre`, `extraire_section`,
  `extraire_notes`, `extraire_nombre`, `extraire_ville`, `mentions_sujets`, `extraire_preferences`, `intention`,
  `_compare` ; motifs `DETRESSE`, `IDEES_NOIRES`, `EMOTION`, `CALCUL`, `ADMISSION`, `REFUS`, `GOUT`, `COUPURE`.
- [vocabulaire.py](../../tawjih-api/src/tawjih/nlu/vocabulaire.py) : `sujets`, `filieres_par_sujet`, `VILLES`,
  `ALIAS_VILLES`, `motifs` ; [sujets.json](../../tawjih-api/src/tawjih/nlu/sujets.json),
  [ecoles.json](../../tawjih-api/src/tawjih/nlu/ecoles.json).
- [traits.py](../../tawjih-api/src/tawjih/nlu/traits.py) : `intention_regles`.
- [entrainer_nlu.py](../../tawjih-api/scripts/entrainer_nlu.py) : `pipeline`, `main` (grille, calibration) ;
  [cascade.json](../../tawjih-api/src/tawjih/nlu/modeles/cascade.json).
- [cascade.py](../../tawjih-api/src/tawjih/nlu/cascade.py) : `comprendre`, `probabilites`, `alerte_detresse`,
  `_avec_intention`, `DETRESSE_FORTE`.
- [llm.py](../../tawjih-api/src/tawjih/nlu/llm.py) : `masquer`, `lettre_arabizi`, `SYSTEME`, `_schema`, `comprendre`.
- [v5.py](../../tawjih-api/src/tawjih/nlu/v5.py) : `comprendre`, `rapide`, `_base`, `trivial`, `_avec_llm`,
  `_finir`, `REGLAGES`, `SYSTEME_V5`.
- [contexte.py](../../tawjih-api/src/tawjih/nlu/contexte.py) : `ecoles`, `lire_historique`, `references`,
  `ambiguite`, `intentions`, `etat`.
- [politique.py](../../tawjih-api/src/tawjih/nlu/politique.py) : `question`, `candidates`, `filieres_du_sujet`.
- [modele.py](../../tawjih-api/src/tawjih/nlu/modele.py) : `Comprehension`, `Etat`, `Reference`, `Preference`.
- Tests : `tawjih-api/tests/test_nlu.py`, `test_cascade.py`, `test_nlu_contexte.py`.

## Résultats expérimentaux

Sources : [rapport d'expériences](../rapport-experiences.md) § 1 et [tawjih-eval/README.md](../../tawjih-eval/README.md).

Banc commun sur dev2 (149 vraies questions Reddit 2026 réécrites) :

| système | intention | macro-F1 | question | cas exact | p95 | étiquette |
|---|---|---|---|---|---|---|
| règles | 40 % [33–48] | 0,34 | 72 % | 25 % [18–32] | 3 ms | DEV (dev2) |
| TF-IDF car. 2–5 + mots 1–2, régression logistique | 62 % [54–70] | 0,49 | 81 % | 33 % [26–40] | 6 ms | DEV (dev2) |
| cascade v4 (LLM si doute) | 78 % [72–85] | — | — | 41 % | 2,7 s | DEV (dev2) |

Quand dev2 servait de test (une passe par version) : règles v2 40 % / 71 % / 24 % ; cascade v3 sans LLM 62 % / 80 % /
32 % ; cascade v4 avec LLM 78 % / 87 % / 40 % (intention / question / exact), TEST à l'époque.

NLU v5, dev v2 (160 cas, annotation assistée par LLM, jamais relue par un humain) — DEV :

| mesure | v4 cascade | v5 rapide (5 déc.) | v5 rapide finalisée (6 déc.) | v5 voie LLM (5 déc.) |
|---|---|---|---|---|
| ensemble d'intentions exact | 46 % | 54 % | 64 % | 76 % |
| demandes multiples (≥ 2 intentions) | — | 37 % | 80 % | — |
| références résolues (31 cas) | — | 58 % | 94 % | 58 % |
| F1 ambiguïté | 0,00 | 0,44 | 0,76 | 0,59 |
| préférences (polarité) | 85 % | 89 % | 89 % | 92 % |
| p95 | 7 ms | 23 ms | 9 ms | 3,9 s |

Test scellé, jalon P3, v5 voie rapide **avant la finalisation** — TEST, une passe : intention 61 % [56–66], question
75 % [70–79], exact 30 % [25–35], macro-F1 0,43 ; cas v2 : ensemble d'intentions 50 %, références sans erreur 97 % (sur tous les cas ; références **résolues** 33 % sur les 18 cas qui en contiennent) ; p95 36 ms.
Voie LLM sur le scellé : NON TESTÉ (quota épuisé).

**Test scellé, 2ᵉ usage, une passe (6 déc., jalon P7, NLU de la démo)** — jeu déjà utilisé, donc pas une
mesure indépendante neuve : intention 60 % [55–66], exact 31 % [26–36], notes 89 → 94 % (+4,8 pts [+2,5 ; +7,3]) ;
cas à ≥ 2 intentions 3 % (inchangé ; 80 % sur dev v2), références résolues 33 % (inchangé ; 94 % sur dev v2),
F1 ambiguïté 0,34 → 0,20 (29 fausses demandes de précision) ; p95 14 ms. **Les gains de contexte du 6 décembre ne se
généralisent pas** ; seule l'extraction progresse. Détail : rapport d'expériences, annexe C.

Garde-fou contre le surapprentissage : 24 phrases nouvelles écrites hors du dev ; à la première exécution, 3 des 5
phrases d'ambiguïté ont échoué, puis les règles ont été généralisées (F1 dev v2 0,68 → 0,76, DEV).

Remarque : le rapport indique 1 000 tirages bootstrap (500 pour le macro-F1) ; le code de `stats.bootstrap` utilise
2 000 tirages par défaut pour les taux (500 pour le macro-F1).

## Limites

- **Intention fragile hors distribution** : 62 % sur de vraies questions sans LLM ; les règles collent aux jeux lus
  (97 % dev contre 40 % dev2).
- **Étage « règles sûres » inactif** avec la calibration actuelle (précision maximale 0,846 < 0,85).
- **Séparateur décimal arabe** : « 13٫5 en maths » donnait `M = 5.0` sans avertissement. Corrigé le 6 décembre :
  `٫` (U+066B) et `،` entre deux chiffres deviennent un point.
- **Lexiques incomplets** : « tnasa7ni » n'est pas dans `RECOMMANDATION` des règles (il l'est dans
  `contexte.CONSEIL`) ; l'intention vient alors du classifieur. « w el thenya, najem nodkhel ? » avec une référence
  résolue donne `info_filiere` et non `question_admission` (l'indice d'admission n'est ajouté aux intentions que si
  l'intention principale est `calcul_score` ou `comparaison`).
- **Historique côté cascade** : `nlu/llm._contenu` remplace par `⟦·⟧` tous les nombres de l'historique, codes de
  filière et chiffres de l'arabizi compris ; la voie v5 (`_contenu_v5`) les garde.
- **Données** : 1 957 messages d'entraînement dont une part synthétique ; aucune détresse réelle ; dev v2 et test
  scellé annotés avec assistance LLM.
- **Voie LLM** non servie et non mesurée sur le scellé.
