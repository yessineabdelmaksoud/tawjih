# Passation de décembre 2026 — feuille de route du coordinateur

Ce fichier et `CONSENTEMENT.md` sont pour le coordinateur. Les participants ne reçoivent que **leur** dossier
(`annotateur-A1/`, `juge-J1/`…) et, pendant la formation, `formation/entrainement.jsonl`. Jamais `../cle/`, jamais le
README du kit, jamais une sortie de script.

## Version évaluée (figée)

| élément | valeur |
|---|---|
| étiquette | `demo-2026-12-06` (la version de la démonstration) |
| `tawjih-api` | `1e69b5c` ; les feuilles B et C ont été générées sur `bc28ca5`, dont le code ne diffère que par un commentaire et le README |
| système de l'étude A | NLU v5 voie rapide, **sans LLM** (rejouée par `noter_kit.py`) |
| système des études B et C | moteur de recommandation et réponses de `/api/chat` en mode déterministe (gabarit) ; aucune version LLM |
| graines de la feuille A | A1 = 202601, A2 = 202602, A3 = 202603 |
| empreintes des paquets | `EMPREINTES.sha256` (vérifier avec `sha256sum -c EMPREINTES.sha256` avant de distribuer) |

**Gel du système.** Rien n'est corrigé dans Tawjih entre la distribution des feuilles et le calcul des résultats, et
rien n'est corrigé sur la foi des cas du kit (rapport d'expériences, annexe B.3).

## Avant

- [ ] Recruter 2 à 3 annotateurs (darja écrite en arabe **et** arabizi, français) et 2 à 3 juges, dont au moins un
      adulte qui connaît l'orientation. Exclure toute personne de l'équipe qui a écrit les cas ou la clé.
- [ ] Faire signer `CONSENTEMENT.md` ; garder les formulaires **hors du dépôt** (ils portent des noms).
- [ ] Attribuer à chacun un identifiant anonyme (A1, A2, A3, J1, J2, J3) ; la correspondance nom ↔ identifiant reste
      hors du dépôt.
- [ ] Vérifier les empreintes, puis remettre à chacun son seul dossier.

## Pendant

| séance | qui | contenu | durée |
|---|---|---|---|
| 1 | annotateurs | consentement, lecture du guide, 5 cas d'entraînement, correction, début de l'étude A | ~1 h 45 |
| 2 (et 3) | annotateurs | fin de l'étude A | ~2 h |
| 4 | juges | étude B | ~1 h 45 |
| 5 | juges | étude C (après l'étude A si la même personne fait les deux) | ~1 h 30 |

- Pause toutes les 45 minutes ; 2 h d'annotation par jour au plus.
- Chacun seul, sans Tawjih ni LLM ; guide officiel et catalogue permis pour B et C.
- Aucun cas de la feuille A n'est discuté pendant la formation ; aucune discussion entre participants avant la remise.
- Noter ci-dessous tout écart au protocole (retard, question posée, cas sauté).

## Après

```bash
mkdir -p tawjih-eval/humain/kit-evaluation/remplies
# y copier : A_A1.csv A_A2.csv A_A3.csv, B_J1.csv … , C_J1.csv … (identifiants anonymes seulement)
cd tawjih-api
uv run python ../tawjih-eval/humain/kit-evaluation/noter_kit.py --json ../tawjih-eval/humain/kit-evaluation/remplies/rapport.json
```

1. Étude A : arbitrer les désaccords **sans regarder les prédictions du système** (`adjudication_A.csv`), puis relancer.
2. Publier les résultats dans le rapport d'expériences avec l'étiquette **HUMAIN**, à côté des chiffres assistés par
   LLM, jamais fusionnés avec eux.
3. Lire les règles d'interprétation fixées à l'avance (`PROTOCOLE.md` § 9) avant de regarder les chiffres.

## Journal de passation

| date | identifiant | séance | écart au protocole |
|---|---|---|---|
| | | | |
