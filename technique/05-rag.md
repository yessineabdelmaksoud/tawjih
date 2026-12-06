# 05 — Recherche documentaire (RAG) : index, recherche dense, preuve suffisante, citations

> Code : indexation [`tawjih-data/scripts/construire_rag.py`](../../tawjih-data/scripts/construire_rag.py),
> schéma [`tawjih-data/sql/01_schema.sql`](../../tawjih-data/sql/01_schema.sql), recherche servie
> [`tawjih-api/src/tawjih/rag/__init__.py`](../../tawjih-api/src/tawjih/rag/__init__.py), outil d'agent
> `chercher_documents` dans [`agent/outils.py`](../../tawjih-api/src/tawjih/agent/outils.py), réglage et mesure
> [`tawjih-eval/src/tawjih_eval/rag.py`](../../tawjih-eval/src/tawjih_eval/rag.py).

## Problème scientifique

Les élèves posent des questions de procédure (inscription, réorientation, bonus géographique) en darja, arabizi,
français ou anglais ; le guide officiel 2026 est en arabe, le livret du bac français en français. Il faut :

1. retrouver le passage qui justifie la réponse malgré l'écart de langue et de vocabulaire (recherche cross-lingue) ;
2. décider s'il y a une **preuve suffisante** ou s'il faut **s'abstenir** (question hors guide, année absente) ;
3. citer la source vérifiable : document, page, extrait **exact** ;
4. tenir une latence acceptable sur CPU.

Aucun nombre servi à l'élève ne vient du RAG : les scores et capacités viennent des tables SQL et du moteur (06).

## Algorithme et fondements

### Corpus et indexation (`construire_rag.py`)

Deux phases : `passages` (extraction et découpage → `data/interim/rag/passages.jsonl`) puis `indexer` (encodage
BGE-M3 et écriture de la table `passages`).

**Sources et analyse** (`phase_passages`) :

| source | fonction | extraction | `genre` / `public` |
|---|---|---|---|
| `guide2026.pdf` (guide officiel, arabe) | `pages_pdf` | transcription depuis l'image si un fichier `transcriptions/<doc>_pNNN.md` existe (`transcription_vision`), sinon PyMuPDF `page.get_text()` normalisé NFKC | `guide` / `bac_tunisien` |
| `guideBE26.pdf` (bac étranger) | `pages_pdf` | idem | `guide` / `bac_etranger` |
| `guide_bm_tp_2026.pdf` (bac français) | `pages_pdf(..., jusqua=fin_texte_mission())` | PyMuPDF, pages de texte avant les tableaux | `guide` / `bac_mission` |
| fiches filières | `fiches_filieres` | SQL : intitulé, établissement, université, domaine, spécialités, conditions, bacs admis + `expansion` (libellés français : sujet NLU, diplôme, ville, domaine, université) ; **sans seuils ni capacités** | `fiche_filiere` / `bac_tunisien`, avec `code` |
| pages universitaires (pilote uj.rnu.tn) | `pages_universites` | HTML collecté | `page_universite` / `tous` |

Le texte des guides arabes est illisible à l'extraction (police à encodage cassé) : il a été transcrit depuis l'image
par des sous-agents LLM, à relire par une personne (README de tawjih-data).

**Découpage** (`decouper`) : les lignes sont regroupées en blocs (ligne vide, titre `#`, ligne de tableau `|` ou de
liste `- ` ferment un bloc) ; les blocs sont accumulés jusqu'à `TAILLE = 900` caractères ; un titre (ligne courte
correspondant à `TITRE`) ouvre un nouveau passage si le tampon dépasse 250 caractères ; chaque passage garde le
dernier titre vu ; les passages de moins de 40 caractères alphanumériques sont écartés. Les doublons (texte
normalisé identique, par exemple en-têtes répétés) ne comptent qu'une fois.

**Métadonnées** stockées par passage : `document_id` (→ `documents.nom`, `type`, `url`, `sha256`, `annee`), `page`,
`ordre`, `titre`, `langue` (`ar` / `fr` / `mixte`, par proportion de caractères arabes et latins), `genre`, `public`,
`code`, `extraction`, `texte`, `texte_norm` (normalisé comme la NLU), `dense vector(1024)`,
`clairseme sparsevec(250002)`, `tsv` (plein texte généré). L'année du document est dans `documents.annee`, pas dans
le passage. Index : HNSW `vector_cosine_ops` sur `dense`, GIN sur `tsv`.

État de la base locale le 6 décembre 2026 (requête SQL sur 127.0.0.1:5433) : 989 passages, tous avec vecteur
dense — 723 fiches filières, 178 passages de `guide2026.pdf` (79 pages, tous en `transcription_vision`), 64 de
`guide_bm_tp_2026.pdf`, 14 de `guideBE26.pdf`, 10 pages universitaires.

### Encodage dense BGE-M3

Vecteur du token `[CLS]` de la dernière couche, normalisé L2 : $\mathbf{e}(x) = h_{\text{CLS}}(x)/\lVert h_{\text{CLS}}(x)\rVert_2$.
Passages tronqués à 512 jetons à l'indexation (`Encodeur.encoder`), questions à 128 (`rag.encoder`).

**Similarité cosinus** : pgvector calcule la distance cosinus `<=>` ; le score servi est

$$
s(q, p) = 1 - d_{\cos}(q,p) = \frac{\mathbf{e}(q)\cdot\mathbf{e}(p)}{\lVert\mathbf{e}(q)\rVert\,\lVert\mathbf{e}(p)\rVert}
$$

(vecteurs déjà normés : produit scalaire). L'index HNSW donne une recherche des plus proches voisins **approchée**.

### Réécriture de requête (déterministe)

1. `glossaire(question)` : pour chaque entrée de `GLOSSAIRE` (10 couples motif → terme arabe du guide, par exemple
   `bonus géo… | ta9rib | tanfil` → « التنفيل الجغرافي », `réorientation` → « إعادة التوجيه »,
   `nsaj+el | inscri…` → « التسجيل الجامعي »), le terme arabe est ajouté entre parenthèses s'il manque.
2. `reecrire(question, etat)` : ajoute le contexte du dialogue (libellés des sujets visés, intitulé + code +
   établissement des filières citées, ville) après « — contexte : ».

### Filtre d'année (`annee_demandee`)

Corpus = orientation 2026 (`ANNEES_CORPUS = {2026, 2027}`) et seuils 2023–2025 (`ANNEES_SEUILS`). Une année hors
de ces ensembles → abstention immédiate `annee_hors_corpus:<année>`, sans encodage ni base. Une année de seuils
restreint d'abord la recherche aux documents nommés `sd_par_%` ; comme ces tableaux ne sont pas indexés, la recherche
est relancée sans filtre (voir Limites). Les seuils chiffrés viennent de l'outil `seuils_historiques`, pas du RAG.

### Reclassement conditionnel et suffisance

Soit $s_1$ le meilleur score dense parmi `profondeur = max(k, n_reclasser) = 5` candidats. Seuils réglés sur le dev
(`SEUILS`) : $\tau_h = 0{,}54$, $\tau_b = 0{,}46$, $\tau_r = -4$, $n = 5$.

$$
\text{suffisant} =
\begin{cases}
\text{vrai} & s_1 \ge \tau_h \quad(\text{raison } \texttt{dense\_haut})\\
\text{faux} & s_1 \le \tau_b \quad(\texttt{dense\_bas:preuve\_insuffisante})\\
r_1 \ge \tau_r & \tau_b < s_1 < \tau_h \quad(\text{reclasseur sur les } n \text{ premiers})
\end{cases}
$$

**Reclasseur cross-encodeur** (`BAAI/bge-reranker-v2-m3`) : la paire (question, titre + passage) est encodée
*ensemble* (troncature 384 jetons) et une tête de classification donne un logit $r(q,p) = \mathbf{w}^\top
h_{\text{[CLS]}}([q; p]) + b$ ; les passages lus sont triés par $r$ décroissant. Le seuil $\tau_r = -4$ porte sur
ce logit brut (pas de sigmoïde). Modes : `conditionnel` (servi), `jamais`, `toujours` ; une variante int8
(`quantifie=True`) existe, non activée.

### Citations et abstention

Si suffisant : jusqu'à 3 citations `Citation(document, page, extrait, passage_id)` ; `extrait(texte, requete)`
renvoie la tranche `texte[debut:debut+280]` autour du premier mot de la requête (≥ 4 lettres) trouvé dans le
passage : c'est par construction une **sous-chaîne exacte** du passage. Sinon `citations = []` et l'outil d'agent
rend `preuve_insuffisante` ; la couverture et le gabarit le disent (« vérifie sur orientation.tn ») ou, pour une
question `HORS_GUIDE`, refusent de deviner.

### Métriques

Pour $Q$ questions répondables, $\text{rang}_q$ = rang du premier passage correct (même document et page attendue,
ou même code de filière) :

$$
\text{rappel@}k = \frac{1}{|Q|}\sum_{q}\mathbb{1}[\text{rang}_q \le k],\qquad
\text{MRR} = \frac{1}{|Q|}\sum_{q}\frac{\mathbb{1}[\text{rang}_q \le k]}{\text{rang}_q}
$$

**RRF** (testé et rejeté, `construire_rag.chercher`) : pour les voies $V$ (dense, clairsemée, plein texte) et le rang
$\text{rang}_v(p)$ compté à partir de 0,

$$
\text{RRF}(p) = \sum_{v \in V} \frac{1}{60 + \text{rang}_v(p) + 1}
$$

## Schéma

```mermaid
flowchart TB
    subgraph IDX["Indexation hors ligne : tawjih-data"]
        A["PDF officiels et transcriptions"] --> B["decouper : blocs, 900 caracteres, titre"]
        C["Fiches SQL et expansion fr"] --> B
        D["Pages universites"] --> B
        B --> E["dedoublonnage texte normalise"]
        E --> F["BGE-M3 : dense 1024 et clairseme"]
        F --> G[("PostgreSQL pgvector : passages")]
    end
    subgraph SRV["Service : tawjih-api rag.chercher_documents"]
        Q["question"] --> R["glossaire puis reecrire"]
        R --> Y{"annee hors corpus ?"}
        Y -->|oui| AB["abstention annee_hors_corpus"]
        Y -->|non| DN["_dense : cosinus, top 5"]
        G --> DN
        DN --> Z{"score dense s1"}
        Z -->|"s1 >= 0,54"| OK["suffisant"]
        Z -->|"s1 <= 0,46"| KO["preuve insuffisante"]
        Z -->|"zone de doute"| RC["reclasseur BGE sur 5"]
        RC -->|"logit >= -4"| OK
        RC -->|"logit < -4"| KO
        OK --> CI["3 citations : document, page, sous-chaine exacte"]
    end
```

## Pipeline d'exécution

1. Hors ligne : `charger_base.py` (référentiel SQL), puis `construire_rag.py passages` (`pages_pdf`,
   `fiches_filieres`, `pages_universites`, `decouper`, dédoublonnage) et `construire_rag.py indexer`
   (`Encodeur.encoder`, réutilisation des vecteurs d'un texte inchangé, `TRUNCATE` puis `INSERT`).
2. En ligne, `outils.chercher_documents(EntreeDocuments)` appelle `rag.chercher_documents(question, etat)` ; toute
   exception (base ou modèle indisponible) devient `recherche_indisponible:<type>`.
3. `reecrire` → `glossaire` puis contexte du dialogue.
4. `annee_demandee` : abstention immédiate hors corpus.
5. `_dense` : `encoder(requete)` puis requête SQL `ORDER BY dense <=> v LIMIT 5`.
6. Décision `dense_haut` / `dense_bas` ou `reclasser` (chargement paresseux `_reclasseur`, verrou `_verrou`).
7. `extrait` pour chaque citation retenue ; `Recherche` rendue (`requete`, `passages`, `suffisant`, `raison`,
   `citations`, `reclasse`, `ms`).

## Exemples entrée / sortie

Exécutés le 6 décembre 2026 sur la base locale (127.0.0.1:5433), `TAWJIH_LLM_DANS_API=0`, questions fictives.

**Réécriture** (sans base) :

```text
glossaire("comment marche le bonus géographique ?")
  → "comment marche le bonus géographique ? (التنفيل الجغرافي)"
reecrire("w fi Sousse ?", {"sujets_vises": ["informatique"], "ville": "Sousse"})
  → "w fi Sousse ? — contexte : Informatique"
reecrire("et les conditions ?", {"codes": ["34701"]})
  → "et les conditions ? — contexte : الصيدلة (34701, كلية الصيدلة بالمنستير)"
```

**« comment marche le bonus géographique ? »** → `suffisant=True`, `raison=dense_haut`, pas de reclassement,
4 195 ms (premier appel, chargement du modèle compris).

```text
P guide2026.pdf p.20  dense 0.595  « 3.3 التنفيل الجغرافي »
P guide2026.pdf p.67  dense 0.5497 ; p.67 0.5439 ; p.68 0.5349 ; p.20 0.5233
C guide2026.pdf p.20  sous-chaîne exacte : oui  « # 3.3 التنفيل الجغرافي / هو نسبة 7% تضاف لمجموع نقاطك … »
C guide2026.pdf p.67  sous-chaîne exacte : oui  (liste des filières avec bonus)
```

**« comment faire une réorientation ? »** → requête `… (إعادة التوجيه)`, `dense_haut` (0,6258), 739 ms ;
citations `guide_bm_tp_2026.pdf` p. 34 et p. 32, `guide2026.pdf` p. 43, toutes sous-chaînes exactes.

**« kifech nsajel fil fac ba3d el orientation ? »** → requête `… (التسجيل الجامعي)` ; meilleur dense 0,4837
(zone de doute) → reclassement : les 5 candidats sont des **fiches filières** (logits −8,57 à −8,92) →
`reclasseur:preuve_insuffisante`, aucune citation. Abstention correcte, réponse manquante (voir Limites).

**« combien gagne un ingénieur informaticien par mois ? »** → dense 0,4601, reclasseur −9,81 →
`preuve_insuffisante` ; dans l'agent, gabarit hors guide (voir 04, exemple 5).

**« quel était le calendrier d'orientation 2019 ? »** → `annee_hors_corpus:2019`, 0 ms, sans base.

**« quel était le dernier orienté en 2024 en médecine à Sfax ? »** → `raison=dense_bas:preuve_insuffisante`, 3,7 s :
le filtre `sd_par_%` ne trouve rien, la recherche relancée sans filtre ramène des pages du guide TP (p. 118–121) sous
le seuil de preuve, donc abstention. Avant le correctif du 6 décembre (commit `bc28ca5`), la réponse était
`aucun_passage` pour toute question citant 2023–2025.

## Choix technologiques et justification

- **BGE-M3** : encodeur multilingue (arabe, français, anglais) sur CPU, poids locaux (`local_files_only=True`) :
  aucune question envoyée à l'extérieur. Meilleure voie mesurée en P1 (dense 83 % de rappel@5, DEV).
- **pgvector** dans la même base PostgreSQL que le référentiel : provenance (`document_id`, `page`) jointe en SQL,
  un seul service à opérer.
- **Reclasseur conditionnel** : le reclasseur gagne du rappel mais coûte cher sur CPU ; on ne le lance que dans la
  zone de doute (contrainte de réglage : reclassement ≤ 30 % des questions, abstention correcte ≥ 80 %).
- **Glossaire déterministe** plutôt qu'une réécriture LLM : aucune donnée envoyée, aucun coût, effet mesurable.
- **Abstention explicite** plutôt qu'une réponse « au plus proche » : une question hors guide ne reçoit pas une
  liste de filières à côté.

## Alternatives envisagées

| alternative | rappel@5 (dev) | décision |
|---|---|---|
| clairsemé (poids lexicaux BGE-M3) | 41 % | ÉCHEC |
| plein texte PostgreSQL | 35 % | ÉCHEC |
| hybride RRF (dense + clairsemé + plein texte) | 59 % (contre 83 % en dense) | ÉCHEC : signaux lexicaux d'une langue à l'autre qui ne se recouvrent pas, la fusion dilue le bon passage dense |
| dense + reclasseur toujours, top-10 | 90 %, MRR 0,79, p95 9,9 s (CPU) | rejeté pour la latence |
| reclasseur quantifié int8 | même premier passage que fp32 dans 16 cas sur 20 | non activé |
| baisser seulement le seuil (bonus géographique) | sans effet sur le dev | rejeté au profit du glossaire |

## Références au code

- [rag/\_\_init\_\_.py](../../tawjih-api/src/tawjih/rag/__init__.py) : `MODELE`, `RECLASSEUR`, `SEUILS`,
  `ANNEES_CORPUS`, `ANNEES_SEUILS`, `Passage`, `Citation`, `Recherche`, `url_pg`, `_encodeur`, `_reclasseur`,
  `encoder`, `reclasser`, `GLOSSAIRE`, `glossaire`, `reecrire`, `annee_demandee`, `_dense`, `extrait`,
  `chercher_documents`.
- [construire_rag.py](../../tawjih-data/scripts/construire_rag.py) : `normaliser`, `langue`, `decouper`,
  `pages_pdf`, `fin_texte_mission`, `expansion`, `fiches_filieres`, `pages_universites`, `phase_passages`,
  `Encodeur`, `Reclasseur`, `phase_indexer`, `chercher` (RRF), `phase_evaluer`.
- [01_schema.sql](../../tawjih-data/sql/01_schema.sql) : tables `documents`, `passages`, index HNSW et GIN.
- [outils.py](../../tawjih-api/src/tawjih/agent/outils.py) : `chercher_documents`.
- [tawjih_eval/rag.py](../../tawjih-eval/src/tawjih_eval/rag.py) : `cache`, `regler`, `latence`, `mesurer`,
  `diagnostic`.

## Résultats expérimentaux

Sources : `docs/rapport-experiences.md` § 3, `tawjih-eval/README.md` (P1, P5, « RAG : où se perd le rappel »).

| configuration | rappel@5 | MRR | p95 | étiquette |
|---|---|---|---|---|
| dense BGE-M3 | 83 % | 0,72 | 0,97 s | DEV |
| hybride RRF | 59 % | — | — | DEV, ÉCHEC |
| dense + reclasseur top-10, toujours | 90 % | 0,79 | 9,9 s (CPU) | DEV |
| dense + reclasseur conditionnel (servi) | 82 % | — | 3,1 s | DEV |

| servi, seuils réglés | rappel@5 | abstention correcte | citations valides | part reclassée | étiquette |
|---|---|---|---|---|---|
| réglé (simulé, dev) | 82 % | 86 % | — | 22 % | DEV |
| dev, de bout en bout (115) | 79 %¹ | 86 % (14 questions) | 264/264 | 23 % | DEV |
| **test (75), une passe au jalon P6** | **66 %** | **73 %** (11 questions) | **168/168** | 24 % | **TEST** |
| avec glossaire (dev) | 79,2 % → **81,2 %** | 85,7 % inchangée | 273/273 | — | DEV, NON TESTÉ en test |

¹ Mesure faite avant le glossaire. Elle n'existe plus en fichier : `tawjih-eval/resultats/p5/mesure-dev.json` contient désormais la mesure avec glossaire (81,2 %, citations 273/273). Le test a été mesuré lui aussi avant le glossaire : la comparaison 79 % / 66 % se fait donc à chaîne égale.

- Cible rappel@5 ≥ 90 % : **ÉCHEC** (66 % en test ; chute de 13 points dev → test : des seuils réglés sur 101
  questions généralisent mal). Abstention ≥ 80 % en test : non atteinte (73 %, sur 11 questions seulement).
- Latence (CPU, 20 questions) : dense seul p50 1,30 s / p95 1,67 s (cible 1,5 s manquée de peu) ; + reclasseur
  5 candidats p50 1,96 s / p95 3,06 s ; de bout en bout sur le test p50 0,86 s, p95 3,3 s.
- Diagnostic (dev seulement) : 80 questions avec la bonne source dans le top-5 servi, 11 classées 6 à 20 en dense,
  6 classées 21 à 300, 3 introuvables, 1 perdue par le filtre d'année, **0** absente de l'index. Rappel dense @5 82 %,
  @10 90 %, @50 91 %, @300 96 %. Les fiches filières prennent 61 des 235 places du top-5 des questions de procédure.

## Limites

- **Tableaux de seuils non indexés** : `construire_rag.py` n'indexe aucun passage `sd_par_%`. Jusqu'au 6 décembre,
  toute question citant 2023–2025 rendait `aucun_passage` ; la recherche est maintenant relancée sans filtre
  (test `test_annee_des_seuils_ne_vide_pas_la_recherche`). Ce correctif est postérieur à la mesure TEST du RAG
  (66 %) et n'a pas été mesuré sur le dev RAG.
- **Encombrement par les fiches** : en arabizi, les 723 fiches reprennent le dessus sur les pages de procédure
  (« kifech nsajel… » ci-dessus) ; piste non testée : filtrer par `genre`.
- Profondeur de recherche de 5 candidats seulement : une bonne source classée 6e ne peut pas être remontée par le
  reclasseur.
- Le découpage ne coupe pas un bloc sans ligne vide : les pages universitaires font en moyenne ~10 000 caractères
  par passage (base locale), au-delà de la troncature de 512 jetons de l'encodeur.
- Transcriptions vision des guides arabes (86 pages : 80 de `guide2026.pdf`, 6 de `guideBE26.pdf` ; la docstring de
  `construire_rag.py` dit encore « 33 pages ») : contrôlées partiellement (`verifier_transcriptions.py`), relecture humaine
  à faire.
- Seuils réglés sur 101 questions de dev : la chute en test (66 %) montre leur fragilité ; le glossaire n'a pas été
  mesuré en test.
- HNSW est approché et le filtre SQL s'applique pendant le parcours de l'index : avec un filtre très sélectif, des
  résultats peuvent manquer (comportement standard de pgvector, non mesuré ici).
