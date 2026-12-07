# Tawjih — documentation et livrables de finalisation

| livrable | fichier |
|---|---|
| installation | [`installation.md`](installation.md) |
| documentation technique (11 composants : problème, algorithme, architecture, exemples, choix, résultats, limites) | [`technique/00-vue-d-ensemble.md`](technique/00-vue-d-ensemble.md) → `10-donnees-et-evaluation.md` |
| diagrammes d'architecture | Mermaid dans `technique/` ; vue interactive [`tawjih-architecture.html`](tawjih-architecture.html), données [`tawjih-donnees.html`](tawjih-donnees.html) (instantanés du 5 décembre, chiffres non à jour) |
| rapport d'expériences (DEV / TEST / ÉCHEC / NON CONCLUANT / NON TESTÉ) | [`rapport-experiences.md`](rapport-experiences.md) |
| kit d'évaluation humaine | `../tawjih-eval/humain/kit-evaluation/` (prêt, non encore passé) |
| paquets de passation (déc. 2026) | `../tawjih-eval/humain/kit-evaluation/passation-2026-12/` : un dossier aveugle par participant, `COORDINATEUR.md`, `CONSENTEMENT.md` |
| script de démonstration testé, captures | [`demo/script-demo.md`](demo/script-demo.md), [`demo/captures/`](demo/captures/), vérification [`demo/scenarios-verifies.md`](demo/scenarios-verifies.md) |
| plan de présentation (15 diapositives) | [`presentation-plan.md`](presentation-plan.md) |
| diapositives (15, sources du deck publié) | [`presentation/`](presentation/) : `deck.json`, `deck.css`, `slides/` ; notes de l'orateur dans chaque diapositive |
| limites | [`limites.md`](limites.md) |

Mode de la démonstration : **LLM externe désactivé** (réponses déterministes). Le mode LLM n'existe que pour des
profils fictifs (`tawjih-api/scripts/demo.sh llm`).
