# Installation — Tawjih

Quatre dépôts côte à côte dans un même dossier :

| dépôt | rôle |
|---|---|
| `tawjih-data/` | collecte et nettoyage des documents officiels, base PostgreSQL + pgvector, index RAG |
| `tawjih-api/` | API FastAPI : NLU, agent LangGraph, moteur de score, RAG, mémoire, passerelle LLM |
| `tawjih/` | front React (Vite) |
| `tawjih-eval/` | jeux d'évaluation, mesures, kit d'évaluation humaine |

Prérequis vérifiés sur la machine de développement : Linux, Python ≥ 3.12 avec `uv` (0.13), Node 22 + npm,
Docker (PostgreSQL 16 + pgvector). Le RAG et la recommandation utilisent BGE-M3 et son reclasseur sur CPU
(téléchargés une fois dans le cache Hugging Face).

---

## 1. Données et base

```bash
cd tawjih-data
uv sync
uv run scripts/valider.py                      # le référentiel livré doit afficher « Résultat : OK »
```

Les CSV et JSON nettoyés (`data/clean/`) sont livrés. Pour tout reconstruire depuis les PDF officiels (facultatif) :
`uv run scripts/collecter_orientation.py` (respecte `robots.txt`), puis `extraire_guide.py`, `extraire_scores.py`.

Base PostgreSQL + pgvector sur `127.0.0.1:5433` :

```bash
export TAWJIH_PG_MDP='<mot de passe choisi>'   # ne pas l'écrire dans un fichier suivi par git
docker compose up -d
uv run scripts/charger_base.py                 # référentiel officiel → tables (idempotent)
uv sync --extra rag
uv run scripts/construire_rag.py passages
uv run scripts/construire_rag.py indexer       # vecteurs BGE-M3 → table passages
uv run scripts/vecteurs_reco.py                # vecteurs de la recommandation (≈ 1 min CPU)
```

Sans la base, l'API fonctionne encore : catalogue lu dans les CSV, mémoire en RAM (`/api/sante` l'indique). Le RAG,
lui, a besoin de la base.

## 2. API

```bash
cd tawjih-api
uv sync --extra postgres --extra cascade --extra llm --extra rag --extra agent
cp .env.example .env && chmod 600 .env          # puis remplir à la main
```

Dans `.env` (ignoré par git) : `TAWJIH_PG_URL=postgresql://tawjih:<mot de passe>@127.0.0.1:5433/tawjih`. Les lignes
LLM sont **facultatives** : sans elles, Tawjih marche entièrement sans LLM. Ne jamais commiter `.env`, ne jamais coller
une clé dans un ticket ou une conversation.

```bash
uv run pytest -q                                # TAWJIH_TESTS_RAG=1 ajoute les tests qui demandent la base (268 au total le 6 déc.)
uv run uvicorn tawjih.api.app:app --port 8000   # doc : http://localhost:8000/docs
curl -s http://127.0.0.1:8000/api/sante         # "llm_dans_api": false par défaut
```

**Le LLM n'est jamais appelé par l'API servie par défaut.** Il faut `TAWJIH_LLM_DANS_API=1` **et** soit le mode démo
fictif (`TAWJIH_DEMO_FICTIF=1` avec `TAWJIH_MEMOIRE=ram`), soit `TAWJIH_LLM_FOURNISSEUR_VALIDE=1`, à ne pas mettre
tant qu'aucun fournisseur n'est validé pour de vrais élèves. Même activé, le LLM ne reçoit aucun nombre de l'élève
(renvois ⟦nK⟧), ni nom, téléphone ou e-mail (`securite.masquer_pii`).

## 3. Front

```bash
cd tawjih
npm install
npm run dev -- --port 5173                      # http://localhost:5173 ; /api relayé vers :8000 (TAWJIH_API)
npm run build                                   # vérification de types + build de production
```

## 4. Démonstration en une commande

```bash
cd tawjih-api && scripts/demo.sh                # API + front, mode déterministe
```

Avant une présentation : `scripts/demo.sh verifier` (12 scénarios rejoués, rapport dans `docs/demo/`). Script et
captures : [`demo/script-demo.md`](demo/script-demo.md).

## 5. Évaluation

```bash
cd tawjih-eval
uv sync
uv run tawjih-eval valider
```

Les commandes de mesure sont dans `tawjih-eval/README.md`. Règles : réglage sur `dev` / `dev2` / `dev v2` /
`dev tâches` seulement ; le test final scellé passe une fois par (jalon, système) et ses erreurs ne sont pas lues
cas par cas ; les cas du kit humain (`humain/kit-evaluation/`) ne servent jamais à régler le système.

## 6. Dépannage

| symptôme | cause probable |
|---|---|
| `/api/sante` → `MemoireRAM` | PostgreSQL ne répond pas sur 5433 (`docker compose ps`), ou `TAWJIH_MEMOIRE=ram` |
| le RAG répond « aucun passage » partout | table `passages` vide : relancer `construire_rag.py indexer` |
| premier appel RAG lent (quelques secondes) | chargement de BGE-M3 et du reclasseur |
| le front affiche une erreur réseau | API non lancée : en dev, Vite relaie `/api` vers `TAWJIH_API` (défaut `http://localhost:8000`) |
| « LLM externe activé » alors qu'on ne le veut pas | relancer sans `TAWJIH_LLM_DANS_API` (ou avec `scripts/demo.sh`, qui le force à 0) |
