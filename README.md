# Tawjih

Hybrid AI assistant for Tunisian university orientation (bac 2026). Academic project.

The language model interprets; the system verifies. Scores, thresholds and programme facts come from a
deterministic engine and the official 2026 catalogue, never from the language model.

## Repository layout

| Folder | Content |
|---|---|
| [`tawjih/`](tawjih/) | Web front end (React, TypeScript, Vite) |
| [`tawjih-api/`](tawjih-api/) | Backend (FastAPI): score engine, NLU, RAG, recommendation, LangGraph agent, safety |
| [`tawjih-data/`](tawjih-data/) | Data collection and cleaning: official 2026 guides, catalogue, 2023–2025 thresholds, RAG index |
| [`tawjih-eval/`](tawjih-eval/) | Evaluation sets, human evaluation kit and results (dev and sealed test reported separately) |
| [`docs/`](docs/) | Documentation and report material (French) |

Each folder started as its own git repository; their full histories are kept here. Each folder has its
own README with setup instructions.

## Versions

- Tag `demo-2026-12-06`: the stable demo version of all five folders (code frozen).
- Branch `integration-chat`: the demo version, plus later evaluation results, the human evaluation kit
  and documentation updates. There is no code change after the tag.

## Configuration and data

- No API keys are included. Copy `.env.example` to `.env` in `tawjih-api/` and `tawjih-data/` and fill
  in your own values.
- Raw Reddit posts and the sealed test cases are not included.
- This public copy leaves out the NLU training file `tawjih-data/data/clean/nlu_entrainement.jsonl`
  (1,957 messages): its Reddit-based messages are too close to the original posts. The trained model
  in `tawjih-api/` is included.
- Two test cases in `tawjih-eval/cas/en.jsonl` (and their entries in
  `tawjih-eval/resultats/p1/cache-llm.jsonl`) have their message replaced with
  `[removed: copied from a public Reddit post]`, for the same reason.
