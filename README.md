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
