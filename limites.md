# Tawjih — limites, dites honnêtement

État au 6 décembre 2026. Détail et chiffres : [`rapport-experiences.md`](rapport-experiences.md) ; limites par
composant : section « Limites » de chaque fichier de [`technique/`](technique/).

## 1. Ce que les chiffres ne prouvent pas

- **Les gains de finalisation de la NLU ne se généralisent pas.** Sur dev v2 : 64 % d'ensembles d'intentions exacts,
  80 % de demandes multiples, 94 % de références, F1 ambiguïté 0,76. Sur le test scellé (une passe, 6 déc., jeu déjà
  utilisé une fois) : demandes multiples 3 % et références 33 %, inchangées ; F1 ambiguïté 0,34 → 0,20. Seules
  l'extraction (notes +4,8 points) et la latence progressent.
- **Filet de détresse, test scellé** : fausses alertes 22 → 5, mais **rappel 13/15 → 11/15**. Signal de sécurité à
  traiter, sur un nouveau jeu de détresse, avant tout usage réel.
- **Sur des conversations jamais vues, l'intention tombe à ≈ 60 %** (kit humain, comparaison avec une clé assistée par
  LLM, donc signal et non mesure) ; 92 % sur dev. Les références de contexte et les négations y sont les plus faibles.
- **Le 100 % de l'agent** porte sur 40 tâches synthétiques dont dev et test partagent les gabarits : il mesure la
  mécanique du graphe, pas une précision généralisable.
- **RAG : 66 % de rappel@5 sur le test** (79 % sur dev à chaîne égale, 81 % avec le glossaire ajouté après la mesure du test), cible 90 % non atteinte. Le correctif du filtre d'année
  (6 déc.) est postérieur à cette mesure.
- **Recommandation** : l'avantage du moteur sur l'alignement seul est NON CONCLUANT (+0,043, IC [−0,005 ; +0,096]) ;
  les jugements de pertinence sont assistés par LLM.
- **Aucune donnée humaine** : toutes les annotations (dev v2, test scellé, pertinence, clés du kit) sont assistées par
  LLM. Le kit d'évaluation humaine est prêt, pas encore passé.
- **Peu de détresses** : 27 au total, toutes de dev, aucune réelle (classe synthétique).

## 2. Ce que le système ne fait pas (ou mal)

- **Darja et arabizi hors distribution** : suites de conversation (« e5er 7aja », « the second one ») parfois prises
  pour du hors sujet ; plusieurs codes dans un message → « Laquelle ? » ; demandes multiples traitées en partie.
- **Absence d'information non dite** : quand le guide ne répond pas (débouchés, logement, seuil 2026), le système peut
  montrer une fiche sans dire que l'information manque. Les questions clairement hors guide (salaire, étranger) sont,
  elles, bien refusées.
- **RAG en arabizi** : une question de procédure peut s'abstenir en arabizi et réussir en français ; les fiches
  filières encombrent le top-5.
- **Bonus géographique** : la règle de l'établissement le plus proche n'est pas calculée (« indécidable ») ; quelques
  établissements sans gouvernorat vérifié.
- **Détresse** : « im so lost, chnowa najem na9ra b 11 ? » devient l'intention détresse et la question attend le tour
  suivant ; une alerte force la voie simple (pas de planification) ; le lexique d'idées noires reste une liste de
  motifs. **La carte d'aide affiche un service fictif** : un service réel doit être identifié et vérifié avant toute
  mise en ligne.
- **Rédaction LLM** : avec le contrôle de rôle, 8 brouillons sur 37 servis ; la précision de ce contrôle n'est pas
  mesurée ; latence p50 5 s. Le gabarit déterministe reste la voie par défaut.
- **Recommandation** : un critère inconnu vaut 0,5 ; des filières sans historique peuvent passer devant des filières
  atteignables connues ; la catégorie « correspond » est large.

## 3. Confidentialité et données

- **Le LLM n'est pas servi aux élèves** : double opt-in (`TAWJIH_LLM_DANS_API=1` + mode démo fictif ou fournisseur
  validé). Aucun fournisseur n'est validé aujourd'hui (offres gratuites).
- Masquage avant tout appel externe : nombres de l'élève (renvois ⟦nK⟧), noms introduits par une formule, téléphones,
  e-mails. Un prénom cité sans formule (« ena Sami ») n'est pas masqué.
- **Rétention partielle** : les conversations expirent (30 jours), les faits du profil non ; le front garde les
  transcriptions dans le `localStorage` sans durée, jusqu'à réinitialisation.
- Les PDF déjà collectés sur orientation.tn l'ont été avant l'ajout de la vérification `robots.txt` au script.
- **Clés d'API exposées pendant le développement** (Gemini, Z.ai) : à **révoquer et remplacer** par leur propriétaire
  avant toute autre utilisation ; elles ne sont dans aucun fichier suivi par git (`.env` ignoré, droits 600).

## 4. Ce qui n'est pas nouveau

Les briques sont standard et choisies pour leur coût et leur robustesse : TF-IDF + régression logistique, BGE-M3 +
pgvector, reclasseur cross-encoder, LangGraph, bootstrap. L'apport du projet est leur assemblage pour la darja et
l'arabizi, le moteur de score officiel déterministe, les garde-fous (nombres hors du LLM, abstention, double opt-in) et
une évaluation qui sépare ce qui a servi au réglage de ce qui ne l'a pas fait.
