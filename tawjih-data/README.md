# tawjih-data

Collecte et nettoyage des données d'orientation universitaire tunisienne pour Tawjih.

## Sources

| Source | Script | Sortie | État |
|---|---|---|---|
| PDF officiels orientation.tn (guides 2026, scores 2023–2026) | `collecter_orientation.py` | `data/raw/orientation.tn/` + `manifeste.json` | 13 PDF collectés |
| Catalogue des filières (guide de capacité, tour principal) | `extraire_guide.py` | `data/interim/catalogue_2026.csv` | 3 276 lignes, 723 codes, 188 établissements |
| Gouvernorat des établissements, filières sans bonus 7 % | `gouvernorats.py` | `data/clean/etablissements_gouvernorats.csv`, `bonus_geographique.json` | 184/188 localisés, 160 filières sans bonus |
| Historique des scores du dernier orienté | `extraire_scores.py` | `data/interim/scores_2023_2025.csv` | 8 388 scores |
| Règles de calcul (FG par section, T, bonus 7 %) | transcrit à la main | `data/clean/regles_2026.json` | à relire par une 2ᵉ personne |
| Reddit, sans clé (archive Arctic Shift) : r/Tunisia, r/TunisiaTech, r/Tunisiajobs depuis 2020 | `collecter_reddit_archive.py` | `data/raw/reddit/<sub>_*.jsonl` (hors git) | collecte en cours |
| Tri des posts Reddit par LLM (orientation ou pas) | `classer_reddit.py` | `data/interim/reddit/<sub>_classes.jsonl`, `_retenus.jsonl` | r/Tunisia : 9 581 posts classés, 2 639 retenus, 31 détresses mises à part |
| Base PostgreSQL + pgvector | `charger_base.py` | tables `documents`, `etablissements`, `filieres`, `offres`, `seuils`, `formules_fg`, `regles` | 723 filières, 3 276 offres, 8 388 seuils |
| Contrôle des pages transcrites | `verifier_transcriptions.py` | `data/interim/rag/verification_transcriptions.json` | 121 éléments confirmés, 3 écarts |
| Index RAG (passages sourcés, BGE-M3, plein texte) | `construire_rag.py` | table `passages` | voir « Base et RAG » |
| Reddit, API officielle (si une app est un jour approuvée) | `collecter_reddit.py` | `data/raw/reddit/*.jsonl` (hors git) | en réserve |
| Sites des universités (`*.rnu.tn`) | `crawler_universites.py` | `data/raw/universites/<domaine>/` | pilote sur uj.rnu.tn |

## Lancer

```bash
uv sync
uv run scripts/collecter_orientation.py        # télécharge les PDF officiels
cd scripts && uv run extraire_guide.py && uv run extraire_scores.py && cd ..
uv run scripts/valider.py                      # doit afficher « Résultat : OK »
```

Reddit sans clé (Reddit n'accepte plus de nouvelles apps en libre-service) :

```bash
uv run scripts/collecter_reddit_archive.py posts --sub Tunisia         # tous les posts depuis 2020 (reprend où il s'arrête)
uv run scripts/collecter_reddit_archive.py filtre --sub Tunisia        # garde ceux qui parlent d'orientation
uv run scripts/collecter_reddit_archive.py commentaires --sub Tunisia  # commentaires des posts retenus
```

Le filtre par mots-clés ratisse large (« bac », « na9ra », « fac » ramènent aussi du hors-sujet : environ 40 % des
posts retenus parlent vraiment d'orientation sur un échantillon de 40). On le garde large pour ne pas perdre de posts et on
fait trancher Claude Haiku, avec une sortie JSON contrainte (catégorie, question d'élève ou non, langue, sujets, section,
résumé). Mettre `ANTHROPIC_API_KEY` dans `.env`, puis :

```bash
uv run scripts/classer_reddit.py essai --sub Tunisia --n 15      # 15 posts tout de suite, pour relire le prompt
uv run scripts/classer_reddit.py soumettre --sub Tunisia         # le reste en Message Batch (-50 %, < 1 h en général)
uv run scripts/classer_reddit.py suivre --sub Tunisia --attendre # récupère les résultats
uv run scripts/classer_reddit.py controle --sub Tunisia          # 80 candidats + 20 rejetés à annoter à la main (CSV)
uv run scripts/classer_reddit.py mesurer --sub Tunisia           # précision / rappel de Haiku et du filtre
uv run scripts/classer_reddit.py exporter --sub Tunisia          # posts orientation + réorientation
```

Catégories : `orientation_post_bac`, `reorientation`, `etudes_etranger`, `debouches_metiers`, `bac_examen`,
`vie_etudiante`, `hors_sujet`. Seuls titre, flair et texte partent à l'API (jamais l'empreinte d'auteur). Coût estimé
pour ~5 700 posts : de l'ordre de 1 $ en lot. L'annotation de contrôle est à l'aveugle : le CSV ne montre pas l'avis de Haiku.

Sans clé d'API, le premier passage (5 décembre 2026) a été fait par 8 sous-agents Claude Haiku dans Claude Code, avec la
même consigne : `preparer --tranches 8` écrit les tranches et `tranches/consignes.md`, chaque agent écrit
`tranches/<sub>_NN.classes.jsonl`, puis `importer` valide et fusionne. Résultat sur r/Tunisia : 5 884 posts, dont
orientation 1 425, réorientation 243, examen du bac 925, études à l'étranger 737, vie étudiante 598, débouchés 277,
hors sujet 1 679. Second passage le même jour (8 sous-agents, 3 697 posts de 2025-2026) : 971 de plus retenus, 18 détresses
de plus mises à part. Relecture par un LLM de 40 posts tirés au hasard : 38 d'accord sur « orientation ou pas ». Le contrôle
humain (`controle` / `mesurer`) reste à faire. Les posts de détresse signalés par les agents sont listés à part dans
`<sub>_detresse_signales.json`.

Reddit par l'API officielle (seulement avec une app approuvée) : copier `.env.example` en `.env`, créer une app « script » sur
https://www.reddit.com/prefs/apps et remplir les champs, puis :

```bash
uv run scripts/collecter_reddit.py --max-posts 50   # essai
uv run scripts/collecter_reddit.py                  # collecte complète, reprend où elle s'arrête
```

## Contrôles (`valider.py`)

1. Le score 2025 du guide de capacité est identique à celui de l'historique, pour chaque (code, type de bac).
2. Scores entre 40 et 240, capacités entre 0 et 2 000.
3. Toute formule T commence par `FG` ; les illisibles sont listées.
4. Les deux exemples chiffrés du guide officiel (p. 19) sont retrouvés par les formules FG.

## Règles de collecte

- Seulement des documents publics ; les listes nominatives d'élèves sont exclues partout.
- Robots.txt respecté, une requête toutes les 1,5 s.
- Reddit : aucun pseudo stocké (empreinte salée), messages supprimés ignorés, données hors git.
- Toujours citer la source (URL + page) ; le ministère indique « tous droits réservés ».

## Base et RAG (5 décembre 2026)

```bash
docker compose up -d                          # PostgreSQL 16 + pgvector sur 127.0.0.1:5433 (mot de passe : TAWJIH_PG_MDP)
uv run scripts/charger_base.py                # référentiel officiel → tables SQL (idempotent)
uv sync --extra rag                           # torch CPU + transformers (poids BGE-M3 lus dans le cache Hugging Face)
uv run scripts/construire_rag.py passages     # extraction + découpage → data/interim/rag/passages.jsonl
uv run scripts/construire_rag.py indexer      # vecteurs dense + clairsemés → table passages
uv run scripts/construire_rag.py chercher "kifech nekhou mot de passe ?"
uv run scripts/construire_rag.py evaluer      # rappel@5 sur data/clean/questions_rag.jsonl
```

- **Schéma** (`sql/01_schema.sql`) : chaque ligne garde sa source (`document_id`, `page`). `seuils` n'a pas de clé
  étrangère : l'historique garde 73 codes fermés depuis. La vue `v_offres` donne une ligne par (filière, bac) avec le
  dernier seuil connu.
- **Corpus RAG** : le texte de `guide2026.pdf` et `guideBE26.pdf` est illisible à l'extraction (police à encodage
  cassé : la lettre ج y est 3 fois trop fréquente). Leurs 86 pages ont été **transcrites depuis l'image** par des
  sous-agents LLM (`data/interim/rag/transcriptions/`, une ligne de provenance en tête, **à relire par une personne**).
  `guide_bm_tp_2026.pdf` (bac français) s'extrait bien avec PyMuPDF. S'y ajoutent une fiche par filière écrite depuis la
  base (sans seuils ni capacités : ces nombres restent dans les tables), complétée de libellés français (sujet du NLU,
  ville, domaine, université) pour les questions en français ou en arabizi, et les pages pilotes d'uj.rnu.tn.
- **Recherche hybride** : BGE-M3 donne un vecteur dense (1024 d) et des poids lexicaux (vecteur clairsemé) ; PostgreSQL
  ajoute le plein texte (`tsvector`, texte normalisé comme le NLU). Les trois listes sont fusionnées par RRF, filtrées
  par public (`bac_tunisien`, `bac_mission`, `bac_etranger`).

Contrôle de la recherche (`evaluer`, 20 questions en arabizi, darja, français et anglais, cibles connues) :

| Voie | rappel@5 | temps par question (CPU) |
|---|---|---|
| dense (BGE-M3) | 15/20 | 0,6 s |
| lexical (poids BGE-M3) | 8/20 | |
| plein texte | 9/20 | |
| hybride RRF | 14/20 | |
| dense + reclasseur (bge-reranker-v2-m3, 20 candidats) | **20/20** | 9,9 s |
| dense + reclasseur, 10 candidats | 19/20 | 4,6 s |
| hybride + reclasseur, 20 candidats | 17/20 | |

Sans les libellés français des fiches, l'hybride tombait à 9/20. Le reclasseur (cross-encodeur : il lit la question et
le passage ensemble) corrige l'ordre ; il est branché dans `chercher` (`reclasseur=`, `a_reclasser=`). Sur CPU il coûte
5 à 10 s par question : en production, il faut un GPU ou une API de reranking externe. C'est un contrôle de fumée
(cibles choisies en connaissant le corpus), pas une évaluation : 20 questions ne départagent pas 19 et 20.

### Clôture de la partie données (5 décembre 2026)

```bash
uv run scripts/extraire_guide.py              # catalogue (2 coupures de page corrigées, voir plus bas)
uv run scripts/verifier_transcriptions.py     # pages transcrites vs catalogue, règles et chiffres du PDF
uv run scripts/gouvernorats.py                # gouvernorat de chaque établissement + filières sans bonus
uv run scripts/charger_base.py                # recharge la base avec ces colonnes
```

- **Transcriptions contrôlées** : les pages lues sur l'image sont comparées à des sources extraites autrement.
  121 éléments concordent : 100 intitulés de la liste p. 68, 13 formules et scores de la p. 69, les 7 formules FG
  de la p. 18 et un exemple de la p. 28. 3 écarts restent : des intitulés de la liste p. 68 un peu différents de ceux
  du catalogue (codes 529, 534 et 744), probablement dans le guide lui-même. Les chiffres de la couche texte du PDF
  sont lisibles même quand les lettres ne le sont pas : 789 des 920 nombres lus sur l'image s'y retrouvent. Les autres
  viennent d'images ou de tableaux, sur les pages 16, 31, 61, 69 et 80. La relecture humaine se limite donc à ces
  points et au texte suivi des autres pages, qu'aucune autre source ne peut confirmer.
- **Deux erreurs d'extraction corrigées dans `extraire_guide.py`**, toutes deux causées par une cellule fusionnée coupée
  par un saut de page :
  - la filière 82450 (bac sport) avait pour nom le texte de ses conditions ;
  - une ligne de 10360 avait un établissement tronqué, sans université.
  
  `valider.py` passe toujours.
- **Gouvernorats** : la ville est lue dans le nom officiel (« … بصفاقس », « … بقصر هلال ») grâce à une table ville →
  gouvernorat écrite à la main. 184 établissements sur 188 sont localisés. Quatre restent vides (« à vérifier »), car leur
  lieu est à cheval sur deux gouvernorats : Ksar Saïd, Charguia, et deux établissements dont le nom ne cite pas de ville.
  Les 28 « … بتونس » sont marqués « adresse à confirmer », parce que plusieurs campus « de Tunis » sont en Ariana ou à
  Manouba ; deux d'entre eux ont déjà été corrigés à la main.
- **Bonus 7 %** : le code national (3 derniers chiffres du code) identifie la formation. La liste p. 68 exclut
  103 codes nationaux, soit 160 filières.
- **Règle de l'établissement le plus proche** : elle s'applique quand la formation n'existe pas dans le gouvernorat de
  l'élève. Elle n'est **pas calculée**, faute de distances officielles. L'API répond alors « indécidable », sans
  supposer de bonus.

### Données d'entraînement du NLU (5 décembre 2026)

```bash
uv run scripts/assembler_nlu.py          # annotations → data/clean/nlu_entrainement.jsonl
uv run scripts/experience_encodeur.py    # expérience : BGE-M3 gelé contre TF-IDF (uv sync --extra rag)
```

- **Source** : posts r/Tunisia de **2020 à 2025** seulement, puisque le test de `tawjih-eval` vient de 2026. Les posts
  déjà utilisés dans `tawjih-eval` sont exclus, ainsi que ceux qui contiennent de la détresse.
- **Annotation assistée par LLM** : des sous-agents ont réécrit chaque post en message d'élève (sans nom, lien ni
  pseudo) et lui ont donné une intention, selon `annotation_nlu/GUIDE.md`, rangé hors git avec les lots d'entrée et
  de sortie. Ces sous-agents n'ont jamais vu le dev ni le test.
- **Synthétiques** : les classes rares (détresse, salutation, hors sujet, inconnue, calcul de score, découverte) et la
  darja en écriture arabe sont écrites de toutes pièces.
- **Règle de protection** : un message réécrit depuis un vrai post et étiqueté détresse est écarté (112 écartés).
  La classe détresse est entièrement synthétique.
- **Contrôles d'`assembler_nlu.py`** : intention connue ; pas de lien ni de pseudo ; pas de doublon ; aucun message
  identique à un cas d'évaluation (7 écartés).
- **Résultat** : 1 957 messages. Par intention : info_filiere 585, comparaison 429, recommandations 218,
  question_admission 149, détresse 140, calcul_score 112, explorer 104, découverte 82, hors sujet 64, salutation 40,
  inconnue 34.
- **Expérience encodeur**, sur un état antérieur du jeu (1 554 messages) : BGE-M3 gelé avec une régression
  logistique fait mieux que TF-IDF sur le dev de `tawjih-eval`, 63 % contre 49 % d'intention, et à égalité sur la
  validation. Il coûte 228 ms par message sur CPU, contre moins d'une milliseconde pour TF-IDF. Il n'est pas encore
  dans la cascade.

### Données ajoutées pour les phases P1 à P5 (5 décembre 2026)

| Fichier | Produit par | Sert à |
|---|---|---|
| `data/clean/questions_rag_v2.jsonl` | rédaction assistée par LLM, vérifiée sur les pages du guide | P1 et P5 : 190 questions sur le guide (dev : 101 avec réponse, 14 sans ; test : 64 et 11). Chaque question avec réponse donne le document et les pages, ou le code de filière, qui la justifient. Les questions sans réponse portent sur une année absente ou un sujet hors guide |
| `data/clean/reco_vecteurs.npz` | `scripts/vecteurs_reco.py` | P4 : vecteurs BGE-M3 (fp16) des 723 intitulés de filières, des 58 sujets et des 8 catégories d'intérêt, calculés une fois. Le moteur de recommandation ne charge donc aucun modèle |
| `data/interim/test-final/cas.jsonl` | `scripts/preparer_test_final.py` | test final scellé (354 cas, sceau sha256 vérifié par `tawjih-eval final`), marqué `double_llm_assistee`. **Ne pas lire, ne pas montrer aux annotateurs.** La correspondance cas → identifiant Reddit reste dans `data/interim/` (ignoré par git) |

```bash
uv run scripts/vecteurs_reco.py   # ≈ 1 min sur CPU, à relancer si le catalogue ou sujets.json change
```

Le petit nombre de questions sans réponse (14 en dev) rend la mesure d'abstention bruitée : l'IC est publié avec elle
(voir `tawjih-eval/README.md`, P5).
