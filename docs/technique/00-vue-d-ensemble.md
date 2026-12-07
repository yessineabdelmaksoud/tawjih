# 00 — Vue d'ensemble du système implémenté

État du code au 6 décembre 2026. Ce dossier `technique/` décrit **le code tel qu'il est**. Le document
[`../tawjih-architecture.html`](../tawjih-architecture.html) est une proposition d'architecture antérieure : là où les
deux diffèrent, c'est le code (et donc ce dossier) qui fait foi.

Tawjih aide un bachelier tunisien à s'orienter après le bac : comprendre un message en darja (écriture arabe ou
arabizi), français ou anglais, calculer un score d'orientation (FG, score T) avec les formules officielles du guide
2026, le comparer aux scores du dernier orienté 2023–2025, chercher dans le guide, recommander des filières, et se
souvenir du profil de l'élève d'une conversation à l'autre.

---

## Problème scientifique

Le système doit transformer un message court, bruité et multilingue (darja en écriture arabe, arabizi avec chiffres-
lettres `3 7 9 5 2`, français, anglais, souvent mélangés) en une réponse **dont chaque nombre est exact et traçable**.
Trois sous-problèmes se superposent :

1. **Compréhension** (NLU) : intention(s), entités (section du bac, notes, codes de filière, sujets, villes,
   établissements), références au contexte (« el thenya »), ambiguïtés (« 140 » : FG ou score T ?), avec peu de données
   annotées et sans pouvoir envoyer les messages d'élèves à un fournisseur externe non validé.
2. **Ancrage** : aucun nombre (score, seuil) ne doit venir d'un modèle de langage. Les calculs sont déterministes
   (moteur de formules), les faits documentaires viennent d'un index de passages cités.
3. **Mémoire et sécurité** : retenir ce que l'élève a dit (section, notes, goûts) sans rien stocker d'émotionnel ni
   d'identifiant, demander confirmation avant d'écraser un fait confirmé, et repérer la détresse.

## Algorithme et fondements

Le système est un **pipeline déterministe** dans lequel les modèles appris n'interviennent qu'à des points précis et
bornés :

- NLU en cascade : règles → classifieur TF-IDF + régression logistique → LLM (optionnel, doublement verrouillé).
  Voir [01-nlu.md](01-nlu.md).
- Routage dans un graphe d'états LangGraph : une demande simple suit une voie déterministe sans planificateur ; une
  demande composée ou documentaire suit `planifier → executer → verifier`, avec un plan d'outils ordonné par
  dépendances et borné à `MAX_ETAPES = 6`.
- Outils typés (Pydantic) : chaque sortie porte des `faits` vérifiables (« T(10700) = 167.25 ») qui forment le dossier
  de la rédaction ; un validateur refuse tout nombre absent du dossier.
- Mémoire : journal de faits append-only, le profil en est une vue dérivée (dernier fait actif par clé).

Les techniques utilisées sont standard (TF-IDF, régression logistique, recherche dense par embeddings, reclassement
cross-encodeur, machine à états). Aucune n'est présentée comme nouvelle ; l'apport du projet est leur assemblage pour
ce domaine et la discipline d'évaluation (étiquettes DEV / TEST).

### Modèle de données

| magasin | contenu | code | écrit par |
|---|---|---|---|
| PostgreSQL, schéma `chat` | `eleves`, `conversations` (avec `attente` en `jsonb`, `expire_le`), `tours` (`intention` contrainte `IS DISTINCT FROM 'detresse'`), `faits` (statut, `remplace_par`, `rejete`) | [`chat/memoire.py`](../../tawjih-api/src/tawjih/chat/memoire.py) `SCHEMA`, `MemoirePG` | l'API, à chaque tour |
| mémoire vive | même contrat (`MemoireRAM`), si `TAWJIH_MEMOIRE=ram` ou si PostgreSQL ne répond pas | `MemoireRAM` | l'API |
| PostgreSQL schéma public + pgvector | `documents`, `etablissements`, `filieres`, `offres`, `seuils`, `formules_fg`, `regles`, `passages` (colonne `dense vector(1024)` BGE-M3, index HNSW cosinus, `tsv` plein texte) | [`tawjih-data/sql/01_schema.sql`](../../tawjih-data/sql/01_schema.sql) | `tawjih-data/scripts/charger_base.py`, `construire_rag.py` |
| fichiers de `tawjih-data/data` | `clean/regles_2026.json` (coefficients du FG, règles), `clean/bonus_geographique.json`, `clean/etablissements_gouvernorats.csv`, et le catalogue 2026 + seuils 2023–2025 (CSV produits par l'extraction) | [`moteur/donnees.py`](../../tawjih-api/src/tawjih/moteur/donnees.py) `catalogue`, `_depuis_fichiers` | pipeline `tawjih-data` |
| artefacts NLU | `nlu/modeles/intention.joblib` (pipeline scikit-learn), `nlu/modeles/cascade.json` (seuils, précision des règles), `nlu/sujets.json`, `nlu/ecoles.json` | [`nlu/cascade.py`](../../tawjih-api/src/tawjih/nlu/cascade.py) `_classifieur` | `scripts/entrainer_nlu.py`, à la main |
| navigateur | `eleve_id`, `conversation_id`, transcription affichée, prénom (jamais envoyé au serveur) | [`tawjih/src/state/store.tsx`](../../tawjih/src/state/store.tsx) | le front |

Le catalogue est lu depuis PostgreSQL si `TAWJIH_PG_URL` est défini, sinon depuis les fichiers ; il est servi au front
en JSON par `GET /api/catalogue` (723 filières).

## Schéma

### Architecture

```mermaid
flowchart LR
    subgraph Front["tawjih : React 19 + Vite"]
        UI["Chat, cartes, profil"]
        ST["store.tsx : eleve_id, conversation_id"]
    end
    subgraph API["tawjih-api : FastAPI"]
        R["routes_chat.py : POST /api/chat"]
        SV["chat/service.py : tour"]
        MEM["chat/memoire.py : MemoirePG ou MemoireRAM"]
        FA["chat/faits.py : journal de faits"]
        NLU["nlu/v5.py : NLU contextuelle"]
        G["agent/graphe.py : graphe LangGraph"]
        OUT["agent/outils.py : 8 outils déclarés, 7 utilisés"]
        MOT["moteur : FG, T, seuils"]
        RAG["rag : chercher_documents"]
        RECO["reco/moteur.py"]
        RED["agent/redaction.py : rédaction et validateur"]
        LLM["llm.py : passerelle LiteLLM"]
        SEC["securite.py : masquer_pii"]
    end
    subgraph Donnees["Stockage"]
        PGC[("PostgreSQL schéma chat")]
        PGV[("PostgreSQL + pgvector : passages")]
        FIC[("tawjih-data/data : catalogue, règles")]
    end
    EXT["Fournisseur LLM externe : optionnel"]
    UI --> ST --> R --> SV
    SV --> NLU
    SV --> FA --> MEM --> PGC
    SV --> G
    G --> NLU
    G --> OUT
    OUT --> MOT --> FIC
    OUT --> RAG --> PGV
    OUT --> RECO --> MOT
    G --> RED
    NLU -.->|"si llm.dans_api"| LLM
    RED -.->|"si llm.dans_api"| LLM
    LLM --> SEC -.-> EXT
```

### Vie d'un tour `/api/chat`

```mermaid
sequenceDiagram
    autonumber
    participant F as Front React
    participant A as FastAPI routes_chat
    participant S as chat.service.tour
    participant M as Memoire
    participant N as NLU v5
    participant G as Graphe LangGraph
    participant O as Outils, moteur, RAG, reco
    F->>A: POST /api/chat message, eleve_id, conversation_id
    A->>M: purger_si_du, au plus une fois par heure
    A->>S: tour(req)
    S->>M: élève, conversation isolée, faits, 6 derniers tours, attente
    S->>N: v5.comprendre message, historique, profil, avec_llm=llm.dans_api
    N-->>S: Comprehension : intention, intentions, entités, références, etat
    S->>S: _notes_de_section puis faits.enregistrer
    S->>M: ajouter_tour eleve, puis faits ajoutés ou à confirmer
    alt le message répond à la carte en attente
        S->>S: _reprendre_clarif, relance de la demande d'origine
    else nouveau message
        S->>G: executer_agent message, profil, c
        G->>G: lire, maj_etat, router
        alt voie simple
            G->>G: simple : gabarit déterministe
        else voie planifiée
            G->>G: planifier
            G->>O: executer : appels typés
            O-->>G: Sortie ok, faits, donnees
            G->>G: verifier : question filière si ambiguë (pas de boucle)
        end
        G->>G: rediger puis valider
        G-->>S: reponse en blocs typés
    end
    S->>M: fixer_attente clarif et contexte, ajouter_tour assistant
    S-->>A: ReponseChat : blocs, suggestions, sources, profil, contexte
    A-->>F: JSON affiché tel quel
```

## Pipeline d'exécution

1. `routes_chat.chat` appelle `memoire.purger_si_du` (purge de rétention déclenchée par le trafic, au plus une fois
   par heure), puis `service.tour`.
2. `service.tour` retrouve l'élève (`eleve_existe`, sinon `creer_eleve`) et la conversation ; une conversation d'un
   autre élève n'est jamais reprise (`conv.eleve_id != eleve` → `creer_conversation`). Il lit `attente`, le profil
   (`faits.profil`) et les 6 derniers tours (`mem.tours`).
3. Selon la requête : `confirmation` → `faits.confirmer` ; `clarification` → `_reprendre_clarif` ; `message` →
   `v5.comprendre(..., avec_llm=llm.dans_api())`.
4. `_notes_de_section` écarte les notes incompatibles avec la section (`moteur.matieres.valider_notes`) ;
   `faits.enregistrer` écrit section, notes, goûts (confirmés) et intérêts (déduits) ; une contradiction d'un fait
   confirmé produit une carte `Confirmation`.
5. `_repond_a_l_attente` : si le message tapé répond à la carte en attente (« sc exp » après « quelle section ? »), la
   demande d'origine est reprise ; sinon `agent.executer_agent`.
6. Graphe ([`agent/graphe.py`](../../tawjih-api/src/tawjih/agent/graphe.py)) : `lire` (réutilise la compréhension
   déjà faite) → `maj_etat` (fusion profil + état du dialogue + références, validation des notes) → `router`
   (détresse, alerte, salutation, hors sujet, découverte, ou une seule intention sans besoin documentaire → `simple`) →
   `simple` (gabarits de `chat/gabarits.py` via `service.repondre`) ou `planifier` → `executer` (`outils.appeler`) →
   `verifier` → `rediger` (`redaction.rediger`, gabarit par défaut) → `valider` (`redaction.valider`, filet final).
7. Retour au service : accusé de profil si l'intention est `inconnue` mais que le profil a changé (`_accuse_profil`),
   mention des notes refusées, mise à jour du `contexte` (sujets, codes, ville), `fixer_attente` (carte posée + message
   d'origine pour une demande planifiée), enregistrement du tour assistant.
8. Le front affiche les blocs (`texte`, `programme`, `score`, `seuils`, `clarif`, `comparaison`, `recommandations`,
   `soutien`, `action`, `citation`, `confirmation`) sans logique métier ; les blocs `score` et `seuils` ne portent que
   les entrées, le nombre est recalculé par l'API à l'affichage.

## Exemples entrée / sortie

Obtenus en exécutant le code (`TAWJIH_MEMOIRE=ram`, `TAWJIH_LLM_DANS_API=0`), messages et notes fictifs.

`GET /api/sante` :

```json
{"statut": "ok", "filieres": 723, "annee_regles": 2026, "memoire": "MemoireRAM", "llm_dans_api": false}
```

Tour 1, « ena bac sc exp » : section `sciences_experimentales` enregistrée (statut `confirme`). Tour 2, même
conversation, « a7sebli score fil 34701 w najem nodkhel ? » : trace du graphe (champ `debug.regles`) :

```text
lire:question_admission:question_admission+calcul_score
maj_etat
planifier:calculer_score,seuils_historiques
executer:calculer_score=notes_manquantes,seuils_historiques=ok
verifier:ok
```

Réponse : blocs `texte` (derniers orientés 2023 : 175.51, 2024 : 172.19, 2025 : 176.37), `texte` (notes manquantes
nommées) et `clarif` mode `notes`. L'`attente` stockée garde la carte et le message d'origine :

```json
{"clarif": {"mode": "notes", "suite": "question_admission", "codes": [],
            "message": "a7sebli score fil 34701 w najem nodkhel ?"},
 "contexte": {"sujets": [], "codes": ["34701"], "ville": null, "intention": "question_admission"}}
```

Tour 3, réponse à la carte avec des notes fictives (MG 14.2, A 13, F 12, Ang 15, PH 11, M 14, SP 15, SVT 16) : la
demande composée est relancée dans le graphe ; blocs `texte` (« Ton score T pour la filière 34701 est 159.80 (FG
144.30) … en dessous du dernier orienté chaque année publiée »), `score` et `seuils` ; `attente` vidée.

## Choix technologiques et justification

| couche | choix | justification |
|---|---|---|
| API | FastAPI + Pydantic | contrat typé (blocs, erreurs structurées `{erreur, message, details}`), OpenAPI pour le front |
| orchestration | LangGraph (dépendance de base) | graphe d'états explicite, nœuds testables un par un ; routage **déterministe**, pas de multi-agent |
| NLU | règles + scikit-learn (TF-IDF, régression logistique) | quelques ms sur CPU, sans réseau ; meilleur rapport justesse / latence mesuré (voir [01](01-nlu.md)) |
| LLM | LiteLLM, sortie validée par schéma | indépendant du fournisseur, chaîne de secours, compteurs par tâche, aucun contenu journalisé |
| base | PostgreSQL 16 + pgvector (image `pgvector/pgvector:pg16`) | données officielles, mémoire et index vectoriel dans un seul moteur, port lié à 127.0.0.1 |
| embeddings | BGE-M3 (dense) + reclasseur `bge-reranker-v2-m3` conditionnel | multilingue (arabe / français / arabizi) ; meilleure voie mesurée (voir [05](05-rag.md)) |
| front | React 19, Vite, TypeScript, composants `@astryxdesign` | affichage pur des blocs ; la logique métier est côté serveur |

### Drapeaux de configuration

| variable | défaut | effet (code) |
|---|---|---|
| `TAWJIH_LLM_DANS_API` | `0` | première clé du verrou : sans `1`, l'API servie n'appelle jamais le LLM (`llm.dans_api`) |
| `TAWJIH_DEMO_FICTIF` | `0` | deuxième clé possible : démo sur profils fictifs, **exige aussi** `TAWJIH_MEMOIRE=ram` |
| `TAWJIH_LLM_FOURNISSEUR_VALIDE` | `0` | deuxième clé alternative : fournisseur validé pour de vrais élèves |
| `TAWJIH_MEMOIRE` | `pg` | `ram` force `MemoireRAM` ; sinon PostgreSQL, et la RAM si la base ne répond pas (`memoire.memoire`) |
| `TAWJIH_PG_URL`, `TAWJIH_PG_MDP` | base locale `127.0.0.1:5433` | connexion PostgreSQL (mémoire, RAG ; catalogue si `TAWJIH_PG_URL` est défini) |
| `TAWJIH_RETENTION_JOURS` | `30` | `expire_le` des conversations ; purge par `purger_si_du` |
| `TAWJIH_DATA` | `../tawjih-data/data` | dossier des données si pas de PostgreSQL |
| `TAWJIH_LLM_MODELE`, `TAWJIH_LLM_SECOURS` | aucun | modèle principal et secours au format LiteLLM ; sans modèle ni clé, `disponible()` est faux |
| `TAWJIH_LLM_SECOURS_EXPERIMENTAL` | `0` | réautorise les secours `zai/` (GLM) exclus par `SECOURS_EXCLUS` |
| `TAWJIH_LLM_DELAI`, `TAWJIH_LLM_ESSAIS`, `TAWJIH_LLM_PAR_MINUTE`, `TAWJIH_LLM_PAUSE_QUOTA`, `TAWJIH_LLM_REFLEXION` | 20 s, 2, 0, 900 s, 0 | délai, réessais, cadence, pause après quota épuisé, mode « réflexion » GLM |
| `TAWJIH_ORIGINES` | `http://localhost:5173` | CORS |
| `TAWJIH_TESTS_RAG` | — | `1` active les tests qui demandent pgvector et BGE |
| `TAWJIH_API` | `http://localhost:8000` | proxy `/api` de Vite (`tawjih/vite.config.ts`) |

Les clés des fournisseurs se lisent dans `tawjih-api/.env` (non versionné), chargé par `llm._charger_env` sans écraser
l'environnement.

## Alternatives envisagées

| alternative | pourquoi écartée (chiffres : [rapport](../rapport-experiences.md)) |
|---|---|
| LLM seul pour la NLU | 83 % d'intention sur dev2 contre 62 % sans LLM (DEV), mais 100 % des messages envoyés à un fournisseur non validé pour la confidentialité, p95 3,1 s |
| transformer affiné (BGE-M3) pour l'intention | 68 % contre 62 % (NON CONCLUANT), p95 426 ms contre 6 ms |
| passe unique déterministe au lieu du graphe | 30 % contre 100 % sur les tâches composées (TEST, gabarits partagés entre dev et test) |
| recherche hybride RRF | 59 % de rappel@5 contre 83 % pour le dense (DEV, ÉCHEC) |
| rédaction par LLM par défaut | aucune valeur mesurable à ce stade, erreurs d'attribution trouvées ; gabarit par défaut |
| logique métier dans le front (ancienne version) | supprimée en P2 : une seule compréhension servie, testée côté serveur |

## Références au code

| composant | fichiers source | document |
|---|---|---|
| NLU : normalisation, règles, classifieur, cascade, étage LLM, v5, politique | [`nlu/`](../../tawjih-api/src/tawjih/nlu/) `texte.py`, `comprendre.py`, `cascade.py`, `llm.py`, `v5.py`, `contexte.py`, `politique.py` ; [`scripts/entrainer_nlu.py`](../../tawjih-api/scripts/entrainer_nlu.py) | [01-nlu.md](01-nlu.md) |
| filet de détresse, confidentialité | [`nlu/cascade.py`](../../tawjih-api/src/tawjih/nlu/cascade.py) `alerte_detresse`, [`securite.py`](../../tawjih-api/src/tawjih/securite.py), [`llm.py`](../../tawjih-api/src/tawjih/llm.py) `structure`, `dans_api` | [02-securite-detresse.md](02-securite-detresse.md) |
| mémoire conversationnelle | [`chat/faits.py`](../../tawjih-api/src/tawjih/chat/faits.py), [`chat/memoire.py`](../../tawjih-api/src/tawjih/chat/memoire.py), [`chat/service.py`](../../tawjih-api/src/tawjih/chat/service.py) | [03-memoire-conversationnelle.md](03-memoire-conversationnelle.md) |
| graphe d'agent et outils typés | [`agent/graphe.py`](../../tawjih-api/src/tawjih/agent/graphe.py), [`agent/outils.py`](../../tawjih-api/src/tawjih/agent/outils.py) | [04-agent-langgraph.md](04-agent-langgraph.md) |
| recherche documentaire | [`rag/__init__.py`](../../tawjih-api/src/tawjih/rag/__init__.py) ; [`tawjih-data/scripts/construire_rag.py`](../../tawjih-data/scripts/construire_rag.py) | [05-rag.md](05-rag.md) |
| moteur de score (FG, T, bonus, position) | [`moteur/`](../../tawjih-api/src/tawjih/moteur/) `formules.py`, `score.py`, `donnees.py`, `matieres.py` | [06-moteur-de-score.md](06-moteur-de-score.md) |
| recommandation | [`reco/moteur.py`](../../tawjih-api/src/tawjih/reco/moteur.py) | [07-recommandation.md](07-recommandation.md) |
| passerelle LLM, rédaction ancrée, validateur | [`llm.py`](../../tawjih-api/src/tawjih/llm.py), [`agent/redaction.py`](../../tawjih-api/src/tawjih/agent/redaction.py) | [08-llm-et-generation.md](08-llm-et-generation.md) |
| explicabilité : blocs, raisons, sources, gabarits | [`chat/blocs.py`](../../tawjih-api/src/tawjih/chat/blocs.py), [`chat/gabarits.py`](../../tawjih-api/src/tawjih/chat/gabarits.py), [`tawjih/src/components/`](../../tawjih/src/components/) | [09-explicabilite.md](09-explicabilite.md) |
| données et évaluation | [`tawjih-data/`](../../tawjih-data/), [`tawjih-eval/`](../../tawjih-eval/) | [10-donnees-et-evaluation.md](10-donnees-et-evaluation.md) |
| API HTTP et front | [`api/app.py`](../../tawjih-api/src/tawjih/api/app.py), [`api/routes_chat.py`](../../tawjih-api/src/tawjih/api/routes_chat.py), [`tawjih/src/`](../../tawjih/src/) | ce document (pipeline ci-dessus) ; contrat des blocs dans [09-explicabilite.md](09-explicabilite.md) |

## Résultats expérimentaux

Repris du [rapport d'expériences](../rapport-experiences.md) § 7, étiquettes conservées.

| expérience | résultat | étiquette |
|---|---|---|
| règles vs TF-IDF (intention, dev2) | 40 % vs 62 % | DEV |
| classique vs transformer | 62 % vs 68 % (BGE affiné), ×70 de latence | NON CONCLUANT |
| LLM seul vs cascade | 83 % vs 78 % ; 100 % vs 37 % d'appels | DEV (dev2) ; cascade v4 TEST 78 % à l'époque |
| NLU v5 multi-intentions | ensemble exact 46 → 64 % (rapide), 76 % (LLM) | DEV |
| filet de détresse | fausses alertes 46 → 7, rappel inchangé ou meilleur | DEV |
| RAG servi | 79 % dev (81 % avec glossaire), 66 % test (avant glossaire) | TEST |
| passe unique vs graphe | 30 % vs 100 % (tâches à gabarits partagés) | TEST, portée limitée |
| recommandation | +0,043 [−0,005 ; +0,096] sur l'alignement seul | NON CONCLUANT |

Configuration servie : NLU v5 voie rapide (sans LLM), rédaction par gabarit. Ces chiffres ne sont **pas** une
précision généralisable : les jeux de dev ont servi au réglage, le test scellé a été passé deux fois (P3 avant la finalisation, P7 sur la
NLU de la démo, rapport annexe C), et les annotations sont assistées par LLM.

## Limites

- Les gains de finalisation de la NLU (multi-intentions, références, ambiguïté) **ne se généralisent pas** au test
  scellé (rapport annexe C) ; le filet de détresse y perd 2 détresses sur 15 (13 → 11) tout en passant de 22 à 5
  fausses alertes.
- La voie LLM (meilleure sur tous les jeux) est coupée en production tant que le fournisseur n'est pas validé.
- Le service d'aide affiché par la carte de soutien est un **exemple fictif**.
- Le catalogue n'a que des intitulés arabes ; le bonus géographique « établissement le plus proche » rend
  « indécidable ».
- Rétention : seules les conversations (et leurs tours) expirent ; les faits et la ligne élève restent jusqu'à
  l'effacement explicite (voir [03](03-memoire-conversationnelle.md)).
- Le RAG chute de 13 points entre dev et test ; l'abstention reste correcte mais la réponse manque en arabizi sur
  certaines questions de procédure.
