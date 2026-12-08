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
- Branch `integration-chat`: the demo version, later evaluation results and the human evaluation kit,
  plus custom LLM/STT integration, LAN microphone support and guided orientation improvements.
  The original demo remains available at the tag above.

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


## Running the local servers

After installing both projects' dependencies and configuring `tawjih-api/.env`, run
from the repository root:

```sh
./scripts/local-servers.sh start
./scripts/local-servers.sh status
```

The API and Vite frontend run as `tawjih-api.service` and `tawjih-web.service` under
the current user's systemd manager. They restart automatically after unexpected
termination and continue running when the launching terminal closes. These are
local development services for the current login session; this does not enable
startup at boot or change logout behavior.

Open `http://127.0.0.1:5173/#/assistant` on the host, or
`http://<computer-LAN-IP>:5173/#/assistant` on another device in the LAN. The API
continues listening on `127.0.0.1:8000` behind the frontend proxy. Browser microphone
recording on a LAN address requires HTTPS.

Use `./scripts/local-servers.sh logs` for logs and `./scripts/local-servers.sh stop`
to stop both services. Stop any manually started servers occupying ports 8000 or
5173 before using this launcher. API configuration changes require a service
restart: `systemctl --user restart tawjih-api.service`.


## Android microphone over the LAN

Generate a local 30-day certificate for the current LAN IP, then start the optional
HTTPS frontend alongside the HTTP frontend:

```sh
python3 scripts/setup-lan-https.py --ip <computer-LAN-IP>
./scripts/local-servers.sh start
```

On Android, download `http://<computer-LAN-IP>:5173/tawjih-lan-ca.crt`, then use
Settings → Security → Encryption & credentials → Install a certificate → CA
certificate (names vary by manufacturer). This installs the local test CA as a
trusted certificate authority; remove it from the phone after testing. Compare
the CA's SHA-256 fingerprint with the value printed by the setup command.

Open `https://<computer-LAN-IP>:5443/#/assistant` in Chrome, tap **Dicter**, and allow
microphone access. The HTTPS connection must be trusted for browser microphone
access. Private keys stay in the ignored `.local/https/` directory outside the
frontend root. Only the public CA certificate is published for download.

The HTTPS service is `tawjih-https.service`, with the same automatic restart policy.
If the computer's LAN IP changes, regenerate the server certificate with the new
IP and run `systemctl --user restart tawjih-https.service`. An existing unexpired
CA is reused, so the phone does not need to trust a new CA for an IP change.
No certificate is installed into the computer's or phone's trust store by these
scripts. CA expiry requires generating and explicitly trusting a replacement CA.
