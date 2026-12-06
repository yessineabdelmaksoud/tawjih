# Tawjih — rapport d'expériences consolidé

État au 6 décembre 2026. Toutes les mesures viennent des fichiers de `tawjih-eval/resultats/` et des commandes
`tawjih-eval` citées. Rien n'est arrondi à l'avantage du système.

## 0. Comment lire ce rapport

Chaque résultat porte une étiquette :

| étiquette | sens |
|---|---|
| **DEV** | mesuré sur un jeu qui a servi au réglage : optimiste par construction |
| **TEST** | mesuré une seule fois par (jalon, système), sur un jeu jamais lu cas par cas, sans réglage après coup |
| **ÉCHEC** | expérience menée, hypothèse non confirmée ; la technique n'est pas gardée |
| **NON CONCLUANT** | écart mesuré, mais l'intervalle de confiance contient zéro |
| **NON TESTÉ** | hypothèse plausible, pas encore mesurée |

Intervalles : bootstrap à 95 % (2 000 tirages par défaut dans `stats.bootstrap` et `apparie.ecarts`, 500 pour le macro-F1), apparié quand deux systèmes sont comparés sur les
mêmes cas.

### Les jeux de données et leur histoire

| jeu | taille | origine | rôle aujourd'hui | à savoir |
|---|---|---|---|---|
| `dev` | 262 cas | 200 synthétiques + 62 Reddit réécrits | réglage | les règles ont été écrites en le lisant : **contaminé** |
| `dev2` | 149 cas | vraies questions Reddit 2026, réécrites et anonymisées par 3 annotateurs LLM | réglage | a servi de **test** pour les NLU v1 à v4 (deux passes), puis est devenu un jeu de dev |
| `dev v2` | 160 cas | schéma v2 (multi-intentions, références, ambiguïté), annotation assistée par LLM | réglage de la v5 | jamais relu par un humain |
| test final scellé | 354 cas | annotation double assistée par LLM, empreinte sha256, registre des passes | mesure | **deux passes** : P3 (NLU v5 voie rapide, 5 déc.) et P7 (NLU finalisée de la démo, 6 déc., annexe C) ; désaccords d'annotation en attente de relecture humaine |
| tâches agent | 40 dev + 40 test | générées par gabarits (graines 2026 et 7) | réglage / mesure | dev et test **partagent les gabarits de phrases** |
| profils reco | 30 réglage + 50 test | synthétiques | réglage / mesure | 2 824 jugements de pertinence **assistés par LLM** |
| questions RAG | 115 dev + 75 test | écrites sur le guide | réglage / mesure | test passé une fois (jalon P6) |
| entraînement du classifieur | 1 957 messages | posts r/Tunisia 2020–2025 réécrits + synthétiques (classes rares) | entraînement | découpe temporelle : aucun post 2026 ; aucune détresse réelle |

Aucune donnée n'est présentée comme humaine si un LLM l'a produite ou annotée.

---

## 1. NLU : intention, extraction, question à poser

### 1.1 Règles contre TF-IDF (classique contre classique)

Banc commun (`tawjih-eval benchmark`, `resultats/p1/benchmark.md`), dev2 (149 vraies questions) :

| système | intention | macro-F1 | question | cas exact | p95 | étiquette |
|---|---|---|---|---|---|---|
| règles (lexiques darja / arabizi / fr / en) | 40 % [33–48] | 0,34 | 72 % | 25 % [18–32] | 3 ms | DEV (dev2) |
| TF-IDF n-grammes de caractères 2–5 + mots 1–2, régression logistique | 62 % [54–70] | 0,49 | 81 % | 33 % [26–40] | 6 ms | DEV (dev2) |

Sur le dev (262), les règles font 97 % : elles ont été écrites en le lisant. L'écart dev / dev2 (−57 points) est la
mesure la plus claire du surapprentissage d'un système à règles. Le TF-IDF de caractères résiste mieux à l'arabizi
et aux fautes. **Décision** : les règles restent pour l'extraction (section 99 %, codes 100 %) et comme trait du
classifieur ; l'intention vient du classifieur.

Histoire de la mesure sur ce même jeu quand il servait de test (une passe par version) : règles v1 43 % → v2 40 %
(les corrections lues sur le dev n'ont rien gagné sur de vraies questions) ; cascade v3 62 %.

### 1.2 Classique contre transformer

| système | dev2 intention | dev2 exact | p95 | étiquette |
|---|---|---|---|---|
| TF-IDF + régression logistique | 62 % | 33 % | 6 ms | DEV (dev2) |
| BGE-M3 gelé + régression logistique | 65 % [57–72] | 36 % | 69 ms | DEV (dev2) |
| BGE-M3 affiné (fine-tuning) | 68 % [61–76] | 36 % | 426 ms | DEV (dev2) |

Le transformer affiné gagne 6 points d'intention (intervalles qui se recouvrent largement) pour 70 fois la latence, et
rien en cas exacts. **NON CONCLUANT** pour l'intention ; **non retenu** pour le service. Sur le dev, le BGE affiné
fait moins bien que le TF-IDF (82 % contre 92 %) : 1 957 exemples d'entraînement ne suffisent pas à l'affiner.

### 1.3 LLM seul contre cascade

| système | dev2 intention | dev2 exact | détresse | p95 | part LLM | $ / 1 000 msg |
|---|---|---|---|---|---|---|
| LLM seul (gemini-3.1-flash-lite) | **83 %** [77–89] | **47 %** | 5/5 | 3,1 s | 100 % | 0,38 |
| cascade v4 (règles → classifieur → LLM si doute) | 78 % [72–85] | 41 % | 4/5 | 2,7 s | 37 % | 0,14 |
| cascade sans LLM | 62 % | 33 % | 2/5 | 9 ms | 0 % | 0 |

La cascade v4 garde 94 % de la justesse du LLM seul pour 37 % des appels. Avant d'être un jeu de dev, dev2 a servi de
test pour la v4 : 78 % / 87 % (question) / 40 % — **TEST** à l'époque, une passe. **Mais la voie servie est sans
LLM** : envoyer les messages d'élèves à un fournisseur gratuit (qui peut entraîner sur les données) n'est pas validé.

### 1.4 NLU contextuelle v5 et demandes multiples

Dev v2 (160 cas), voie rapide (sans réseau) — **DEV** : les règles de cette section ont été réglées sur ce jeu.

| mesure | v4 cascade | v5 rapide (5 déc.) | **v5 rapide finalisée (6 déc.)** | v5 voie LLM (5 déc.) | cible |
|---|---|---|---|---|---|
| ensemble d'intentions exact | 46 % | 54 % | **64 %** | 76 % | ≥ v4 |
| demandes multiples (cas à ≥ 2 intentions) | — | 37 % | **80 %** | — | — |
| références résolues (31 cas) | — | 58 % | **94 %** | 58 % | ≥ 80 % |
| références sans erreur, tous cas | — | 92 % | **99 %** | — | — |
| F1 ambiguïté | 0,00 | 0,44 | **0,76** | 0,59 | ≥ 0,7 |
| préférences (polarité) | 85 % | 89 % | 89 % | 92 % | ≥ 90 % |
| p95 | 7 ms | 23 ms | 9 ms | 3,9 s | ≤ 50 ms |

Ce qui a changé le 6 décembre (`tawjih-api/src/tawjih/nlu/contexte.py`) : réponse à un choix proposé par l'assistant
(« el louwla, FG »), « l'autre » qui retrouve la paire d'avant, établissement écrit à côté du code (« 31318 (IHEC
Sousse) »), pronoms et « même ville » côté élève, ellipses de ville (« و في سوسة ؟ », « et à Monastir plutôt ? ») ;
ambiguïté : sens d'un petit nombre (moyenne ou note), « bac sciences », formule sans section, délai, établissement
présent dans plusieurs villes ; seconde demande (seuil, débouchés, inscription).

**Garde-fou contre le surapprentissage.** 24 phrases nouvelles, écrites hors du dev, testent ces règles
(`tests/test_nlu_contexte.py`). À la première exécution, **3 des 5 phrases d'ambiguïté ont échoué** : les règles ne
généralisaient pas (« 3andi 12 », « bac sciences », « date limite »). Elles ont été corrigées de façon générale, puis
le dev v2 remesuré (F1 0,68 → 0,76). Ces chiffres sont **DEV**. **La passe unique sur le test scellé (annexe C) montre
qu'ils ne se généralisent pas** : demandes multiples et références inchangées, ambiguïté en recul.

**Test scellé, jalon P3, v5 voie rapide (avant la finalisation)** — **TEST**, une passe : intention 61 % [56–66],
question 75 % [70–79], exact 30 % [25–35], macro-F1 0,43 ; sur les cas v2 : ensemble d'intentions 50 %, références sans erreur 97 %
(sur tous les cas ; références **résolues** 33 % sur les 18 cas qui en contiennent), ambiguïté 95 % (exactitude du drapeau, pas F1) ; détresse 13/15, 22 fausses alertes. La passe P3 de la voie LLM
n'a pas eu lieu (quota épuisé) : **NON TESTÉ**.

### 1.5 Deux défauts trouvés en finalisation (corrigés, testés)

- Les chiffres de l'arabizi étaient lus comme des nombres : « info 3andi 14 » donnait la note `Info = 3` ; avant le
  LLM, le masquage coupait « a7sebli » en « a⟦n1⟧sebli », et le LLM prenait ce renvoi pour un score de 7. Correctif :
  un chiffre collé à des lettres n'est ni une note ni un nombre à masquer.
- « je préfère l'informatique » après « ma n7ebch el tob » était lu comme un refus (la négation débordait).

---

## 2. Filet de détresse

| version | dev (15 détresses / 262) | dev2 (5 vraies / 149) | dev v2 (7 / 160) | étiquette |
|---|---|---|---|---|
| avant (alerte si p(détresse) ≥ 0,07) | 15/15 · 2 fausses alertes | 2/5 · 8 fausses alertes | 7/7 · **36** fausses alertes | DEV |
| **finalisé : deux niveaux** | **15/15 · 0** | **5/5 · 4** | **7/7 · 3** | DEV |

Défaut de sécurité trouvé : le docstring promettait que le lexique de détresse des règles était prioritaire ; le code
ne le garantissait pas. « ما عادش نحب نعيش » (je ne veux plus vivre) était reconnu par les règles puis écrasé par le
classifieur. Nouveau filet (`nlu/cascade.py`) :

1. idées noires explicites (lexique dédié), ou lexique des règles confirmé par le classifieur → intention détresse ;
2. lexique seul, probabilité ≥ 0,8, probabilité ≥ 0,07 avec un indice d'émotion, ou deux indices d'émotion → alerte :
   la question d'orientation reçoit sa réponse, avec la carte de soutien ;
3. le classifieur ne peut plus choisir « détresse » par défaut sur un message court (« et l'autre ? ») sans
   probabilité forte ni indice d'émotion.

Le rappel ne baisse sur aucun jeu ; les fausses alertes passent de 46 à 7 sur les trois jeux. Avertissement : 27
détresses au total, toutes de dev. **Test scellé, une passe (annexe C) : fausses alertes 22 → 5, mais rappel 13/15 →
11/15** (deux détresses perdues, aucune gagnée) : la baisse de fausses alertes se généralise, la baisse de rappel est
un signal de sécurité à traiter avant tout usage réel. Les messages d'idées noires
explicites reçoivent un texte dédié (adulte de confiance, SAMU 190) ; la carte d'aide reste un **exemple fictif**
tant qu'un service réel n'est pas identifié.

---

## 3. Recherche documentaire (RAG)

Corpus : guide d'orientation 2026 (arabe), livret bacheliers (français), tableaux de seuils. 101 questions de dev
avec réponse.

### 3.1 Dense contre hybride, avec et sans reclassement (`resultats/p1`, `resultats/p5`)

| configuration | rappel@5 | MRR | p95 | étiquette |
|---|---|---|---|---|
| dense BGE-M3 (pgvector, cosinus) | 83 % | 0,72 | 0,97 s | DEV |
| clairsemé (poids lexicaux BGE-M3) | 41 % | — | — | DEV, **ÉCHEC** |
| plein texte PostgreSQL | 35 % | — | — | DEV, **ÉCHEC** |
| hybride RRF (dense + clairsemé + plein texte) | 59 % | — | — | DEV, **ÉCHEC** |
| dense + reclasseur BGE sur le top-10, toujours | 90 % | 0,79 | 9,9 s (CPU) | DEV |
| **dense + reclasseur conditionnel (servi)** | 82 % | — | 3,1 s | DEV |

L'hybride fait **moins** bien que le dense : questions en français ou arabizi, guide en arabe ; les signaux lexicaux
ne se recouvrent pas d'une langue à l'autre et la fusion RRF dilue le bon passage dense. Le reclasseur gagne 7 points
de rappel mais coûte 10 s au p95 sur CPU : il n'est lancé que dans la zone de doute du score dense (22 % des
questions), réglé sous contrainte (abstention correcte ≥ 80 %, reclassement ≤ 30 %).

| servi (seuils réglés) | rappel@5 | abstention correcte | citations valides | étiquette |
|---|---|---|---|---|
| dev, de bout en bout (115) | 79 %¹ | 86 % | 264/264 | DEV |
| **test (75), une passe au jalon P6** | **66 %** | **73 %** (11 questions) | **168/168** | **TEST** |

¹ Mesure faite avant le glossaire. Elle n'existe plus en fichier : `tawjih-eval/resultats/p5/mesure-dev.json` contient désormais la mesure avec glossaire (81,2 %, citations 273/273). Le test a été mesuré lui aussi avant le glossaire : la comparaison 79 % / 66 % se fait donc à chaîne égale.

Chute de 13 points dev → test : des seuils réglés sur 101 questions généralisent mal. Cible de 90 % : **ÉCHEC**.

### 3.2 Diagnostic : où se perd le rappel (dev seulement, `tawjih-eval rag diagnostic`)

| cause | questions |
|---|---|
| bonne source dans le top-5 servi | 80 |
| classée 6 à 20 en dense | 11 |
| classée 21 à 300 en dense | 6 |
| introuvable en dense comme en plein texte | 3 |
| perdue par le filtre d'année | 1 |
| absente de l'index (analyse, découpage) | **0** |

Rappel dense @5 82 %, @10 90 %, @50 91 %, @300 96 %. Les fiches filières (723 passages) prennent 61 des 235 places
du top-5 des questions de procédure : c'est l'encombrement, pas l'extraction, qui coûte.

### 3.3 Réécriture par glossaire du domaine

La question « bonus géographique » échouait alors que la bonne page (guide p. 20) était **classée première** : son
score dense en darja (0,44) restait sous le seuil d'abstention (0,46) ; même le reclasseur la notait −7. Écart de
vocabulaire : « bonus géographique » / « التنفيل الجغرافي ». Un glossaire de 10 entrées (français / arabizi → termes
du guide) ajoute le terme arabe à la requête.

| | rappel@5 | abstention correcte | citations | étiquette |
|---|---|---|---|---|
| sans glossaire | 79,2 % | 85,7 % | — | DEV |
| avec glossaire | **81,2 %** | 85,7 % | 273/273 | DEV |

Baisser seulement le seuil ne changeait rien sur le dev. **NON TESTÉ** sur le split test (une passe par jalon).
Limite vue en démonstration : la même question de procédure passe en français (« comment faire une réorientation ? »
→ pages 32 et 34) mais s'abstient en arabizi (« kifech na3mel réorientation ba3d el tour principal ? ») : les fiches
filières reprennent le dessus. L'abstention est correcte (aucune fausse citation), la réponse manque.

### 3.4 Hypothèses non testées

- Orienter les questions de procédure vers les pages du guide plutôt que vers les fiches (métadonnée `genre`).
- Un hybride restreint au même alphabet (arabe ↔ arabe) plutôt qu'une fusion globale.
- Le reclasseur quantifié int8 (même premier passage que fp32 dans 16 cas sur 20) : non activé.

---

## 4. Agent : passe unique contre graphe LangGraph

40 tâches composées (score + admission, comparaison + scores, éligibilité + score, recommandation dans une ville,
documents + score, références multi-tours). Les faits attendus sont calculés par le moteur, pas par l'agent.

| | dev (40) | test (40, une passe) | étiquette |
|---|---|---|---|
| passe unique déterministe (ablation) | 30 % | 30 % [17,5–45] | DEV / TEST |
| **graphe (planifier → exécuter → vérifier)** | 100 % | **100 %** [100–100] | DEV / TEST |
| écart | +70 | **+70** [55–82,5] | |

**Ce que ce 100 % mesure** : la mécanique (plan ordonné, dépendances, outils, explication de ce qui manque) sur des
tâches synthétiques dont dev et test partagent les gabarits de phrases. **Ce qu'il ne mesure pas** : la
généralisation à des formulations nouvelles. Ce n'est **pas une précision généralisable**.

Autres mesures : 129/129 requêtes simples du dev v2 sans planificateur (le graphe ne coûte rien aux demandes
simples) ; 3 étapes au plus pour une borne de 6 ; p50 5 ms, p95 0,16 s sans LLM (mesure de finalisation ; le README P6
notait 2 étapes et p95 94 ms avant les correctifs du graphe). Parité de `/api/chat` après
intégration (dev2) : question posée 81 % après la finalisation (79 % [72–86] mesuré à l'intégration, README
d'évaluation ; l'écart est dans l'intervalle).

Validation par scénarios de bout en bout (12 scénarios, `tawjih-api/scripts/demo_scenarios.py`) : 12/12 en mode
déterministe. Ce sont des démonstrations écrites par l'équipe, pas une mesure.

---

## 5. Recommandation

50 profils de test, pool des top-10 de 5 systèmes, 1 772 jugements de pertinence **assistés par LLM** sur ces 50 profils
(2 824 sur les 80 profils, réglage compris), NDCG@10 condensé (Sakai) pour le biais de pool (`resultats/p4/rapport.md`).

| système | NDCG@10 | IC 95 % | violations de contraintes | étiquette |
|---|---|---|---|---|
| **moteur** (filtres durs → faisabilité → alignement → notes) | **0,793** | [0,726 ; 0,857] | **0** | TEST |
| alignement seul (BGE-M3 + sujets) | 0,750 | [0,683 ; 0,817] | 0 | TEST |
| ancien front (règles) | 0,340 | [0,265 ; 0,422] | 124 | TEST |
| marge (score − seuil) | 0,307 | [0,240 ; 0,376] | 0 | TEST |
| aléatoire | 0,303 | [0,245 ; 0,366] | 0 | TEST |

Moteur − alignement : **+0,043, IC [−0,005 ; +0,096] : NON CONCLUANT**. Le moteur bat nettement les baselines
naïves et ne viole aucune contrainte dure ; son avantage sur l'alignement seul n'est pas démontré. 1 683 raisons sur
1 683 renvoient à un champ calculé. Les jugements étant assistés par LLM, la relecture humaine (kit, étude B) est
nécessaire avant toute conclusion.

---

## 6. Génération ancrée par LLM et repli déterministe

Le LLM rédige à partir d'un dossier de faits où chaque nombre est un renvoi ⟦fK⟧ ; le code remet les valeurs ; le
validateur refuse tout nombre absent du dossier ; en cas de refus, gabarit déterministe.

| tâches de dev (37 réponses planifiées) | sans LLM | GLM-4.5-flash (5 déc.) | Gemini 3.5 flash-lite (5 déc.) |
|---|---|---|---|
| rédactions LLM servies | 0 (gabarit) | 22/37 | 0/37 (quota épuisé) |
| refusées par le validateur | — | 4 | — |
| inexploitables | — | 11 | — |
| **nombres non justifiés servis** | **0** | **0** | 0 |
| p50 / p95 de bout en bout | 5 ms / 0,10 s | 2,1 s / 8,2 s | — |

**Défaut trouvé en démonstration (6 déc.)** : le validateur vérifiait qu'un nombre était dans le dossier, pas qu'il
était à sa place. Des brouillons Gemini disaient « ton score pour la filière 166.00 » (le T à la place du code) ou
« le seuil pour 167.00 » (le T pris pour un seuil), et passaient. Correctif : contrôle de rôle (le mot de rôle le plus
proche avant un renvoi doit être celui de son fait ; un renvoi juste après « filière » est toujours faux), testé.
Mesure après correctif (Gemini 3.1 flash-lite, même 40 tâches de dev) : annexe A.

Conclusion : la rédaction LLM n'apporte pas de valeur mesurable (qualité inégale, latence de plusieurs secondes,
erreurs d'attribution sans le contrôle de rôle ; avec lui, 8 brouillons servis sur 37). Le **gabarit déterministe reste la rédaction
par défaut** ; la clarté des deux est à juger par des humains (kit, étude C). La voie LLM de la NLU, elle, apporte
+14 à +22 points d'intention : c'est là qu'est la valeur du LLM, bloquée par la confidentialité.

---

## 7. Tableau de synthèse

| expérience | résultat principal | étiquette |
|---|---|---|
| règles vs TF-IDF | 40 % vs 62 % d'intention (dev2) | DEV |
| classique vs transformer | 62 % vs 68 % (BGE affiné), ×70 de latence | NON CONCLUANT |
| LLM seul vs cascade | 83 % vs 78 % ; 100 % vs 37 % d'appels | DEV (dev2) ; cascade v4 TEST 78 % à l'époque |
| NLU multi-intentions v5 | ensemble exact 46 → 64 % (rapide), 76 % (LLM) | DEV |
| références / ambiguïté | 58 → 94 % ; F1 0,44 → 0,76 | DEV |
| NLU finalisée, test scellé (2ᵉ usage) | intention 61 → 60 % ; multi 3 → 3 % ; références 33 → 33 % ; F1 ambiguïté 0,34 → 0,20 | TEST (jeu déjà utilisé) : gains de dev ÉCHEC |
| filet de détresse | fausses alertes 46 → 7, rappel inchangé ou meilleur | DEV |
| filet de détresse, test scellé | fausses alertes 22 → 5 ; rappel 13/15 → 11/15 | TEST (jeu déjà utilisé) |
| dense vs hybride | 83 % vs 59 % | DEV, hybride ÉCHEC |
| avec vs sans reclasseur | 90 % vs 83 % (×10 latence) ; conditionnel servi | DEV |
| RAG servi | 79 % dev (81 % avec glossaire), **66 % test** (avant glossaire) | TEST |
| glossaire | 79,2 → 81,2 % | DEV, NON TESTÉ en test |
| passe unique vs graphe | 30 % vs 100 % (tâches à gabarits partagés) | TEST, portée limitée |
| recommandation | +0,043 [−0,005 ; +0,096] sur l'alignement | NON CONCLUANT |
| rédaction LLM | 0 nombre non justifié ; avec contrôle de rôle, 8/37 brouillons servis (22 refusés) | DEV, NON CONCLUANT sur la qualité |

## 8. Ce qui manque pour une conclusion indépendante

1. **Test scellé des changements de finalisation** : fait une fois le 6 décembre (annexe C). Les gains de dev ne se
   généralisent pas, sauf l'extraction et les fausses alertes. Ce scellé a maintenant servi deux fois : il ne peut plus
   départager d'autres versions.
2. **Relecture humaine** : annotations NLU (dev v2, désaccords du scellé), pertinence des recommandations, qualité des
   réponses. Le kit `tawjih-eval/humain/kit-evaluation/` est prêt à l'emploi.
3. **Un nouveau jeu final** annoté par des humains, jamais vu par l'équipe : le scellé actuel est assisté par LLM.
4. **Voie LLM de la NLU sur le scellé** (P3) : en attente de quota.

## Annexe A — rédaction Gemini avec contrôle de rôle

`uv run tawjih-eval agent redaction --jeu dev`, 6 décembre, modèle `gemini/gemini-3.1-flash-lite` (le 3.5 flash-lite
du 5 décembre avait épuisé son quota), NLU sans LLM, profils fictifs, mémoire vive. Fichiers :
`tawjih-eval/resultats/p7/redaction-dev-gemini-3.1-flash-lite.json` (+ `.jsonl` par tâche). Jeu de **dev** ; le test
de rédaction n'a pas été relancé.

| 40 tâches de dev | valeur |
|---|---|
| réponses planifiées (passent par la rédaction) | 37 (3 requêtes simples restent au classifieur) |
| appels LLM | 37, 0 échec réseau, 15 605 jetons, 0,008 $ |
| **brouillons LLM servis** | **8 / 37 (22 %)** |
| refusés par le contrôle de rôle | 22 |
| refusés autrement (renvoi ⟦nK⟧ des notes de l'élève, renvoi non résolu) | 7 |
| nombres non justifiés servis | **0** |
| réponses valides (gabarit ou LLM) | 40 / 40 |
| latence de bout en bout p50 / p95 / max | 5,0 s / 10,0 s / 25,1 s |

Lecture :

- Le contrôle de rôle fait ce pour quoi il a été écrit : aucun nombre mal attribué n'est servi. Il est **strict** :
  22 brouillons sur 37 sont rejetés. Combien de ces rejets visaient un brouillon en réalité correct n'est **pas
  mesuré** (les brouillons rejetés ne sont pas journalisés) : la précision du contrôle reste une hypothèse à tester.
- Le coût en latence est payé même quand le brouillon est rejeté (p50 5 s contre 5 ms pour le gabarit).
- Décision : le gabarit déterministe reste la rédaction par défaut ; la voie LLM n'est activable qu'en démonstration
  (double opt-in, profils fictifs). Ne pas affiner le contrôle sur ces 40 tâches puis le déclarer meilleur : il
  faudrait des brouillons annotés hors dev.

## Annexe B — défauts relevés en fin de projet (6 décembre)

### B.1 Trouvés en écrivant la documentation et en jouant la démo, corrigés

Chaque correctif a un test ; aucun n'a été mesuré sur un jeu d'évaluation (ils sont postérieurs aux mesures).

| défaut | effet | commit |
|---|---|---|
| carte des seuils : « le score que tu as indiqué » après un calcul | texte faux | `8e74a2b` (front), `e44a986` |
| comparaison : nom d'établissement arabe en tête de phrase | paragraphe affiché de droite à gauche | `e44a986` |
| réponse tapée à une carte (« sc exp ») | « C'est noté », demande d'origine perdue | `4ae8a76` |
| masquage des noms compilé en `re.I` | « ⟦nom⟧ Salah » : un nom de famille fuyait vers le fournisseur | `4ae8a76` |
| séparateur décimal arabe `٫` | « 13٫5 en maths » → M = 5, sans avertissement | `4ae8a76` |
| « en finir avec le dossier » | intention détresse, texte d'urgence | `4ae8a76` |
| effacement d'un identifiant non UUID (PostgreSQL) | erreur 500 | `4ae8a76` |
| filtre d'année du RAG (2023–2025) | toute question citant ces années : « aucun passage » | `bc28ca5` |
| case du bonus sans gouvernorat | bonus appliqué à une filière exclue (p. 68) | `bc28ca5` |
| motif `date` non délimité | « candidate » déclenchait la recherche documentaire | `bc28ca5` |
| `collecter_orientation.py` | ne lisait pas `robots.txt` | `a5d50f0` (tawjih-data) |

### B.2 Constatés, non corrigés (limites connues)

- Filet de détresse : « im so lost, chnowa najem na9ra b 11 ? » devient l'intention détresse (la question
  d'orientation attend le tour suivant) ; « ma n7ebch el tob » lève encore l'alerte douce (p ≈ 0,86).
- Une alerte de détresse force la voie simple : une demande composée n'est alors pas planifiée.
- Rétention : `purger` efface conversations et tours, pas les faits (section, notes, goûts) ; le front garde les
  transcriptions dans le `localStorage` sans durée.
- Recommandation : un critère inconnu vaut 0,5 ; des filières sans historique de seuils peuvent passer devant des
  filières atteignables connues ; la catégorie « correspond » est large (347 filières pour « informatique »).
- Réponses d'erreur 422 au format FastAPI, pas au format `Erreur` déclaré.

### B.3 Ce que le kit d'évaluation montre sur des conversations jamais vues — NON HUMAIN

En générant les feuilles du kit (91 conversations écrites pour lui, absentes de tous les jeux), le système a été
comparé à la **clé proposée par l'équipe, assistée par LLM**. Ce n'est pas un résultat humain et ce n'est pas une
mesure de référence ; c'est un signal :

- intention juste dans **≈ 60 %** des cas (NLU v5 sans LLM), contre 92 % sur dev et 62 % sur dev2 : le chiffre de dev
  ne se généralise pas, celui de dev2 oui ;
- les écarts les plus nets : préférences et négations (≈ 0,22), références de contexte (≈ 0,33) ;
- défauts typiques : suites de conversation (« e5er 7aja, les seuils », « is the second one easier? ») traitées comme
  hors sujet ; plusieurs codes dans un message (« 30318, 40318 w 10318 w rattebhom ») → « Laquelle ? » ; demandes
  multiples traitées en partie ; absence d'information dans le guide (débouchés, logement, seuil 2026) non signalée ;
  « history » lu comme le sujet « histoire ».

**Décision : aucun de ces défauts n'est corrigé avant la passation humaine.** Corriger le système sur les cas du kit
les ferait entrer dans le développement et le kit cesserait d'être une évaluation indépendante. Ils sont listés ici
pour que les juges et le jury sachent à quoi s'attendre ; les mesures humaines diront leur ampleur réelle.

## Annexe C — passe scellée de la NLU finalisée (6 décembre) — TEST sur un jeu déjà utilisé

**Ce n'est pas un nouveau test indépendant.** Le scellé avait déjà servi le 5 décembre (jalon P3). Ses scores agrégés
ont été lus et publiés avant le travail de finalisation. Ses cas n'ont jamais été ouverts et ses erreurs jamais lues cas
par cas, mais la NLU a été réglée après ces scores. Ce second usage est donc moins fort qu'une première mesure.

**Conditions.**
- **Une seule passe**, autorisée par le responsable du projet, inscrite au registre (`test-final.registre.jsonl`, jalon P7).
- **Provenance consignée et commitée avant la passe** : `tawjih-eval/resultats/test-final/finalisation-provenance.json`, commit `f151c03`. Elle contient :
  - l'étiquette `demo-2026-12-06` et le commit de chaque dépôt, tous propres et égaux à l'étiquette ; `tawjih-api` est en `1e69b5c` ;
  - les empreintes `cascade.json` `e568234d…` et `intention.joblib` `2f3430a9…` ;
  - les seuils du classifieur : règles 0,85, classifieur 0,75, détresse 0,07 ;
  - l'empreinte du jeu `2075b2c1…`, 354 cas.
- **Configuration de la démo** : voie rapide sans LLM (`--mode v5`). Le modèle et les clés LLM ont été vidés dans l'environnement de la passe, donc aucun appel externe n'était possible.
- **Comparaison appariée avec P3**, même jeu et même empreinte : `resultats/test-final/finalisation-apparie.json`. Le script n'affiche que des agrégats. Bootstrap à 95 % sur 2 000 tirages.
- **Aucun seuil, aucune règle, aucun modèle n'a été modifié après lecture des résultats.**

| mesure | P3 (5 déc., avant finalisation) | **P7 (6 déc., NLU de la démo)** | écart apparié [IC 95 %] | rappel dev v2 |
|---|---|---|---|---|
| intention | 61,0 % [55,9–66,1] | **60,5 %** [55,4–65,5] | −0,6 pt [−1,7 ; +0,6] · 1 gagné, 3 perdus | — |
| question à poser | 74,6 % | 74,6 % | 0 | — |
| cas exacts | 29,9 % [24,9–34,7] | **31,4 %** [26,3–36,2] | +1,4 pt [0,0 ; +3,1] · 7 gagnés, 2 perdus | — |
| macro-F1 intention | 0,43 | 0,43 | — | — |
| **extraction** : notes | 88,7 % | **93,5 %** | **+4,8 pts [+2,5 ; +7,3]** · 17 gagnés, 0 perdu | — |
| nombre / sens du nombre | 94,9 % / 94,6 % | 96,6 % / 96,3 % | +1,7 pt [+0,3 ; +3,4] | — |
| section · sujets · codes · ville | 93,8 · 66,9 · 100 · 89,0 % | identiques | 0 | — |
| F1 des cases | 0,75 | 0,77 | — | — |
| **multi-intentions** : ensemble exact, 354 cas v2 | 49,7 % | 49,7 % | 0 · 1 gagné, 1 perdu | 54 → 64 % |
| cas à ≥ 2 intentions (70) | 2,9 % | **2,9 %** | 0 | 37 → 80 % |
| **références** : sans erreur, tous cas | 96,6 % | 96,6 % | 0 | 92 → 99 % |
| références résolues, cas qui en ont (18) | 33 % | **33 %** | 0 | 58 → 94 % |
| **ambiguïté** : exactitude du drapeau | 94,6 % | **89,0 %** | **−5,6 pts [−8,8 ; −2,5]** · 6 gagnés, 26 perdus | — |
| F1 ambiguïté (15 cas ambigus) | 0,34 (VP 5, FP 9, FN 10) | **0,20** (VP 5, FP 29, FN 10) | — | 0,44 → 0,76 |
| **détresse** : rappel (15) | 13/15 | **11/15** | 2 perdues, 0 gagnée | — |
| fausses alertes (339 non-détresses) | 22 | **5** | −17 | 46 → 7 (3 jeux) |
| latence p50 / p95 | 14 / 36 ms | 6 / 14 ms | — | p95 9 ms |
| échecs | 0 | 0 | — | — |

**Lecture.**

1. **Ce qui se généralise.**
   - L'extraction des notes et des nombres progresse : +4,8 points sans aucun cas perdu. Les correctifs viennent de règles générales : chiffres collés à l'arabizi, virgule décimale arabe.
   - Les fausses alertes de détresse passent de 22 à 5.
   - La latence est divisée par deux.
2. **Ce qui ne se généralise pas : ÉCHEC des gains de dev v2.**
   - Demandes multiples et références résolues sont strictement inchangées.
   - Sur les 70 cas à plusieurs intentions, le système en prédit plusieurs pour 9 seulement, et en prédit aussi plusieurs sur 13 cas qui n'en ont qu'une.
   - L'ambiguïté recule : 20 fausses demandes de précision de plus, aucun cas ambigu de plus détecté.
   - Les règles de contexte ont appris les formulations de dev v2 malgré le garde-fou des 24 phrases. Le kit le laissait voir : environ 60 % d'intention, références faibles (annexe B.3).
3. **Sécurité : le rappel de détresse baisse de 13/15 à 11/15.**
   - Les deux messages perdus ne reçoivent ni l'intention détresse ni l'alerte douce.
   - L'effectif est petit, mais la direction n'est pas acceptable pour un usage réel. Le resserrement du filet (moins de fausses alertes) a un coût que dev ne montrait pas.
   - Conformément à l'engagement, rien n'est corrigé sur la foi de ce test. Ces deux cas ne seront pas lus. Le prochain réglage du filet devra se faire sur un nouveau jeu de détresse, puis se mesurer sur un jeu jamais vu.
4. **La voie LLM de la NLU** n'est pas utilisée dans la démo et n'a pas été mesurée sur le scellé : NON TESTÉ.

**Conséquence.** Les chiffres de la NLU finalisée à présenter sont ceux de ce tableau, avec l'étiquette « TEST, jeu déjà utilisé une fois ». Les chiffres de dev v2 (64 %, 80 %, 94 %, 0,76) ne doivent plus être présentés seuls. Le scellé a maintenant servi deux fois : la prochaine conclusion indépendante exige un nouveau jeu final annoté par des humains.
