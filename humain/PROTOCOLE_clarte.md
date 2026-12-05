# Protocole humain : clarté des réponses (P7)

**But.** Vérifier que les réponses servies par Tawjih sont claires pour un bachelier tunisien. Le critère de la feuille de route est une **note moyenne ≥ 4/5**. Ce critère demande des humains : aucun LLM ne note à leur place, et rien n'est publié comme « humain » sans eux.

**État.** Le protocole et la fiche sont prêts. La passation n'a pas encore eu lieu.

## Matériel

- La fiche se génère avec `uv run tawjih-eval agent fiche` et produit `humain/fiche-clarte.csv` et `humain/cle-clarte.json`.
- Elle contient **40 réponses** tirées des tâches de test de l'agent (`agent/taches-test.jsonl`), jamais des tâches de dev.
- Pour chaque tâche, on prend la réponse **rédigée par le LLM** quand le validateur l'a acceptée, et la réponse **gabarit** (repli déterministe).
- L'ordre est tiré au hasard (graine 2026).
- La fiche montre seulement le message de l'élève, la réponse (texte et contenu des cartes) et le profil résumé (section, sans les notes).
- La source (LLM ou gabarit) et l'identifiant de tâche restent dans `cle-clarte.json`, qui n'est jamais montré aux évaluateurs.

## Évaluateurs

- Au moins **5 personnes** : 3 bacheliers ou étudiants de 1re année (session 2025 ou 2026) et 2 adultes qui accompagnent l'orientation (conseiller, enseignant, parent averti).
- Les dialectes de la fiche (darja, arabizi, français, anglais) doivent être lus couramment par au moins 3 évaluateurs.
- Consentement écrit. Aucune donnée personnelle des évaluateurs n'est conservée en dehors d'un identifiant E1…E5.
- Aucun exemple de dev ou de test du NLU ne leur est montré (discipline de test du projet).

## Échelles, de 1 à 5 par réponse

1. **Clarté** : « J'ai compris la réponse du premier coup. » C'est le critère principal.
2. **Utilité** : « Je sais quoi faire ensuite. »
3. **Confiance justifiée** : « La réponse dit d'où viennent les chiffres et ne promet rien. »
4. Champ libre (facultatif) : ce qui gêne.

## Analyse

- Le script est à écrire au moment de la passation, sur le modèle de `stats.bootstrap`.
- Clarté moyenne, avec un IC à 95 % par bootstrap sur les réponses (rééchantillonnage des réponses, moyenne des évaluateurs). **Succès si la borne basse est ≥ 4,0.** Avec une moyenne ≥ 4 mais une borne basse < 4, on publie le résultat comme non concluant.
- Accord inter-évaluateurs : alpha de Krippendorff ordinal. En dessous de 0,4, les consignes sont revues avant toute conclusion.
- Comparaison LLM et gabarit, appariée par tâche : différence moyenne et IC. Elle sert à décider si la rédaction LLM vaut son coût et son taux de repli.
- Les réponses notées ≤ 2 par au moins deux évaluateurs sont relues : on corrige le gabarit ou la consigne de rédaction, sans retoucher les tâches de test.

## Ce qui est déjà mesuré sans humains (`tawjih-eval agent redaction`)

- Nombres non justifiés dans les textes servis. Cible : 0. Le validateur refuse tout nombre absent du dossier de faits, et le gabarit les reprend du dossier.
- Taux de repli et motifs : LLM indisponible, nombre hors dossier, année, citation, éligibilité.
- Latence de bout en bout, p50 et p95.
