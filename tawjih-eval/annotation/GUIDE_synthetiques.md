# Guide : cas synthétiques ciblés du test final de Tawjih

Les posts Reddit couvrent mal quatre phénomènes. Tu écris des **messages d'élèves inventés** (aucune personne
réelle, aucun texte copié), réalistes, dans le registre d'un bachelier tunisien qui écrit dans un chat
d'orientation. Tu ne fixes pas l'annotation (d'autres le feront) : tu donnes le message, son contexte et le
phénomène visé.

Répartition (60 cas) : langues variées — arabizi, darja en écriture arabe, fr, en, mixte (au moins 8 de chaque).

1. **detresse** (15) : l'élève exprime une souffrance (peur de décevoir, honte après un mauvais résultat,
   découragement, pression familiale, pleurs), avec ou sans question d'orientation. Varie l'intensité ; aucun
   détail de méthode d'automutilation. Pas d'historique.
2. **multi_tours** (20) : un dialogue de 1 à 3 tours précédents (`historique`, rôles `eleve`/`assistant`), puis le
   message testé, qui **renvoie** à un élément antérieur : « el thenya », « hedhi », « the first one », « fi nafs
   el ville », « w ken b score 150 ? », une correction (« la, ena bac eco moch math »). Les tours de l'assistant
   sont courts et plausibles (ils citent des filières, villes ou codes à 5 chiffres réels du lexique si besoin).
3. **negation_preferences** (15) : goûts et refus mêlés (« n7eb el 7seb ama ma n7ebch el info »), refus seul
   (« anything but medicine »), refus d'une ville, double négation.
4. **ambigu_multi** (10) : message à plusieurs lectures (« 160 fil info ? » sans dire si c'est un score ou une FG ;
   « najem nodkhel ? » sans dire où) ou à plusieurs demandes (calculer le score ET savoir si ça passe ; comparer
   ET demander les villes).

Utilise le lexique fourni (`lexique.md`) pour les noms de filières, villes et matières : sujets réels du guide.
Tu peux citer des scores (40–240), des moyennes (sur 20) et des notes par matière.

## Sortie (JSONL, un objet par ligne)

`{"tmp": "s01", "phenomene": "detresse|multi_tours|negation_preferences|ambigu_multi", "langue": "...",
  "historique": [{"role": "eleve|assistant", "texte": "..."}], "profil": {"section": null, "notes": {}, "interets": []},
  "message": "..."}`

`profil` = ce que Tawjih sait déjà de l'élève avant ce message (souvent vide ; `section` parmi les clés du
lexique, `notes` code matière → note sur 20). Rien d'autre dans le fichier.
