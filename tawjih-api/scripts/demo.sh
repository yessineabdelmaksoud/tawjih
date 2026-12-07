#!/usr/bin/env bash
# Démonstration reproductible de Tawjih : API (port 8000) + front (port 5173).
#
#   scripts/demo.sh                mode déterministe (défaut) : aucun appel LLM ; mémoire PostgreSQL si la base répond
#   scripts/demo.sh llm            mode LLM (facultatif) : profils fictifs et messages synthétiques SEULEMENT ;
#                                  mémoire vive (rien n'est gardé) ; repli déterministe si le fournisseur ne répond pas
#   scripts/demo.sh verifier       rejoue les 12 scénarios de démonstration sur le vrai /api/chat et écrit le rapport
#                                  (docs/demo/) ; ajouter --url http://127.0.0.1:8000 pour viser un serveur lancé
#
# Le mode est affiché sous la zone de saisie du chat (« LLM externe activé / désactivé ») et par /api/sante.
set -euo pipefail
ICI=$(cd "$(dirname "$0")/.." && pwd)
FRONT="$ICI/../tawjih"
mode=${1:-deterministe}

case "$mode" in
  deterministe)
    export TAWJIH_LLM_DANS_API=0
    ;;
  llm)
    echo "Mode LLM : les messages partent vers le fournisseur configuré dans tawjih-api/.env (nombres masqués)."
    echo "N'utiliser que des profils fictifs et des messages synthétiques. Aucun vrai élève."
    read -r -p "Taper FICTIF pour continuer : " reponse
    [ "$reponse" = "FICTIF" ] || { echo "Abandon."; exit 1; }
    export TAWJIH_LLM_DANS_API=1 TAWJIH_DEMO_FICTIF=1 TAWJIH_MEMOIRE=ram
    ;;
  verifier)
    shift
    cd "$ICI" && exec env TAWJIH_LLM_DANS_API=0 uv run python scripts/demo_scenarios.py "$@"
    ;;
  *)
    echo "usage : scripts/demo.sh [deterministe|llm|verifier]"; exit 2
    ;;
esac

cd "$ICI"
uv run uvicorn tawjih.api.app:app --port 8000 &
API=$!
trap 'kill "$API" "${WEB:-}" 2>/dev/null || true' EXIT
until curl -sf http://127.0.0.1:8000/api/sante >/dev/null; do sleep 0.5; done
curl -s http://127.0.0.1:8000/api/sante; echo
npm --prefix "$FRONT" run dev -- --port 5173 --strictPort &
WEB=$!
echo "Front : http://localhost:5173  ·  API : http://localhost:8000/docs  ·  Ctrl+C pour arrêter"
wait
