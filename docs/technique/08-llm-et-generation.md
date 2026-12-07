# 08 — Passerelle LLM et génération ancrée

> Code : passerelle [`tawjih-api/src/tawjih/llm.py`](../../tawjih-api/src/tawjih/llm.py), masquage
> [`securite.py`](../../tawjih-api/src/tawjih/securite.py), rédaction et validateur
> [`agent/redaction.py`](../../tawjih-api/src/tawjih/agent/redaction.py), filet final `valider` dans
> [`agent/graphe.py`](../../tawjih-api/src/tawjih/agent/graphe.py). L'usage du LLM par la NLU est décrit dans
> `01-nlu.md`.

## Problème scientifique

Un LLM rédige des phrases plus naturelles qu'un gabarit, mais il peut inventer un nombre, attribuer un nombre au
mauvais rôle (le T présenté comme un seuil), citer une page non retrouvée ou promettre une admission. Les données
d'élèves ne doivent pas partir chez un fournisseur non validé. Il faut donc :

1. un point de sortie unique vers les fournisseurs, configurable, avec bascule en cas de panne et mesure du coût ;
2. une génération **ancrée** : le LLM ne voit pas les nombres, il ne manipule que des renvois vers des faits
   vérifiés ;
3. un validateur déterministe qui refuse tout texte non justifié, et un repli déterministe qui marche sans réseau.

## Algorithme et fondements

### Passerelle (`llm.py`)

- **Configuration** par variables d'environnement (lues dans `tawjih-api/.env` sans écraser l'environnement) :
  `TAWJIH_LLM_MODELE` (modèle principal au format LiteLLM), `TAWJIH_LLM_SECOURS` (liste ordonnée), délai, essais,
  cadence par minute, durée de pause de quota. Les clés restent sous leur nom habituel chez chaque fournisseur ; la
  passerelle vérifie seulement leur **présence** (`_cle_presente`), elle ne les journalise jamais.
- **Chaîne ordonnée** `chaine()` : principal puis secours, sans doublon ; les modèles `zai/` (GLM) sont **exclus de
  la bascule automatique** (`SECOURS_EXCLUS`) sauf `TAWJIH_LLM_SECOURS_EXPERIMENTAL=1` (qualité insuffisante mesurée
  sur le dev v2) ; un GLM choisi comme modèle principal reste utilisable.
- **`structure(systeme, contenu, schema, tache, temperature)`** :
  1. `masquer_pii(contenu)` (e-mails, téléphones, noms introduits par « esmi / je m'appelle / my name is… ») ;
  2. pour chaque modèle de la chaîne : sauté s'il est en pause de quota (`_pause`, compteur `sautes`) ; un secours
     sans clé est sauté ; `_cadence()` espace les appels ; `litellm.completion(..., response_format=schema)` ;
  3. **bascule seulement sur erreur du fournisseur** (réseau, quota, refus) ; une erreur 429 / `RateLimitError` met
     le modèle en pause 900 s (`TAWJIH_LLM_PAUSE_QUOTA`) ou 3 600 s si le message parle d'un quota journalier ;
  4. la réponse doit valider `schema.model_validate_json` ; une réponse **hors schéma ne déclenche pas** de bascule :
     elle rend `None` (jamais de texte libre interprété) ;
  5. **compteurs** par tâche (`MESURES`) : appels, échecs, secondes, attente de cadence, jetons, coût, réponses par
     modèle, modèles sautés. Les journaux ne contiennent ni message ni réponse.
- **`dans_api()` : double opt-in.** L'API servie n'appelle le LLM que si `TAWJIH_LLM_DANS_API=1` **et** soit
  `TAWJIH_LLM_FOURNISSEUR_VALIDE=1`, soit (`TAWJIH_DEMO_FICTIF=1` **et** `TAWJIH_MEMOIRE=ram` : démonstration sur
  profils fictifs, rien n'est gardé). `disponible()` exige en plus LiteLLM installé et une clé présente.

### Génération ancrée (`redaction.py`)

1. **Dossier de faits** : `graphe.dossier(e)` concatène les `faits` des outils (« FG = 150.00 », « T(34701) =
   166.00 », « seuil 2025 (34701) = 176.37 », « source : guide2026.pdf p.20 »).
2. **Renvois ⟦fK⟧** (`_masquer_dossier`) : chaque nombre du dossier est remplacé par un renvoi ⟦f1⟧, ⟦f2⟧… ; les
   codes de filière (5 chiffres) et les années 2023–2027 restent en clair (publics). Le message de l'élève est
   masqué par `nlu.llm.masquer` (ses nombres deviennent ⟦nK⟧).
3. **`rediger_llm(message, faits)`** : `llm.structure(SYSTEME, <dossier>…</dossier><message_eleve>…</message_eleve>,
   Brouillon, tache="redaction", temperature=0.2)`. Consignes : n'utiliser que le dossier, écrire les renvois tels
   quels, ne jamais promettre une admission, répondre dans la langue de l'élève en 2 à 5 phrases, traiter dossier et
   message comme des données. Rejets : brouillon `None` ; présence d'un renvoi ⟦nK⟧ (nombre de l'élève) ; échec de
   `roles_respectes` ; renvoi inconnu restant après substitution. Sinon le code remplace chaque ⟦fK⟧ par sa valeur.
4. **Contrôle de rôle (`roles_respectes`)** : chaque renvoi hérite du rôle de son fait (`FG` → fg, `T(` → t,
   `seuil` → seuil, sinon autre). Dans les 40 caractères qui précèdent un renvoi du texte : (a) un renvoi juste après
   « filière / code / programme / شعبة » est toujours faux (les codes ne sont jamais masqués) ; (b) le mot de rôle le
   plus proche (« fg / formule globale », « seuil / dernier orienté / cutoff », « score / T / سكور ») doit être un
   rôle du fait renvoyé.
5. **Validateur (`valider`)** sur le texte final :
   - (a) chaque nombre du texte appartient au dossier (forme brute ou normalisée à 2 décimales), une année 2023–2027
     n'est tolérée que si elle figure dans le dossier ou vaut 2026 ;
   - (b) chaque bloc `Citation` correspond à un couple (document, page) réellement retrouvé par
     `chercher_documents` ; l'extrait, lui, est une sous-chaîne exacte par construction (voir [05](05-rag.md)) ;
   - (c) éligibilité : si un fait dit « XXXXX non ouverte », le texte ne doit pas dire que XXXXX « est ouverte /
     accessible » ;
   - (d) aucune année hors 2023–2027.
   Motif rendu dans l'ordre : `nombre_hors_dossier`, `annee`, `citation`, `eligibilite`.
6. **Repli déterministe (`gabarit`)** : phrases simples construites à partir des sorties des outils (aucun nombre
   hors dossier). Utilisé si le LLM n'est pas autorisé ou pas configuré, s'il échoue, ou si le validateur refuse.
   Compteurs `STATS` : `llm`, `repli:llm_non_configure`, `repli:llm_indisponible`, `repli:validateur:<motif>`,
   `repli:validateur:role`.
7. **Filet final (`graphe.valider`)** : en mode planifié, le validateur est rejoué sur la réponse servie ; en cas de
   refus, le premier texte est remplacé par « Voici ce que j'ai calculé (détails et sources dans les cartes
   ci-dessous). », les textes de couverture et toutes les cartes (calculées) sont conservés ; compteur
   `filet:<motif>`.

## Schéma

```mermaid
flowchart TB
    O["sorties des outils"] --> D["dossier de faits"]
    D --> M["_masquer_dossier : nombres vers renvois fK"]
    MSG["message eleve"] --> MQ["nlu.llm.masquer : nombres vers nK"]
    M --> Q{"dans_api et disponible ?"}
    MQ --> Q
    Q -->|non| G["gabarit deterministe"]
    Q -->|oui| S["llm.structure : masquer_pii, chaine ordonnee"]
    S -->|"None : panne, hors schema"| G
    S --> RR{"roles_respectes et pas de nK ?"}
    RR -->|non| G
    RR -->|oui| SUB["substitution des valeurs"]
    SUB --> V{"valider : nombres, citations, eligibilite, annees"}
    V -->|refus| G
    V -->|ok| T["texte LLM"]
    G --> C["+ couverture + cartes"]
    T --> C
    C --> F{"graphe.valider : filet final"}
    F -->|refus| FR["phrase sans nombre + cartes"]
    F -->|ok| OUT["reponse servie"]
```

## Pipeline d'exécution

1. `graphe.rediger` (mode planifié) → `redaction.rediger(e)`.
2. `dossier(e)` ; `blocs_des_resultats(e)` (cartes et sources, indépendantes du texte).
3. Si `llm.dans_api() and llm.disponible() and faits` : `rediger_llm` → `_masquer_dossier`, `nlu.llm.masquer`,
   `llm.structure` (→ `masquer_pii`, `chaine`, `_completion`, `model_validate_json`), `roles_respectes`,
   substitution ; puis `valider(Reponse([Texte]), faits, e)`.
4. Sinon, ou en cas d'échec : `gabarit(e, faits)`.
5. `couverture(e)` ajoute les explications (voir [04](04-agent-langgraph.md)).
6. `graphe.valider` rejoue `redaction.valider` sur la réponse ; filet final si refus.

## Exemples entrée / sortie

Exécutés le 6 décembre 2026 sans aucun appel réseau : le fournisseur est simulé (`llm._completion` ou
`llm.structure` remplacés dans le script de démonstration), modèles fictifs `mistral/modele-a`, `zai/glm-x`,
`gemini/modele-b`, clés factices.

**Chaîne et double opt-in** :

```text
chaine() → ['mistral/modele-a', 'gemini/modele-b']                 (zai/glm-x exclu)
chaine() avec TAWJIH_LLM_SECOURS_EXPERIMENTAL=1 → ['mistral/modele-a', 'zai/glm-x', 'gemini/modele-b']
dans_api : DANS_API=0 → False ; DANS_API=1 seul → False ; DANS_API=1 + DEMO_FICTIF=1 + MEMOIRE=ram → True ;
           DANS_API=1 + DEMO_FICTIF=1 + MEMOIRE=postgres → False ; DANS_API=1 + FOURNISSEUR_VALIDE=1 → True
```

**Bascule et pause de quota** (le premier modèle lève une erreur 429) :

```text
appel 1 → intention='calcul_score' ; modèles essayés ['mistral/modele-a', 'gemini/modele-b']
          journal : « LLM mistral/modele-a : quota épuisé, sauté pendant 900 s »
appel 2 → intention='calcul_score' ; modèles essayés ['gemini/modele-b']   (modele-a en pause)
appel 3, réponse {"autre": 1} hors schéma → None, sans bascule
compteurs « demo » : appels 3, échecs 1, jetons 84, par_modele {gemini/modele-b: 2}, sautes 1
```

**Masquage du dossier** (faits réels de l'exemple 34701 de [06](06-moteur-de-score.md)) :

```text
['FG = ⟦f1⟧', 'T(34701) = ⟦f2⟧', 'seuil 2023 (34701) = ⟦f3⟧', 'seuil 2024 (34701) = ⟦f4⟧',
 'seuil 2025 (34701) = ⟦f5⟧', 'position de T(34701) : en-dessous']
valeurs : f1 150.00 · f2 166.00 · f3 175.51 · f4 172.19 · f5 176.37
```

**Contrôle de rôle** :

```text
« Ton score pour 34701 est ⟦f2⟧ (FG ⟦f1⟧) ; le dernier orienté 2025 était à ⟦f5⟧. » → True
« Ton score pour la filière ⟦f2⟧ est bon. »                                        → False (renvoi après « filière »)
« Le seuil pour toi est ⟦f2⟧. »                                                     → False (T présenté comme seuil)
```

**`rediger_llm` avec un brouillon simulé** : contenu envoyé au fournisseur
`<dossier> - FG = ⟦f1⟧ / - T(34701) = ⟦f2⟧ / … </dossier> <message_eleve>a7sebli score fil 34701 w najem nodkhel ?
… ⟦n1⟧ ⟦n2⟧ ⟦n3⟧</message_eleve>` ; brouillon « Score-ek T fi 34701 houwa ⟦f2⟧ ; akher wa7ed tqbal fi 2025 kan b
⟦f5⟧, ya3ni enti ta7t. » → texte servi « Score-ek T fi 34701 houwa 166.00 ; akher wa7ed tqbal fi 2025 kan b 176.37,
ya3ni enti ta7t. ». Brouillon « Le seuil 2025 est ⟦f2⟧. » → `None`, `STATS['repli:validateur:role'] = 1`.

**Validateur** :

```text
« Ton score T pour 34701 est 166.00, sous le dernier orienté 2025 (176.37). » → ok
« Ton score T pour 34701 est 168.00. »          → nombre_hors_dossier ['168.00']
« En 2021 le dernier orienté était plus bas. »  → nombre_hors_dossier ['2021'] (annees_hors ['2021'])
« La filière 34701 est ouverte à ta section. » + fait « 34701 non ouverte … » → eligibilite
Citation(guide2026.pdf, page 99) non retrouvée → citation
```

**Masquage PII** : `masquer_pii("a7sebli score fil 34701 ? ena Sami, 22 123 456, sami.fictif@example.com")` →
`"a7sebli score fil 34701 ? ena Sami, ⟦tel⟧, ⟦email⟧"` (le code 34701 n'est pas pris pour un téléphone ; le prénom
sans formule d'introduction n'est pas masqué, voir Limites).

## Choix technologiques et justification

- **LiteLLM** : une seule API pour Mistral, Gemini, OpenAI, Groq, Z.ai ; changer de fournisseur ne touche pas au
  code ; `response_format=schema` demande une sortie JSON structurée ; `drop_params` évite qu'un paramètre refusé
  par un modèle soit fatal.
- **Sortie validée par Pydantic** : aucune réponse libre n'est interprétée.
- **Bascule sur erreur fournisseur seulement** : une réponse hors schéma vient du modèle, pas de la disponibilité ;
  basculer mélangerait des modèles de qualité différente dans une même mesure.
- **Renvois ⟦fK⟧** : le LLM ne voit ni les notes ni les scores ; il ne peut pas recopier un nombre faux, seulement
  un renvoi, et le contrôle de rôle vérifie la place de ce renvoi.
- **Gabarit par défaut** : la rédaction LLM n'apporte pas encore de valeur mesurable (rapport § 6).

## Alternatives envisagées

| alternative | statut | raison (chiffres du rapport / README) |
|---|---|---|
| GLM-4.5-flash dans la bascule automatique | exclu | dev v2 : question à poser 69 % contre 77 % sans LLM, cas exacts 36 % contre 40 %, p95 11,3 s, 14/143 réponses hors schéma |
| laisser le LLM voir les nombres et valider après coup | rejeté | le validateur de nombres seul laissait passer des erreurs d'attribution (« ton score pour la filière 166.00 ») trouvées en démonstration le 6 décembre |
| rédaction LLM par défaut | non retenue | GLM : 22/37 rédactions servies, 4 refusées, 11 inexploitables, p95 8,2 s ; qualité inégale (mélange de langues, clé brute) ; Gemini 3.1 flash-lite avec contrôle de rôle : 8/37 servies, p50 5,0 s contre 5 ms pour le gabarit |
| LLM appelé pour de vrais élèves | bloqué | fournisseur gratuit pouvant entraîner sur les données : confidentialité non validée |

## Références au code

- [llm.py](../../tawjih-api/src/tawjih/llm.py) : `_charger_env`, `modele`, `dans_api`, `secours`,
  `SECOURS_EXCLUS`, `chaine`, `_cle_presente`, `disponible`, `_pause_quota`, `_quota`, `_options`, `Compteur`,
  `Mesures`, `MESURES`, `_cadence`, `_completion`, `structure`.
- [securite.py](../../tawjih-api/src/tawjih/securite.py) : `masquer_pii`, `contient_pii`.
- [redaction.py](../../tawjih-api/src/tawjih/agent/redaction.py) : `NOMBRE`, `ANNEES_OK`, `STATS`,
  `nombres_du_dossier`, `gabarit`, `Brouillon`, `SYSTEME`, `_masquer_dossier`, `rediger_llm`, `_ROLE_FAIT`,
  `_MOTS_ROLE`, `_APRES_FILIERE`, `roles_respectes`, `rediger`, `valider`.
- [graphe.py](../../tawjih-api/src/tawjih/agent/graphe.py) : `dossier`, `rediger`, `valider` (filet final).
- Tests : [test_p7.py](../../tawjih-api/tests/test_p7.py) (dont `test_role_des_nombres_verifie`),
  [test_llm_secours.py](../../tawjih-api/tests/test_llm_secours.py).

## Résultats expérimentaux

Sources : `docs/rapport-experiences.md` § 6, `tawjih-eval/README.md` (P3, P7, « Rédaction LLM réelle »).

| tâches de dev (37 réponses planifiées) | sans LLM | GLM-4.5-flash (5 déc.) | Gemini 3.5 flash-lite (5 déc.) | étiquette |
|---|---|---|---|---|
| rédactions LLM servies | 0 (gabarit) | 22/37 | 0/37 (quota épuisé) | DEV |
| refusées par le validateur | — | 4 | — | DEV |
| inexploitables | — | 11 | — | DEV |
| **nombres non justifiés servis** | **0** | **0** | 0 | DEV |
| p50 / p95 de bout en bout | 5 ms / 0,10 s | 2,1 s / 8,2 s | — | DEV |

- 40 tâches de **test**, sans LLM : 0 nombre non justifié servi, taux de repli 100 % (37 réponses planifiées, LLM
  non configuré), p50 5 ms, p95 0,10 s, max 7,6 s (démarrage à froid des modèles RAG). Avec LLM : à mesurer.
- **Après le contrôle de rôle** (rapport, annexe A ; `gemini/gemini-3.1-flash-lite`, 40 tâches de **dev**, NLU sans
  LLM ; le test de rédaction n'a pas été relancé) :

  | 40 tâches de dev | valeur | étiquette |
  |---|---|---|
  | réponses planifiées (passent par la rédaction) | 37 | DEV |
  | appels LLM | 37, 0 échec réseau, 15 605 jetons, 0,008 $ | DEV |
  | brouillons LLM servis | **8 / 37 (22 %)** | DEV |
  | refusés par le contrôle de rôle | 22 | DEV |
  | refusés autrement (renvoi ⟦nK⟧, renvoi non résolu) | 7 | DEV |
  | nombres non justifiés servis | **0** | DEV |
  | réponses valides (gabarit ou LLM) | 40 / 40 | DEV |
  | latence de bout en bout p50 / p95 / max | 5,0 s / 10,0 s / 25,1 s | DEV |

  Le contrôle est **strict** : la part des 22 rejets qui visaient un brouillon en réalité correct n'est pas mesurée
  (les brouillons rejetés ne sont pas journalisés). Conclusion du rapport : la rédaction LLM n'apporte pas de valeur
  mesurable ; **NON CONCLUANT sur la qualité** ; le gabarit reste la rédaction par défaut.
- Clarté (≥ 4/5) : à juger par des humains (`humain/PROTOCOLE_clarte.md`) : **non passé**.

## Limites

- Le contrôle de rôle est lexical (40 caractères, mots-clés fr / darja / ar / en) : une formulation sans mot de
  rôle passe ; un mot de rôle d'une autre langue que celles listées n'est pas reconnu ; à l'inverse il rejette
  22 brouillons sur 37 en dev, sans mesure de ses faux rejets. Le temps d'appel au LLM est payé même quand le
  brouillon est rejeté.
- Le validateur vérifie qu'un nombre est dans le dossier, pas qu'une phrase est vraie (« ton score est au-dessus »
  avec les bons nombres mais une mauvaise conclusion n'est pas détecté) ; seule l'éligibilité « non ouverte » est
  contrôlée sémantiquement.
- Le contrôle des citations porte sur (document, page) ; l'exactitude de l'extrait est garantie en amont par
  `rag.extrait`, pas revérifiée par le validateur.
- `masquer_pii` ne masque un nom que s'il suit une formule d'introduction (« esmi », « je m'appelle »…) ou une
  signature ; un prénom isolé (« ena Sami ») passe.
- La qualité des textes LLM n'a pas été jugée par des humains ; la rédaction LLM reste désactivée par défaut et
  coupée pour de vrais élèves.
