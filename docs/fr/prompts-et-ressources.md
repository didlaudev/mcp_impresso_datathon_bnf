# Prompts et ressources

[English](../en/prompts-and-resources.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

## Prompts : des demandes guidées

Un prompt est une demande prête à l'emploi, avec des champs à remplir. Il applique la méthode qui ménage le quota : mesurer d'abord avec les facettes, puis lire les seuls passages utiles, citer les sources (le prompt `iconographie` ne lit aucun texte et ne consomme pas de quota). Le prompt lui-même ne fait aucun appel à l'API ; c'est l'assistant qui exécute ensuite la demande.

| Prompt | Champs (* obligatoire) | Pour quoi faire |
|---|---|---|
| `recherche_presse` — *Recherche dans la presse* | sujet*, variantes, date_debut, date_fin, langue, pays | un sujet : mesure, lecture des passages, personnes et lieux cités, synthèse sourcée |
| `personne_dans_la_presse` — *Une personne dans la presse* | nom*, prenom, periode, fonction, lieux, wikidata_id, variantes, informations | une personnalité ou un individu : identification dans les entités (Wikidata, Wikipédia, DBpedia), homonymes, répartition des mentions **avec contrôle de cohérence des dates**, contextes, entourage ; repli sur le texte pour les personnes absentes de ces bases |
| `revue_de_presse` — *Revue de presse d'un événement* | evenement*, date*, variantes, jours_avant (défaut 3), jours_apres (défaut 15), pays | couverture d'un événement par journal et par pays, agences, citations |
| `iconographie` — *Iconographie d'un sujet* | sujet*, variantes, date_debut, date_fin, journaux, types_image, description | les images d'un sujet, d'un lieu ou d'une personne, **sans quota** : légendes et répartitions, liste avec liens Gallica, images semblables par le sens, reprises d'une même photo, crédits d'agence, synthèse et limites |

Pour `langue` et `pays`, des valeurs sont proposées pendant la saisie (`fr`, `de`, `lb`, `it`, `en` ; `CH`, `LU`, `FR`).

**Contrôle de cohérence des dates** (`personne_dans_la_presse`) : le prompt demande de comparer la répartition des mentions par année aux dates de vie. Une mention **antérieure à la naissance**, ou très postérieure au décès hors nécrologies et commémorations, est traitée comme un **rattachement douteux** (homonyme, parent du même nom, rue ou institution portant ce nom), exclue du décompte et listée à part. De même pour un journal dont la période de parution ne recouvre pas la vie de la personne.

Où les trouver :
- **Claude Desktop** : menu **+** de la zone de saisie → `impresso` → choisir le prompt, remplir les champs.
- **MCP Inspector** : onglet *Prompts* → choisir → remplir → *Get Prompt* (affiche la demande produite).

### Exemple de test : `personne_dans_la_presse`

| Champ | Valeur |
|---|---|
| nom | Guisan |
| prenom | Henri |
| periode | 1874-1960 |
| fonction | général, commandant en chef de l'armée suisse 1939-1945 |
| lieux | Mézières (VD), Pully, Berne, Grütli |
| wikidata_id | Q123497 |
| variantes | Guisan, Gén. Guisan, général Guisan |
| informations | Rapport du Grütli, 25 juillet 1940 |

À vérifier dans le résultat :
- la demande produite reprend les 8 informations dans « Ce que l'on sait » et contient, à l'étape 2, « VÉRIFIE LA COHÉRENCE DES DATES » ;
- exécutée par l'assistant, elle retient l'entité Q123497 (Henri Guisan, 1874-1960), écarte les homonymes du corpus (Louis, Yves, Isabelle, Hélène Guisan) et classe comme rattachements douteux les mentions antérieures à 1874.

Variante sans identifiant Wikidata : `nom` = Pilet-Golaz, `prenom` = Marcel, `periode` = 1889-1958, `fonction` = conseiller fédéral. L'entité doit alors être retrouvée par son nom.

### Autres exemples

- `recherche_presse` : sujet = Bir Hakeim ; variantes = Hacheim, Hakim, Hakeïm ; date_debut = 1942-05-01 ; date_fin = 1942-07-31 ; langue = fr.
- `revue_de_presse` : evenement = Armistice franco-allemand ; date = 1940-06-22 ; jours_avant = 2 ; jours_apres = 10 ; pays = CH.

### Exemple de test : `iconographie`

| Champ | Valeur |
|---|---|
| sujet | Conseil des ministres à Vichy |
| variantes | conseil des ministres, Vichy, maréchal Pétain |
| date_debut | 1941-05-01 |
| date_fin | 1941-06-15 |
| journaux | oeuvre, lepetitparisien, GDL, IMP, EXP |
| types_image | scene |
| description | cabinet meeting around a long table, ministers seated |

À vérifier dans le résultat :
- la demande produite rappelle les six étapes (légendes, liste, par le sens, reprises, crédits, rédaction) et ne prévoit aucune lecture de texte ;
- exécutée par l'assistant, elle retrouve la photo de *L'Œuvre* du 18/05/1941 (`oeuvre-1941-05-18-a-i0005`), puis, en mode apparence, ses reprises dans la presse suisse (*L'Impartial*, *Gazette de Lausanne*, *L'Express*), avec les liens Gallica ou les liens vers les articles.

Une image personnelle (par exemple le tirage d'une photo de presse) se compare de la même façon : la déposer dans le dossier `images` du serveur, puis demander *« Cherche les reprises de mon_tirage.jpg en mode apparence, en mai et juin 1941 »*. Les correspondances marquées `meme_photo_candidate` sont à confirmer à l'œil.

## Ressources : des contenus à consulter

| Ressource | Contenu | Quota |
|---|---|---|
| `impresso://guide` | mode d'emploi pour l'assistant : corpus, quota, méthode, images, pièges | non |
| `impresso://journaux` | tous les titres (identifiant, langues, période), gardés 24 h | non |
| `impresso://quota` | plan, jeton, documents lus dans la fenêtre de 30 jours | non |
| `impresso://cache` | articles déjà lus (500 plus récents), avec l'adresse de chacun | non |
| `impresso://article/{identifiant}` | texte d'un article **déjà en cache** | non |
| `impresso://exports` | fichiers d'export JSON / CSV | non |
| `impresso://exports/{fichier}` | contenu d'un export (`.json` ou `.csv` du dossier `exports/`, 5 Mo au plus) | non |

Où les trouver :
- **Claude Desktop** : menu **+** → `impresso` → joindre une ressource à la conversation.
- **MCP Inspector** : onglet *Resources* → *List Resources* (contenus fixes) ou *List Templates* (ressources à paramètre).

### Ressources à paramètre

Une ressource à paramètre est une adresse dont une partie, entre accolades, est à remplir.

| Ressource | Paramètre | Valeur attendue | Exemple |
|---|---|---|---|
| `impresso://article/{identifiant}` | `identifiant` | identifiant d'un article **déjà lu** : `<journal>-<AAAA-MM-JJ>-<édition>-i<numéro>` | `impresso://article/EXP-1941-11-24-a-i0005` |
| `impresso://exports/{fichier}` | `fichier` | nom d'un fichier du dossier `exports/`, sans chemin | `impresso://exports/Hakeim_Hacheim_20261029-160737_production.csv` |

**Autocomplétion** : en tapant le début de la valeur, le serveur propose les valeurs possibles, par exemple `EXP` (articles de *L'Express* déjà lus), `1942-06` (articles de juin 1942), `Hak` (exports dont le nom commence ainsi). Seuls les articles accessibles au compte sont proposés.

Un article qui n'est pas encore en cache se lit avec l'outil `impresso_article` ou `impresso_passages` (compte dans le quota) ; il devient ensuite lisible par la ressource.

Les ressources suivent les mêmes règles d'accès que les outils : client local ou distant autorisé, droits vérifiés, articles du cache réservés au compte qui les a lus.
