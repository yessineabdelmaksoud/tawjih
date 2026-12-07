# 04 — Agent LangGraph : routage, planification, outils typés

> Code : [`agent/graphe.py`](../../tawjih-api/src/tawjih/agent/graphe.py),
> [`agent/outils.py`](../../tawjih-api/src/tawjih/agent/outils.py),
> [`agent/redaction.py`](../../tawjih-api/src/tawjih/agent/redaction.py),
> reprise des cartes dans [`chat/service.py`](../../tawjih-api/src/tawjih/chat/service.py).
> La NLU (nœud `lire`) est décrite dans `01-nlu.md` ; la rédaction et le validateur dans
> [08-llm-et-generation.md](08-llm-et-generation.md).

## Problème scientifique

Un message d'élève contient souvent plusieurs demandes liées par des dépendances : « a7sebli score fil 34701 w
najem nodkhel ? » demande un calcul (T), puis une comparaison de ce T avec les derniers orientés, qui *dépend* du
résultat du calcul. D'autres demandes exigent une information absente (section, notes, filière précise) ou relèvent
du guide officiel (procédure, bonus géographique). Le problème est donc de :

1. décider si une demande se traite par un seul calcul déterministe ou par une suite d'outils ;
2. ordonner les outils selon leurs dépendances, avec une borne sur le nombre d'appels ;
3. ne jamais répondre pour une filière prise au hasard quand plusieurs sont possibles ;
4. ne rien abandonner en silence : chaque sous-demande reçoit une réponse ou une explication ;
5. reprendre la demande d'origine quand l'élève répond à une carte de clarification.

Le planificateur n'est pas un LLM : c'est une table de règles déterministe. Le choix est délibéré (reproductibilité,
latence, aucune donnée envoyée à l'extérieur, voir « Choix technologiques »).

## Algorithme et fondements

### État `Etat`

`Etat` est un `TypedDict(total=False)` partagé par les nœuds LangGraph. Champs principaux :

| champ | rôle |
|---|---|
| `message`, `historique`, `profil`, `contexte`, `eleve_id` | entrée du tour |
| `c` | compréhension NLU v5 (`nlu.Comprehension`) : intention, `intentions`, codes, sujets, références, état |
| `entrees` | entrées normalisées des outils (section, notes validées, codes, sujets, refus, ville, intérêts…) |
| `mode` | `simple` ou `planifie` |
| `plan`, `resultats`, `questions`, `replanifie` | plan d'outils, sorties, étapes non lancées faute d'entrée |
| `reponse`, `validation`, `trace` | réponse finale, verdict du validateur, trace lisible des nœuds |
| `imposes` | choix fait dans une carte (`{"codes": [...]}`) pour reprendre une demande composée |
| `notes_refusees` | notes écartées car hors section (pour le dire à l'élève) |

### Graphe

Les nœuds sont `lire → maj_etat → router → simple | planifier → executer → verifier → rediger → valider`.
`router` est une arête conditionnelle (`add_conditional_edges`), pas un nœud. `recursion_limit = 20`.

### Règles du routeur (`router`)

Appliquées dans cet ordre (première règle vraie) :

1. intention `detresse` ou `alerte_detresse` → `simple` (le filet de détresse, voir `02-securite.md`) ;
2. intention `hors_sujet` ou `inconnue` **et** besoin documentaire (`_besoin_documents`) → `planifier` : le
   classifieur peut se tromper sur « kifech nsajel fil bonus », le guide a peut-être la réponse ;
3. intention `salutation`, `hors_sujet`, `inconnue`, `decouverte` → `simple` ;
4. au moins deux intentions distinctes, **ou** besoin documentaire, **ou** choix imposé par une carte (`imposes`)
   → `planifier` ;
5. sinon → `simple` (une seule demande : gabarits déterministes de P2, qui posent la bonne question s'il manque
   une information).

`_besoin_documents` est vrai si le message normalisé correspond à l'expression `DOCUMENTS` (inscription, calendrier,
procédure, fiche de choix, tours, bonus, réorientation, documents, conditions d'accès, règles…) ou à `HORS_GUIDE`
(salaires, études à l'étranger, visa, Campus France…). Pour `HORS_GUIDE`, on cherche quand même et on s'abstient si
le guide n'a pas de preuve, au lieu de répondre à côté.

### Planificateur déterministe (`planifier`)

Soit $I$ la liste ordonnée et dédupliquée des intentions. Le plan est construit ainsi :

- **plan de procédure seule** : si le message est hors guide, ou s'il a un besoin documentaire sans aucune filière
  (ni code, ni sujet, ni école), on retire `info_filiere` et `explorer` de $I$ : seule la recherche documentaire
  tourne, sans vérifier un accès que personne n'a demandé ;
- si `comparaison` ∈ $I$ avec au moins deux codes ou deux sujets, on retire `calcul_score` et `question_admission`
  (l'outil `comparer` calcule déjà T et seuils de chaque filière) ;
- si une intention a besoin d'une filière et qu'aucun code n'est connu → `chercher_filieres` d'abord (id `filieres`) ;
- puis, par intention : `calcul_score` → `calculer_score` ; `question_admission` → `calculer_score` puis
  `seuils_historiques` ; `comparaison` → `comparer` ; `info_filiere` → `verifier_eligibilite` ;
  `recommandations` → `recommander` ; `explorer` → `chercher_filieres` (id `explorer`) ;
- besoin documentaire → `chercher_documents` en dernier ;
- une étape par `id` (ordre conservé), puis troncature à `MAX_ETAPES = 6`.

L'ordre de construction **est** l'ordre topologique des dépendances : `filieres` avant tout outil qui consomme un
code, `score` avant `seuils` (qui reçoit `t`).

### Résolution des dépendances (`_entree`)

Pour chaque étape, `_entree(etape, entrees, res, message)` construit l'entrée de l'outil à partir de l'état et des
résultats déjà obtenus, ou rend `None` (étape non lancée, ajoutée à `questions`).

Règle centrale, pour les outils qui ont besoin d'**une** filière :

$$
\text{code} =
\begin{cases}
\text{codes}[0] & \text{si } |\text{codes}| = 1 \text{ ou si l'élève a cité exactement un code} \\
\varnothing & \text{sinon (plusieurs candidates issues de la recherche)}
\end{cases}
$$

où `codes` = codes cités par l'élève, sinon codes trouvés par `chercher_filieres`. Avec plusieurs candidates, on
**attend le choix de l'élève** (carte) au lieu de calculer pour la première venue. `seuils_historiques` reçoit le `t`
de `calculer_score` s'il a réussi. `comparer` prend les codes cités, ou une filière par sujet
(`politique.filieres_du_sujet`, filtrée par la section), ou les deux premières trouvées.
`chercher_documents` reçoit seulement la partie documentaire du message (`question_documents`), pour que la demande
de calcul ne brouille pas la recherche.

### Les outils typés (`outils.py`) : 8 déclarés, 7 utilisés

| outil | entrée Pydantic | sortie (`Sortie`) | erreurs rendues |
|---|---|---|---|
| `chercher_filieres` | `EntreeFilieres` (sujets, ville, section, codes, limite=10) | codes, items | `aucune_filiere` |
| `calculer_score` | `EntreeScore` (section, notes, code) | FG, T, position | `notes_manquantes` (+ liste), `non_ouverte_a_la_section`, `formule_a_verifier` |
| `verifier_eligibilite` | `EntreeEligibilite` | ouverte, conditions, sections | `code_inconnu` |
| `seuils_historiques` | `EntreeSeuils` (code, section, t?) | seuils 2023–2025, position | `non_ouverte_a_la_section` |
| `chercher_documents` | `EntreeDocuments` (question, etat) | citations | `preuve_insuffisante`, `recherche_indisponible:<type>` |
| `recommander` | `EntreeReco` (limite=3) | items P4 | `section_manquante`, `aucune_recommandation` |
| `comparer` | `EntreeComparer` (codes ≥ 2) | lignes T + seuils | `moins_de_deux_filieres` |
| `mettre_a_jour_profil` | `EntreeProfil` (eleve_id, faits) | clés écrites | `eleve_inconnu` |

`mettre_a_jour_profil` est déclaré mais **jamais planifié ni appelé** : le profil est écrit par le service de chat
(`faits.enregistrer` pour les messages, `faits.choisir` pour les cartes et la page profil). Le graphe utilise donc 7 outils.

`Sortie = {ok, erreur, faits, donnees}`. Les `faits` sont des phrases courtes vérifiables (« T(34701) = 166.00 »)
qui forment le dossier de faits de la rédaction. `appeler(nom, entree)` valide l'entrée (`model_validate`), valide
les notes contre la section (`valider_notes`), et **rend** toute erreur sous forme de `Sortie(ok=False)` : aucune
exception ne casse le graphe.

### Vérification sans replanification (`verifier`)

`verifier` regarde si `chercher_filieres` a rendu plus d'une filière alors qu'un calcul ou des seuils attendaient
une filière : il ajoute alors la question `filiere`. Il marque `replanifie = True`. Il n'y a **pas** de boucle :
l'arête `verifier → rediger` est directe ; la « replanification » consiste à retirer l'étape et à noter la question,
une seule fois. Le champ `replanifie` est écrit mais jamais relu. La docstring de `graphe.py` parle encore d'« une
replanification au plus » : elle ne correspond pas aux arêtes (code gelé, docstring non corrigée).

Repli supplémentaire dans `executer` : si `comparer` échoue (une filière inconnue) et qu'un score était demandé, le
score des filières reconnues est calculé (au plus deux).

### Couverture (`redaction.couverture`)

Une phrase, sans aucun chiffre, par sous-demande non satisfaite : outil en erreur (motif traduit par `_POURQUOI`,
notes manquantes nommées avec leur libellé), étape non lancée (`_SANS_ENTREE` : ce qu'il manquait), intention
comprise mais servie par aucun outil (« Je n'ai pas pu traiter … dans ce message »), notes refusées car hors section.

### Cartes de clarification et reprise

`blocs_des_resultats` ajoute un bloc `Clarif` : `mode="filiere"` (avec au plus 12 codes) si la question `filiere`
est posée, sinon `mode="section"` si la section manque, sinon `mode="notes"` si des notes du FG manquent. Le service
de chat mémorise la carte **et le message d'origine** (`attente_message`). Quand l'élève répond (clic ou message tapé
reconnu par `_repond_a_l_attente`), `_reprendre_clarif` enregistre la valeur puis relance `executer_agent` sur le
message d'origine avec `imposes={"codes": [choix]}` : la règle 4 du routeur force la planification.

## Schéma

```mermaid
flowchart LR
    S([START]) --> L["lire : NLU v5"]
    L --> M["maj_etat : entrees, notes validees"]
    M -->|"router"| R{router}
    R -->|"detresse, salutation, une seule demande"| SI["simple : gabarits P2"]
    R -->|"multi-intention, documents, HORS_GUIDE, imposes"| P["planifier : MAX_ETAPES = 6"]
    P --> X["executer : outils types"]
    X --> V["verifier : question filiere ?"]
    SI --> RD["rediger"]
    V --> RD
    RD --> VA["valider : filet final"]
    VA --> E([END])
```

```mermaid
sequenceDiagram
    participant El as Eleve
    participant Ch as chat.service.tour
    participant Ag as executer_agent
    El->>Ch: n7eb informatique fi Sousse, a7sebli score w najem nodkhel ?
    Ch->>Ag: message et profil
    Ag-->>Ch: carte Clarif mode filiere avec 8 codes
    Ch-->>El: carte de choix et phrases de couverture
    El->>Ch: clarification 30523
    Ch->>Ag: message d origine avec imposes codes 30523
    Ag-->>Ch: seuils et note Info manquante
    Ch-->>El: reponse reprise
```

## Pipeline d'exécution

1. `executer_agent(message, profil, historique, contexte, eleve_id, c, imposes)` compile le graphe une fois
   (`construire_graphe`, cache `_GRAPHE`) et l'invoque.
2. `lire` : `v5.comprendre(...)` (voie LLM seulement si `llm.dans_api()`), sauf si `c` est déjà fourni par le service.
3. `maj_etat` : fusionne profil, état du dialogue et message ; filtre les notes par `_notes_valides` →
   `valider_notes` ; les filières des tours précédents ne valent que si le message ne nomme pas un autre sujet.
4. `router` choisit `simple` ou `planifier`.
5. `simple` appelle `chat.service.repondre` (gabarits) ; texte dédié en cas d'idées noires explicites.
6. `planifier` produit le plan ordonné, borné.
7. `executer` : pour chaque étape, `_entree` puis `outils.appeler` ; repli de `comparer`.
8. `verifier` : question `filiere` si plusieurs candidates.
9. `rediger` : gabarit ou LLM validé (`redaction.rediger`), couverture, cartes.
10. `valider` : `redaction.valider` ; si refus, texte remplacé par une phrase sans nombre, cartes conservées.

## Exemples entrée / sortie

Obtenus le 6 décembre 2026 avec `TAWJIH_MEMOIRE=ram TAWJIH_LLM_DANS_API=0`, profil fictif sciences expérimentales,
notes MG 15, F 13, Ang 15, M 14, SP 15, SVT 17, A 12, PH 12, via `executer_agent` et `TestClient(app)`.

**1. Demande composée, une filière citée** — « a7sebli score fil 34701 w najem nodkhel ? »

```text
trace : lire:question_admission:question_admission+calcul_score → maj_etat
        → planifier:calculer_score,seuils_historiques
        → executer:calculer_score=ok,seuils_historiques=ok → verifier:ok → rediger:gabarit → valider:ok
faits : FG = 150.00 · T(34701) = 166.00 · seuil 2023 (34701) = 175.51 · seuil 2024 (34701) = 172.19
        · seuil 2025 (34701) = 176.37 · position de T(34701) : en-dessous
texte : « Ton score T pour la filière 34701 est 166.00 (FG 150.00). Derniers orientés pour 34701 : 2023 : 175.51,
        2024 : 172.19, 2025 : 176.37. Ton score est en dessous du dernier orienté chaque année publiée. Ce n'est
        jamais une garantie : les seuils changent chaque année. »
blocs : [score 34701] [seuils 34701, t=166.0]          (729 ms, dont chargement initial)
```

**2. Plusieurs candidates : attente du choix** — « n7eb informatique fi Sousse, a7sebli score w najem nodkhel ? »

```text
plan      : chercher_filieres, calculer_score, seuils_historiques
executer  : chercher_filieres=ok (8 codes) ; calculer_score et seuils_historiques NON lancés (_entree → None)
questions : calculer_score, seuils_historiques, filiere
texte 1   : « Il y a plusieurs filières possibles : laquelle veux-tu ? »
texte 2   : « Je n'ai pas pu calculer ton score : il me faut une filière précise (choisis-la ci-dessous). Je n'ai
             pas pu donner les derniers orientés : il me faut une filière précise (choisis-la ci-dessous). »
carte     : clarif mode=filiere, suite=question_admission,
            codes=[30311, 30523, 30524, 30566, 31311, 31523, 31524, 32523]
```

**3. Reprise après la carte** (`/api/chat`, `clarification = {bloc_id, valeur: "30523"}`) :

```text
trace : planifier:calculer_score,seuils_historiques → executer:calculer_score=notes_manquantes,seuils_historiques=ok
texte : « Derniers orientés pour 30523 : 2023 : 153.86, 2024 : 151.35, 2025 : 151.77. Ce n'est jamais une
          garantie : les seuils changent chaque année. »
        « Pour le calcul du score : il me manque ta note de Informatique (Info). Ajoute-la dans ton profil ou
          écris-la ici. »
```

**4. Comparaison avec un code inexistant** — « a7sebli score fil 99999 w 9arenha m3a 34702 »

```text
plan    : comparer → moins_de_deux_filieres ; repli calculer_score(34702)=ok
texte   : « Ton score T pour la filière 34702 est 167.00 (FG 150.00). »
          « Pour la comparaison : une des filières citées n'existe pas dans le guide 2026, et il en faut au moins
            deux reconnues. »
```

**5. Hors guide** — « chhal salaire mta3 ingenieur informatique ? » : plan `chercher_documents` seul (procédure
seule, `info_filiere` retiré), `preuve_insuffisante`, texte : « Le guide d'orientation 2026 ne traite pas ce sujet
(salaires, études à l'étranger) : je préfère ne pas répondre plutôt que deviner. »

**6. Voie simple** — « a7sebli score fil 34701 » avec seulement MG et M : `simple:gabarit`, carte `notes`
(`suite=calcul_score`, `codes=[34701]`), 3,9 ms.

## Choix technologiques et justification

- **LangGraph** : graphe d'états explicite, nœuds testables isolément, arêtes conditionnelles lisibles ; la trace de
  chaque tour est produite par les nœuds eux-mêmes (`_trace`).
- **Planificateur à règles plutôt que LLM** : plan reproductible, aucune latence réseau, aucun message envoyé à un
  fournisseur (la voie LLM est coupée pour de vrais élèves, voir 08). La borne `MAX_ETAPES = 6` protège contre
  l'emballement ; les plans observés font au plus 3 étapes (rapport § 4).
- **Pydantic en entrée et en sortie** : une entrée invalide devient une erreur rendue, jamais une exception.
- **Pas de boucle de replanification** : un seul motif (filière ambiguë) ajoute une question ; cela borne le coût
  et rend le comportement prévisible.

## Alternatives envisagées

| alternative | statut | raison (chiffres du rapport) |
|---|---|---|
| passe unique déterministe (P2, sans planificateur) | gardée comme ablation | 30 % de réussite sur les tâches de test contre 100 % pour le graphe (TEST, gabarits partagés) |
| planification par LLM (ReAct, appel d'outils) | non retenue | confidentialité non validée ; la voie LLM coûte plusieurs secondes (p95 3,9 s en NLU, dev v2) |
| boucle de replanification libre | non retenue | coût et comportement non bornés ; un seul motif de replanification existe (filière ambiguë) |
| choisir la première filière trouvée | rejetée | défaut trouvé en démonstration : seuils donnés pour une filière prise au hasard (README, intégration) |

## Références au code

- [graphe.py](../../tawjih-api/src/tawjih/agent/graphe.py) : `Etat`, `MAX_ETAPES`, `DOCUMENTS`, `HORS_GUIDE`,
  `lire`, `maj_etat`, `_notes_valides`, `_besoin_documents`, `hors_guide`, `question_documents`, `router`,
  `simple`, `planifier`, `_entree`, `executer`, `verifier`, `dossier`, `rediger`, `valider`,
  `construire_graphe`, `executer_agent`.
- [outils.py](../../tawjih-api/src/tawjih/agent/outils.py) : `Sortie`, `Entree*`, les 8 fonctions, `OUTILS`,
  `appeler`.
- [redaction.py](../../tawjih-api/src/tawjih/agent/redaction.py) : `blocs_des_resultats`, `couverture`,
  `_POURQUOI`, `_SANS_ENTREE`, `gabarit`.
- [service.py](../../tawjih-api/src/tawjih/chat/service.py) : `tour`, `_repond_a_l_attente`, `_reprendre_clarif`.
- Tests : [test_p6.py](../../tawjih-api/tests/test_p6.py), [test_integration.py](../../tawjih-api/tests/test_integration.py).

## Résultats expérimentaux

Sources : `docs/rapport-experiences.md` § 4, `tawjih-eval/README.md` (P6, Intégration).

| mesure | valeur | étiquette |
|---|---|---|
| passe unique déterministe (ablation), 40 tâches | dev 30 % ; test 30 % [17,5–45] | DEV / TEST |
| graphe (planifier → exécuter → vérifier), 40 tâches | dev 100 % ; test **100 %** [100–100] | DEV / TEST |
| écart graphe − passe unique | +70 [55–82,5] | TEST |
| requêtes simples du dev v2 sans planificateur | 129/129 | DEV |
| étapes par plan | « 3 étapes au plus » (rapport) ; « au plus 2 étapes observées » (README P6) | DEV |
| latence sans LLM | p50 5 ms ; p95 0,16 s (rapport) ; p95 94 ms (README P6) | DEV |
| première passe test avant correctif | 40/40 réussies mais 37/40 validées ; seconde passe 40/40 | TEST |
| parité `/api/chat` (dev2, question posée) | 81 % selon le rapport ; 79 % [72–86] selon le README (Intégration) | DEV |

**Ce que le 100 % mesure** : la mécanique (plan ordonné, dépendances, outils, explication de ce qui manque) sur des
tâches synthétiques dont dev et test **partagent les gabarits de phrases**. Ce n'est **pas** une précision
généralisable à des formulations nouvelles. Les 12 scénarios de démonstration (12/12) sont écrits par l'équipe : ce
ne sont pas une mesure.

## Limites

- Le routeur et le planificateur dépendent de la NLU : une intention mal comprise donne un plan faux (la NLU voie
  rapide fait 64 % d'ensembles d'intentions exacts sur le dev v2, voir 01).
- `DOCUMENTS` est une liste de motifs : « date » correspondait aussi à « candidate » (corrigé le 6 décembre,
  `\bdates?\b`). D'autres déclenchements inutiles de la recherche documentaire restent possibles.
- La troncature à `MAX_ETAPES` peut en théorie retirer `chercher_documents` (dernière étape) sans phrase de
  couverture, car aucune intention ne lui est associée dans `couverture` ; non observé (plans de 3 étapes au plus).
- La vérification ne traite qu'un motif (filière ambiguë) ; une section manquante produit une carte, pas un
  nouveau plan.
- Appelé directement, `executer_agent("ena sc exp")` rend « Ma fhemtekch mli7 » ; l'accusé de profil est ajouté par
  `chat.service.tour` (`_accuse_profil`), pas par le graphe.
- Les tâches du banc sont synthétiques et écrites par l'équipe ; la généralisation relève du test scellé et de
  l'évaluation humaine (voir [10](10-donnees-et-evaluation.md)).
