# 09 — Explicabilité de bout en bout

> Composants concernés : moteur de score ([06](06-moteur-de-score.md)), recommandation ([07](07-recommandation.md)),
> RAG ([05](05-rag.md)), agent et couverture ([04](04-agent-langgraph.md)), rédaction ([08](08-llm-et-generation.md)),
> cartes du front [`tawjih/src/components/cards/`](../../tawjih/src/components/cards/).

## Problème scientifique

Un élève (et sa famille) doit pouvoir **vérifier** ce que Tawjih affirme : d'où vient un score, pourquoi une filière
est proposée, quelle page du guide justifie une règle, et ce que l'assistant n'a **pas** fait. L'explicabilité visée
n'est pas une approximation post hoc d'un modèle opaque (type LIME / SHAP) : c'est une **traçabilité par
construction**. Chaque élément affiché doit être :

1. **calculé** par le serveur (jamais par le front, jamais par le LLM) ;
2. **rattaché** à sa source : ligne de calcul, champ calculé, document et page ;
3. **complet** : une demande non traitée est dite, avec la raison.

## Algorithme et fondements

Quatre mécanismes, un par type d'affirmation.

### 1. Lignes de calcul du score (`fg_lignes`, `t_lignes`)

Le moteur produit `Resultat(valeur, lignes)` où chaque `Ligne(libelle, detail, valeur)` est un terme du calcul
($\mathrm{FG} = \sum_m c_{s,m} n_m$, puis $T$). Propriété vérifiable par l'élève :

$$
\mathrm{FG} = \sum_{\ell \in \texttt{fg\_lignes}} \ell.\text{valeur},\qquad
T = \sum_{\ell \in \texttt{t\_lignes}} \ell.\text{valeur}
$$

`t_lignes` = « FG (formule globale) » (valeur FG), « Formule de la filière » (détail = formule du guide, valeur
$T - \mathrm{FG}$), et, si le bonus s'applique, « Bonus géographique (7 %) » (détail « T × 0,07 »). Le bonus non
décidable est dit par `bonus_applique = null` et `bonus_raison`.

### 2. Raisons des recommandations (`Raison(texte, champ)`)

Chaque raison ou écart d'un item porte un chemin `champ` vers une valeur calculée de l'item
(`alignement.sujets_correspondants`, `faisabilite.annees_au_dessus`, `notes.manquantes`…). La fonction
`resoudre(item, champ)` suit ce chemin et lève `KeyError` s'il n'existe pas : l'ensemble des raisons est
**vérifiable automatiquement** ($\forall r,\ \texttt{resoudre}(item, r.\text{champ})$ définie). Le front affiche
les raisons telles quelles (« Pourquoi elle est là », « À savoir »), sans pourcentage de compatibilité.

### 3. Citations (document, page, extrait exact)

`rag.extrait` renvoie une tranche du passage retenu : l'extrait est une **sous-chaîne exacte** du texte indexé pour
ce document et cette page. Le validateur de rédaction refuse une citation dont (document, page) n'a pas été retrouvé
par l'outil.

### 4. Couverture : ce qui n'a pas été fait, et pourquoi

`redaction.couverture(e)` produit une phrase **sans chiffre** par sous-demande non satisfaite :

| situation | phrase (extraits réels du code) |
|---|---|
| outil en erreur | « Pour le calcul du score : il me manque ta note de Informatique (Info). … » ; motifs `_POURQUOI` (« cette filière n'est pas ouverte à ta section », « le guide 2026 ne donne pas de réponse fiable à cette question ; vérifie sur orientation.tn »…) |
| étape non lancée faute d'entrée | « Je n'ai pas pu calculer ton score : il me faut une filière précise (choisis-la ci-dessous). » |
| intention comprise, aucun outil | « Je n'ai pas pu traiter la comparaison dans ce message : reformule cette partie, je m'en occupe. » |
| notes refusées (hors section) | « Je n'ai pas utilisé ces notes, qui ne correspondent pas à ta section : … » |
| repli de lieu | « Aucune filière recommandée n'est à {ville} : je te montre les meilleures ailleurs. » |

Le filet final (`graphe.valider`) conserve ces phrases même quand il remplace le texte principal.

### 5. Le front n'affiche que des valeurs calculées par le serveur

| carte | ce qu'elle affiche | source |
|---|---|---|
| `ScoreCard` | T, formule officielle, FG, lignes `t_lignes` (« +16 (ce que FG+(SP+SVT)/2 ajoute au FG) »), tableau détaillé FG et T (« Voir le calcul détaillé »), seuils et écarts ; mention « Calculé par le moteur de score de Tawjih à partir du guide officiel 2026, pas par l'IA. » ; ligne **« Bonus géographique : Non inclus »** | `/api/score` (le bloc de chat `score` ne porte que code, section, notes ; la carte rappelle l'API) |
| `HistoricalThresholdCard` | dernier orienté année par année, écart, position ; « pas de score publié » pour une année vide, jamais 0 ; « ton score T calculé » ou « le score que tu as indiqué » selon `origine` ; jamais une probabilité | `/api/score` ou `/api/comparer` |
| `RecommendationCard` | raisons et écarts écrits par le serveur ; T, position, écarts de `/api/scores` | bloc `recommandations`, `/api/recommandations`, `/api/scores` |
| `ComparisonCard` | 2 ou 3 filières côte à côte, « Pas ouverte à ta section » | catalogue officiel, `/api/scores` |
| `CitationCard` | titre du document, page, extrait tel quel (`Blockquote`, `dir="auto"`) | bloc `citation` |
| `ClarificationCard` | choix de filière, section ou notes (notes du FG préremplies, validées 0–20) | bloc `clarif` |
| `ProgramCard`, `ConfirmationCard`, `SupportCard` | fiche officielle ; confirmation d'un fait du profil ; soutien (rien de mémorisé) | catalogue, faits, bloc `soutien` |

**Note « bonus géographique non inclus »** : le front n'envoie à `/api/score` que code, section et notes ; il
n'envoie ni gouvernorat ni case de bonus. La carte le dit : « Non inclus. S'il s'applique à toi (filière dans ton
gouvernorat d'origine, hors liste du guide p. 68), ton score réel est 7 % plus élevé. La règle de l'établissement le
plus proche n'est pas encore calculée. » `HistoricalThresholdCard` précise aussi que l'écart est calculé sans bonus.

**Indicateur de mode LLM** (`ModeLlm`, sous le champ de saisie du chat) : lit `GET /api/sante` → `llm_dans_api`
(= `llm.dans_api()`) et affiche toujours l'un des deux textes : « LLM externe activé (démonstration, profils
fictifs) : les nombres de l'élève ne lui sont jamais envoyés. » ou « LLM externe désactivé : réponses
déterministes, aucun message ne quitte le serveur. » (rien si l'API ne répond pas).

### 6. Trace technique

Chaque réponse porte `debug` (intention, `source` = `gabarit` ou `llm`, `regles` = trace des nœuds du graphe) et
`etapes` (« outil : calculer_score »…), pour le diagnostic.

## Schéma

```mermaid
flowchart LR
    subgraph SRV["tawjih-api : seul producteur de valeurs"]
        MO["moteur : fg_lignes, t_lignes, bonus_raison"]
        RE["reco : Raison texte et champ"]
        RA["rag : document, page, extrait exact"]
        CO["couverture : ce qui manque et pourquoi"]
        VA["validateur : nombres dans le dossier"]
    end
    subgraph FR["tawjih : affichage seulement"]
        SC["ScoreCard et note bonus non inclus"]
        HT["HistoricalThresholdCard"]
        RC["RecommendationCard"]
        CC["CitationCard"]
        TX["texte de reponse"]
        ML["ModeLlm sous le composer"]
    end
    MO --> SC
    MO --> HT
    RE --> RC
    RA --> CC
    CO --> TX
    VA --> TX
    S["GET /api/sante : llm_dans_api"] --> ML
```

## Pipeline d'exécution

1. L'agent appelle les outils ; chaque `Sortie` porte `faits` (texte vérifiable) et `donnees` (valeurs).
2. `blocs_des_resultats` convertit les sorties en blocs typés (`Score`, `Seuils(origine="calcule")`,
   `Comparaison`, `Recommandations` avec `Raison(texte, champ)`, `Citation`, `Clarif`) et en `sources`.
3. `couverture` écrit les explications ; `rediger` assemble texte + explications + blocs ; `valider` et le filet
   final garantissent qu'aucun texte non justifié n'est servi.
4. `AssistantMessage.tsx` choisit la carte selon `bloc.type` ; `ScoreCard` et `HistoricalThresholdCard` appellent
   `/api/score` ou `/api/comparer` et affichent la réponse telle quelle (`nombreFr` ne fait que formater).
5. `ChatWorkspace` affiche `ModeLlm` d'après `/api/sante`.

## Exemples entrée / sortie

Tous issus des exécutions décrites en 04 à 08 (6 décembre 2026, mode déterministe, élève fictif).

**Lignes de calcul** (`/api/score`, 34701) : `fg_lignes` somme 60 + 14 + 22,5 + 25,5 + 13 + 15 = **150** ;
`t_lignes` : FG 150 + « Formule de la filière » FG+(SP+SVT)/2 = 16 → **T = 166**. Avec bonus (10101, Tunis) :
150 + 12 (FG+AR) + « Bonus géographique (7 %) » « 162 × 0,07 » = 11,34 → **173,34**. Bonus indécidable
(Tataouine) : `bonus_applique: null`, raison « formation absente de ton gouvernorat : le bonus va à
l'établissement le plus proche du chef-lieu, que Tawjih ne calcule pas encore ».

**Raisons vérifiables** (recommandation) :

```text
« Correspond à ce que tu aimes : Informatique »  → resoudre(item, "alignement.sujets_correspondants") = ['informatique']
« Score T pas encore calculable : il manque des notes (Info) » → resoudre(item, "notes.manquantes") = ['Info']
1010 raisons / 1010 résolues pour le profil fictif
```

**Citation** : `guide2026.pdf`, page 20, extrait commençant par « # 3.3 التنفيل الجغرافي / هو نسبة 7% تضاف لمجموع
نقاطك… » — sous-chaîne exacte du passage vérifiée par script.

**Couverture** (« n7eb informatique fi Sousse, a7sebli score w najem nodkhel ? ») : « Je n'ai pas pu calculer ton
score : il me faut une filière précise (choisis-la ci-dessous). Je n'ai pas pu donner les derniers orientés : il me
faut une filière précise (choisis-la ci-dessous). » + carte de choix de 8 filières.

**Indicateur** : `GET /api/sante` avec `TAWJIH_MEMOIRE=ram TAWJIH_LLM_DANS_API=0` →
`{"statut": "ok", "filieres": 723, "annee_regles": 2026, "memoire": "MemoireRAM", "llm_dans_api": false}` → le
front affiche « LLM externe désactivé : réponses déterministes, aucun message ne quitte le serveur. »

## Choix technologiques et justification

- **Traçabilité par construction** plutôt qu'explication post hoc : les calculs sont déterministes et simples ; les
  montrer coûte moins cher et trompe moins qu'approximer un modèle.
- **Raisons reliées à des champs** : rend l'explicabilité testable (`resoudre`, `verifier_raisons`) au lieu de la
  laisser déclarative.
- **Front sans logique métier** (supprimée en P2, test d'absence) : une seule source de vérité, pas de divergence
  entre ce que calcule le serveur et ce qu'affiche le front.
- **Dire ce qui manque** (couverture) plutôt que dégrader en silence : défaut corrigé à l'intégration (README).

## Alternatives envisagées

| alternative | raison du rejet |
|---|---|
| pourcentage de « compatibilité » par filière | non interprétable, non vérifiable ; remplacé par des raisons liées à des champs |
| explications post hoc (LIME, SHAP) sur un modèle appris | pas de modèle appris à expliquer ; le score est une somme pondérée documentée |
| explications rédigées par le LLM | non vérifiables ; le LLM ne voit pas les nombres (08) |
| probabilité d'admission affichée sur la carte de seuils | la carte montre des écarts et une position, « jamais une probabilité » ; la probabilité ne sert qu'au classement interne |
| calcul du score dans le front | supprimé en P2 ; divergence possible avec le serveur |

## Références au code

- Moteur : [score.py](../../tawjih-api/src/tawjih/moteur/score.py) (`Ligne`, `calculer_fg`, `calculer_t`),
  [app.py](../../tawjih-api/src/tawjih/api/app.py) (`_lignes`, `score`, `sante`).
- Reco : [moteur.py](../../tawjih-api/src/tawjih/reco/moteur.py) (`Raison`, `evaluer`, `resoudre`) ;
  [tawjih_eval/reco.py](../../tawjih-eval/src/tawjih_eval/reco.py) (`verifier_raisons`).
- RAG : [rag/\_\_init\_\_.py](../../tawjih-api/src/tawjih/rag/__init__.py) (`extrait`, `Citation`).
- Agent : [redaction.py](../../tawjih-api/src/tawjih/agent/redaction.py) (`blocs_des_resultats`, `couverture`,
  `valider`), [graphe.py](../../tawjih-api/src/tawjih/agent/graphe.py) (`valider`), blocs
  [chat/blocs.py](../../tawjih-api/src/tawjih/chat/blocs.py) (`Score`, `Seuils`, `Raison`, `Citation`, `Clarif`).
- Front : [ScoreCard.tsx](../../tawjih/src/components/cards/ScoreCard.tsx),
  [HistoricalThresholdCard.tsx](../../tawjih/src/components/cards/HistoricalThresholdCard.tsx),
  [RecommendationCard.tsx](../../tawjih/src/components/cards/RecommendationCard.tsx),
  [ComparisonCard.tsx](../../tawjih/src/components/cards/ComparisonCard.tsx),
  [CitationCard.tsx](../../tawjih/src/components/cards/CitationCard.tsx),
  [ClarificationCard.tsx](../../tawjih/src/components/cards/ClarificationCard.tsx),
  [ProgramCard.tsx](../../tawjih/src/components/cards/ProgramCard.tsx),
  [ConfirmationCard.tsx](../../tawjih/src/components/cards/ConfirmationCard.tsx),
  [SupportCard.tsx](../../tawjih/src/components/cards/SupportCard.tsx),
  [ChatWorkspace.tsx](../../tawjih/src/components/ChatWorkspace.tsx) (`ModeLlm`),
  [AssistantMessage.tsx](../../tawjih/src/components/AssistantMessage.tsx),
  [services/api.ts](../../tawjih/src/services/api.ts) (`score`, `scores`, `comparer`, `sante`).

## Résultats expérimentaux

Sources : `docs/rapport-experiences.md`, `tawjih-eval/README.md`, `tawjih-eval/resultats/p4/rapport.md`.

| propriété | mesure | étiquette |
|---|---|---|
| raisons de recommandation vérifiables par un champ calculé | 1 683 / 1 683 (50 profils de test) | TEST |
| citations valides (extrait retrouvé tel quel dans le passage de cette page) | 264/264 dev ; 168/168 test ; 273/273 dev avec glossaire | DEV / TEST |
| nombres non justifiés servis | 0 (sans LLM, test ; GLM-4.5-flash et Gemini 3.1 flash-lite avec contrôle de rôle, dev) | TEST / DEV |
| validation des réponses de l'agent (test P6) | 37/40 avant correctif (gabarit « explorer » citant 8 filières pour 5 justifiées), 40/40 après | TEST |
| question posée par `/api/chat` = politique | 100 % (parité P2) | DEV |

La **clarté** perçue des explications n'est pas mesurée : le protocole humain (`humain/PROTOCOLE_clarte.md`) n'est
pas passé.

## Limites

- Les valeurs sont traçables, pas nécessairement **comprises** : aucune mesure humaine de compréhension.
- La note « Bonus géographique : Non inclus » est fixe : la carte ne sait pas si le bonus s'appliquerait à l'élève,
  même quand l'API pourrait le décider avec un gouvernorat.
- `ComparisonCard` affiche au plus 3 filières alors que l'outil `comparer` en accepte 4.
- La couverture est écrite en français alors que le gabarit de la voie simple répond souvent en darja : la langue
  des explications n'est pas toujours celle de l'élève.
- La trace `debug` est technique : elle n'est pas destinée à l'élève.
- Les raisons disent *quel* critère a joué, pas *combien* il a pesé dans le rang (les poids sont transmis à la carte
  par `poids`, mais pas la contribution de chaque critère).
