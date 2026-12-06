# 03 — Mémoire conversationnelle : journal de faits et profil

Code : [`chat/faits.py`](../../tawjih-api/src/tawjih/chat/faits.py),
[`chat/memoire.py`](../../tawjih-api/src/tawjih/chat/memoire.py),
[`chat/service.py`](../../tawjih-api/src/tawjih/chat/service.py),
[`moteur/matieres.py`](../../tawjih-api/src/tawjih/moteur/matieres.py),
[`api/routes_chat.py`](../../tawjih-api/src/tawjih/api/routes_chat.py).

---

## Problème scientifique

Tawjih doit se souvenir de ce que l'élève a dit (section, notes, goûts, intérêts) d'un tour et d'une conversation à
l'autre, à partir d'une compréhension **imparfaite** (voir [01](01-nlu.md)). Contraintes :

- une erreur de compréhension ne doit jamais écraser en silence un fait que l'élève a confirmé ;
- une note mal rangée (matière d'une autre section, hors 0–20) donnerait un score faux sans que personne ne le voie ;
- une question de clarification (« quelle section ? », « tes notes ? ») ne doit pas faire perdre la demande composée
  d'origine (« calcule mon score **et** dis-moi si je peux entrer ») ;
- tout doit rester traçable (qui a dit quoi, quand, ce qui a été remplacé), corrigeable, effaçable, et rien
  d'émotionnel ou d'identifiant ne doit être stocké ([02](02-securite-detresse.md)) ;
- une conversation ne doit jamais être reprise par un autre élève.

## Algorithme et fondements

### Journal de faits (event sourcing) et profil dérivé

Un fait est un tuple $f = (\text{id}, \text{eleve}, \text{cle}, \text{valeur}, \text{statut}, \text{source},
\text{tour\_id}, \text{cree\_le}, \text{remplace\_par}, \text{rejete})$ avec
$\text{statut} \in \{\texttt{confirme}, \texttt{deduit}, \texttt{a\_confirmer}\}$. Le journal n'est jamais modifié
par une correction : on **ajoute** un fait et on pointe l'ancien par `remplace_par`.

$$\text{actif}(f) \iff f.\text{remplace\_par} = \varnothing \;\land\; \lnot f.\text{rejete} \;\land\;
f.\text{statut} \ne \texttt{a\_confirmer}$$

$$\text{profil}(e) = \big\{\, k \mapsto f.\text{valeur} \;:\; f = \max_{\text{id}}\{g \in \text{faits}(e) :
g.\text{cle} = k,\ \text{actif}(g)\} \,\big\}$$

« Remplacé » n'est pas un statut stocké : c'est l'état d'un fait dont `remplace_par` est renseigné. « Rejeté »
(`rejete = true`) marque une contradiction refusée ou un fait oublié.

**Clés fermées** (`faits.cle_valide`) : `section` (7 valeurs), `note:<code>` (code de `matieres.LIBELLES`, valeur
numérique dans [0 ; 20]), `interet:<id>` (8 intérêts, valeur `True`), `gout:<sujet>` (`positive` | `negative`),
`universite:<nom officiel>`, `gouvernorat` (gouvernorats du catalogue), `mobilite` (`reste` | `peut_bouger`). Rien
d'autre : ni nom, ni contact, ni humeur. La ville citée dans un message est un **filtre de la demande**, gardé dans le
`contexte` de la conversation, pas un fait sur l'élève.

### Règles d'écriture (`faits._ecrire`, appelée par `enregistrer`)

| situation (fait actif existant pour la clé) | effet |
|---|---|
| clé ou valeur invalide | rien n'est écrit (journalisé, sans contenu) |
| même valeur ; ancien `deduit`, nouveau `confirme` | l'ancien passe à `confirme` |
| même valeur, autres cas | rien |
| ancien `confirme`, nouveau `deduit` | rien : une déduction ne remet jamais en cause ce que l'élève a confirmé |
| ancien `confirme`, nouveau `confirme` différent | nouveau fait `a_confirmer` + carte `Confirmation` (ancienne / nouvelle valeur) |
| pas d'ancien, ou ancien `deduit` | nouveau fait ; l'ancien reçoit `remplace_par` |

`enregistrer` écrit, depuis un tour compris : la section, chaque note et chaque préférence avec le statut `confirme`
(l'élève l'a dit), les intérêts avec le statut `deduit` (source `deduit_du_message`). Rien pour une intention
`detresse` ou `hors_sujet`.

Autres opérations :

- `choisir` (carte de clarification, page profil) : l'élève choisit lui-même → `confirme`, remplace l'ancien ; clé
  invalide → `FaitInvalide` ;
- `confirmer(fait_id, accepte)` : accepté → le fait `a_confirmer` devient `confirme` et l'ancien est remplacé ;
  refusé → `rejete = true`, l'ancien reste actif ;
- `oublier(cle)` : le fait actif est rejeté (`PUT /api/eleves/{id}/faits` avec `valeur: null`).

### Validation des notes selon la section (`moteur/matieres.py`)

`valider_notes(notes, section)` rend des notes aux codes canoniques ou lève `NotesInvalides` avec **toutes** les
erreurs d'un coup :

1. `canonique` : alias officiels (`AR → A`, `ANG → Ang`, `Inf → Info`…) ; inconnu → `matiere_inconnue` ;
2. si une section est connue : la matière doit appartenir à
   $\mathcal{M}(s) = \{\text{MG}\} \cup \text{coef}_{FG}(s) \cup \bigcup_{f \in \text{offres}(s)} \text{matières}(T_f)$
   (coefficients du FG de `regles_2026.json` et matières des formules T des filières ouvertes à la section) ; sinon
   `hors_section` ;
3. valeur numérique (`note_invalide`) dans [0 ; 20] (`hors_bornes`).

Points d'application (une seule règle) :

| point d'entrée | comportement |
|---|---|
| message tapé (`service._notes_de_section`) | note par note : les notes valides sont gardées, les autres écartées et dites à l'élève |
| carte de notes (`service._reprendre_clarif`, mode `notes`) | tout ou rien : une seule erreur → rien n'est enregistré, la carte est reposée |
| graphe (`graphe._notes_valides` dans `maj_etat`) | note par note, avec la section en vigueur (les anciennes notes d'une autre section restent stockées mais ne sont pas utilisées) |
| outils (`outils.appeler`) | erreur `notes_invalides` rendue par l'outil |
| `PUT /api/eleves/{id}/faits` | `cle_valide` → 422 `fait_invalide` ; `faits.hors_section` → 422 `notes_invalides` avec `details` |
| `/api/fg`, `/api/score`, `/api/scores` | validateur Pydantic `matieres_de_la_section` → 422 de validation |

### Clarification en attente et reprise

La conversation porte un champ `attente` (`jsonb`) :

```text
attente = { "clarif":   Clarif posée (id, mode, suite, codes, nombre…) + {message, historique} si la demande était planifiée,
            "contexte": {sujets, codes, ville, intention} recalculés par la NLU v5 }
```

Reprise :

- **par la carte** : `RequeteChat.clarification.bloc_id` doit être l'`id` de la carte en attente ;
- **par un message tapé** : `_repond_a_l_attente` reconnaît une réponse au mode attendu (`section` si une section est
  comprise, `notes` si des notes, `interets`, `filiere` si un code de la carte ou une seule candidate, `type_nombre`
  si `score` ou `fg`), sauf pour une détresse ou un hors-sujet.

`_reprendre_clarif` complète le profil (`faits.choisir`) puis : si `attente.message` existe (carte posée par le graphe),
**relance toute la demande d'origine** dans `agent.executer_agent`, avec `imposes = {"codes": [choix]}` pour une
carte de filière ; sinon reconstruit la réponse de l'intention `suite` par les gabarits. Si la reprise pose une
nouvelle carte, le message d'origine y est recopié : la même demande sera reprise encore.

### Deux implémentations, un contrat

`Memoire` est un `Protocol` (élèves, conversations, `attente`, tours, faits, effacement, purge) :

| | `MemoireRAM` | `MemoirePG` |
|---|---|---|
| stockage | listes en mémoire du processus, verrou `threading.Lock` | schéma `chat` (`eleves`, `conversations`, `tours`, `faits`), créé à l'initialisation |
| identifiants | `uuid4` pour élèves et conversations, compteur pour tours et faits | `uuid` ; `bigserial` pour tours et faits |
| durée de vie | jusqu'au redémarrage | persistante |
| choix | `TAWJIH_MEMOIRE=ram`, tests, démo fictive, ou PostgreSQL injoignable | défaut (`TAWJIH_MEMOIRE=pg`) |
| effacement | filtrage des listes | `DELETE FROM chat.eleves` + `ON DELETE CASCADE` |

`/api/sante` dit laquelle est active (`memoire`). `MemoirePG.eleve_existe` et `conversation` vérifient le format
(`uuid.UUID`) avant de requêter ; toutes les requêtes sont paramétrées.

### Isolation, effacement, rétention

- **Isolation** : `tour` crée un élève si `eleve_id` est absent ou inconnu ; une conversation n'est reprise que si
  `conv.eleve_id == eleve`, sinon une nouvelle est créée.
- **Effacement** : `DELETE /api/eleves/{id}` → `effacer_eleve` supprime élève, conversations, tours et faits et rend
  les compteurs ; le bouton de réinitialisation du front l'appelle aussi.
- **Rétention** : chaque conversation a `expire_le = création + TAWJIH_RETENTION_JOURS` (30 jours) ; `purger`
  supprime les conversations expirées (et leurs tours, par cascade) ; `purger_si_du` l'appelle au plus une fois par
  heure, déclenchée par `/api/chat`, et réessaie plus tard si elle échoue.
- **Historique en contexte** : les 6 derniers tours de la conversation (`mem.tours(conv.id)`).

## Schéma

```mermaid
stateDiagram-v2
    [*] --> deduit: enregistrer, intérêt
    [*] --> confirme: enregistrer ou choisir
    deduit --> confirme: même valeur confirmée
    deduit --> remplace: nouvelle valeur
    confirme --> remplace: choisir, ou contradiction acceptée
    confirme --> a_confirmer_nouveau: contradiction confirmée, nouveau fait
    a_confirmer_nouveau --> confirme: confirmer accepte
    a_confirmer_nouveau --> rejete: confirmer refuse
    confirme --> rejete: oublier
    remplace --> [*]
    rejete --> [*]
```

```mermaid
sequenceDiagram
    participant E as Élève
    participant S as service.tour
    participant F as faits
    participant G as graphe
    participant M as Memoire
    E->>S: a7sebli score fil 34701 w najem nodkhel ?
    S->>G: executer_agent, voie planifiée
    G-->>S: seuils servis, carte clarif notes
    S->>M: fixer_attente clarif + message d'origine
    E->>S: clarification bloc_id, notes
    S->>S: valider_notes avec la section du profil
    S->>F: choisir note par note, statut confirme
    S->>G: executer_agent message d'origine, profil mis à jour
    G-->>S: score T, seuils, position
    S->>M: fixer_attente vide
```

## Pipeline d'exécution

1. `service.tour` : `eleve_existe` / `creer_eleve`, `conversation` / `creer_conversation` (isolation), lecture de
   `attente`, `F.profil(mem.faits(eleve))`, `mem.tours(conv.id)`.
2. Branche `confirmation` : `F.confirmer` ; tour « oui » / « non » enregistré.
3. Branche `clarification` (id identique à la carte en attente) : tour enregistré avec le libellé choisi,
   `_reprendre_clarif`, recopie du message d'origine dans la prochaine attente.
4. Branche `message` : `v5.comprendre` → `_notes_de_section` (validation note par note) → `mem.ajouter_tour`
   (texte protégé pour une détresse) → `F.enregistrer` (cartes `Confirmation` éventuelles) → profil relu →
   `_repond_a_l_attente` puis `_reprendre_clarif`, sinon `executer_agent` (avec `attente_message` si la voie est
   planifiée).
5. Post-traitement : `_accuse_profil` si l'intention est `inconnue` et que le message a apporté un élément de profil ;
   phrase sur les notes refusées ; `contexte` mis à jour depuis `c.etat` (sauf détresse).
6. Les cartes `Confirmation` sont ajoutées aux blocs ; la première `Clarif` de la réponse devient la nouvelle
   `attente` (`fixer_attente`) ; tour assistant enregistré ; `ReponseChat` rend le profil (`vue_profil`, avec les
   statuts par clé) et le contexte.
7. Hors chat : `GET /api/eleves/{id}/profil?historique=` (faits actifs, ou tout le journal), `PUT …/faits`,
   `POST …/faits/{fait_id}/confirmation`, `DELETE /api/eleves/{id}`.

## Exemples entrée / sortie

Exécution réelle sur `MemoireRAM`, sans LLM, messages et notes fictifs.

`valider_notes({"Ge": 14, "M": 21, "Math": 12}, "sciences_experimentales")` :

```json
[{"matiere": "Ge", "motif": "hors_section", "message": "Gestion (Ge) n'est pas une matière de la section Sciences expérimentales"},
 {"matiere": "M", "motif": "hors_bornes", "message": "note hors de 0–20 pour M : 21"},
 {"matiere": "Math", "motif": "matiere_inconnue", "message": "matière inconnue : Math"}]
```

Une conversation (élève fictif) :

| tour | entrée | réponse (blocs) | journal après le tour |
|---|---|---|---|
| 1 | « ena bac sc exp » | texte + carte `interets` | `(2, section, sciences_experimentales, confirme)` |
| 2 | « 3andi 15 fil gestion w 14 fil maths » | accusé « C'est noté : notes M 14 » + « Je n'ai pas enregistré ces notes, qui ne correspondent pas à ta section : Ge. » | + `(5, note:M, 14.0, confirme)` |
| 3 | « ena bac math » | texte, carte `interets`, carte `confirmation` `{cle: section, ancienne: Sciences expérimentales, nouvelle: Mathématiques}` | + `(12, section, mathematiques, a_confirmer)` ; le fait 2 reste actif |
| 4 | confirmation `fait_id=12, accepte=false` | « D'accord, je garde ce que j'avais. » | fait 12 : `rejete = true` |
| 5 | « s9att fil bac w ma najjamtech nwajeh baba » | texte de soutien + `soutien` | aucun fait ; tour élève stocké `[message non conservé]`, intention `None` |
| 6 | « salam » avec le `conversation_id` du tour 1 mais sans `eleve_id` | — | nouvel élève **et** nouvelle conversation |

Reprise d'une demande composée (autre élève fictif, section sciences expérimentales) : « a7sebli score fil 34701 w
najem nodkhel ? » → trace `planifier:calculer_score,seuils_historiques`, `executer:calculer_score=notes_manquantes,
seuils_historiques=ok`, carte `notes` ; `attente.clarif.message` = le message d'origine. Réponse par la carte avec
MG 14.2, A 13, F 12, Ang 15, PH 11, M 14, SP 15, SVT 16 → huit faits `note:*` confirmés, puis la demande entière est
rejouée : « Ton score T pour la filière 34701 est 159.80 (FG 144.30) … », blocs `score` et `seuils` ; `attente`
vidée. La même carte avec en plus `EP: 17` est refusée en bloc : « Je n'ai rien enregistré : Éducation physique (EP)
n'est pas une matière de la section Sciences expérimentales. »

API (`TestClient`, mémoire vive), élève de section économie et gestion :

```text
PUT /api/eleves/{id}/faits {"cle": "note:SVT", "valeur": 15}
→ 422 {"erreur": "notes_invalides", "message": "Sciences de la vie et de la terre (SVT) n'est pas une matière de la section Économie et gestion", "details": [...]}
PUT /api/eleves/{id}/faits {"cle": "note:Ec", "valeur": 13.5}
→ 200, fait (note:Ec, 13.5, confirme, source "correction")
DELETE /api/eleves/{id}
→ {"efface": true, "lignes": {"conversations": 1, "tours": 2, "faits": 4, "eleves": 1}}
GET /api/eleves/{id}/profil → 404
```

Purge : `purger(maintenant + 31 jours)` sur la mémoire vive supprime les 2 conversations ; les 3 faits de l'élève
restent.

## Choix technologiques et justification

- **Journal append-only plutôt que profil mutable** : chaque valeur garde son tour d'origine, son statut et son
  remplaçant ; une correction n'efface rien, une contradiction est visible et réversible ; le profil est une vue
  recalculée, donc toujours cohérente avec le journal.
- **Confirmation des contradictions** : protège les faits confirmés contre les erreurs de la NLU (intention à 62 %
  sur de vraies questions, voir [01](01-nlu.md)) sans bloquer les corrections volontaires (`choisir`).
- **Une seule règle de validation des notes** pour l'API, le chat, les outils et le profil : une matière inconnue ou
  d'une autre section est refusée **et dite**, jamais ignorée.
- **`attente` minimale** : seule la carte posée et le message d'origine sont gardés ; l'état du dialogue est recalculé
  à chaque tour par la NLU v5 à partir des faits et des tours (une seule source de vérité).
- **PostgreSQL avec repli RAM** : même base que les données officielles et l'index RAG ; la RAM permet les tests et
  une démo sans persistance.
- **Purge déclenchée par le trafic** : pas de planificateur à exploiter ; au plus une requête de purge par heure.

## Alternatives envisagées

| alternative | raison du rejet |
|---|---|
| profil mutable (dernière valeur écrase) | perte de traçabilité ; une erreur de compréhension écraserait une section confirmée sans que l'élève le voie |
| état du dialogue persisté en plus des faits | deux sources de vérité qui divergent ; défaut constaté en démonstration (« un nouveau sujet reprenait la filière du tour précédent »), corrigé en recalculant l'état par la v5 |
| mémoire côté navigateur (ancienne version du front : `data/memoire.ts`, `services/assistant.ts`) | supprimée en P2 : logique métier en double, non testable côté serveur ; un test vérifie son absence |
| ignorer les notes hors section | un score faux sans avertissement : défaut « clés de matières » corrigé à l'intégration |
| purge par tâche planifiée | infrastructure en plus ; la purge horaire au fil du trafic suffit à ce volume |

Aucune mesure chiffrée ne compare ces alternatives ; les rejets reposent sur les défauts constatés et décrits dans
[tawjih-eval/README.md](../../tawjih-eval/README.md).

## Références au code

- [faits.py](../../tawjih-api/src/tawjih/chat/faits.py) : `Profil`, `Profil.connu`, `actifs`, `profil`, `libelle`,
  `_ecrire`, `enregistrer`, `choisir`, `confirmer`, `oublier`, `hors_section`, `cle_valide`, `FaitInvalide`.
- [memoire.py](../../tawjih-api/src/tawjih/chat/memoire.py) : `Fait.actif`, `Memoire`, `MemoireRAM`, `MemoirePG`,
  `SCHEMA`, `_protege`, `retention`, `purger_si_du`, `memoire`, `fixer_memoire`.
- [service.py](../../tawjih-api/src/tawjih/chat/service.py) : `tour`, `_notes_de_section`, `_repond_a_l_attente`,
  `_reprendre_clarif`, `_accuse_profil`, `vue_profil`, `vue_faits`, `RequeteChat`, `ReponseChat`.
- [matieres.py](../../tawjih-api/src/tawjih/moteur/matieres.py) : `valider_notes`, `NotesInvalides`,
  `matieres_de_section`, `canonique`, `LIBELLES`, `ALIAS`, `SECTIONS`.
- [graphe.py](../../tawjih-api/src/tawjih/agent/graphe.py) : `maj_etat`, `_notes_valides`, `executer_agent`
  (`imposes`).
- [routes_chat.py](../../tawjih-api/src/tawjih/api/routes_chat.py) : `chat`, `lire_profil`, `corriger`, `confirmer`,
  `effacer`.
- [schemas.py](../../tawjih-api/src/tawjih/api/schemas.py) : validateur `matieres_de_la_section`.
- Tests : `tests/test_p2.py` (reprise après clarification, contradiction confirmée ou refusée, correction, effacement,
  purge, absence de champ émotionnel), `tests/test_integration.py` (`test_clarification_reprend_la_demande_composee`,
  `test_notes_d_une_autre_section_refusees_dans_la_carte`, `test_correction_de_profil_change_le_calcul`,
  `test_isolation_des_sessions`), `tests/test_p7.py::test_purge_retention_horaire`.

## Résultats expérimentaux

Source : [tawjih-eval/README.md](../../tawjih-eval/README.md) (P2, Intégration) et
[rapport d'expériences](../rapport-experiences.md) § 4.

- **Parité de `/api/chat` (P2)** : la question posée par `/api/chat` est celle de la politique dans 100 % des cas ;
  dev2 : intention 62 %, question 81 %, p95 23 ms ; dev : 92 % / 97 % — DEV.
- **Après intégration** (v5 + graphe) : question posée sur dev2 79 % [72–86], contre 81 % [74–87] avant (cascade v4)
  — DEV ; écart de 2 cas sur 149 (par exemple une comparaison sans section où l'API demande maintenant la section).
  Le rapport (§ 4) indique 81 % après la finalisation, inchangé par celle-ci.
- **Tests de propriétés** : contradiction, reprise, isolation, effacement, rétention, absence de champ émotionnel
  (`tawjih-api/tests`, 209 tests après intégration selon le README d'évaluation). Ce sont des vérifications, pas des
  mesures statistiques.
- **Démonstration** (non une mesure) : SVT corrigée sur la page profil, puis nouvelle conversation : le T est
  recalculé sans rien redemander.

Aucune mesure de la mémoire sur des conversations réelles n'existe.

## Limites

- **Réponse tapée à une carte** (défaut constaté en écrivant cette page, corrigé le 6 décembre, commit `4ae8a76`) :
  « sc exp » tapé après la carte `section` recevait « C'est noté » et la demande d'origine était perdue. Désormais la
  reprise par message suit le même chemin que la carte (carte `notes`, demande d'origine gardée) ; test
  `test_reponse_tapee_a_la_carte_reprend_la_demande`.
- **Rétention partielle** : `purger` ne supprime que les conversations et leurs tours ; les faits (section, notes,
  goûts) et la ligne élève n'expirent jamais, jusqu'à un effacement explicite. Dans PostgreSQL, leur `tour_id` passe à
  `NULL` (`ON DELETE SET NULL`).
- **Validation incohérente selon le canal** : note par note pour un message, tout ou rien pour une carte. Une matière
  réelle du bac absente du FG et des formules T de la section (EP en sciences expérimentales) fait refuser toute la
  carte, alors que la docstring de `matieres_de_section` parle des « matières qu'un bachelier de cette section peut
  avoir ».
- **Changement de section** : les anciennes notes restent dans le profil (visibles, corrigeables) et sont seulement
  filtrées à l'usage.
- **Contradictions limitées aux faits confirmés** : un intérêt déduit est remplacé sans confirmation ; un fait
  `a_confirmer` jamais tranché reste dans le journal (inactif).
- **Pas de contrôle de concurrence** : deux tours simultanés du même élève peuvent écrire deux faits ; le profil prend
  le plus récent par `id`.
- **`MemoireRAM`** : perdue au redémarrage ; le repli automatique sur la RAM quand PostgreSQL ne répond pas fait
  perdre la persistance sans erreur visible pour l'élève (seul `/api/sante` le signale).
- **Le texte de la réponse assistant d'un tour de détresse est conservé** (voir [02](02-securite-detresse.md)).
