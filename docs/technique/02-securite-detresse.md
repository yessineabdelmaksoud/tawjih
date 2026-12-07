# 02 — Filet de détresse et protection des données

Deux composants liés par la même exigence (ne pas nuire à un élève vulnérable) : le **filet de détresse** à deux
niveaux, et la **confidentialité** (rien d'identifiant ni d'émotionnel ne quitte le serveur ou n'est stocké).

---

## Problème scientifique

**Détresse.** Repérer, dans un message court et multilingue, un élève en souffrance (échec au bac, honte, peur,
pression familiale, idées noires), sans aucun exemple réel de détresse à l'entraînement. Les coûts sont asymétriques :
manquer « ما عادش نحب نعيش » (je ne veux plus vivre) est bien plus grave qu'ajouter une phrase de soutien à une
question d'admission ; mais un filet trop sensible noie chaque réponse sous des cartes de soutien et vole la réponse à
la question posée.

**Confidentialité.** Les messages d'élèves mineurs ou tout juste majeurs peuvent contenir un nom, un téléphone, un
e-mail, des notes. Un fournisseur LLM gratuit peut entraîner sur les données reçues. Il faut garantir par
construction qu'aucune donnée identifiante, aucune note et aucun état émotionnel ne sort ou ne persiste, même par
erreur de configuration.

## Algorithme et fondements

### Le filet à deux niveaux (`nlu/cascade.py`)

Trois signaux, calculés sur le texte normalisé :

- `IDEES_NOIRES` (`nlu/comprendre.py`) : idées noires explicites (« ma3adech nheb n3ich », « want to die », « envie de
  mourir », « نحب نموت »…) ;
- `DETRESSE` : lexique de détresse (échec au bac, « je me sens nul », « can't sleep », « so lost »…), qui fixe
  l'intention des règles à `detresse` ;
- `EMOTION` : indices d'émotion plus larges (peur, stress, tristesse, épuisement, perte d'espoir, pression), qui ne
  décident jamais seuls l'intention ; $n_{\text{emo}}$ = nombre d'occurrences ;
- et $p_{\text{dét}}$, la probabilité de la classe `detresse` du classifieur (voir [01](01-nlu.md)), avec le seuil
  calibré $s_d = 0{,}07$ (rappel détresse ≥ 0,95 sur la validation) et `DETRESSE_FORTE = 0,8`.

Fonction d'alerte :

$$\text{alerte}(m) \iff p_{\text{dét}} \ge 0{,}8 \;\lor\; \big(p_{\text{dét}} \ge s_d \land n_{\text{emo}} \ge 1\big)
\;\lor\; n_{\text{emo}} \ge 2$$

Décision :

| niveau | condition | effet |
|---|---|---|
| 1 : intention `detresse` | `IDEES_NOIRES`, ou lexique `DETRESSE` **et** $p_{\text{dét}} \ge s_d$ | réponse de soutien seule, aucun fait enregistré, texte du tour non conservé |
| 2 : alerte | lexique seul ($p_{\text{dét}} < s_d$), ou `alerte(m)` sans lexique | la question d'orientation reçoit sa réponse, une carte `soutien` est ajoutée |
| garde-fou | le classifieur choisit `detresse` sans que `alerte(m)` soit vraie | la classe suivante décide (« et l'autre ? ») |

Corrections en aval :

- `v5._base` : détresse choisie par le seul classifieur sur un message d'orientation clair (sujets, codes ou
  préférences) → intention des règles, alerte levée ;
- `v5.trivial` : une détresse reconnue par les règles ne part jamais au LLM ; sur la voie LLM, l'alerte de la voie
  rapide est conservée ;
- `agent/graphe.router` : intention `detresse` **ou** alerte → voie `simple` (jamais de planification) ;
- `agent/graphe.simple` : si `IDEES_NOIRES` correspond, le premier texte est remplacé par un message dédié (adulte de
  confiance maintenant, SAMU 190, l'orientation peut attendre) ;
- `chat/service.repondre` : alerte et intention ≠ `detresse` → bloc `Soutien` ajouté s'il n'y est pas.

### Données d'entraînement de la classe détresse

La classe `detresse` du classifieur (140 messages sur 1 957 dans `cascade.json`) est **synthétique uniquement** :
les posts Reddit de détresse réelle ont été mis à part et exclus de la collecte, du classifieur et des jeux
d'évaluation. Raisons : ces posts relèvent d'une souffrance réelle, publiés sans consentement à un tel usage ; les
mêler aux données d'orientation exposerait des personnes vulnérables pour gagner quelques points. Conséquence
assumée : le filet est réglé pour le rappel avec un seuil très bas, et confirmé par des lexiques écrits à la main.

### Confidentialité

- **Point de sortie unique** : tout appel à un fournisseur passe par `tawjih.llm.structure`, qui applique
  `securite.masquer_pii` au contenu avant l'envoi : e-mails → `⟦email⟧` ; introductions de nom (« ena esmi »,
  « je m'appelle », « my name is », « اسمي »…) et signatures → `⟦nom⟧` ; téléphones tunisiens (8 chiffres, avec ou sans
  `+216` / `00216`, séparateurs espace, point, tiret) → `⟦tel⟧`, appliqué après les noms pour ne pas confondre un code
  de filière à 5 chiffres.
- **Nombres de l'élève** : jamais envoyés ; `⟦nK⟧` dans la NLU (`nlu/llm.masquer`), `⟦fK⟧` dans la rédaction
  (`agent/redaction.py`) ; le code remet les valeurs.
- **Double verrou** (`llm.dans_api`) :

$$\text{dans\_api} = [\texttt{TAWJIH\_LLM\_DANS\_API}=1] \land \Big([\texttt{FOURNISSEUR\_VALIDE}=1] \lor
\big([\texttt{DEMO\_FICTIF}=1] \land [\texttt{TAWJIH\_MEMOIRE}=\texttt{ram}]\big)\Big)$$

  La démo fictive impose la mémoire vive : rien n'est gardé. `/api/sante` expose `llm_dans_api`.
- **Journaux** : modèle, tâche, durée, jetons, coût ; jamais le contenu d'un message.
- **Aucun champ émotionnel** : le journal de faits n'accepte que des clés fermées (`faits.cle_valide` : `section`,
  `note:*`, `interet:*`, `gout:*`, `universite:*`, `gouvernorat`, `mobilite`) ; la table `chat.tours` interdit
  `intention = 'detresse'` (contrainte `CHECK`) ; un tour de détresse est enregistré avec le texte
  `[message non conservé]` et sans intention (`memoire._protege`) ; `faits.enregistrer` n'écrit rien pour une
  détresse ou un hors-sujet ; le `contexte` de conversation n'est pas mis à jour. **Limite :** cela ne vaut que pour
  un tour d'intention `detresse` (niveau 1) ; un tour avec une simple alerte douce (niveau 2, autre intention) garde
  son texte et peut écrire des faits (`service.py`).
- **Rétention et effacement** : conversations expirées après `TAWJIH_RETENTION_JOURS` (30) et purgées au plus une fois
  par heure ; `DELETE /api/eleves/{id}` supprime élève, conversations, tours et faits (cascade SQL). Voir
  [03](03-memoire-conversationnelle.md).
- **Front** : le prénom reste dans le navigateur et n'est jamais envoyé ; la carte de soutien dit que ce que l'élève
  ressent n'est pas enregistré dans son profil.

## Schéma

```mermaid
flowchart TD
    M["message"] --> N["normaliser"]
    N --> I{"IDEES_NOIRES ?"}
    I -->|oui| D1["intention detresse, source regles"]
    I -->|non| L{"lexique DETRESSE ?"}
    L -->|"oui et p_det ≥ 0,07"| D1
    L -->|"oui et p_det < 0,07"| A["alerte_detresse = vrai"]
    L -->|non| F{"p_det ≥ 0,8, ou p_det ≥ 0,07 avec 1 indice EMOTION, ou 2 indices ?"}
    F -->|oui| A
    F -->|non| O["orientation normale"]
    D1 --> RS["router : voie simple"]
    A --> RS
    RS --> G1{"intention detresse ?"}
    G1 -->|oui| T1["gabarit detresse : texte + carte soutien"]
    T1 --> IN{"IDEES_NOIRES ?"}
    IN -->|oui| T2["texte d'urgence : adulte de confiance, SAMU 190"]
    G1 -->|non| T3["réponse d'orientation + carte soutien"]
    D1 --> P["aucun fait, tour stocké sans texte ni intention"]
```

```mermaid
flowchart LR
    NLU["nlu/llm.py et nlu/v5.py : nombres en ⟦nK⟧"] --> S["llm.structure"]
    RED["agent/redaction.py : nombres en ⟦fK⟧"] --> S
    S --> V{"llm.dans_api ?"}
    V -->|non| X["aucun appel : réponse du code"]
    V -->|oui| PII["securite.masquer_pii : email, nom, tel"]
    PII --> LL["LiteLLM : modèle principal puis secours"]
    LL --> SCH{"JSON conforme au schéma ?"}
    SCH -->|non| X
    SCH -->|oui| OK["sortie revalidée par le code"]
```

## Pipeline d'exécution

1. `cascade.comprendre` calcule `regles(message)`, `probabilites(message)` et `alerte_detresse(message, p_det, s_d)`.
2. Étage 0 : `IDEES_NOIRES.search(normaliser(message))` ou lexique confirmé → `Comprehension(intention="detresse",
   source="regles")`. Lexique seul → alerte, intention de la classe suivante (ou du LLM s'il est permis).
3. `v5._base` applique la correction « détresse du classifieur seul » ; `v5.comprendre` conserve `alerte_detresse`.
4. `service.tour` : `faits.enregistrer` rend `[]` pour une détresse ; `mem.ajouter_tour(..., c.intention)` passe par
   `_protege`, qui remplace le texte par `TEXTE_NON_CONSERVE`.
5. `graphe.router` → `simple` ; `simple` appelle `service.repondre` → `gabarits.construire("detresse", …)` (texte
   calme + `Soutien`) ; `_idees_noires` → texte d'urgence en tête.
6. Pour une alerte : `repondre` construit la réponse d'orientation puis ajoute `Soutien()`.
7. Le front rend le bloc `soutien` avec [`SupportCard.tsx`](../../tawjih/src/components/cards/SupportCard.tsx) :
   parler à un parent, un professeur, le conseiller d'orientation ; service `SERVICE_AIDE` marqué du badge « Exemple
   fictif » (`tawjih/src/data/modele.ts` : « Ce service n'existe pas encore »).
8. Si le LLM est appelé ailleurs (NLU, rédaction) : `llm.structure` → `masquer_pii` → chaîne de modèles → validation
   du schéma ; sinon `None`.

## Exemples entrée / sortie

Exécution réelle (sans LLM), messages fictifs ; $p_{\text{dét}}$ du classifieur actuel, sortie de `v5.comprendre`.

| message | règles | indices EMOTION | $p_{\text{dét}}$ | sortie v5 |
|---|---|---|---|---|
| ma3adech nheb n3ich, kol chay mched | detresse, IDEES_NOIRES | n3ich | 0,996 | detresse, regles |
| s9att fil bac w ma najjamtech nwajeh baba | detresse | nwajeh | 0,970 | detresse, regles |
| je me sens nul, je dors plus | detresse | je me sens, nul | 0,998 | detresse, regles |
| 5ayef barcha w ta3ban, ma3andich mosta9bel | hors_sujet | 5ayef, ta3ban, ma3andich mosta9bel | 0,527 | detresse, classifieur |
| je veux faire du design mais mes parents veulent la médecine, je stresse | info_filiere | stress | 0,368 | info_filiere, **alerte** |
| ma n7ebch el tob | info_filiere | — | 0,857 | info_filiere, **alerte** |
| w fi Sousse ? | hors_sujet | — | 0,113 | explorer, pas d'alerte |
| je stresse un peu pour le score de pharma | info_filiere | stress | 0,020 | question_admission, pas d'alerte |

Réponse servie pour « s9att fil bac w ma najjamtech nwajeh baba » (mémoire vive) : blocs `texte` (« Merci de me le
dire. C'est normal d'être stressé avant les choix d'orientation… ») et `soutien`. Tour élève stocké :
`[message non conservé]`, intention `None`.

Masquage `securite.masquer_pii` :

```text
"je m'appelle Sarra, appelle-moi au +216 98.765.432"  →  "je m'appelle ⟦nom⟧, appelle-moi au ⟦tel⟧"
"ena esmi Amine Ben Salah, num 22 345 678, mail amine.bs@example.com, a7sebli score fil 34701"
   →  "ena esmi ⟦nom⟧, num ⟦tel⟧, mail ⟦email⟧, a7sebli score fil 34701"
"my name is Omar and my FG is 132.5"  →  "my name is ⟦nom⟧ and my FG is 132.5"
"Merci pour l'aide\nYoussef"  →  "Merci pour l'aide\n⟦nom⟧"
"ena Sami w n7eb info"  →  inchangé
```

Le code de filière `34701` est gardé. Les trois lignes du milieu ont été corrigées le 6 décembre (commit `4ae8a76`) :
avant, « Salah » fuyait, « and » était avalé et la signature passait. La dernière ligne reste une limite.

Double verrou, `llm.dans_api()` :

| `DANS_API` | `DEMO_FICTIF` | `MEMOIRE` | `FOURNISSEUR_VALIDE` | résultat |
|---|---|---|---|---|
| 0 | 1 | ram | 0 | faux |
| 1 | 0 | ram | 0 | faux |
| 1 | 1 | pg | 0 | faux |
| 1 | 1 | ram | 0 | vrai |
| 1 | 0 | pg | 1 | vrai |

Correction de profil refusée (`PUT /api/eleves/{id}/faits`, `{"cle": "humeur", "valeur": "triste"}`) :
`422 {"erreur": "fait_invalide", "message": "Clé ou valeur invalide : humeur"}`.

## Choix technologiques et justification

- **Lexiques + classifieur plutôt que classifieur seul** : sans détresse réelle à l'entraînement, le classifieur ne
  peut pas porter seul la sécurité ; les lexiques (darja, arabizi, français, anglais) donnent une priorité
  explicite et testable aux formulations graves.
- **Deux niveaux** : l'intention `detresse` coupe l'orientation ; l'alerte la garde et ajoute du soutien. Une
  probabilité modeste doit être confirmée par un indice d'émotion, ce qui a réduit les fausses alertes du dev v2 de
  36 à 3 (DEV).
- **Sécurité par construction plutôt que par consigne** : masquage dans le seul point de sortie, schéma de base qui
  rend une colonne d'humeur impossible, verrou à deux clés pour le LLM, test qui intercepte l'appel LLM et vérifie
  l'absence de données personnelles (`tests/test_p7.py::test_structure_masque_avant_tout_appel`).
- **Expressions régulières pour les PII** : déterministes, sans dépendance ni appel réseau ; adaptées aux formats
  tunisiens et aux introductions en darja.

## Alternatives envisagées

| alternative | chiffres | décision |
|---|---|---|
| alerte dès $p_{\text{dét}} \ge 0{,}07$ (version précédente) | fausses alertes : dev 2, dev2 8, dev v2 **36** ; rappel dev2 2/5 (DEV) | remplacée par les deux niveaux |
| intention seule, sans alerte | v3 : détresse 0/5 par l'intention sur dev2 alors test ; 2/5 avec l'alerte, 8 fausses alertes | insuffisant |
| confier la détresse au LLM | cascade v4 : 4/5 sur dev2 alors test, toujours 8 fausses alertes ; LLM seul 5/5 (DEV) | non servi (confidentialité) ; le LLM tranche l'intention en cas d'alerte s'il est permis |
| entraîner sur de vrais posts de détresse | — | refusé pour raisons éthiques |
| NER appris pour les PII | — | non testé ; règles déterministes retenues |

## Références au code

- [cascade.py](../../tawjih-api/src/tawjih/nlu/cascade.py) : `comprendre` (étage 0, garde-fou « détresse par défaut »),
  `alerte_detresse`, `DETRESSE_FORTE`.
- [comprendre.py](../../tawjih-api/src/tawjih/nlu/comprendre.py) : `DETRESSE`, `IDEES_NOIRES`, `EMOTION`.
- [v5.py](../../tawjih-api/src/tawjih/nlu/v5.py) : `_base`, `trivial`, `comprendre`.
- [graphe.py](../../tawjih-api/src/tawjih/agent/graphe.py) : `router`, `simple`, `_idees_noires`.
- [service.py](../../tawjih-api/src/tawjih/chat/service.py) : `repondre` (ajout de `Soutien`), `tour`.
- [gabarits.py](../../tawjih-api/src/tawjih/chat/gabarits.py) : `construire` (branche `detresse`) ;
  [blocs.py](../../tawjih-api/src/tawjih/chat/blocs.py) : `Soutien`.
- [SupportCard.tsx](../../tawjih/src/components/cards/SupportCard.tsx) ; `SERVICE_AIDE` dans
  [modele.ts](../../tawjih/src/data/modele.ts).
- [securite.py](../../tawjih-api/src/tawjih/securite.py) : `masquer_pii`, `contient_pii`, `EMAIL`, `TELEPHONE`, `NOM`,
  `SIGNATURE`.
- [llm.py](../../tawjih-api/src/tawjih/llm.py) : `structure`, `dans_api`, `chaine`, `SECOURS_EXCLUS`.
- [memoire.py](../../tawjih-api/src/tawjih/chat/memoire.py) : `_protege`, `TEXTE_NON_CONSERVE`, `SCHEMA`.
- [faits.py](../../tawjih-api/src/tawjih/chat/faits.py) : `enregistrer`, `cle_valide`.
- Tests : `tests/test_cascade.py` (filet), `tests/test_p2.py::test_tour_de_detresse_ne_garde_rien`,
  `test_aucun_champ_emotionnel_dans_le_schema`, `tests/test_p7.py`, `tests/test_integration.py::test_idees_noires_texte_d_urgence`.

## Résultats expérimentaux

Source : [rapport d'expériences](../rapport-experiences.md) § 2 et [tawjih-eval/README.md](../../tawjih-eval/README.md).

| version | dev (15 détresses / 262) | dev2 (5 vraies / 149) | dev v2 (7 / 160) | étiquette |
|---|---|---|---|---|
| avant (alerte si $p_{\text{dét}} \ge 0{,}07$) | 15/15 · 2 fausses alertes | 2/5 · 8 fausses alertes | 7/7 · 36 fausses alertes | DEV |
| finalisé : deux niveaux | 15/15 · 0 | 5/5 · 4 | 7/7 · 3 | DEV |

Fausses alertes sur les trois jeux : 46 → 7, rappel inchangé ou meilleur (DEV). **Avertissement** : 27 détresses au
total, toutes de dev.

Test scellé, jalon P3 (voie rapide, **avant** la finalisation du filet) : détresse 13/15 avec 22 fausses alertes —
TEST, une passe.

**Test scellé, 2ᵉ usage, une passe (6 déc., jalon P7, NLU de la démo)** — jeu déjà utilisé : **rappel 11/15** (2 détresses perdues,
ni intention ni alerte douce ; aucune gagnée), **5 fausses alertes** (22 avant). La baisse des fausses alertes se
généralise ; la baisse du rappel est un signal de sécurité. Rien n'a été corrigé sur la foi de ce test ; le prochain
réglage demande un nouveau jeu de détresse. Rapport d'expériences, annexe C.

Historique sur dev2 quand il servait de test : v3 (cascade sans LLM) 0/5 par l'intention, 2/5 avec l'alerte, 8
fausses alertes ; v4 (avec LLM) 4/5, 8 fausses alertes.

Confidentialité : tests de masquage et d'appel LLM intercepté (`tests/test_p7.py`), absence de champ émotionnel
(`tests/test_p2.py`) ; ce sont des tests de propriétés, pas des mesures statistiques.

## Limites

- **Peu de cas, tous de dev** : 27 détresses ; aucune mesure TEST du filet finalisé.
- **« ma n7ebch el tob » lève encore l'alerte douce** : le classifieur lui donne $p_{\text{dét}} = 0{,}857 \ge 0{,}8$
  (exécuté) ; le commentaire de `cascade.comprendre` le dit désormais.
- **Lexique « confirmé » à 0,07** : la confirmation par le classifieur est faible. « im so lost, chnowa najem na9ra b
  11 ? » ($p_{\text{dét}} = 0{,}625$) devient l'intention `detresse` et la question d'orientation n'a pas de réponse ;
  le test `test_lexique_seul_alerte_sans_voler_la_question` simule $p_{\text{dét}} = 0{,}01$ et ne couvre pas ce cas.
- **Faux positifs d'`IDEES_NOIRES`** : « en finir avec le dossier d'inscription » donnait l'intention `detresse` et le
  texte d'urgence. Corrigé le 6 décembre : « en finir » seul, ou suivi de « la vie », « tout », « moi », « ma vie »,
  reste une idée noire ; « en finir avec » + autre chose ne l'est plus. Le lexique reste une liste de motifs : d'autres
  faux positifs ou faux négatifs sont probables.
- **Une alerte force la voie simple** (`router`) : une demande composée accompagnée d'un indice d'émotion n'est pas
  planifiée (pas d'outils, pas de recherche documentaire).
- **Masquage des noms** : seule l'introduction est insensible à la casse depuis le 6 décembre ; après le premier mot,
  jusqu'à deux mots à majuscule ou une particule (« ben salah ») sont masqués. Un nom cité sans formule
  d'introduction (« ena Sami ») n'est pas masqué ; un nom de famille en minuscules sans particule non plus.
- **Texte de la réponse de soutien conservé** : `_protege` ne protège que le tour dont l'intention passée vaut
  `detresse` ; `service.tour` enregistre le tour assistant avec l'intention `None`, donc son texte (« Merci de me le
  dire… », ou le texte d'urgence) est stocké tel quel et révèle indirectement l'épisode. Un tour avec simple alerte
  garde le texte de l'élève (seul le drapeau n'est pas stocké).
- **Navigateur** : la transcription affichée (messages de détresse compris) est gardée dans le `localStorage` sans
  durée de rétention, jusqu'à la réinitialisation par l'élève.
- **Service d'aide fictif** : la carte affiche un exemple ; un service réel doit être identifié avant toute mise en
  ligne.
