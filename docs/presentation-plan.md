# Tawjih — plan de présentation (15 diapositives)

Fil rouge : **un assistant d'orientation post-bac pour la darja et l'arabizi, où aucun chiffre ne vient du LLM, et
dont chaque résultat dit s'il a servi au réglage.** Chiffres : [`rapport-experiences.md`](rapport-experiences.md).
Règle pour toutes les diapositives : chaque chiffre porte son étiquette (DEV / TEST / NON CONCLUANT) ; ne jamais
annoncer « 100 % » sans dire sur quoi.

---

### 1. Titre et problème

- Tawjih : orientation après le bac en Tunisie, 723 filières (guide officiel 2026), score T à calculer par filière.
- Le problème NLP : des élèves qui écrivent en **darja (arabe), arabizi, français, anglais, mélangés**, avec des
  demandes composées (« a7sebli score fil 34701 w najem nodkhel ? »).
- Visuel : trois messages réels de démonstration dans trois écritures.

### 2. Contraintes qui ont décidé de l'architecture

- Un chiffre faux (score, seuil) peut orienter un élève de travers → **aucun nombre généré par le LLM**.
- Mineurs, données personnelles → **le LLM n'est pas servi aux élèves** (double opt-in), masquage avant tout appel.
- Peu de données annotées, aucune humaine → méthode d'évaluation stricte (dev / test scellé / kit humain).
- Visuel : trois contraintes → trois décisions.

### 3. Architecture d'ensemble

```mermaid
flowchart LR
  M["message élève"] --> N["NLU v5\nrègles + TF-IDF/LR\n(+ LLM optionnel)"]
  N --> D{"filet détresse"}
  D -- "idées noires" --> S["texte d'urgence + carte de soutien"]
  D -- "sinon" --> G["graphe LangGraph\nrouter → planifier → exécuter → vérifier"]
  G --> T["outils typés : score, seuils,\ncomparer, recommander, RAG"]
  T --> R["rédaction : gabarit\n(ou LLM + validateur)"]
  R --> V["valider → réponse + cartes"]
  N <--> MEM[("mémoire : journal de faits\nPostgreSQL")]
```

- À dire : chaque boîte a un repli déterministe ; le LLM est optionnel à deux endroits seulement.

### 4. NLU : cascade et comparaisons

- Cascade : règles (extraction : section 99 %, codes 100 %) → TF-IDF char 2–5 + word 1–2 → régression logistique →
  LLM si doute.
- Tableau (dev2, 149 vraies questions, DEV) : règles 40 % · TF-IDF 62 % · BGE-M3 fine-tuned 68 % (×70 latence,
  NON CONCLUANT) · LLM seul 83 % · cascade v4 78 % avec 37 % d'appels LLM.
- Leçon : règles 97 % sur le dev qu'elles ont lu, 40 % sur de vraies questions → surapprentissage mesuré.

### 5. NLU v5 : contexte, références, ambiguïté, multi-intentions

- Dialogue state : références (« el thenya », « l'autre », « celle de l'IHEC »), ellipses (« و في صفاقس؟ »),
  options proposées par l'assistant.
- Ambiguïté : « 3andi 12 » (moyenne ou note ?), « bac sciences », délai de quelle étape.
- Tableau dev v2 (DEV) : ensemble exact 54 → 64 %, multi-intentions 37 → 80 %, références 58 → 94 %, F1 ambiguïté
  0,44 → 0,76, p95 9 ms.
- Garde-fou : 24 phrases nouvelles écrites hors dev ; 3 sur 5 ont d'abord échoué → règles généralisées.
- **Puis le test scellé (TEST, 2ᵉ usage du jeu)** : multi-intentions 3 %, références 33 %, inchangées ; F1 ambiguïté
  0,34 → 0,20. Seule l'extraction progresse (notes 89 → 94 %). **À dire : les gains de dev ne se généralisent pas,
  et c'est la méthode qui nous l'a montré.**

### 6. Sécurité : le filet de détresse

- Deux niveaux : idées noires explicites → intention détresse, aucun outil ; émotion + probabilité → alerte douce,
  la question reçoit sa réponse.
- Défaut trouvé : le lexique des règles était écrasé par le classifieur (« ما عادش نحب نعيش »).
- Tableau (DEV) : rappel inchangé ou meilleur, fausses alertes 46 → 7. Limite : 27 détresses, synthétiques.
- Test scellé (TEST, 2ᵉ usage) : fausses alertes 22 → 5, mais **rappel 13/15 → 11/15**. À dire : compromis de
  sécurité non acceptable en usage réel ; non corrigé sur le test, à reprendre sur un nouveau jeu.
- Capture : `demo/captures/S12-detresse.png` (et dire que le service d'aide affiché est fictif).

### 7. Le moteur de score : déterministe par construction

- FG puis formule T de la filière (ex. T = FG + (SP + SVT)/2), testés sur les exemples officiels du guide.
- Exemple chiffré : FG 150 → T 166 pour 34701 ; seuils 2023–2025 175,51 / 172,19 / 176,37 → « en dessous », jamais
  une probabilité ; bonus géographique dit « non inclus ».
- Pourquoi pas le LLM : reproductibilité, vérifiabilité, coût nul.

### 8. Agent LangGraph : plan, outils, vérification

- Diagramme du graphe ; outils typés avec résultat `ok | section_manquante | notes_manquantes | …`.
- Ablation (tâches composées) : passe unique 30 % → graphe 100 % (dev et test, +70 [55–82,5]).
- **À dire explicitement** : tâches synthétiques à gabarits partagés ; mesure de la mécanique, pas de la
  généralisation. 129/129 demandes simples sans planificateur.

### 9. RAG : dense, reclasseur conditionnel, citations exactes

- Comparaison (DEV) : dense BGE-M3 83 % · hybride RRF 59 % (ÉCHEC, langues croisées) · reclasseur toujours 90 %
  mais 9,9 s · **conditionnel servi 82 %, 3,1 s**.
- Glossaire du domaine (« bonus géographique » → التنفيل الجغرافي) : 79,2 → 81,2 % (DEV).
- **TEST, une passe : 66 %** (cible 90 % : ÉCHEC), 168/168 citations valides, abstention correcte 73 %.
- Capture : `demo/captures/S8-rag-citations.png`.

### 10. Génération ancrée et repli

- Dossier de faits avec renvois ⟦fK⟧ ; le code remet les valeurs ; validateur de nombres + contrôle de rôle.
- Résultat (DEV) : 0 nombre non justifié servi ; avec contrôle de rôle 8/37 brouillons LLM servis, p50 5 s →
  **le gabarit reste la voie par défaut**. Le LLM apporte surtout en NLU (+14 à +22 points d'intention), bloqué par
  la confidentialité.

### 11. Recommandation explicable et mémoire

- Moteur : filtres durs → faisabilité (seuils) → alignement (goûts, BGE-M3) → notes ; 1 683/1 683 raisons reliées à un
  champ calculé.
- NDCG@10 (TEST, jugements assistés par LLM) : moteur 0,793 · alignement seul 0,750 · ancien front 0,340 ; écart
  moteur − alignement **NON CONCLUANT**.
- Mémoire : journal de faits (source, confirmé / déduit), correction par l'élève, confirmation avant d'écraser un
  fait confirmé. Captures S10a/S10b, S2b.

### 12. Méthode d'évaluation

- Jeux : dev (contaminé), dev2, dev v2, test scellé (sha256, registre : une passe par jalon et système), tâches,
  RAG, profils ; bootstrap 95 %, comparaisons appariées.
- Étiquettes DEV / TEST / ÉCHEC / NON CONCLUANT / NON TESTÉ.
- Kit d'évaluation humaine prêt (91 conversations jamais vues, κ, α, NDCG humain, grilles) ; **non encore passé**.
- Signal non humain : ≈ 60 % d'intention sur ces conversations → le chiffre de dev ne se généralise pas.
- Exemple de la méthode qui marche : provenance commitée avant la passe scellée, une seule passe, rien modifié
  après, résultats décevants publiés (rapport, annexe C).

### 13. Démonstration

- 10 passages, mode **LLM externe désactivé** (bandeau visible) : darja/arabizi, négation, multi-intentions,
  clarification, score, seuils, multi-outils, RAG avec pages, recommandations, mémoire, abstention, détresse.
- Script : [`demo/script-demo.md`](demo/script-demo.md) ; secours : `scripts/demo.sh verifier` + captures.

### 14. Défis et décisions

| défi | décision | coût accepté |
|---|---|---|
| arabizi, fautes, code-switching | TF-IDF de caractères plutôt que transformer | −6 points (NON CONCLUANT) contre ×70 latence |
| chiffres faux du LLM | moteur déterministe, renvois ⟦fK⟧, contrôle de rôle | rédaction moins fluide |
| confidentialité | LLM non servi, double opt-in | −14 à −22 points d'intention |
| langues croisées en RAG | dense seul + glossaire, hybride abandonné | rappel test 66 % |
| peu de données humaines | test scellé, kit humain, étiquettes | conclusions prudentes |

### 15. Limites et suite

- Gains de contexte de la NLU non généralisés (scellé) ; rappel de détresse 11/15 au scellé ; ≈ 60 % hors distribution ; RAG 66 % en test ; aucune
  annotation humaine ; service d'aide fictif ; aucun fournisseur LLM validé.
- Suite, dans l'ordre : passer le kit humain → nouveau jeu de détresse et nouveau jeu final annotés par des humains
  (le scellé a servi deux fois) → valider un fournisseur LLM pour activer la voie LLM de la NLU.
- Détail : [`limites.md`](limites.md).
