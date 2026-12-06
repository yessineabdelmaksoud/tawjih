# 10 — Données et méthodologie d'évaluation

> Données : [`tawjih-data/`](../../tawjih-data/) ([README](../../tawjih-data/README.md), `scripts/`, `sql/`).
> Évaluation : [`tawjih-eval/`](../../tawjih-eval/) ([README](../../tawjih-eval/README.md),
> `src/tawjih_eval/`), rapport consolidé [`docs/rapport-experiences.md`](../rapport-experiences.md).
> Ce document décrit les mécanismes ; il ne reproduit aucun cas d'évaluation. Le fichier des cas scellés et
> `tawjih-data/data/interim/` n'ont pas été ouverts pour l'écrire.

## Problème scientifique

**Données.** Les sources officielles (guide d'orientation 2026, guide de capacité, tableaux des derniers orientés
2023–2025) sont des PDF, dont une partie à police cassée ; les questions réelles d'élèves n'existent que sur des
forums publics (Reddit), avec des enjeux de vie privée ; certaines classes (détresse) ne doivent jamais venir de
messages réels.

**Évaluation.** Le projet n'a ni utilisateurs mesurés, ni grand jeu annoté par des humains. Il faut donc éviter trois
pièges : (1) mesurer sur des données qui ont servi au réglage (surapprentissage), (2) présenter des annotations
produites par un LLM comme humaines, (3) arrondir les résultats à l'avantage du système. La méthodologie impose des
étiquettes (DEV, TEST, ÉCHEC, NON CONCLUANT, NON TESTÉ), des intervalles de confiance et un test final scellé à
passages comptés.

## Algorithme et fondements

### A. Pipeline de données (`tawjih-data`)

| étape | script | produit | volumes (README tawjih-data) |
|---|---|---|---|
| collecte des PDF officiels | `collecter_orientation.py` (pause 1,5 s entre requêtes, `manifeste.json`) | `data/raw/orientation.tn/` | 13 PDF |
| extraction du catalogue (guide de capacité) | `extraire_guide.py` (PyMuPDF, cellules fusionnées reportées, y compris d'une page à l'autre) | `catalogue_2026.csv` : une ligne par (code, type de bac) | 3 276 lignes, **723 filières**, 188 établissements |
| historique des derniers orientés | `extraire_scores.py` | `scores_2023_2025.csv` | 8 388 scores |
| règles de calcul | transcription manuelle | `clean/regles_2026.json` (FG, T, bonus, exemples officiels) | à relire par une 2ᵉ personne |
| transcriptions contrôlées | `verifier_transcriptions.py` : pages lues sur l'image comparées au catalogue, aux règles et à la couche texte du PDF (dont les chiffres restent lisibles) | `verification_transcriptions.json` | 121 éléments confirmés, 3 écarts |
| gouvernorats et bonus | `gouvernorats.py` : ville lue dans le nom officiel de l'établissement via une table ville → gouvernorat écrite à la main ; codes nationaux exclus du bonus (guide p. 68) | `etablissements_gouvernorats.csv`, `bonus_geographique.json` | 184/188 localisés ; 160 filières sans bonus |
| base | `charger_base.py` (idempotent) | PostgreSQL + pgvector | 723 filières, 3 276 offres, 8 388 seuils |
| contrôles | `valider.py` | score 2025 du guide = historique ; bornes 40–240 ; formules commençant par `FG` ; exemples officiels p. 19 retrouvés | « Résultat : OK » |
| index RAG | `construire_rag.py` | table `passages` (voir [05](05-rag.md)) | 989 passages en base locale |
| vecteurs de recommandation | `vecteurs_reco.py` | `clean/reco_vecteurs.npz` | voir [07](07-recommandation.md) |

**Reddit** (`collecter_reddit_archive.py`, archive Arctic Shift sans clé ; `collecter_reddit.py` en réserve pour
l'API officielle) : aucun pseudo stocké, seulement une **empreinte salée**
$h = \mathrm{SHA256}(\text{sel} \,\|\, \texttt{:} \,\|\, \text{auteur})[{:}16]$, `None` pour un auteur absent ou
supprimé ; messages supprimés ignorés ; données hors git. `crawler_universites.py` respecte `robots.txt`
(`RobotFileParser.can_fetch`), reste sur le domaine de départ et espace ses requêtes. Le tri « orientation ou pas »
est fait par LLM (`classer_reddit.py`, sortie JSON contrainte ; seuls titre, flair et texte partent à l'API, jamais
l'empreinte) ; les posts de détresse signalés sont mis à part et exclus.

**Classes synthétiques** (`assembler_nlu.py`) : les classes rares (détresse, salutation, hors sujet, inconnue,
calcul de score, découverte) et la darja en écriture arabe sont écrites de toutes pièces ; tout message réécrit
depuis un vrai post et étiqueté détresse est écarté : la classe détresse est **entièrement synthétique**. Contrôles :
pas de lien ni de pseudo, pas de doublon, aucun message identique à un cas d'évaluation. Découpe temporelle : posts
2020–2025 pour l'entraînement, 2026 pour l'évaluation (dev2).

### B. Méthodologie d'évaluation (`tawjih-eval`)

**Jeux et rôles** (rapport § 0) :

| jeu | taille | origine | rôle |
|---|---|---|---|
| `dev` | 262 | 200 synthétiques + 62 Reddit réécrits | réglage (contaminé : règles écrites en le lisant) |
| `dev2` | 149 | vraies questions Reddit 2026, réécrites et anonymisées par 3 annotateurs LLM | ancien test (v1 à v4), devenu jeu de réglage |
| `dev v2` | 160 | schéma v2, annotation assistée par LLM | réglage de la NLU v5 ; jamais relu par un humain |
| test final scellé | 354 | annotation double assistée par LLM (`double_llm_assistee`) | mesure, une passe par (jalon, système) |
| tâches agent | 40 dev + 40 test | gabarits (graines 2026 et 7) | dev et test **partagent les gabarits** |
| profils reco | 30 réglage + 50 test | synthétiques ; 2 824 jugements assistés par LLM | réglage / mesure |
| questions RAG | 115 dev + 75 test | rédaction assistée par LLM, vérifiée sur les pages du guide | test passé une fois (P6) |

**Test final scellé** (`final.py`). Le fichier des cas vit hors du dépôt (`TAWJIH_TEST_FINAL`, par défaut sous
`tawjih-data/data/interim/test-final/`, ignoré par git). Le dépôt ne garde que :

- `test-final.sceau.json` : `sha256` du fichier, `nb_cas`, date, répartitions (langue, origine, annotation,
  version de schéma), jalons autorisés ;
- `test-final.registre.jsonl` : une ligne par passage (date, jalon, système, mode, `sha256`, réglages LLM — noms de
  modèles seulement —, machine, mesures agrégées) et les rescellements (ancien et nouveau `sha256`, motif).

Règles appliquées par le code : `sceller` refuse un second scellement sans `--remplacer --motif` (motif consigné) ;
tous les cas doivent avoir `split = "test"` ; `passer` vérifie l'empreinte ($\mathrm{SHA256}(\text{fichier}) =$
`sceau.sha256`, sinon « Rien ne passe »), n'accepte que les jalons `P3`, `P6`, `P7`, refuse un second passage du
même (jalon, système), n'affiche que des mesures agrégées (aucun détail par cas) et écrit les prédictions à côté du
fichier des cas, hors du dépôt.

**Intervalles de confiance** (`stats.bootstrap`) : bootstrap percentile, rééchantillonnage des cas avec remise,
graine 2026 ; IC 95 % = quantiles 2,5 % et 97,5 % des $B$ statistiques rééchantillonnées. Comparaison de deux
systèmes : bootstrap **apparié** sur les mêmes cas (`apparie.ecarts`, `reco.noter`, `agent`) : on rééchantillonne
les indices de cas et on calcule la différence des deux systèmes sur le même tirage. Un écart dont l'IC contient 0
est **NON CONCLUANT**. Autres statistiques : macro-F1 (moyenne des F1 par classe attendue), F1 micro de slots,
κ de Cohen entre annotateurs, quantiles de latence.

**Parité** (`parite.py`) : la question posée par `/api/chat` est comparée à celle de la politique NLU
(`tawjih.nlu.politique`) et à l'annotation, cas par cas, avec IC.

**Banc de tâches de l'agent** (`agent.py`) : 6 familles de tâches composées ; une tâche réussit si **tous** ses faits
attendus, calculés directement par le moteur, se retrouvent dans ce que l'élève voit (blocs développés comme le
front) ; ablation par passe unique déterministe ; les cas à une seule demande du dev v2 doivent passer par la voie
simple.

**Banc RAG** (`rag.py`) : `cache` (dense top-20 + reclasseur), `regler` (seuils sous contraintes : abstention
correcte ≥ 80 %, reclassement ≤ 30 %), `latence`, `mesurer --split test` (aux jalons seulement), `diagnostic`
(dev seulement) ; citation valide = extrait retrouvé tel quel dans le passage de cette page, en base.

**Recommandation** (`reco.py`) : pool des top-10 de 5 systèmes, jugements 0–3, NDCG@10 condensé, violations de
contraintes (voir [07](07-recommandation.md)).

**Données assistées par LLM et données humaines.** Le champ `annotation` de chaque cas dit qui a fixé l'attendu
(`llm_assistee`, `double_llm_assistee`, `humaine`, `double_humaine`, vide = non renseigné). Aucune donnée produite
ou annotée par un LLM n'est présentée comme humaine. Les données assistées par LLM : dev2 (réécriture et
annotation), dev v2, test scellé, jugements de recommandation, questions RAG, réécriture des messages
d'entraînement.

**Évaluation humaine.** Protocole de clarté P7 : [`humain/PROTOCOLE_clarte.md`](../../tawjih-eval/humain/PROTOCOLE_clarte.md),
fiche à l'aveugle `humain/fiche-clarte.csv` et clé `humain/cle-clarte.json` (à ne pas montrer aux évaluateurs).
Le kit d'évaluation humaine [`tawjih-eval/humain/kit-evaluation/`](../../tawjih-eval/humain/kit-evaluation/) était
**en cours d'écriture** au moment de la rédaction (voir son
[README](../../tawjih-eval/humain/kit-evaluation/README.md)). D'après ce README : trois études — A, annotation NLU
indépendante (accord inter-annotateurs κ de Cohen / α de Krippendorff, puis exactitude contre le consensus
humain) ; B, pertinence des recommandations (NDCG@10 sur jugements humains 0–3) ; C, qualité des réponses générées
(rubriques 1–5, IC 95 % bootstrap) — sur des conversations et profils **inventés pour le kit**, sans reprise des cas
d'évaluation ; les étiquettes attendues sont une proposition de l'équipe rédigée avec l'aide d'un LLM, la référence
sera le consensus humain. **État déclaré : prêt, non encore passé par des humains.**

## Schéma

```mermaid
flowchart TB
    subgraph D["tawjih-data"]
        PDF["PDF officiels orientation.tn"] --> EX["extraire_guide, extraire_scores"]
        PDF --> TR["transcriptions vision"] --> VT["verifier_transcriptions"]
        EX --> GV["gouvernorats : ville vers gouvernorat, liste p. 68"]
        EX --> DB[("PostgreSQL : filieres, offres, seuils")]
        GV --> DB
        VT --> RAG["construire_rag : passages"]
        DB --> RAG
        RD["Reddit : empreinte salee"] --> CL["classer_reddit : LLM, detresse exclue"]
        CL --> NLU["assembler_nlu : 2020-2025 + synthetiques"]
    end
    subgraph E["tawjih-eval"]
        DEV["dev, dev2, dev v2 : reglage"] --> MES["noter, benchmark, parite"]
        SC["cas scelles hors depot"] --> VS{"sha256 = sceau ?"}
        VS -->|non| STOP["rien ne passe"]
        VS -->|oui| JL{"jalon P3, P6, P7 et premier passage ?"}
        JL -->|oui| PASS["passer : mesures agregees"] --> REG["registre.jsonl"]
        JL -->|non| STOP
        MES --> BS["bootstrap IC 95 %, apparie"]
    end
```

## Pipeline d'exécution

1. Données : `collecter_orientation.py` → `extraire_guide.py`, `extraire_scores.py` → `valider.py` →
   `verifier_transcriptions.py`, `gouvernorats.py` → `charger_base.py` → `construire_rag.py passages|indexer` →
   `vecteurs_reco.py`.
2. NLU : `collecter_reddit_archive.py posts|filtre|commentaires` (`empreinte`) → `classer_reddit.py` →
   `assembler_nlu.py`.
3. Réglage sur dev / dev2 / dev v2 : `tawjih-eval predire`, `noter`, `benchmark executer|rapport`, `parite`.
4. Bancs : `tawjih-eval agent taches|mesurer|redaction`, `rag cache|regler|latence|diagnostic`,
   `reco profils|pool|regler|noter`.
5. Test scellé : `final sceller` (une fois) → `final statut` → `final passer --jalon … --systeme … --mode …`
   (`verifier_sceau`, `predire`, `noter.resumer`, écriture au registre).
6. Rapport consolidé : `docs/rapport-experiences.md`, étiquettes DEV / TEST / ÉCHEC / NON CONCLUANT / NON TESTÉ.

## Exemples entrée / sortie

**Empreinte salée** (`collecter_reddit_archive.empreinte`, auteurs fictifs) :

```text
empreinte('utilisateur_fictif', 'sel-A') → 5512d0ec568a5f1c
empreinte('utilisateur_fictif', 'sel-B') → 1ce4b02c3f4c43b7     (autre sel : autre empreinte)
empreinte(None, 'sel-A') → None ; empreinte('[deleted]', 'sel-A') → None
```

**Mécanique du sceau**, rejouée sur un fichier **temporaire fictif** d'un seul cas écrit pour la démonstration
(`TAWJIH_TEST_FINAL`, `SCEAU` et `REGISTRE` redirigés vers le scratchpad ; le vrai test scellé n'est pas touché) :

```text
final sceller                     → « Scellé : 1 cas, sha256 abb4343044485e95… »  (code 0)
final sceller --remplacer         → « --remplacer demande un --motif (consigné dans le registre). »  (code 1)
final passer --jalon P2 …         → « Jalon P2 refusé : le test final se mesure seulement aux jalons P3, P6, P7. »
final passer --jalon P3 --systeme "regles demo" --mode regles
                                  → « Test final · P3 · regles demo · 1 cas (inscrit au registre) » + mesures agrégées
même commande                     → « « regles demo » est déjà passé au jalon P3. Un passage par (jalon, système). »
cas ajouté au fichier, jalon P6   → « L'empreinte du test final ne correspond plus au sceau : le fichier a changé.
                                     Rien ne passe. »
registre : [{'jalon': 'P3', 'systeme': 'regles demo', 'mode': 'regles'}]
```

Les mêmes règles sont couvertes par `tawjih-eval/tests/test_p1.py` (8 tests passés le 6 décembre 2026).

**Bootstrap et NDCG condensé** (valeurs jouets) :

```text
stats.bootstrap([1]*30 + [0]*10, moyenne)            → (0.6, 0.875)   moyenne 0,75
reco.ndcg(["A", "X", "B", "C"], {"A": 3, "B": 0, "C": 2}) → 0.9558    (X non jugé, retiré avant le calcul)
```

## Choix technologiques et justification

- **Scellé par empreinte + registre versionné** : vérifiable a posteriori (qui a passé quoi, quand, avec quel
  modèle) sans publier les cas ; un fichier modifié bloque toute mesure.
- **Une passe par (jalon, système)** : empêche de régler sur le test en le repassant.
- **Bootstrap percentile apparié** : pas d'hypothèse de normalité ; l'appariement retire la variance due aux cas.
- **Étiquettes obligatoires** : un chiffre de réglage ne peut pas être lu comme une généralisation.
- **Synthétique pour la détresse** : aucune souffrance réelle n'entre dans les données.
- **Empreinte salée** plutôt que pseudonyme : déduplication par auteur possible sans identifier personne.

## Alternatives envisagées

| alternative | raison du rejet |
|---|---|
| garder dev2 comme test final | il a servi deux fois (v3, v4) : il ne peut plus servir de test indépendant (README) |
| relire les erreurs du test pour corriger | rendrait le test optimiste ; l'écart dev / dev2 des règles (97 % → 40 % d'intention) montre l'effet |
| annotation humaine complète dès le départ | non disponible ; remplacée par une annotation assistée par LLM, déclarée comme telle, avec relecture humaine planifiée |
| messages de détresse réels (Reddit) | exclus par principe ; classe détresse synthétique |
| test scellé repassé à chaque changement | interdit par le registre ; une seule passe de la NLU finalisée, décidée par le responsable (P7, 6 déc.) |

## Références au code

- [final.py](../../tawjih-eval/src/tawjih_eval/final.py) : `JALONS`, `SCEAU`, `REGISTRE`, `chemin_cas`,
  `empreinte`, `passages`, `verifier_sceau`, `sceller`, `statut`, `passer`.
- [stats.py](../../tawjih-eval/src/tawjih_eval/stats.py) : `bootstrap`, `macro_f1`, `f1_ensembles`, `quantile`,
  `kappa` ; [apparie.py](../../tawjih-eval/src/tawjih_eval/apparie.py) : `ecarts`.
- [parite.py](../../tawjih-eval/src/tawjih_eval/parite.py), [agent.py](../../tawjih-eval/src/tawjih_eval/agent.py),
  [rag.py](../../tawjih-eval/src/tawjih_eval/rag.py), [reco.py](../../tawjih-eval/src/tawjih_eval/reco.py),
  [noter.py](../../tawjih-eval/src/tawjih_eval/noter.py), [schema.py](../../tawjih-eval/src/tawjih_eval/schema.py).
- Données : [collecter_orientation.py](../../tawjih-data/scripts/collecter_orientation.py),
  [extraire_guide.py](../../tawjih-data/scripts/extraire_guide.py),
  [extraire_scores.py](../../tawjih-data/scripts/extraire_scores.py),
  [verifier_transcriptions.py](../../tawjih-data/scripts/verifier_transcriptions.py),
  [gouvernorats.py](../../tawjih-data/scripts/gouvernorats.py),
  [charger_base.py](../../tawjih-data/scripts/charger_base.py), [valider.py](../../tawjih-data/scripts/valider.py),
  [collecter_reddit_archive.py](../../tawjih-data/scripts/collecter_reddit_archive.py) (`empreinte`),
  [crawler_universites.py](../../tawjih-data/scripts/crawler_universites.py),
  [classer_reddit.py](../../tawjih-data/scripts/classer_reddit.py),
  [assembler_nlu.py](../../tawjih-data/scripts/assembler_nlu.py).

## Résultats expérimentaux

Sources : `docs/rapport-experiences.md`, `tawjih-eval/README.md`, `tawjih-eval/resultats/p4/rapport.md`.
Synthèse (rapport § 7) ; le détail est dans les documents 01 à 08.

| expérience | résultat principal | étiquette |
|---|---|---|
| règles vs TF-IDF | 40 % vs 62 % d'intention (dev2) | DEV |
| classique vs transformer | 62 % vs 68 % (BGE affiné), ×70 de latence | NON CONCLUANT |
| LLM seul vs cascade | 83 % vs 78 % ; 100 % vs 37 % d'appels | DEV (dev2) ; cascade v4 TEST 78 % à l'époque |
| NLU v5, test scellé P3 (voie rapide, une passe) | intention 61 % [56–66], question 75 % [70–79], exact 30 % [25–35] | TEST |
| NLU finalisée, test scellé P7 (démo, une passe) | intention 60 % [55–66], exact 31 % [26–36], multi 3 %, F1 ambiguïté 0,20, détresse 11/15 · 5 fausses alertes | TEST, jeu déjà utilisé |
| dense vs hybride | 83 % vs 59 % | DEV, hybride ÉCHEC |
| RAG servi | 79 % dev (81 % avec glossaire), **66 % test** (avant glossaire) | TEST |
| passe unique vs graphe | 30 % vs 100 % (tâches à gabarits partagés) | TEST, portée limitée |
| recommandation | +0,043 [−0,005 ; +0,096] sur l'alignement | NON CONCLUANT |
| rédaction LLM | 0 nombre non justifié ; avec contrôle de rôle, 8/37 brouillons servis (22 refusés) | DEV, NON CONCLUANT sur la qualité |

État du scellé : **deux passes** (P3, NLU v5 voie rapide ; P7, NLU finalisée de la démo, provenance consignée avant
la passe dans `resultats/test-final/finalisation-provenance.json`) ; la passe P3 voie LLM n'a pas eu lieu (quota) :
**NON TESTÉ**. Données
d'entraînement : 1 957 messages (dont classes rares synthétiques).

## Limites

- **Le test scellé est assisté par LLM** et a déjà servi deux fois : une évaluation finale indépendante demande un
  nouveau jeu annoté par des humains, jamais vu par l'équipe (rapport § 8).
- Les désaccords d'annotation du scellé attendent une relecture humaine ; dev v2 n'a jamais été relu.
- Banc d'agent : dev et test partagent les gabarits ; le 100 % ne mesure pas la généralisation.
- Petits effectifs : 27 détresses au total (toutes de dev) ; abstention RAG mesurée sur 14 (dev) et 11 (test)
  questions.
- Transcriptions vision et coefficients FG : relecture humaine incomplète.
- `collecter_orientation.py` ne lisait pas `robots.txt` (seul `crawler_universites.py` le faisait), alors que le
  README de tawjih-data énonce la règle pour toute la collecte. Corrigé le 6 décembre (commit `a5d50f0`) : chaque page
  et chaque PDF passe par `RobotFileParser`. Les fichiers déjà collectés l'ont été sans cette vérification.
- Le registre ne lie pas l'interdiction de second passage à l'empreinte : après un rescellement, un (jalon, système)
  déjà passé reste bloqué (comportement prudent, mais à connaître).
- Le kit d'évaluation humaine est prêt mais **aucune étude humaine n'a été passée** : aucun chiffre de ce document
  n'est un résultat humain.
- Le rapport annonce des IC à « 1 000 tirages, 500 pour le macro-F1 » ; dans le code, `stats.bootstrap` et
  `apparie.ecarts` tirent par défaut `n = 2000` (500 pour le macro-F1 apparié).
