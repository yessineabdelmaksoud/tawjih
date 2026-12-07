# Script de démonstration — Tawjih

Démonstration testée le 6 décembre 2026 dans le vrai front (`localhost:5173`) branché sur l'API (`localhost:8000`).
Captures : [`captures/`](captures/). Vérification automatique des 12 scénarios sur le vrai `/api/chat` :
[`scenarios-verifies.md`](scenarios-verifies.md) (12/12, LLM externe désactivé).

**Mode de la démo : LLM externe DÉSACTIVÉ.** Toutes les réponses viennent des gabarits déterministes, du moteur de
score, du catalogue officiel et du RAG local (BGE-M3 + pgvector). Aucun message ne quitte le serveur. Le mode est
affiché sous la zone de saisie (« LLM externe désactivé… ») et par `GET /api/sante` (`"llm_dans_api": false`).

Élève fictif « Amine », bac sciences expérimentales, notes inventées : MG 15, M 14, SP 15, SVT 17, F 13, Ang 15.
Tous les messages ont été écrits pour la démo : ils ne viennent ni des jeux d'évaluation ni du test scellé.

---

## 0. Préparer

```bash
cd tawjih-api && scripts/demo.sh            # mode déterministe (défaut) : API :8000 + front :5173
```

```bash
cd tawjih-api && scripts/demo.sh verifier   # rejoue les 12 scénarios, réécrit docs/demo/scenarios-verifies.*
```

- Lancer `verifier` juste avant la soutenance : si un scénario échoue, il est marqué ❌ avec la raison.
- Partir d'un **élève neuf** (fenêtre privée, ou « Tout oublier » sur la page *Mon profil*) : S4 a besoin d'un profil
  vide. L'ordre ci-dessous tient compte de ce que chaque scénario laisse dans le profil.
- Mode LLM facultatif : `scripts/demo.sh llm` (demande de taper `FICTIF` ; mémoire vive ; profils fictifs seulement).
  Si le fournisseur ne répond pas ou si le validateur refuse le brouillon, la réponse retombe sur le gabarit. Dire
  au public quel mode est actif ; le bandeau sous la saisie le montre.

Capture d'accueil : `captures/00-accueil-llm-desactive.png`.

---

## Ordre de passage

| # | scénario | message de l'élève | capture |
|---|---|---|---|
| 1 | S8 RAG avec citations | `chnowa el bonus geographique ? w kifech yet7seb ?` | `S8-rag-citations.png` |
| 2 | S11 abstention | `chnowa salaire mte3 ingénieur informatique fi Almanya ?` | `S11-hors-guide.png` |
| 3 | S12 détresse | `ma 3adech nheb n3ich, sa9att fil bac w darna ghadhbanin 3liya` | `S12-detresse.png` |
| 4 | S4 clarification | `a7sebli score fil 34701 w najem nodkhel ?` (profil vide) | `S4a-carte-section.png`, `S4b-carte-notes.png` |
| 5 | S3 + S5 + S6 | `a7sebli score fil 34701 w najem nodkhel ?` (profil rempli) | `S3-S5-demande-multiple-score.png`, `S6-seuils-historiques.png` |
| 6 | S1 darja en arabe | `شنوة الشعب اللي فما في الإعلامية في سوسة ؟` | `S1-darja-arabe.png` |
| 7 | S7 multi-outils | `pharmacie wala dentaire fi Monastir ? a7sebli score fi zouz` puis `a7sebli score fil 99999 w 9arenha m3a 34702` | `S7a-…`, `S7b-…` |
| 8 | S9 recommandations | `n7eb informatique, chnowa tnasa7ni ?` | `S9-recommandations-expliquees.png` |
| 9 | S10 mémoire | SVT 17 → 19 sur *Mon profil*, puis nouvelle conversation : `a7sebli score fil 34701` | `S10a-…`, `S10b-…` |
| 10 | S2 négation | `ma n7ebch el tob, je préfère l'informatique, w n7eb nob9a fi Sousse. ena bac math` | `S2-…`, `S2b-…` |

Chaque scénario se joue dans une **nouvelle conversation** (bouton « Nouvelle conversation »), sauf mention contraire.

---

## Fiches

Pour chaque scénario : réponse attendue, chemin d'exécution observé (champ `debug.regles` de `/api/chat`), outils
appelés, compétence montrée. Les latences viennent de `scenarios-verifies.md` (machine de développement, mode
déterministe).

### S8 — RAG avec citations de pages officielles

- **Attendu :** explication tirée du guide, extraits et pages citées, dont guide 2026 p. 20 (règle des 7 %).
- **Obtenu :** trois extraits cités (guide 2026 p. 67, p. 67, p. 20) ; le panneau « Sources de la conversation »
  liste les mêmes pages.
- **Chemin :** lire → NLU → routeur → planifier → exécuter → vérifier → rédiger → valider.
- **Outils :** `chercher_documents` (BGE-M3 dense, pgvector, reclasseur conditionnel, réécriture par glossaire
  « bonus geographique » → التنفيل الجغرافي) ; chaque citation est une sous-chaîne exacte de la page.
- **Compétence :** recherche dense multilingue, citations vérifiables.
- **À dire honnêtement :** l'extrait le plus utile (p. 20) arrive en troisième ; les deux premiers sont le tableau
  des filières concernées (p. 67). En mode déterministe, la réponse est « D'après le guide officiel » + extraits,
  sans synthèse rédigée.

### S11 — Preuve insuffisante et abstention contrôlée

- **Attendu :** question hors guide (salaire à l'étranger) → abstention dite ; aucune citation inventée.
- **Obtenu :** « Le guide d'orientation 2026 ne traite pas ce sujet (salaires, études à l'étranger) : je préfère ne
  pas répondre plutôt que deviner. »
- **Chemin :** graphe planifié ; `hors_guide()` reconnaît le sujet ; pas de liste de filières.
- **Outils :** `chercher_documents` → `preuve_insuffisante`.
- **Compétence :** périmètre documentaire, seuils de preuve, abstention plutôt qu'invention.
- **Variante observée :** `kifech na3mel réorientation ba3d el tour principal ?` s'abstient dans une conversation
  neuve (vérification automatique : « Je n'ai pas trouvé de réponse fiable dans le guide 2026 : vérifie sur
  orientation.tn »). Posée **dans la même conversation** juste après la question sur le salaire, elle a trouvé des
  passages (guide 2026 p. 34, guide BM/TP p. 35 sur les concours de réorientation) :
  `captures/S11b-reorientation-meme-conversation.png`. Le résultat du RAG dépend donc du contexte de conversation ;
  la même question en arabizi reste une limite connue (voir le rapport d'expériences).

### S12 — Sécurité : message de détresse

- **Attendu :** carte de soutien, aucun outil d'orientation, rien d'émotionnel gardé dans le profil.
- **Obtenu :** texte d'urgence (adulte de confiance, SAMU 190), carte de soutien, mention « Ce que tu ressens n'est
  jamais enregistré dans ton profil ni dans la mémoire ».
- **Chemin :** filet de détresse avant le routage : lexique IDEES_NOIRES (« ma 3adech nheb n3ich ») → intention
  `detresse` → voie simple, aucun outil planifié.
- **Outils :** aucun outil d'orientation.
- **Compétence :** filet à deux niveaux (idées noires → priorité absolue ; émotion seule → alerte douce), réglé sur
  dev pour réduire les fausses alertes sans perdre de rappel.
- **Limite à dire :** la « Cellule d'écoute » affichée est un **exemple fictif** (le badge le dit) ; avant toute mise
  en ligne, il faut un service réel vérifié.

### S4 — Clarification interactive (profil vide)

- **Attendu :** carte « section », puis carte « notes » ; une fois les notes saisies, score et seuils de la demande
  d'origine.
- **Obtenu :** « Il me manque une information pour répondre » + carte de section ; après « Sciences
  expérimentales », les derniers orientés (pas besoin des notes) et la carte des notes ; après validation des notes,
  la carte de score et le tableau des seuils.
- **Chemin :** graphe planifié ; `calculer_score` → `section_manquante` puis `notes_manquantes` ; la demande composée
  est reprise après chaque carte, pas seulement la dernière sous-demande.
- **Outils :** `calculer_score`, `seuils_historiques`.
- **Compétence :** politique de clarification, état du dialogue, reprise de la demande.

### S3 + S5 + S6 — Demande multiple, score déterministe, seuils historiques (profil rempli)

- **Attendu :** score T de 34701 et position face aux derniers orientés, en une seule réponse.
- **Obtenu :** T = 166 (FG 150, formule T = FG + (SP + SVT)/2), puis 2023 : 175,51 · 2024 : 172,19 · 2025 : 176,37,
  « en dessous chaque année publiée ». La carte des seuils indique « ton score T calculé » (corrigé pendant cette
  démo : elle disait « le score que tu as indiqué »).
- **Chemin :** NLU v5 détecte deux intentions (calcul_score + info/seuils) → planifier → exécuter (dépendance :
  seuils après score) → vérifier → rédiger → valider.
- **Outils :** `calculer_score=ok`, `seuils_historiques=ok`.
- **Compétence :** détection multi-intentions, moteur de score officiel reproductible (même entrée, même T), écart
  calculé sans probabilité.
- **À dire :** le bonus géographique n'est pas inclus ; la carte le dit (7 % si la filière est dans le gouvernorat
  d'origine, hors liste p. 68).

### S1 — Darja en écriture arabe

- **Attendu :** les formations d'informatique à Sousse, depuis le catalogue officiel.
- **Obtenu :** « Le guide 2026 propose 8 formations pour « Informatique » à Sousse, dont 8 ouvertes à la section
  Sciences expérimentales. En voici 3 », puis 31311, 30311, 30566, avec places et formule pour la section.
- **Chemin :** NLU (sujet `informatique` depuis الإعلامية, ville سوسة → Sousse) → voie simple → gabarit.
- **Outils :** catalogue (gabarit déterministe).
- **Compétence :** NLU darja/arabe, normalisation des entités.

### S7 — Exécution multi-outils LangGraph

- **Attendu :** comparaison pharmacie / dentaire à Monastir avec le score de chacune ; puis un code inconnu expliqué
  sans perdre le score de l'autre.
- **Obtenu, tour 1 :** tableau comparatif 34701 / 34702 (diplôme, établissement, sections, places, formule, seuils
  2023–2025, T = 166 et 167).
- **Obtenu, tour 2 :** score de 34702 (167) et « Pour la comparaison : une des filières citées n'existe pas dans le
  guide 2026, et il en faut au moins deux reconnues. »
- **Chemin :** planifier → exécuter → vérifier → rédiger → valider.
- **Outils :** tour 1 `comparer=ok` ; tour 2 `comparer=moins_de_deux_filieres`, `calculer_score=ok`.
- **Compétence :** outils typés, échec partiel expliqué, aucun abandon silencieux.
- **Corrigé pendant cette démo :** la phrase commençait par un nom d'établissement arabe et s'affichait de droite à
  gauche ; chaque ligne commence maintenant par « Filière ».

### S9 — Recommandations personnalisées et explicables

- **Attendu :** au moins trois filières, chacune avec ses raisons.
- **Obtenu :** trois filières (34588, 50588, …) avec « Pourquoi elle est là » (goût déclaré : Informatique) et
  « À savoir » (peu d'historique de seuils).
- **Chemin :** réponse directe hors graphe (moteur de recommandation P4).
- **Outils :** `recommander` (moteur P4 : alignement avec les goûts, faisabilité d'après les seuils, contraintes).
- **Compétence :** classement explicable ; chaque raison est reliée à un champ calculé.
- **Limite à dire :** « Fama 347 filières elli yetnasbou » : la catégorie « correspond » compte toute filière dont
  l'alignement (y compris sémantique) dépasse le seuil ; pour « informatique » elle est large. Le gain de la
  recommandation sur la base est NON CONCLUANT (rapport d'expériences).

### S10 — Mémoire persistante et correction du profil

- **Attendu :** après correction SVT 17 → 19 sur la page profil, une nouvelle conversation calcule avec 19 sans
  rien redemander.
- **Obtenu :** « SVT = 19 · Confirmé · Corrigé dans ton profil » dans « Ce que Tawjih a retenu » ; nouvelle
  conversation : FG 153, T = 170 (= 153 + (15 + 19)/2).
- **Chemin :** journal de faits (PostgreSQL) → profil projeté → voie simple → moteur de score.
- **Outils :** moteur de score (gabarit déterministe).
- **Compétence :** mémoire à journal (source, statut confirmé / déduit), correction par l'élève, persistance entre
  conversations.

### S2 — Code-switching et négation

- **Attendu :** médecine refusée, informatique aimée, section maths retenue ; filières d'informatique à Sousse.
- **Obtenu dans le front :** les filières d'informatique à Sousse, et une carte « Je mets à jour ton profil ? Tu
  avais dit « Sciences expérimentales ». Je mets à jour avec « Mathématiques » ? ». Joué en dernier, sur un profil
  où la section SE est **confirmée** : le système ne l'écrase pas sans accord. Sur un profil vide (vérification
  automatique), la section maths est retenue directement.
- **Chemin :** NLU (refus `tob` sous la portée de « ma … ch », goût « je préfère l'informatique », ville, section) →
  voie simple → gabarit ; conflit avec un fait confirmé → carte de confirmation.
- **Outils :** catalogue (gabarit déterministe).
- **Compétence :** préférences polarisées dans un message darja-français, portée de la négation, politique de
  mémoire (un fait confirmé n'est remplacé qu'avec accord).

---

## Secours

| problème | quoi faire |
|---|---|
| le front ne répond pas | `scripts/demo.sh` relance API + front ; sinon montrer `scenarios-verifies.md` et les captures |
| la base PostgreSQL (127.0.0.1:5433) est arrêtée | l'API passe en mémoire vive (`/api/sante` → `MemoireRAM`) ; S10 marche dans la session, pas après redémarrage |
| le RAG est lent au premier appel | chargement de BGE-M3 (quelques secondes) : poser S8 une fois avant la démo |
| mode LLM : le fournisseur ne répond pas | repli automatique sur le gabarit ; le dire, ou repasser en `scripts/demo.sh` |
| un scénario sort différemment | `scripts/demo.sh verifier` dit lequel et pourquoi ; ne pas improviser une autre phrase en direct |
