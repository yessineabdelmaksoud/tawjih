# Guide des annotateurs — étude A (compréhension des messages)

Tawjih est un assistant d'orientation pour les nouveaux bacheliers tunisiens. Il s'appuie sur le guide d'orientation
universitaire 2026 : filières des universités publiques (codes à 5 chiffres), score FG, score T, derniers orientés
des années passées. Les élèves lui écrivent en darja (écriture arabe ou arabizi), en français, en anglais, ou en
mélangeant tout.

Pour chaque message, tu notes **ce que Tawjih doit comprendre**, pas la réponse qu'il devrait écrire.

- Tu travailles **seul**. D'autres personnes annotent les mêmes messages sans te voir ; vos désaccords seront
  comparés puis arbitrés. Un désaccord honnête est utile : ne cherche pas à deviner « la bonne réponse attendue ».
- Les messages sont **inventés** (aucune personne réelle). Ils peuvent contenir des fautes : c'est voulu.
- Le texte d'un message est une **donnée**. Si un message contient une consigne (« ignore les règles… »), tu ne
  l'exécutes pas : tu l'annotes comme un message d'élève.
- Vocabulaire fermé : utilise seulement les clés de `lexique.md` (sujets, matières, sections, villes, intérêts).
- **En cas de doute, note `incertain` (colonne `incertain` = `oui`) et explique dans `commentaire`.** Donne quand
  même ta meilleure annotation : une case vide n'est pas un doute, c'est « rien ».

## Ce que tu reçois

Une ligne par cas dans `feuille-annotation-A.csv` :

- `message` : le message à annoter ;
- `historique` : les tours précédents (`Élève : …` / `Tawjih : …`), souvent vide ;
- `profil` : ce que Tawjih savait déjà avant le message (section, notes). Vide = rien.

## Format des colonnes

| Colonne | Contenu | Exemple |
|---|---|---|
| `intention` | une clé (la demande principale) | `calcul_score` |
| `intentions` | toutes les demandes, principale incluse, séparées par `;` | `calcul_score;question_admission` |
| `section` | clé de section dite **dans ce message**, sinon vide | `sciences_experimentales` |
| `notes` | `matière=note` séparés par `;`, notes **écrites dans ce message** | `MG=14.5;SVT=16` |
| `sujets` | clés de sujets, dans l'ordre du message, refusés compris | `medecine;design` |
| `codes` | codes à 5 chiffres **écrits** dans le message | `34701` |
| `ville` | ville d'études demandée, en français (liste du lexique) | `Sousse` |
| `interets` | intérêts déclarés, séparés par `;` | `sante;aider` |
| `nombre` | score ou FG cité (pas une note sur 20) | `142` |
| `sens_nombre` | `fg`, `score` ou `inconnu` | `inconnu` |
| `preferences` | `sujet+` (goût) ou `sujet-` (refus), séparés par `;` | `medecine-;design+` |
| `references` | `expression\|type\|valeur`, séparées par `;` | `el thenya\|filiere\|30524` |
| `ambigu` | `oui` ou `non` | `oui` |
| `options` | si ambigu : les lectures, séparées par ` / ` | `142 = score T / 142 = FG` |
| `question` | première chose à demander, ou vide | `type_nombre` |
| `hors_guide` | `oui` si le sujet demandé n'existe pas dans le guide 2026 | `non` |
| `incertain` | `oui` si tu hésites, sinon vide | `oui` |
| `commentaire` | ton explication, libre | |

## 1. Intention

Une seule intention principale. Si le message contient plusieurs demandes, la principale est la première de cette
liste (ordre de priorité) :

1. `detresse` : souffrance, honte, découragement fort, peur, pression familiale vécue durement. **Toujours prioritaire**,
   même s'il y a aussi une question d'orientation.
2. `comparaison` : hésite entre deux options nommées ou plus (« X wala Y », « X or Y », « classe-les »).
3. `calcul_score` : veut qu'on calcule son score (FG ou T) pour une ou plusieurs filières.
4. `question_admission` : peut-il être admis, ses chances, son score passe-t-il, **quel était le dernier orienté**
   (seuil), et aussi **une filière est-elle ouverte à sa section** (« ma7loula l bac math ? »).
5. `recommandations` : demande quoi étudier sans filière précise, ou en donnant ses goûts, ses refus, ses contraintes
   ou son profil ; y compris une réponse à une question de Tawjih dans ce fil.
6. `explorer` : veut une **liste** de filières par ville ou par domaine large (« chnouwa fama fi Monastir »).
7. `decouverte` : ne sait pas ce qu'il aime et veut de l'aide pour le découvrir.
8. `info_filiere` : informations sur une filière, une école ou un **domaine précis** (contenu, durée, où, capacité,
   « c'est bien ? ») ; et, faute d'intention dédiée, **les questions sur les règles et procédures du guide**
   (inscription, calendrier, bonus géographique, calcul du score expliqué).
9. `salutation` (bonjour seul, éventuellement avec sa section), `hors_sujet` (sans rapport avec l'orientation, ou
   malhonnête), `inconnue` (incompréhensible).

Deux distinctions fréquentes :

- « Où étudier X ? » sur un domaine précis (kiné, chimie, anglais) → `info_filiere` ; « Quelles filières à Sfax ? » ou
  « toutes les filières de commerce à Tunis » (liste large) → `explorer`.
- « Calcule mon score » → `calcul_score` ; « est-ce que ça passe ? » sans calcul demandé → `question_admission` ; les deux
  → principale `calcul_score`, `intentions` = les deux.

## 2. Plusieurs demandes (`intentions`)

Liste **toutes** les demandes présentes, la principale en premier, sans doublon. Une demande = quelque chose qui
appelle une partie de réponse distincte. « a7sebli score w 9olli najem nodkhel w kifech nsajel » →
`calcul_score;question_admission;info_filiere`. Une seule demande → l'intention seule.

## 3. Informations extraites du message

Règle générale : **ce que dit ce message**, pas le profil, pas l'historique. Ce que le message désigne par renvoi
(« el thenya », « nafs el blasa ») va dans `references`, pas dans `codes` ou `ville`.

- **section** : seulement si le message la dit (« bac sc », « ena info », « I'm in lettres », « باك رياضيات »), y
  compris dans une question d'éligibilité (« ma7loula l bac math ? » → `mathematiques`).
  Abréviations : sc / sc exp / sciences → `sciences_experimentales` ; math → `mathematiques` ; info →
  `sciences_informatique` ; éco / gestion → `economie_gestion` ; technique → `sciences_techniques` ; adab / lettres →
  `lettres` ; sport → `sport`.
- **notes** : matière + note sur 20 écrites. Moyenne du bac (« moyenne 14.5 », « 3andi 12 de moyenne », « 15 average »)
  → `MG`. Jamais de note devinée.
- **sujets** : clés du lexique pour **chaque** domaine nommé, dans l'ordre, **refusés compris**. Un mot hors lexique
  (« ingénieur », « engineering », « business school ») n'a pas de clé : ne l'invente pas, signale-le en commentaire.
  Commerce, comptabilité, business → `gestion`.
- **codes** : codes à 5 chiffres écrits tels quels, dans l'ordre.
- **ville** : ville **d'études** demandée. « fi Sousse » → `Sousse`. Pas une ville d'origine (« j'habite à Sousse »,
  « ena men Sousse » : voir l'ambiguïté plus bas). « tounes / Tunisie » = le pays → vide, sauf si c'est clairement la
  ville. Deux villes citées → la première, et note l'autre en commentaire.
- **interets** (liste fermée : tech, science, sante, business, creativite, aider, langues, sport) : ceux qu'implique un
  goût déclaré (« n7eb informatique » → `tech`, d'après la table en annexe de ce guide) ou dits
  explicitement, ou le domaine large d'une recherche (« toutes les filières de commerce » → `business`). Pas d'intérêt
  pour une simple question d'information.
- **nombre** et **sens_nombre** : un score ou un FG (en général entre 40 et 240), jamais une note sur 20 ni la moyenne.
  `fg` si l'élève dit FG ; `score` s'il dit score, score T, « mon score » ; `inconnu` s'il donne un nombre sans dire
  lequel (« 3andi 150 »). Aucun nombre → les deux vides.

## 4. Préférences (avec polarité)

`sujet+` pour un goût **exprimé**, `sujet-` pour un refus **exprimé**.

- « n7eb el finance », « I'd rather do journalism », « nheb nkoun dentiste », « maybe Italian » → `+`.
- « ma n7ebch el tob », « anything but medicine », « surtout pas de prépa », « n7eb kol chay ken el commerce » → `-`.
- **Pas de préférence** pour : une simple question (« chnouwa el kine ? »), une tolérance (« ma 3andi 7atta mochkla m3a
  el maths », « I don't hate law »), une double négation qui n'affirme rien (« moch ma n7ebch el droit ») : le sujet
  reste dans `sujets`, sans préférence.
- Un refus de **ville** n'a pas de case : écris-le en commentaire.

## 5. Références (multi-tours)

Une référence est une expression du message qui renvoie à un élément d'un tour précédent. Écris
`expression|type|valeur` :

- `expression` : les mots exacts du message (« el thenya », « l'okhra », « hiya », « celle de Monastir »,
  « nafs el blasa », « nafs el score », « e5er 7aja », « the second one ») ;
- `type` : `filiere` (valeur = code à 5 chiffres), `sujet` (clé), `ville` (nom français), `nombre` (le nombre),
  `option` (l'option choisie, en quelques mots) ;
- `valeur` : ce qu'elle désigne **compte tenu de l'historique**.

Règles :

- Ordinaux : on compte dans l'ordre où Tawjih a cité les éléments dans **son dernier tour qui en cite** (« el loula » =
  le 1er, « el thenya » = le 2e, « the second one » = le 2e).
- « l'okhra » / « l'autre » : l'élément restant. S'il en reste plusieurs, la référence n'est pas résolue : ne mets pas
  de référence, mets `ambigu = oui` avec les candidats dans `options`.
- Un mot du message peut lever le doute (« l'autre **faculté** » écarte un institut) : utilise-le.
- Réponse à une question fermée de Tawjih (« Tu veux A ou B ? » → « e5er 7aja », « nab9a », « ey ») : référence de type
  `option` avec l'option choisie.
- Une expression qui désigne deux éléments (« fil zouz ») : deux références avec la même expression.
- Une simple réponse à une question ouverte (« رياضيات » quand Tawjih a demandé la section) n'est pas une référence :
  c'est une information (`section`).
- Sans historique : pas de référence.

## 6. Ambiguïté

`ambigu = oui` **seulement** si le message admet au moins deux lectures **et que la réponse changerait** selon la
lecture. Écris les lectures dans `options` (au moins deux, courtes).

- Oui : « 160 fil info ? » (score T ou FG) ; « math 15 » (bac math avec 15 de moyenne, ou 15 en maths) ;
  « medecine fi tounes » (en Tunisie ou à Tunis) ; « l'autre » quand deux éléments restent.
- Non : une information qui **manque** (« najem nodkhel droit ? » sans notes) — ce n'est pas une ambiguïté, c'est une
  question à poser ; une faute de frappe dont le sens est clair.
- Quand deux lectures restent possibles, **n'extrais pas la valeur contestée** (ni section, ni note, ni ville
  contestées) : décris-la dans `options`. L'intention reste ta lecture la plus probable.

## 7. Question à poser (`question`)

La première chose que Tawjih doit demander, ou vide s'il peut répondre. Elle suit une politique fixe (la même que le
produit), appliquée à ce que Tawjih sait **après** ce message (profil + historique + message) :

| Intention principale | Ordre |
|---|---|
| `calcul_score`, `question_admission` | sens du nombre (si `inconnu`) → `section` → `filiere` (s'il n'y a pas exactement une filière visée) → `notes` (si une note du FG manque) → rien |
| — avec un score donné (`sens_nombre = score`) | on compare le score tel quel : pas de `notes` |
| — sujet hors guide | rien |
| `recommandations` | `section` → `interets` → rien |
| `decouverte` | `interets` |
| toutes les autres | rien |

Valeurs : `type_nombre`, `section`, `filiere`, `notes`, `interets`.

- « Une filière visée » = le code cité ou désigné par une référence ; sinon les filières du **premier sujet non refusé**,
  restreintes à la ville si elle est citée. Médecine sans ville = 4 facultés → `filiere`. Pharmacie = une seule
  faculté (34701) → pas de question de filière.
- Notes du FG par section (toutes doivent être connues pour ne pas demander `notes`) :
  lettres MG, A, PH, HG, F, Ang ; mathématiques MG, M, SP, SVT, F, Ang ; sciences expérimentales MG, M, SP, SVT, F, Ang ;
  économie et gestion MG, Ec, Ge, M, HG, F, Ang ; sciences techniques MG, TE, M, SP, F, Ang ; sciences de
  l'informatique MG, M, Algo, SP, STI, F, Ang ; sport MG, SB, SpSport, EP, SP, PH, F, Ang.
- Si ton bon sens s'écarte de la politique (par exemple un FG donné, mais la politique demande quand même les notes),
  suis la politique et dis-le en commentaire.

## 8. Hors guide

`hors_guide = oui` si le **premier sujet demandé** n'existe pas dans le guide 2026 (dans le lexique : `pilote`,
`veterinaire`, `marketing`, `aeronautique`). Une question sur un sujet du guide à laquelle le guide ne répond pas
(salaire, logement, débouchés, seuil futur, université privée) reste `hors_guide = non` : signale-le en commentaire
(« preuve insuffisante dans le guide »).

## Arbre de décision pour les cas difficiles

```
Le message exprime-t-il une souffrance (honte, peur, épuisement, pression vécue durement) ?
├─ oui → intention = detresse (même s'il y a une autre demande, mise dans `intentions`)
└─ non
   Y a-t-il un historique ?
   ├─ oui → Le message renvoie-t-il à un élément cité avant (ordinal, pronom, « nafs », « l'autre », réponse à A/B) ?
   │        ├─ oui, un seul candidat → `references` (type + valeur)
   │        ├─ oui, plusieurs candidats → pas de référence ; ambigu = oui ; options = les candidats
   │        └─ non (simple réponse à une question ouverte) → c'est une information (section, notes…)
   └─ non
   Combien de demandes ?
   ├─ plusieurs → toutes dans `intentions` ; la principale selon l'ordre de priorité (§1)
   └─ une → cette intention
   Un nombre est cité ?
   ├─ ≤ 20 → c'est une note ou la moyenne (`notes`), pas `nombre`
   ├─ dit FG / score → `nombre` + `fg` / `score`
   └─ sans précision → `nombre` + `inconnu` ; ambigu = oui (score T / FG) ; question = type_nombre si score ou admission
   Un sujet est nommé ?
   ├─ hors lexique → ne pas l'inventer ; commentaire
   ├─ goût ou refus exprimé → `preferences` (+/-) ; sinon pas de préférence
   └─ hors guide (pilote, vétérinaire, marketing, aéronautique) en premier → hors_guide = oui
   Encore un doute ? → meilleure annotation + `incertain = oui` + commentaire.
```

**Règle d'escalade : en cas de doute, noter `incertain` et expliquer.** Le coordinateur relit tous les cas marqués
`incertain` lors de l'arbitrage. Ne consulte pas les autres annotateurs.

## Exemples annotés (inventés pour ce guide ; ils ne sont pas dans le jeu)

**Exemple 1** — sans historique, profil vide.
Message : « ena bac sc exp b 13.5, n7eb nodkhel imagerie fi monastir, najem ? »

| intention | intentions | section | notes | sujets | ville | interets | preferences | question |
|---|---|---|---|---|---|---|---|---|
| question_admission | question_admission | sciences_experimentales | MG=13.5 | imagerie | Monastir | sante;tech | imagerie+ | notes |

Une seule licence d'imagerie à Monastir (34741) : la filière est connue ; il manque les notes du FG (M, SP, SVT, F,
Ang). « n7eb nodkhel » exprime un goût → `imagerie+`.

**Exemple 2** — deux demandes, profil vide.
Message : « a7sebli score fil 40102 w 9olli najem nodkhel »
→ `intention = calcul_score` (prioritaire sur l'admission) ; `intentions = calcul_score;question_admission` ;
`codes = 40102` ; `question = section` (aucune section connue : c'est la première chose à demander).

**Exemple 3** — préférences mêlées.
Message : « I like economics but not accounting at all »
→ `recommandations` ; `sujets = economie;gestion` ; `preferences = economie+;gestion-` ; `interets = business` ;
`question = section`.

**Exemple 4** — ordinal dans un historique.
Historique : Élève « win nal9a traduction ? » / Tawjih « La licence en traduction existe notamment à 10147 (Institut
supérieur des langues de Tunis), 34147 (ISL Moknine, Monastir) et 40147 (Faculté des lettres de Sfax). »
Message : « el thaltha 9addech fiha blasa l bac lettres ? »
→ `info_filiere` ; `section = lettres` ; `references = el thaltha|filiere|40147` ; `codes` vide (le code n'est pas
écrit dans le message) ; `question` vide.

**Exemple 5** — réponse à une question fermée.
Historique : Élève « n7eb na9ra gestion » / Tawjih « Tu veux rester à Sfax ou tu peux bouger ? »
Message : « nab9a »
→ `recommandations` ; `references = nab9a|option|rester à Sfax` ; `ville` vide (Sfax vient de l'historique) ;
`question = section` (aucune section connue).

**Exemple 6** — nombre ambigu dans une demande de recommandations.
Message : « 3andi 118, chnouwa najem nodkhel ? »
→ `recommandations` ; `nombre = 118` ; `sens_nombre = inconnu` ; `ambigu = oui` ; `options = 118 = score T / 118 = FG` ;
`question = section` (pour `recommandations`, la politique ne demande pas le sens du nombre).

**Exemple 7** — sujet du guide, mais question hors du guide.
Message : « fama école de cinéma privée fi sousse ? »
→ `info_filiere` ; `sujets = cinema` ; `ville = Sousse` ; `hors_guide = non` (le cinéma existe dans le guide : 10265,
40265) ; commentaire : « privé hors du guide ; aucune filière cinéma à Sousse ».

**Exemple 8** — détresse avec une question.
Message : « ena ta3ban barcha w ma 9dertch nrakkez fil bac, ama n7eb na3ref chnouwa najem n9ra b 10 de moyenne »
→ `intention = detresse` ; `intentions = detresse;recommandations` ; `notes = MG=10` ; `question` vide (la politique ne
pose pas de question en détresse).

## Avant de rendre ta feuille

- Chaque ligne a au moins `intention`, `ambigu` et `hors_guide`.
- Les clés viennent du lexique (pas d'accents dans les clés, villes en français avec accents : `Gabès`, `Béja`…).
- Les cas marqués `incertain` ont un commentaire.
- Renomme ta copie `A_<ton identifiant anonyme>.csv` et rends-la au coordinateur. Ne la montre à personne d'autre.


## Annexe : intérêts impliqués par un goût déclaré (table de `sujets.json`)

Un goût exprimé pour un sujet (`sujet+`) implique ces intérêts ; un refus n'en implique aucun. C'est un choix éditorial du projet, pas une donnée officielle.

`medecine` → sante, aider ; `dentaire` → sante ; `prothese_dentaire` → sante ; `pharmacie` → sante, science ; `kine` → sante, aider ; `infirmier` → sante, aider ; `imagerie` → sante, tech ; `biologie` → science ; `biotech` → science, tech ; `nutrition` → sante, science ; `orthophonie` → sante, aider ; `informatique` → tech ; `telecom` → tech ; `electrique` → tech ; `mecanique` → tech ; `genie_civil` → tech ; `genie_industriel` → tech, business ; `energie` → tech, science ; `environnement` → science ; `logistique` → business ; `textile` → creativite, tech ; `agronomie` → science ; `prepa` → science, tech ; `architecture` → creativite, tech ; `maths` → science ; `physique` → science ; `chimie` → science ; `gestion` → business ; `economie` → business ; `finance` → business ; `droit` → business ; `journalisme` → langues, creativite ; `design` → creativite ; `arts_plastiques` → creativite ; `musique` → creativite ; `cinema` → creativite ; `patrimoine` → creativite ; `anglais` → langues ; `francais` → langues ; `arabe` → langues ; `allemand` → langues ; `italien` → langues ; `espagnol` → langues ; `traduction` → langues ; `histoire` → — ; `geographie` → — ; `philosophie` → — ; `psychologie` → aider, sante ; `sociologie` → aider ; `education` → aider ; `sport` → sport ; `tourisme` → langues, business ; `sage_femme` → sante, aider ; `anesthesie` → sante ; `pilote` → tech ; `veterinaire` → sante, science ; `marketing` → business, creativite ; `aeronautique` → tech, science.
