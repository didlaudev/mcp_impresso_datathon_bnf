# Les outils

[English](../en/tools.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

On n'appelle pas les outils soi-même : on formule une demande, et l'assistant choisit l'outil et ses paramètres. Ce tableau aide à formuler les demandes et à comprendre ce que fait l'assistant.

| Outil | Ce qu'il fait | Quota |
|---|---|---|
| `impresso_status` | version, jeton, compte, plan, quota estimé, client, cache | non |
| `impresso_search` | recherche d'articles (métadonnées) avec filtres | voir ci-dessous |
| `impresso_facet` | comptages par journal, année, mois, langue, pays, personnes, lieux | **non** |
| `impresso_passages` | recherche et lecture en un appel : seulement les passages utiles | oui, sauf articles en cache |
| `impresso_entites_articles` | personnes, lieux, organisations cités dans un ensemble d'articles | oui, sauf articles en cache |
| `impresso_ner` | reconnaissance d'entités sur un texte libre ou un passage d'article | texte libre : non ; article : oui |
| `impresso_similaires` | articles proches par le sens (embeddings) | texte libre : non ; article : oui |
| `impresso_article` | texte complet d'un article | oui, sauf en cache |
| `impresso_journaux` | titres disponibles et leurs identifiants | non |
| `impresso_entites` | personnes et lieux du corpus, liens Wikidata, répartition | non |
| `impresso_instance` | instance utilisée, droits du compte, bascule à chaud | non |
| `impresso_depeches` | propagation des dépêches : même texte repris dans plusieurs journaux | non |

## Paramètres communs

- `term` : mot ou expression. Plusieurs mots sont combinés en **ET** (`tous_les_mots=True`, défaut).
- `variantes` : autres graphies, combinées en **OU** avec `term`. Indispensable avec l'OCR : `term="Hakeim", variantes=["Hacheim", "Hakim"]`.
- `date_debut`, `date_fin` : `AAAA-MM-JJ` ; l'une ou l'autre peut manquer.
- `journal_id` : identifiant(s) Impresso (`GDL`, `JDG`, `lematin`…), voir `impresso_journaux`. Plusieurs valeurs = OU.
- `langue` : `fr`, `de`, `lb`, `it`, `en` ; `pays` : `CH`, `LU`, `FR`…
- `order_by` : `date`, `-date`, `relevance`.
- `exporter=True` : écrit aussi le résultat complet en JSON et CSV dans `exports/`.
- `cache_seul=True` : n'utilise que les articles déjà lus (réponse immédiate, aucun quota).

## Les outils en détail

### `impresso_facet` — mesurer avant de lire

Répartition des résultats d'une recherche, **sans télécharger les articles**. Avec `facet="newspaper"`, chaque titre indique son pays et ses langues. `facet` : `newspaper` (défaut), `year`, `month`, `language`, `country`, `person`, `location`, `agence`… Mêmes filtres que la recherche, plus `entity_id` (ne compter que les articles qui citent une entité). C'est toujours la première étape.

- `facet="agence"` : agences de presse reconnues dans les articles (Havas, Reuters, ATS, DNB, Stefani, AFP…). Chiffres minimaux : une signature mal lue par l'OCR n'est pas comptée.
- `par_journal=True` (avec `agence`) : pour les 10 premières agences, les journaux qui les citent — qui reprend quelle agence.

### `impresso_search` — trouver des articles

Métadonnées des articles (titre, journal, date, lien). Filtres en plus : `titre` (mot du titre), `une=True` (en une), `mention` (personne ou lieu reconnu), `entity_id` (id d'entité de `impresso_entites`). `limite` : 1 à 50 (défaut 10), `offset` pour la suite. L'outil prévient lui-même que les articles renvoyés peuvent compter dans le quota : préférer `impresso_facet` pour mesurer et `impresso_passages` pour lire.

### `impresso_passages` — lire l'essentiel

Recherche (ou liste d'`ids`) puis, pour chaque article, **seulement les passages où apparaît le terme** :
- `contexte` : caractères gardés autour de la mention (défaut 350, 200 en sortie compacte) ; `max_passages` par article (défaut 3, 2 en sortie compacte) ;
- `limite` : 1 à **500** articles (défaut 50), recherche paginée automatiquement ; au-delà d'une centaine, il faut souvent relancer l'appel (« incomplet ») pendant que les téléchargements continuent en arrière-plan ; `offset` : rang de départ, pour lire la suite (la réponse donne `suite.offset`) ;
- `compact` : sortie réduite (date, journal, titre, lien, texte des passages ; sans liens d'image, titres répétés ni positions), automatique au-delà de 30 articles — environ quatre fois plus courte ;
- `exporter=True` : export JSON/CSV **complet**, écrit en une seule fois quand tous les articles sont chargés ;
- `surligner` : termes à repérer s'ils diffèrent de la recherche ; accents, casse et tirets tolérés ;
- `mise_en_page` (défaut activé) : pour les pages BnF non découpées, retrouve le vrai titre, l'intertitre et la rubrique d'après la taille des caractères, et donne un lien vers l'image du bloc (IIIF) et vers la page sur Gallica ;
- `entites=True` : ajoute les entités présentes dans chaque passage ;
- `regrouper_depeches` (défaut activé) : quand une même dépêche (réutilisation de texte détectée par Impresso) se trouve dans plusieurs articles, seule la première occurrence par date garde son texte ; les autres passages deviennent une référence (`meme_depeche_que`, `groupe_id`). Le récapitulatif est dans `depeches_reprises` ; le détail d'un groupe s'obtient avec `impresso_depeches(groupe_id=…)`. L'export JSON/CSV garde tous les textes.

Chaque passage indique sa position dans le texte de l'article (`debut`, `fin`).

Les numéros BnF (`lematin`, `jdpl`…) sont souvent des pages entières de plusieurs dizaines de milliers de caractères : cet outil évite de tout lire.

### `impresso_entites_articles` — qui est cité ?

Entités reconnues par Impresso dans un ensemble d'articles (`ids` ou recherche) : libellé, identifiant Wikidata, occurrences, nombre d'articles, première et dernière date, **formes lues dans le texte** (ex. « maréchal Pétain »). Filtres : `types` (`personnes`, `lieux`, `organisations`, `agences`), `filtre` (texte), `wikidata_id`, `min_occurrences`, `max_par_type`. `par_article=True` détaille article par article ; `formes_non_rattachees` liste les mentions qu'aucune entité ne rattache (OCR fautif, nom non lié). Le rattachement automatique peut se tromper : se fier d'abord aux formes lues.

### `impresso_ner` — repérer des entités dans un texte

Modèle de reconnaissance d'entités d'Impresso, sur un `texte` libre ou sur un article (`id`, avec `surligner` pour viser un passage). `mode` : `ner_nel` (repérage et lien Wikidata, défaut), `ner` (repérage seul, rapide), `nel` (lien seul). `types` : `pers`, `loc`, `org`, `comp.function` (grades, fonctions), `time`… Utile quand l'OCR a fait manquer un nom, ou pour un texte venu d'ailleurs (Gallica, fiche d'archives).

### `impresso_similaires` — chercher par le sens

Articles proches par le sens d'un `texte`, d'un passage d'article (`id` + `surligner`, conseillé pour les pages BnF) ou d'un article entier (`id`), même sans les mots exacts ni la même graphie. Filtres de date, journal, langue, pays ; `limite` 1 à 50.

- **Sens seul** : `candidats` (défaut 50, max 100) voisins demandés en un appel, triés par pertinence. Le score est relatif au meilleur résultat de la requête.
- **Mode hybride** : avec `term` / `variantes`, tous les articles qui contiennent les mots (jusqu'à 1000) sont classés par le serveur selon le **cosinus réel** avec la requête (comparable d'une requête à l'autre). Les articles sans embedding (OCR faible, moins de 200 caractères) sont listés à part dans `sans_embedding` : ce sont souvent des dépêches courtes, à lire directement.
- **Jeu de test** : `tests/bir_hakeim.py` rejoue la recherche de référence (prisonniers de Bir Hakeim, juin–juillet 1942) et indique le rang des huit articles connus.
- **Classement par passage** (`par_passage`, activé par défaut en mode hybride) : un article long (au moins 500 mots : page entière, sommaire, chronique) n'a qu'un vecteur pour tous ses sujets. Pour **tous** les articles longs (jusqu'à 200, `articles_longs_max`), les passages autour des mots sont encodés et le meilleur cosinus est gardé (`cosinus_article`, `cosinus_passage`, `meilleur_passage`). Leur lecture compte dans le quota, sauf s'ils sont en cache.
- **Durée** : une recherche sémantique peut prendre jusqu'à 1 à 3 minutes chez Impresso. Après 40 s, l'outil répond `incomplet` ; la recherche continue et le même appel, relancé 20 à 30 s plus tard, sert le résultat depuis le cache.

### `impresso_article` — un article en entier

Métadonnées et texte OCR complet (`id`, ex. `GDL-1940-06-18-a-i0012`). `max_caracteres` tronque le texte (défaut 8000, 0 = sans limite).

### `impresso_journaux` et `impresso_entites`

- `impresso_journaux` : titres disponibles (identifiant, langues, période) ; `term` filtre sur le nom. `couverture` signale l'écart entre la période de publication annoncée et les dates numérisées (ex. *Gazette du Valais* : publiée jusqu'en 1922, numérisée jusqu'en 1896).
- `impresso_entites` : personnes et lieux de tout le corpus, par nom (`term`), `wikidata_id` ou `entity_id` ; `wikidata=True` ajoute dates et description Wikidata ; `repartition` (`year`, `decade`, `month`, `newspaper`, `language`) et `exemples` pour la première entité trouvée.
  - Personnes : dates de naissance et de décès ajoutées ; mentions antérieures à la naissance écartées (`depuis_naissance`).
  - `verifier_formes=True` (avec `exemples`, lecture des articles) : formes lues dans chaque article (« René Guisan », « général Guisan ») et verdict — `confirme`, `autre_prenom` (homonyme probable, initiale différente comprise), `initiale_compatible`, `nom_avec_titre`, `nom_seul`, `non_trouve` — avec l'âge de la personne à la date (avant la naissance = homonyme certain, enfant, mention posthume). Seules les formes qui contiennent le nom sont lues ; les prénoms sont cherchés avant le nom.
  - `comptage` : nombre d'articles selon l'index des entités et nombre réellement accessible par la recherche (Guisan : 13 560 contre 10 979) ; répartitions et exemples portent sur les articles accessibles.

### `impresso_depeches` — suivre une dépêche d'un journal à l'autre

S'appuie sur la réutilisation de texte détectée par Impresso. Pour chaque groupe (un même texte repris) : nombre de reprises, recouvrement du texte, première et dernière date, délai en jours, sources citées dans l'extrait (agences : Reuter, Havas, DNB, ATS… ; communiqués officiels : allemand, italien, britannique, France libre…), extrait lisible et liste des reprises par date (journal, article, lien). Une synthèse indique les journaux qui reprennent le plus et ceux qui publient en premier.

- `term` / `variantes` : mot du texte repris ; `groupe_id` : détailler un groupe.
- `taille_min` / `taille_max` (défaut 2 à 100 reprises : au-delà, surtout des annonces répétées), `delai_max` (jours), `recouvrement_min` (%).
- Le texte des reprises n'est pas fourni (titres sous droits) : enchaîner avec `impresso_passages(ids=[…])`. Sans quota.

### `impresso_status` et `impresso_instance`

- `impresso_status` : à demander en premier en cas de doute (« Vérifie l'état du serveur Impresso »).
- `impresso_instance` : instance utilisée, test réel de l'API, droits du compte, répartition du cache. `choisir` permet de basculer sans redémarrer (`production`, `auto`, `configuration` pour revenir au réglage du client).

## Exemples de demandes

- *« Quels journaux Impresso ont un titre contenant "gazette" ? »*
- *« Combien d'articles mentionnent la grippe espagnole par année, de 1915 à 1922 ? »*
- *« Dans quels journaux parle-t-on du Titanic en avril 1912 ? »*
- *« Cherche "exposition nationale" en français, en une, en 1914, par date. »*
- *« Que disent les journaux suisses de Bir Hakeim en juin 1942 ? Graphies : Hakeim, Hacheim, Hakim. Seulement les passages, exporte le résultat. »*
- *« Quelles personnes sont les plus citées dans les articles sur la Société des Nations en 1920 ? »*
- *« Trouve l'entité Henri Guisan, sa répartition par année, et les cinq premiers articles qui la citent. »*
- *« Trouve des articles proches de cette phrase : "les prisonniers français libres risquent d'être traités comme francs-tireurs". »*
- *« Parmi les articles qui citent Bir Hakeim en juin–juillet 1942, lesquels parlent du sort des prisonniers ? »* (mode hybride)
- *« Quelles dépêches sur Bir Hacheim ont été reprises par plusieurs journaux en juin 1942, par qui et avec quel délai ? »*
