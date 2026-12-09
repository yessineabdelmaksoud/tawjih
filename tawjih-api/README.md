# tawjih-api

Backend de Tawjih : catalogue officiel des filières 2026 et calcul déterministe du score d'orientation.
Aucun chiffre ne vient du modèle de langage : FG, T et positions sortent de ce moteur, testé sur les
exemples officiels du guide.

## Lancer

```bash
uv sync
uv run uvicorn tawjih.api.app:app --reload --port 8000   # doc interactive : http://localhost:8000/docs
uv run pytest -q
```

Démonstration reproductible (API + front, voir `docs/demo/script-demo.md` à la racine) :

```bash
scripts/demo.sh            # mode déterministe : aucun appel LLM
scripts/demo.sh verifier   # rejoue les 12 scénarios sur le vrai /api/chat → docs/demo/scenarios-verifies.*
scripts/demo.sh llm        # facultatif : profils fictifs seulement (taper FICTIF), mémoire vive, repli sur gabarit
```

Les données viennent de `../tawjih-data/data` (ou du dossier indiqué par `TAWJIH_DATA`). Pour les lire dans PostgreSQL
(base chargée par `tawjih-data/scripts/charger_base.py`) : `uv sync --extra postgres` puis
`TAWJIH_PG_URL=postgresql://tawjih:<mot de passe>@127.0.0.1:5433/tawjih`. Les deux sources donnent le même catalogue
(723 filières identiques, mêmes tests).
Origines CORS autorisées : `TAWJIH_ORIGINES` (par défaut `http://localhost:5173`, le front).

## Qwen personnalisé et saisie vocale OmniASR

La configuration reste dans `tawjih-api/.env`, ignoré par Git. Renseigner `LLM_API_KEY` et `STT_API_KEY`
avec les jetons Bearer (sans le préfixe `Bearer`), puis redémarrer l'API. Aucun secret n'est envoyé au navigateur.

```dotenv
LLM_API_BASE=https://lambda-way.deslabcloud.com
LLM_API_KEY=
LLM_MODEL=Qwen/Qwen3.5-122B-A10B-GPTQ-Int4
STT_API_URL=https://lambda-way.deslabcloud.com/omniasr/transcriptions
STT_API_KEY=
STT_MODEL=omniasr
STT_LANGUAGE=ar
```

Le modèle personnalisé passe par la passerelle LiteLLM existante, avec les mêmes schémas, masquages et
validateurs. `TAWJIH_LLM_MODELE`, s'il est renseigné, reste prioritaire. Pour activer le LLM en démonstration :
`TAWJIH_LLM_DANS_API=1`, `TAWJIH_DEMO_FICTIF=1`, `TAWJIH_MEMOIRE=ram`. Les profils de cette démo sont fictifs et
ne persistent pas au redémarrage. Les règles existantes de validation du fournisseur restent applicables aux
vrais élèves. Un délai de 120 secondes peut être configuré avec `TAWJIH_LLM_DELAI=120`.

Dans le chat, **Dicter** enregistre jusqu'à 60 secondes, convertit l'audio en WAV PCM 16 bits mono et appelle
`POST /api/transcriptions`. **Importer un WAV** accepte aussi un fichier existant (PCM 16 bits, 60 secondes,
10 Mo maximum). Le backend transmet le fichier au service OmniASR avec `model_name` et `language`, attend au
maximum 120 secondes et renvoie `{ "text": "…" }`. Les réponses amont `{ "text": "…" }` et
`{ "transcription": "…" }` sont acceptées. L'audio n'est pas enregistré. Le texte est ajouté au brouillon :
l'élève peut le corriger avant d'appuyer sur **Envoyer**. Les contrôles vocaux restent désactivés sans clé STT.

`GET /api/sante` expose uniquement les disponibilités `llm_disponible` et `stt_disponible`, sans les secrets.

```bash
uv sync --extra cascade --extra llm --extra postgres
# Démarrage qui respecte les choix du .env (scripts/demo.sh force le mode déterministe) :
.venv/bin/python -m uvicorn tawjih.api.app:app --host 127.0.0.1 --port 8000
```

## Routes

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/sante` | état du service |
| GET | `/api/regles` | formules FG par section, libellés des matières |
| GET | `/api/filieres?type_bac=&q=&domaine=&tutelle=&limite=&decalage=` | liste filtrée des 723 filières |
| GET | `/api/filieres/{code}` | une filière : formule, capacité et scores 2023–2025 par type de bac |
| POST | `/api/fg` | `{section, notes}` → FG avec le détail ligne par ligne |
| POST | `/api/score` | `{code, section, notes, gouvernorat?}` → FG, T, position, écarts, sources ; avec `gouvernorat`, le bonus de 7 % est décidé par Tawjih (`bonus_applique` : oui / non / indécidable, et `bonus_raison`) |
| GET | `/api/catalogue` | les 723 filières en un appel (≈ 80 ko compressé) : intitulé, diplôme et durée lus dans le guide, libellés français du domaine et de l'université, offres par bac |
| POST | `/api/scores` | `{section, notes, codes?}` → FG une fois, puis T et position pour chaque filière (erreur par filière au lieu de tout bloquer) |
| POST | `/api/comparer` | `{code, section, t}` → place un score T donné par l'élève face aux derniers orientés, sans le recalculer |
| POST | `/api/chat` | **le seul point d'entrée conversationnel** · un tour : `{message?, eleve_id?, conversation_id?, clarification?, confirmation?}` → blocs typés à afficher, suggestions, sources, profil, état du dialogue (voir « Un tour de /api/chat ») |
| POST | `/api/eleves` | crée un élève (201) et rend son profil vide |
| GET | `/api/eleves/{id}/profil?historique=` | profil dérivé + faits (confirmé / déduit / à confirmer, remplacé par…), rétention en jours |
| PUT | `/api/eleves/{id}/faits` | `{cle, valeur}` : corriger un fait (`valeur: null` l'oublie) ; clé hors liste fermée → 422 `fait_invalide` ; note d'une matière hors de la section → 422 `notes_invalides` |
| POST | `/api/eleves/{id}/faits/{fait_id}/confirmation?accepte=` | accepter ou refuser une contradiction avant remplacement |
| DELETE | `/api/eleves/{id}` | effacement complet (élève, conversations, tours, faits) |
| POST | `/api/recommandations` | **P4** · `{eleve_id | profil, categorie?, limite?}` → filières classées, chaque raison renvoie à un champ calculé |

Erreurs structurées (`{erreur, message, details}`), pour que l'assistant sache quoi redemander :

| Code HTTP | `erreur` | Quand |
|---|---|---|
| 404 | `filiere_inconnue` | code absent du guide 2026 |
| 409 | `non_ouverte_a_la_section` | la filière n'accepte pas ce bac (`details.types_bac_acceptes`) |
| 409 | `formule_a_verifier` | formule illisible dans le PDF officiel (code 10377) : pas de calcul approximatif |
| 422 | `notes_manquantes` | `details.manquantes` liste les matières à demander à l'élève |
| 422 | (validation) | matière inconnue (`Math`), matière d'une autre section (SVT en économie-gestion), note hors 0–20 : refusées, jamais ignorées |

## Un tour de /api/chat

```
message ─► NLU v5 (voie rapide ; voie LLM seulement si TAWJIH_LLM_DANS_API=1)
        ─► notes validées contre la section ─► faits enregistrés (contradiction → carte de confirmation)
        ─► le message répond à la carte en attente ? ─► reprise de la demande en attente
        ─► conseil général : clarifier FG/T → section connue → intérêts → propositions motivées
        ─► sinon graphe LangGraph : lire → maj_etat → router ─┬─ simple : gabarit déterministe (une demande)
                                                             └─ planifier → outils → vérifier → rédiger → valider
```

- **Une seule source de vérité** : les faits (profil) et les tours stockés. L'état du dialogue (sujets, filières, ville
  en cours) est recalculé à chaque tour par la NLU v5 ; `attente` ne garde que la carte posée et, pour une demande
  composée, le message d'origine à reprendre. Le parcours de conseil garde aussi dans le contexte de cette
  conversation le nombre annoncé, son sens confirmé et la ville demandée ; il ne les transforme pas en notes
  du profil. Les codes des cartes affichées sont résumés dans le tour assistant pour résoudre « la première ».
- **Isolation** : une conversation n'est reprise que pour son élève ; sinon une nouvelle est créée.
- **Outils servis** : calcul du score (moteur déterministe), seuils historiques, accès à la filière, comparaison,
  recommandation (P4), recherche documentaire avec citations (P5, pgvector + BGE, si l'extra `rag` est installé).
- **Aucune sous-demande abandonnée** : chaque étape planifiée a un résultat ou une phrase qui dit pourquoi
  (`agent/redaction.couverture`) ; une demande comprise mais servie par aucun outil est signalée.
- **Pas de dégradation silencieuse** : outil en échec, filtre de ville ou de section vide, code inconnu, note
  manquante (nommée) → dit à l'élève. Recherche indisponible → « recherche indisponible », pas de réponse inventée.
- **Cartes** : section, notes, filière, type de nombre. Une carte posée par le graphe reprend la demande composée
  entière quand l'élève répond (score et seuils, pas seulement la dernière intention).
- **Rédaction** : gabarit déterministe par défaut. Avec `TAWJIH_LLM_DANS_API=1`, le LLM rédige à partir du dossier
  de faits (nombres masqués), le validateur vérifie, gabarit sinon.

## Conseil guidé et nombres dictés

`chat/conseil.py` accompagne une recherche générale de voie avant de lancer un calcul pour une filière.
Exemple : « باك انفورماتيك و سكور متاعي مية و ثمانين شنوا نجم نلقاه » reconnaît la section informatique
et le nombre 180. La section ne devient pas automatiquement un domaine souhaité. Le bot demande si le nombre
est un FG ou un T ; après « FG », il demande les intérêts manquants, précise les parcours et les villes, puis propose au plus trois options du
moteur existant, avec raisons et sources. Un T sans cible demande sa formation et son établissement, sans ouvrir
tout le catalogue. « Je ne sais pas » permet d'explorer ses intérêts ; aucune admission n'est déduite du seul FG.

La ville donnée dans une relance est conservée et filtrée sans substitution silencieuse par une autre ville.
Les intérêts reconnus explicitement par les règles priment sur des intérêts supplémentaires inférés par le modèle.
Les réponses fermées courtes à la question FG/T sont traitées localement sans appel externe.

`nlu/nombres.py` reconnaît les cardinaux arabes/darja courants de 0 à 999 et certaines décimales dictées, avant
extraction **et** masquage des nombres dans les messages et l'historique envoyés au LLM. Ce parseur limité ne
constitue pas une reconnaissance générale de toutes les variantes de nombres parlés.

Les consignes NLU distinguent le parcours scolaire de la formation visée. La rédaction demande une réponse
à la question, les raisons documentées et une prochaine étape utile ; les faits manquants ne sont pas inventés.
La disponibilité de la recherche documentaire reste indépendante de ces consignes.

Régressions : `uv run pytest tests/test_conseil.py -q` (exemple darja, FG/T, choix et réponses tapées, intérêts,
ville, références aux cartes, interruption de demande, masquage, soutien).

## Choix progressifs des parcours et des établissements

Le conseil suit maintenant les intérêts → les parcours → les villes → les établissements.
`chat/parcours.py` regroupe les offres ouvertes à la section par intitulé officiel, avec des exemples de
spécialités du catalogue (variables selon l’établissement). Ces pistes sont des aides au choix, sans création
de diplôme ou de programme de cours. Les réponses libres et les cartes permettent de choisir plusieurs
parcours et plusieurs villes, de ne pas préciser de lieu, ou de revenir sur un choix. Une ville déjà fournie
n’est pas redemandée ; la localisation de l’établissement est utilisée, pas celle de son université de tutelle.

La sélection finale respecte ces filtres, les refus et l’ouverture à la section, et propose jusqu’à trois
établissements distincts. Quand les notes permettent de calculer T, les offres dépassant au moins un seuil
historique passent avant celles sous tous les seuils connus. Sans notes suffisantes, le classement reste un
classement d’intérêts, sans diagnostic d’admission ; un FG annoncé seul n’est pas appliqué aux seuils.
Les conditions particulières publiées sont affichées. Aucune offre compatible : les contraintes restent
visibles et l’élève peut changer les villes ou revoir les parcours, sans substitution silencieuse.

Le contrat `Clarif` ajoute `parcours` et `villes`, les options, leurs descriptions et le résumé des choix.
Le frontend propose une sélection multiple et une recherche de villes, puis affiche les établissements en
premier dans les recommandations du chat. Les suivis explicites ne dépendent pas d’un appel au LLM.

Vérification : `uv run pytest tests/test_parcours.py -q`.

## Régressions issues de conversations étudiantes

`tests/test_personas.py` rejoue des problèmes observés sur des profils fictifs de bacheliers tunisiens :
moyenne sur 20 confondue avec FG/T, correction d'un score, notes arabes mal associées, refus et préférences,
comparaison des dernières cartes, ville conservée et conditions supplémentaires du catalogue.

Les questions d'éligibilité et de durée utilisent le catalogue avant de demander des notes. Une condition
publiée (par exemple un accès marqué « + ») reste visible ; la présence d'une offre ne garantit pas l'admission.
La comptabilité est reconnue comme spécialisation des licences de gestion qui la mentionnent, sans créer
un intitulé de diplôme absent du guide. Les préférences simples et les entrées numériques explicites peuvent
être traitées localement ; le LLM reste disponible pour les messages qui nécessitent une compréhension plus
large. Une indisponibilité documentaire n'autorise pas l'invention de modules, de dates ou de procédures.

`chat/explications.py` fournit ces suivis factuels, l'explication d'absence de garantie, la reprise lorsque les
notes ne sont pas disponibles et une méthode de choix quand l'élève demande comment décider.

```bash
uv run pytest tests/test_personas.py tests/test_conseil.py -q
```

## Structure

```
src/tawjih/moteur/   formules.py (lecteur sûr des formules T), score.py (FG, T, bonus, position),
                     donnees.py (catalogue : PostgreSQL ou fichiers, règle du bonus), matieres.py (codes et alias),
                     libelles.py (diplôme, durée, libellés FR des domaines et universités)
src/tawjih/api/      app.py (routes), routes_chat.py (chat, profil, recommandations), schemas.py (contrat)
src/tawjih/chat/     service.py (un tour), faits.py (journal de faits, clés fermées), memoire.py (PostgreSQL ou RAM,
                     rétention), blocs.py (contrat des blocs), gabarits.py (réponses déterministes)
src/tawjih/nlu/      cascade.py, comprendre.py (règles), llm.py (étage LLM), politique.py, modeles/ (classifieur),
                     v5.py + contexte.py + ecoles.json (NLU contextuel P3)
src/tawjih/reco/     moteur.py (P4 : filtre dur, faisabilité, alignement, raisons), scores.py
src/tawjih/rag/      chercher_documents (P5 : réécriture, filtre d'année, dense pgvector, reclasseur conditionnel)
src/tawjih/agent/    graphe.py (P6 : LangGraph), outils.py (8 outils typés), redaction.py (P7 : LLM + validateur + repli)
src/tawjih/llm.py    passerelle LiteLLM, indépendante du fournisseur ; masque noms, téléphones, e-mails
src/tawjih/securite.py  masquage des données personnelles (P7)
scripts/             entrainer_nlu.py
tests/               moteur, catalogue, API, NLU, cascade, P2, P4, P5, P6, P7
```

## Drapeaux

| Variable | Défaut | Effet |
|---|---|---|
| `TAWJIH_LLM_DANS_API` | `0` | demande que l'API servie appelle le LLM (NLU v5 voie LLM, rédaction P7). **Ne suffit pas seul** : il faut aussi l'un des deux drapeaux ci-dessous (double opt-in, `llm.dans_api`) |
| `TAWJIH_DEMO_FICTIF` | — | `1` avec `TAWJIH_MEMOIRE=ram` : démonstration sur profils fictifs (rien n'est gardé) |
| `TAWJIH_LLM_FOURNISSEUR_VALIDE` | — | `1` : le fournisseur a été validé pour de vrais élèves (ce n'est le cas d'aucun aujourd'hui) |
| `TAWJIH_MEMOIRE` | `pg` | `ram` force la mémoire vive (sinon PostgreSQL, et la RAM si la base ne répond pas) |
| `TAWJIH_RETENTION_JOURS` | `30` | les conversations expirent ; purge au plus une fois par heure, déclenchée par `/api/chat` |
| `TAWJIH_TESTS_RAG` | — | `1` lance les tests P5 qui demandent pgvector et les modèles BGE |

Extras : `uv sync --extra postgres --extra cascade --extra llm --extra rag --extra agent`.

## Fournisseurs LLM et bascule

Tout appel passe par `tawjih.llm.structure` (noms, téléphones et e-mails masqués avant l'envoi). Les modèles sont
essayés dans l'ordre de la chaîne `TAWJIH_LLM_MODELE` puis `TAWJIH_LLM_SECOURS` :

```
TAWJIH_LLM_MODELE=gemini/gemini-3.1-flash-lite
TAWJIH_LLM_SECOURS=gemini/gemini-3.5-flash-lite
GEMINI_API_KEY=…   ZAI_API_KEY=…   (dans .env, jamais commité)
```

- On passe au modèle suivant sur une erreur du fournisseur (réseau, quota 429, refus). Une réponse hors schéma n'est
  pas réessayée ailleurs : elle rend `None` et le code répond sans LLM.
- Un modèle au quota épuisé est sauté pendant 15 min (`TAWJIH_LLM_PAUSE_QUOTA`), ou 1 h si le fournisseur parle du
  quota du jour : les 500 requêtes par jour de l'offre gratuite Gemini ne coûtent plus un essai raté par message.
- **GLM est exclu de la bascule automatique** (`llm.SECOURS_EXCLUS`) : listé dans `TAWJIH_LLM_SECOURS`, il est ignoré
  sauf `TAWJIH_LLM_SECOURS_EXPERIMENTAL=1`. Il reste utilisable comme modèle principal choisi exprès (expériences).
- GLM (Z.ai, `glm-4.5-flash` gratuit) est appelé sans son mode « réflexion » : environ 1 à 2 s au lieu de 4 à 7 s,
  et une sortie JSON valide. `TAWJIH_LLM_REFLEXION=1` le réactive.
- Qualité mesurée sur le dev v2 (`tawjih-eval/README.md`, P3) : GLM-4.5-flash fait moins bien que la voie rapide
  sans LLM sur la question à poser (69 % contre 77 %), avec 14 réponses hors schéma sur 143 et 11 s au p95.
- Un secours sans clé est sauté. `disponible()` est vrai dès qu'un modèle de la chaîne a sa clé.
- Les mesures (`llm.MESURES`) comptent les réponses par modèle (`par_modele`) et les modèles sautés (`sautes`) ; les
  résultats d'évaluation les reprennent (`reponses_par_modele`), pour qu'une passe qui mêle deux modèles se voie.

Avant de vrais élèves : ni l'offre gratuite Gemini ni celle de Z.ai ne sont validées pour la confidentialité.
`TAWJIH_LLM_DANS_API` reste à 0.

## Limites connues

- Bonus géographique : Tawjih applique la règle « même gouvernorat » et la liste des filières exclues (p. 68). Il ne
  calcule pas encore la règle de l'établissement le plus proche : il répond alors « indécidable » (`null`).
  4 établissements n'ont pas encore de gouvernorat vérifié.
- Noms des filières en arabe uniquement ; les noms français viendront des sites universitaires.

## Compréhension des messages (NLU)

`POST /api/comprendre` `{message, historique?, profil?}` → intention, section, notes, sujets, codes, ville,
intérêts, nombre (FG ou score) et son sens, hors guide, filières candidates, et **la première question à poser**.
La réponse ajoute `details` : pour chaque sujet, son libellé, `hors_guide` et ses filières (le premier filtré
par la ville). Le front ne l'appelle plus pour le chat depuis P2 : il passe par `POST /api/chat`.

- `tawjih/nlu/comprendre.py` : règles et lexiques (darja en écriture arabe, arabizi, français, anglais), sans réseau.
- `tawjih/nlu/politique.py` : que demander en premier (sens du nombre > section > filière > notes du FG ;
  section > intérêts). Du code, pas du modèle : le jeu d'évaluation (`tawjih-eval`) applique la même fonction.
- `tawjih/nlu/sujets.json` : sujets reliés au catalogue par un motif sur l'intitulé arabe (source unique).
- `tawjih/nlu/cascade.py` : **la cascade** servie par `/api/comprendre`. Chaque étage rend une intention et une
  confiance ; on ne passe au suivant qu'en cas de doute :

  | étage | quand il tranche | coût |
  |---|---|---|
  | 1. règles (`comprendre.py`) | leur précision mesurée pour l'intention prédite ≥ 0,85 (inactif avec la calibration actuelle : précision maximale 0,846) | 0, sans réseau |
  | 2. classifieur (TF-IDF caractères 2–5 + mots 1–2 + intention des règles, régression logistique) | probabilité ≥ 0,75 | < 1 ms |
  | 3. LLM externe (`nlu/llm.py`) | les deux doutent, ou le filet détresse s'allume | un appel |
  | sans LLM configuré | le classifieur (repli choisi sur la validation) | 0 |

  Quel que soit l'étage, l'extraction (section, notes, codes, ville) et la question à poser viennent du code.
  La réponse dit `source` (`regles`, `classifieur`, `llm`) et `confiance`.
  **Filet détresse à deux niveaux** (`cascade.alerte_detresse`) : idées noires explicites (`IDEES_NOIRES`) ou
  lexique confirmé par le classifieur → intention `detresse` (texte d'urgence, SAMU 190, aucun outil) ; sinon
  `alerte_detresse` est levée si p ≥ 0,8, ou p ≥ 0,07 avec un indice d'émotion (`EMOTION`), ou deux indices.
  `service.repondre` ajoute alors la carte de soutien à la réponse. Réglé sur dev : fausses alertes 46 → 7 sans perte
  de rappel (`docs/rapport-experiences.md`).
- `tawjih/llm.py` : **passerelle LLM unique, indépendante du fournisseur** (LiteLLM : Mistral, Gemini, OpenAI, Groq,
  Anthropic…). Sortie JSON validée par un schéma Pydantic, modèles de secours, délai, et des compteurs par tâche
  (appels, échecs, secondes, jetons, coût) sans jamais journaliser le contenu des messages. Réglages dans `.env`
  (copier `.env.example`, ignoré par git) : `TAWJIH_LLM_MODELE`, `TAWJIH_LLM_SECOURS`, `TAWJIH_LLM_DELAI` et la clé
  du fournisseur. Sans eux, Tawjih marche sans LLM.
- `tawjih/nlu/llm.py` : l'étage LLM. **Le LLM ne voit aucun nombre de l'élève** : notes et scores deviennent des
  renvois ⟦n1⟧, ⟦n2⟧ ; le LLM dit à quoi sert chaque renvoi et le code remet la valeur. Il ne peut ni inventer ni
  modifier une note. Sujets et villes sont des listes fermées, les codes doivent figurer dans le message ;
  hors schéma ou en erreur, il rend `None` et la cascade continue sans lui.
- `scripts/entrainer_nlu.py` : entraîne le classifieur et calibre les seuils sur une part de **validation** (20 %,
  graine 2026) des 1 957 messages annotés de `tawjih-data` ; ni le dev ni le test de `tawjih-eval` n'y servent.
  Écrit `nlu/modeles/intention.joblib` et `cascade.json` (seuils, précision des règles par intention, mesures, courbe
  seuil → part envoyée au LLM). `--sans-regles` fait l'ablation.

```bash
uv sync --extra cascade --extra llm
uv run scripts/entrainer_nlu.py
cp .env.example .env    # puis remplir le modèle et la clé à la main (facultatif)
```

Mesures. Sur la validation (392 messages) : règles 48 %, classifieur 74 % (F1 macro 0,74), cascade sans LLM 74 %
(70 % sur la part réécrite depuis Reddit). En gardant 90 % d'exactitude sur ce que la cascade tranche seule, 46 % des
messages iraient au LLM. Le seuil du classifieur règle ce compromis :

| seuil classifieur | 0,3 | 0,5 | 0,6 | 0,7 | 0,8 | 0,9 |
|---|---|---|---|---|---|---|
| part envoyée au LLM | 10 % | 20 % | 31 % | 40 % | 52 % | 67 % |
| exactitude sur le reste | 75 % | 79 % | 85 % | 89 % | 93 % | 96 % |

Sur le test de `tawjih-eval` (149 vraies questions Reddit 2026, mesuré une fois), sans LLM : intention 40 → **62 %**,
question 71 → 80 %, cas exacts 24 → **32 %** par rapport aux règles seules. La détresse reste le point faible (2 sur 5,
alerte comprise). Avec l'étage LLM (`gemini-3.1-flash-lite`, qui ne tranche que l'intention) : intention **78 %**, question
87 %, cas exacts **40 %**, détresse 4 sur 5 ; 56 % des messages du test passent par le LLM, 2 s par appel (détail
dans `tawjih-eval/README.md`). `TAWJIH_LLM_PAR_MINUTE` espace les appels pour les quotas des offres gratuites ;
les tests retirent le LLM configuré (`tests/conftest.py`) et ne touchent jamais au réseau.
**L'API servie n'appelle pas le LLM par défaut** : il faut `TAWJIH_LLM_DANS_API=1` **et** soit le mode démo fictif
(`TAWJIH_DEMO_FICTIF=1`, `TAWJIH_MEMOIRE=ram`), soit `TAWJIH_LLM_FOURNISSEUR_VALIDE=1`, à ne pas mettre tant que le
fournisseur n'est pas validé pour de vrais élèves. L'évaluation (`tawjih-eval predire --llm`) n'en dépend pas.

Goûts et refus déclarés : « n7eb informatique », « j'aime le droit » donnent `preferences` (sujet, polarité) et
les catégories d'intérêt du sujet (`sujets.json`, champ `interets`, choix éditorial) ; « ma n7ebch el medecine »
donne une préférence négative, et un sujet refusé n'est jamais visé. `candidates` et le détail du premier sujet
visé sortent d'une seule fonction (`politique.filieres_du_sujet`) et ne peuvent plus diverger.
