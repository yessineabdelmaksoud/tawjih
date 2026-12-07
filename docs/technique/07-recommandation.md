# 07 — Recommandation de filières : filtres, faisabilité, alignement, explicabilité

> Code : [`reco/moteur.py`](../../tawjih-api/src/tawjih/reco/moteur.py),
> [`reco/scores.py`](../../tawjih-api/src/tawjih/reco/scores.py),
> [`reco/__init__.py`](../../tawjih-api/src/tawjih/reco/__init__.py),
> [`reco/baseline_front.py`](../../tawjih-api/src/tawjih/reco/baseline_front.py) ; vecteurs hors ligne
> [`tawjih-data/scripts/vecteurs_reco.py`](../../tawjih-data/scripts/vecteurs_reco.py) ; évaluation
> [`tawjih-eval/src/tawjih_eval/reco.py`](../../tawjih-eval/src/tawjih_eval/reco.py).

## Problème scientifique

Parmi ~720 filières, proposer à un élève celles qui (a) lui sont **ouvertes** (section, refus, mobilité), (b) sont
**atteignables** compte tenu de son score T et des seuils passés, (c) correspondent à **ce qu'il aime**, et dire
**pourquoi** pour chacune, avec des raisons vérifiables. Difficultés : historique de seuils court (3 années au plus)
et parfois absent ; préférences exprimées en langage libre (sujets, intérêts) ; aucune vérité terrain humaine
disponible pour évaluer le classement.

## Algorithme et fondements

`evaluer(ProfilReco)` enchaîne : filtre dur → critères → score pondéré → catégorie → raisons.

### 1. Filtres durs (`eligibles`)

Une filière est éliminée si : section absente ou non ouverte (`p.section not in f.offres`) ; elle appartient à un
sujet refusé (`filieres_par_sujet` de chaque `sujets_refuses`) ; l'élève reste sur place (`mobilite = "reste"`) et a
donné des universités ou un gouvernorat, et la filière n'y est pas.

### 2. Faisabilité (`faisabilite`) : modèle normal sur l'historique

Soit $\{S_a\}$ les $n$ seuils publiés (2023–2025) de l'offre, $\mu$ leur moyenne, $\hat\sigma$ leur écart-type de
population (`statistics.pstdev`, 0 si $n = 1$), $\sigma_{\min}$ la **médiane des variations absolues d'une année à
l'autre** sur tout le catalogue (`sigma_min`) :

$$
\sigma = \max(\hat\sigma, \sigma_{\min}) \times
\begin{cases} 2 & n = 1 \\ 1 & n \ge 2 \end{cases}
\qquad
P(\text{admis}) = \Phi\!\left(\frac{T-\mu}{\sigma}\right) = \frac12\left[1+\operatorname{erf}\!\left(\frac{T-\mu}{\sigma\sqrt2}\right)\right]
$$

C'est l'hypothèse « seuil de l'an prochain $\sim \mathcal N(\mu, \sigma)$ » ; $P$ est arrondi à 3 décimales. Sans
année publiée ou sans T calculable, $P$ = `None`. `historique_court` = vrai si $n \le 1$. On garde aussi
`annees_au_dessus` = nombre d'années où $T \ge S_a$. Valeur mesurée sur le catalogue local : $\sigma_{\min} = 6{,}3156$.

### 3. Alignement (`alignement`, `_semantique`)

- **exact** : la filière appartient à un sujet aimé (règles du catalogue, `filieres_par_sujet`) ;
- **intérêt** : un intérêt déclaré correspond au domaine de la filière (`INTERETS_PAR_DOMAINE`) ;
- **sémantique** : similarité BGE-M3 **précalculée** (`reco_vecteurs.npz` : vecteur moyen normé des passages
  `fiche_filiere` par filière ; vecteurs de courtes descriptions multilingues par sujet et par intérêt) :
  $\text{brut}(f) = \max_{q} w_q\, \mathbf{F}_f\cdot\mathbf{q}$ avec $w = 1$ pour un sujet aimé, $0{,}8$ pour un
  intérêt ; puis normalisation min-max sur les filières éligibles :
  $\text{sem}(f) = (\text{brut}(f)-\min)/(\max-\min)$ (0,5 si tous égaux).

Avec l'échelle `ECHELLE = {exact: 1.0, interet: 0.7, semantique: 0.8}` :

$$
a(f) = \begin{cases} 1 & \text{exact}\\ \max(0{,}7,\ 0{,}8\,\text{sem}) & \text{intérêt}\\ 0{,}8\,\text{sem} & \text{sinon (None sans préférence)}\end{cases}
$$

### 4. Notes (`points_forts`)

Pour les matières $M_f$ de la formule T présentes dans les notes : écart moyen à la moyenne générale
$\bar e = \frac{1}{|M_f|}\sum_{m}(n_m - MG)$, puis $\text{fit} = 1/(1+e^{-\bar e/1{,}5})$ ; points forts = matières
au-dessus de MG.

### 5. Contraintes souples

`universite_preferee` et `meme_gouvernorat` (booléens ou `None`), moyenne des connues.

### 6. Score et catégories

$$
\text{score}(f) = \sum_{k} w_k\, \tilde c_k(f),\quad \tilde c_k = \begin{cases} c_k & \text{connu}\\ 0{,}5 & \text{inconnu (neutre)}\end{cases}
$$

avec `POIDS = {alignement 0,8 ; faisabilité 0,1 ; notes 0,1 ; contraintes 0,0}`, réglés sur les 30 profils de
réglage seulement. Les contraintes souples ont un poids nul : elles restent affichées comme raisons, et le filtre dur
couvre l'élève qui ne veut pas bouger. Tri par score décroissant puis code.

Catégorie : si $a \ge 0{,}6$ (`SEUIL_ALIGNE`) → `ambitieux` si $P < 0{,}4$, sinon `correspond` ; sinon `repli` si
$P \ge 0{,}8$ ; sinon `explorer`.

### 7. Explicabilité (`Raison(texte, champ)`, `resoudre`)

Chaque raison ou écart porte un `champ` (chemin pointé dans l'item : `alignement.sujets_correspondants`,
`alignement.interets_correspondants`, `alignement.semantique`, `faisabilite.annees_au_dessus`,
`faisabilite.historique_court`, `notes.points_forts`, `notes.manquantes`, `contraintes.universite_preferee`,
`contraintes.meme_gouvernorat`). `resoudre(item, champ)` suit ce chemin dans `item.dict()` et lève `KeyError` s'il
n'existe pas : une raison qui ne renvoie à aucun champ calculé est détectable automatiquement
(`tawjih_eval.reco.verifier_raisons`). Aucun pourcentage de « compatibilité » n'est affiché.

### 8. Protocole d'évaluation

- 80 profils synthétiques (30 réglage, 50 test) ; 5 systèmes : `moteur`, `alignement` seul, `marge`
  (T − moyenne des seuils), `aleatoire`, `front` (ancienne logique portée telle quelle, `baseline_front.classer`).
- **Pool** : union mélangée des top-10 des 5 systèmes par profil ; chaque paire (profil, filière) du pool reçoit une
  pertinence $g \in \{0,1,2,3\}$, **jugement assisté par LLM** (`reco/GUIDE_jugement.md`).
- **NDCG@10 condensé** (Sakai 2007) : les filières non jugées sont retirées du classement avant le calcul, pour ne
  pas punir un système sur des filières que personne n'a jugées. Pour la liste condensée $L'$ :

$$
\mathrm{DCG@10} = \sum_{r=1}^{10} \frac{2^{g(L'_r)}-1}{\log_2(r+1)},\qquad
\mathrm{NDCG@10} = \frac{\mathrm{DCG@10}}{\mathrm{IDCG@10}}
$$

  où IDCG@10 est le DCG des 10 meilleurs gains jugés du profil, triés.
- IC 95 % par bootstrap percentile sur les profils ; écart moteur − meilleure baseline par bootstrap **apparié** ;
  violations de contraintes dures comptées dans le top-10.

## Schéma

```mermaid
flowchart TB
    P["ProfilReco : section, notes, interets, sujets aimes et refuses, mobilite"] --> F["eligibles : filtres durs"]
    F --> L{"pour chaque filiere"}
    L --> T["reco.scores.resultat : T via le moteur"]
    T --> FA["faisabilite : P = Phi de T moins mu sur sigma"]
    L --> AL["alignement : exact, interet, semantique BGE-M3"]
    L --> NO["points_forts : sigmoide ecart a MG"]
    L --> CT["contraintes souples, poids 0"]
    FA --> S["score = 0,8 a + 0,1 P + 0,1 fit, 0,5 si inconnu"]
    AL --> S
    NO --> S
    CT --> S
    S --> CAT["categorie : correspond, ambitieux, repli, explorer"]
    S --> RA["raisons et ecarts avec champ"]
    RA --> RS["resoudre item, champ : verifiable"]
```

## Pipeline d'exécution

1. `recommander(profil)` (chat) ou l'outil d'agent `outils.recommander` construit `ProfilReco`
   (`depuis_profil`).
2. `eligibles(p)` applique les filtres durs.
3. `fg(section, notes)` une fois ; `_semantique(codes, p)` charge `reco_vecteurs.npz` (`_vecteurs`, numpy seul,
   aucun modèle chargé à l'exécution).
4. Pour chaque code : `resultat(code, section, notes, fg)` (T et position, moteur de [06](06-moteur-de-score.md)),
   `faisabilite`, `points_forts`, `_sujets_de`, intérêts du domaine, `alignement`, contraintes, score, catégorie,
   raisons (`Raison`) et écarts.
5. Tri ; le chat garde les 3 premières `correspond` (sinon `ambitieux` / `explorer`) ; l'outil d'agent garde les
   3 premières, filtrées par la ville si elle est donnée (`aucune_locale` sinon, dit par la couverture).
6. `blocs_des_resultats` transforme les items en bloc `Recommandations` avec `Raison(texte, champ)`.

## Exemples entrée / sortie

Exécutés le 6 décembre 2026 (`TAWJIH_MEMOIRE=ram TAWJIH_LLM_DANS_API=0`).

**Faisabilité** pour 34701 (seuils 175,51 / 172,19 / 176,37) :

```text
faisabilite(166.0, seuils) → proba 0.084, moyenne_seuils 174.69, sigma 6.316, annees_au_dessus 0
faisabilite(180.0, seuils) → proba 0.8,   annees_au_dessus 3
faisabilite(150.0, {2025: 148.0}) → historique_court True, sigma 12.631 (σ_min doublé), proba 0.563
alignement(True,False,0.2)=1.0 · alignement(False,True,0.5)=0.7 · alignement(False,True,0.95)=0.76
· alignement(False,False,0.5)=0.4 · alignement(False,False,None)=None
```

**Profil fictif** : sciences expérimentales, notes de l'exemple de 06, intérêt `sante`, sujet aimé `informatique`,
sujet refusé `medecine`. Éligibles : 709 (713 pour la section seule : 4 retirées par le refus). Catégories :
repli 368, explorer 176, correspond 162, ambitieux 3. Trois premiers :

```text
34588 (كلية العلوم بالمنستير) correspond, score 0.9, T 150.0, aucune année de seuil
  raison : « Correspond à ce que tu aimes : Informatique »   champ alignement.sujets_correspondants → ['informatique']
  écart  : « Peu d'historique de seuils : chances estimées avec prudence »  champ faisabilite.historique_court → True
50588 (كلية العلوم بقابس) correspond, score 0.9 — mêmes raisons
10520 (INSAT, Tunis) correspond, score 0.8917, T non calculable
  raison : « Correspond à ce que tu aimes : Informatique »
  écart  : « Score T pas encore calculable : il manque des notes (Info) »  champ notes.manquantes → ['Info']
raisons résolues par resoudre : 1010 / 1010
```

## Choix technologiques et justification

- **Score pondéré documenté** plutôt qu'un modèle appris : pas de données d'admission individuelles ; chaque critère
  est interprétable et devient une raison.
- **Modèle normal avec plancher $\sigma_{\min}$** : avec 3 points, l'écart-type observé peut être quasi nul et
  donner des probabilités de 0 ou 1 ; le plancher empirique (variation médiane réelle d'une année à l'autre) évite
  cette fausse certitude.
- **Vecteurs BGE-M3 précalculés** : alignement sémantique cross-lingue sans charger de modèle dans l'API.
- **Raisons liées à des champs** : l'explication est un sous-produit du calcul ; `resoudre` la rend testable.

## Alternatives envisagées

Chiffres des 50 profils de test (TEST, jugements assistés par LLM) :

| système | NDCG@10 | décision |
|---|---|---|
| alignement seul (BGE-M3 + sujets) | 0,750 | baseline la plus forte ; non distinguée du moteur (IC de l'écart contient 0) |
| ancien front (règles d'intérêts + marge) | 0,340, **124** violations de contraintes | remplacé |
| marge (score − seuil) | 0,307 | rejeté : ignore les préférences |
| aléatoire | 0,303 | plancher |
| contraintes souples pondérées | poids nul au réglage | gardées comme raisons seulement |

## Références au code

- [moteur.py](../../tawjih-api/src/tawjih/reco/moteur.py) : `POIDS`, `SEUIL_ALIGNE`, `ECHELLE`, `alignement`,
  `CATEGORIES`, `ProfilReco`, `Raison`, `Item`, `_vecteurs`, `sigma_min`, `faisabilite`, `points_forts`,
  `manquantes`, `_sujets_de`, `_semantique`, `eligibles`, `evaluer`, `classement`, `resoudre`.
- [scores.py](../../tawjih-api/src/tawjih/reco/scores.py) : `fg`, `resultat`.
- [\_\_init\_\_.py](../../tawjih-api/src/tawjih/reco/__init__.py) : `depuis_profil`, `recommander`.
- [baseline_front.py](../../tawjih-api/src/tawjih/reco/baseline_front.py) : `INTERETS_PAR_DOMAINE`, `classer`.
- [tawjih_eval/reco.py](../../tawjih-eval/src/tawjih_eval/reco.py) : `pool`, `ndcg`, `violations`, `mesurer`,
  `regler`, `verifier_raisons`, `noter`.
- Tests : [test_p4.py](../../tawjih-api/tests/test_p4.py).

## Résultats expérimentaux

Sources : `tawjih-eval/resultats/p4/rapport.md`, `docs/rapport-experiences.md` § 5, `tawjih-eval/README.md` (P4).
50 profils de test, pool des top-10 de 5 systèmes, 1 772 jugements de pertinence **assistés par LLM** sur ces 50 profils
(2 824 sur les 80 profils, réglage compris), NDCG@10 condensé.

| système | NDCG@10 | IC 95 % | violations (top-10) | étiquette |
|---|---|---|---|---|
| **moteur** | **0,793** | [0,726 ; 0,857] | **0** | TEST |
| alignement seul | 0,750 | [0,683 ; 0,817] | 0 | TEST |
| front (ancien) | 0,340 | [0,265 ; 0,422] | 124 | TEST |
| marge | 0,307 | [0,240 ; 0,376] | 0 | TEST |
| aléatoire | 0,303 | [0,245 ; 0,366] | 0 | TEST |

- Moteur − alignement : **+0,043, IC [−0,005 ; +0,096] : NON CONCLUANT** (bootstrap apparié, 50 profils). Le
  critère « au-dessus avec IC » n'est pas atteint.
- Raisons vérifiables par un champ calculé : **1 683 / 1 683**.
- Les jugements étant assistés par LLM, la relecture humaine (kit, étude B) est nécessaire avant toute conclusion.

## Limites

- **Avantage sur l'alignement seul non démontré** ; jugements produits avec l'aide d'un LLM, profils synthétiques.
- **Neutralité des inconnus** : une filière sans aucun seuil publié, ou dont le T n'est pas calculable (note
  manquante), reçoit 0,5 en faisabilité et peut passer devant une filière atteignable connue (exemple ci-dessus :
  34588 et 50588 en tête à 0,9 sans historique ; 10520 à 0,8917 avec T non calculable). La raison « Peu
  d'historique » ou « Score T pas encore calculable » le signale, mais le rang n'en tient pas compte.
- L'hypothèse normale et $\sigma_{\min}$ global ignorent les tendances et les différences entre filières ; 3 années
  au plus.
- Le bonus géographique n'entre pas dans le T de la recommandation (`resultat` appelle `calculer_t` sans bonus).
- La similarité sémantique est normalisée min-max sur les éligibles : elle est relative au profil, pas absolue.
- Poids réglés sur 30 profils synthétiques ; pas de mesure sur de vrais élèves.
