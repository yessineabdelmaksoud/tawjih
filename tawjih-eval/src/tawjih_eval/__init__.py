"""Jeu d'évaluation de Tawjih : compréhension des messages et comportement de clarification."""

import sys


def main() -> None:
    commande = sys.argv[1] if len(sys.argv) > 1 else "valider"
    if commande == "valider":
        from .valider import main as valider

        sys.exit(valider(sys.argv[2:]))
    if commande == "noter":
        from .noter import main as noter

        sys.exit(noter(sys.argv[2:]))
    if commande == "predire":
        from .predire import main as predire

        sys.exit(predire(sys.argv[2:]))
    if commande == "final":
        from .final import main as final

        sys.exit(final(sys.argv[2:]))
    if commande == "reco":
        from .reco import main as reco

        sys.exit(reco(sys.argv[2:]))
    if commande == "parite":
        from .parite import main as parite

        sys.exit(parite(sys.argv[2:]))
    if commande == "agent":
        from .agent import main as agent

        sys.exit(agent(sys.argv[2:]))
    if commande == "rag":
        from .rag import main as rag

        sys.exit(rag(sys.argv[2:]))
    if commande == "benchmark":
        from .benchmark import main as benchmark

        sys.exit(benchmark(sys.argv[2:]))
    print("usage : tawjih-eval [valider [--fichier F] | predire … | noter <predictions.jsonl> | final … | benchmark … | parite … | reco … | rag … | agent …]")
    sys.exit(2)
