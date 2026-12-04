# Historique des versions / Changelog

Français ci-dessous — [English below](#english).

## 1.2.0 — 2026-12-04

Version publique. Elle regroupe les versions de développement 1.1.01 à 1.1.10 (détail ci-dessous). Thème : **images de presse**. Aucune recherche d'image ne consomme de quota.

### Nouveautés
- **Nouvel outil `impresso_gallica`** (13 outils) : à partir d'une URL IIIF Gallica (aperçu d'image Impresso, page, `info.json`), d'un lien `gallica.bnf.fr/ark:/12148/…` ou d'un ARK seul, donne le **lien permanent** (ARK, à citer), la visionneuse et le zoom à la bonne page, l'image seule (réduite et en pleine résolution), la page entière, le document, le manifeste IIIF et la notice. Calcul local, sans appel réseau. `impresso_article` donne aussi ces liens pour les titres BnF.
- **Nouvel outil `impresso_images`** (14 outils) : recherche dans les **légendes** (expression, variantes en OU, noms composés traités comme une expression), **type d'image** en français (portrait, scène, carte, carte géopolitique, caricature, paysage, bande dessinée, graphique, plan, météo…), journaux, dates, **une**, **numéro** (toutes les images d'un numéro) ; **répartitions** par type, journal, année ; pour chaque image : date, journal, page, légende, type, liens Gallica (titres BnF) ou lien vers l'article (titres suisses et luxembourgeois).
- **Nouvel outil `impresso_images_similaires`** (15 outils) : images proches d'une **description**, d'une **image du corpus** ou d'une **image personnelle** (fichier sur l'ordinateur du serveur, dossier `images` par défaut) ; mode **`sujet`** (OpenCLIP : même sujet) ou **`apparence`** (DINOv2 : même photo reprise ailleurs, recadrée) ; mêmes filtres qu'`impresso_images` ; cosinus réel de chaque image ; repères `meme_photo_probable` (≥ 0,92) et, pour une image personnelle, `meme_photo_candidate` (≥ 0,88, à confirmer à l'œil) ; recherche en arrière-plan avec cache.
- **Classement exact jusqu'à 2 000 images** (`MCP_IMAGES_EXHAUSTIF_MAX`) : l'API applique les filtres après la sélection des plus proches voisins ; le serveur lit alors tout le sous-ensemble filtré, **sans pagination** (découpage par dates, journal par journal pour les jours chargés), et le classe lui-même. Au-delà, recherche approchée à nombre de voisins croissant.
- **Envoi d'une image personnelle** : réduction automatique avant l'envoi (1 024 pixels de côté, JPEG de 700 Ko au plus), orientation des photos de téléphone corrigée, TIFF, WebP, PNG, GIF et BMP convertis ; fichier lu jusqu'à 50 Mo. Pillow ajouté à `requirements.txt`. Le dossier `images` est ignoré par Git.
- **Nouveau prompt `iconographie`** (« Iconographie d'un sujet », 4 prompts) : méthode guidée en six étapes, des légendes aux reprises d'une même photo, avec crédits d'agence, synthèse et limites.
- **`inspecteur.py --cli --cli-complet`** : test complet par MCP Inspector, sans quota, en 12 étapes (outils, prompts, ressources et modèles, quota, prompt `iconographie`, `impresso_status`, `impresso_gallica`, `impresso_images`, `impresso_images_similaires` dont l'envoi d'une image générée d'environ 6 Mo), avec **résultats attendus** : un résultat vide ou incomplet est signalé « RÉSULTAT INATTENDU ».
- Guide intégré : rubriques « Images » et « Images par le sens » ; citer les titres BnF avec le lien permanent Gallica.
- `tests/verifier.py` vérifie les 4 prompts, dont `iconographie`.
- Tutoriels : le guide de recherche (français et anglais) ajoute un troisième cas, une image — la photo du conseil des ministres de mai 1941 retrouvée à partir d'un tirage.

### Limites de l'API contournées par le serveur
- `term` combiné à l'exclusion des non-images, et filtre de numéro combiné à cette exclusion : liste vide ; filtrage par la légende (`title`) ou par le serveur.
- Noms composés découpés en mots reliés par OU : mis entre guillemets.
- Ordre instable des images d'une page à l'autre (doublons et images manquantes) : lecture sans pagination.
- Images de plus d'environ 1 Mo refusées (HTTP 413) : réduction avant l'envoi.
- Gallica refuse les requêtes d'un programme (protection Cloudflare) : les liens sont calculés localement et s'ouvrent dans un navigateur ; le serveur ne télécharge rien depuis Gallica.

### Points d'attention
- Seuls le contenu visuel et le type d'image sont classés par Impresso ; la classification reste approximative.
- Titres BnF : légende et aperçu Gallica, pas de lien vers l'article. Titres suisses et luxembourgeois : lien vers l'article, ni légende ni aperçu (droits).
- Un tirage personnel comparé à une reproduction de presse donne des cosinus plus bas (trame, papier) : au seuil candidat (0,88), une photo différente mais de même composition peut apparaître ; vérifier à l'œil.

*Détail des versions de développement 1.1.01 à 1.1.10 :*

## 1.1.10 — 2026-12-04 (développement)

Corrections après le premier test réel d'une image personnelle (un tirage du conseil des ministres de mai 1941, retrouvé dans *L'Œuvre* du 18/05/1941 et ses reprises suisses).
- **Réduction automatique de l'image avant l'envoi** (`impresso_images_similaires`, paramètre `fichier`) : l'API refusait l'original (HTTP 413, « Request Entity Too Large ») — un JPEG de 1,6 Mo, soit 2,1 Mo encodé, alors que le serveur annonçait 10 Mo. L'image est maintenant réduite à 1 024 pixels de côté et réencodée en JPEG (700 Ko au plus, en pratique 100 à 250 Ko) ; orientation des photos de téléphone corrigée, transparence posée sur fond blanc ; TIFF, WebP, PNG, GIF et BMP convertis. La réponse indique la taille d'origine et la taille envoyée. Fichier lu jusqu'à 50 Mo.
- **Dossier `images` par défaut** : `fichier="photo_test_1.jpg"` suffit pour une image déposée dans le dossier `images` du serveur (ignoré par Git) ; un chemin complet reste possible.
- **Seuil « même photo candidate »** pour une image personnelle en mode `apparence` : 0,88 (`meme_photo_candidate`), en plus de `meme_photo_probable` (0,92). La trame d'impression et le papier abaissent le cosinus entre un tirage et une reproduction de presse (0,91 à 0,94 constatés pour la même photo).
- **`inspecteur.py --cli --cli-complet`** : nouvelle étape d'envoi d'une image générée à la volée (3 000 × 2 000 pixels, environ 6 Mo, sans question de droits), qui vérifie l'envoi et la réduction (12 étapes).
- `requirements.txt` : Pillow ajouté explicitement (déjà présent comme dépendance indirecte).

## 1.1.09 — 2026-12-04 (développement)

- **Correctif `impresso_images` avec un numéro** (`numero=...`), relevé par le test complet de MCP Inspector : avec le réglage par défaut (`images_seulement=True`), la liste revenait vide — *Le Matin* du 15/03/1905 : 0 image au lieu de 9. Côté API, la liste des images combine mal l'exclusion des non-images avec le filtre de numéro (la répartition, elle, fonctionnait). Le serveur lit maintenant tout le numéro (100 images au plus) et écarte lui-même les non-images ; total et pagination recalculés.
- **`inspecteur.py --cli --cli-complet` vérifie les résultats attendus** : 15 outils, prompt `iconographie` présent, 5 ressources, 2 modèles, jeton valide, lien permanent Gallica exact, 9 images pour le numéro de référence, 28 images « goumiers », 3 images semblables. Un résultat vide ou incomplet est signalé « RÉSULTAT INATTENDU » au lieu de « réussi » (le « total = 0 » de la 1.1.08 était passé inaperçu).

## 1.1.08 — 2026-12-04 (développement)

- **Nouveau prompt `iconographie`** (« Iconographie d'un sujet », 4 prompts) : recherche guidée des images d'un sujet, d'un lieu ou d'une personne, sans quota. Méthode en six étapes : légendes et répartitions (`impresso_images`), liste avec liens Gallica, recherche par le sens (`impresso_images_similaires`, mode sujet, sous 2 000 images pour un classement exact), reprises d'une même photo (mode apparence), crédits d'agence, synthèse et limites (titres suisses sans légende ni aperçu, classification approximative, images de propagande). Paramètres : sujet, variantes, date_debut, date_fin, journaux, types_image, description.
- **`inspecteur.py --cli --cli-complet`** : test complet par MCP Inspector, sans quota — listes des outils, prompts, ressources et modèles de ressources ; lecture de `impresso://quota` ; prompt `iconographie` ; outils `impresso_status`, `impresso_gallica`, `impresso_images` (numéro, répartition) et `impresso_images_similaires`. Une ligne de résumé par étape et un bilan qui distingue « réussi », « ERREUR DE L'OUTIL » (erreur renvoyée dans la réponse, que le code de sortie ne montre pas) et « ÉCHEC ». `--cli` seul garde son comportement (liste des outils).
- Message d'accueil de l'interface web : onglets Tools (15 outils), Prompts (dont « iconographie ») et Resources.

## 1.1.07 — 2026-12-04 (développement)

- **Correctif du classement exact d'`impresso_images_similaires`** : une recherche annoncée « exhaustive sur 2 000 images » avait manqué la reprise de la photo du conseil des ministres de mai 1941 dans la *Gazette de Lausanne* (26/05/1941). Cause : l'API ne renvoie pas les images dans un ordre stable d'un appel à l'autre ; lues page par page, certaines revenaient deux fois et d'autres jamais (simulation : 1 271 images différentes sur 2 000).
- **Nouvelle lecture sans pagination** : la période est découpée par dichotomie en tranches de dates qui tiennent chacune en une seule page (100 images au plus) ; un jour de plus de 100 images est lu journal par journal ; doublons écartés par identifiant ; filet de sécurité par pages triées dans les deux sens si le compte n'y est pas. Simulation : 2 000 images sur 2 000, en 51 appels.
- Le résultat indique le **nombre réel d'images lues** et, s'il y a lieu, le nombre d'images que l'API n'a pas renvoyées (`manquantes`).
- Les dates incomplètes (« 1941 », « 1941-05 ») sont acceptées pour le découpage.

## 1.1.06 — 2026-12-03 (développement)

Corrections après la recherche réelle « Orléans et le Loiret, 1940–1944 ».
- **Noms composés dans la légende** (`term`, `variantes` d'`impresso_images` et d'`impresso_images_similaires`) : « Sully-sur-Loire », « Beaune-la-Rolande », « Saint-Jean d'Angély » sont maintenant cherchés comme une **expression**. Sans guillemets, l'API les découpait en mots reliés par OU : « sur » ou « la » trouvaient 18 556 images au lieu d'une trentaine.
- **`impresso_images_similaires` : classement exact jusqu'à 2 000 images** (au lieu de 1 000 ; variable `MCP_IMAGES_EXHAUSTIF_MAX`). Les cartes BnF de 1940–1943 (1 009 images) passaient de peu en recherche approchée.
- **Mode `apparence` (DINOv2)** : la recherche approchée s'arrête à 300 voisins (au lieu de 1 000). Constaté le 03/12 : plus de 4 minutes sans résultat pour les reprises d'une photo du pont d'Orléans.

## 1.1.05 — 2026-12-03 (développement)

Développement de la **v1.2.0 (images)**. Étape 4 : images semblables.
- **Nouvel outil `impresso_images_similaires`** (15 outils), sans quota :
  - trois sources : une **description** (`texte`), une **image du corpus** (`image_id`) ou une **image personnelle** (`fichier`, sur l'ordinateur du serveur : jpg, png… 10 Mo au plus) ;
  - deux modes : **`sujet`** (OpenCLIP, défaut : images sur le même sujet) et **`apparence`** (DINOv2, images seulement : même photo reprise ailleurs, recadrée ; `meme_photo_probable` au-delà d'un cosinus de 0,92) ;
  - mêmes filtres qu'`impresso_images` (mots de la légende, type, dates, journaux, une) ;
  - **cosinus réel** de chaque image (l'API ne renvoie pas de score) et liens Gallica / lien vers l'article.
- **Contournement du filtrage tardif de l'API** (constaté le 03/12 : les filtres sont appliqués après la sélection des plus proches voisins de tout le corpus) : si les filtres laissent au plus 1000 images (`MCP_IMAGES_EXHAUSTIF_MAX`), elles sont toutes lues et **classées par le serveur** (résultat exact) ; au-delà, recherche approchée à k croissant (100, 500, 1000 voisins) jusqu'à obtenir assez d'images, avec une note si le résultat reste court.
- Recherche en **arrière-plan** avec cache, comme `impresso_similaires` : réponse « incomplet » puis relance du même appel.
- Dans les recherches par vecteur, les éléments classés « non-image » sont écartés par le serveur (et non par le filtre d'exclusion de l'API, peu fiable en combinaison, cf. 1.1.04).

## 1.1.04 — 2026-12-03 (développement)

- **Correctif `impresso_images`** (test réel de la 1.1.03) : une recherche par légende avec le réglage par défaut (`images_seulement=True`) renvoyait **0 image** — « goumiers » : 0, alors que la répartition par journal en comptait 28. Cause : côté API, le paramètre `term` combiné à un filtre d'exclusion (non-images) vide le résultat. Un mot seul et les variantes passent maintenant par le filtre « légende » (`title`), qui fonctionne avec l'exclusion ; une expression (guillemets ou plusieurs mots) garde `term`, et ne retient alors que les images classées « image ».

## 1.1.03 — 2026-12-03 (développement)

Développement de la **v1.2.0 (images)**. Étape 3 : recherche d'images.
- **Nouvel outil `impresso_images`** (14 outils), sans quota :
  - recherche dans les **légendes** (`term`, expression exacte entre guillemets, `variantes` en OU) ;
  - **type d'image** en français (`type_image` : portrait, scene, carte — toutes les cartes —, carte_geopolitique, caricature, paysage, bande_dessinee, graphique, plan, meteo, objet, ornement, mode, jeu…) ou par code de l'API ; message clair si le type est inconnu ;
  - journal(aux), dates, **une** (`une=True` seulement : l'API ne sait pas exclure la une), **numéro** (toutes les images d'un numéro), `images_seulement` (écarte les éléments classés « non-image », par défaut) ;
  - **répartitions** (`repartition` : type, journal, annee, image), seules avec `limite=0` ;
  - pour chaque image : date, journal, page, légende (« Untitled » → absente, `[REDACTED]` → masquée), type en français ; **titres BnF** : lien permanent Gallica, visionneuse et image seule ; **titres suisses et luxembourgeois** : lien vers l'article Impresso qui contient l'image (pas d'aperçu : droits).
- Appels HTTP directs (`/images`, `/search-facets/images/...`) : impresso-py n'expose pas les facettes images et son filtre `is_front` plante.
- Guide intégré : rubrique « Images ».

## 1.1.02 — 2026-12-03 (développement)

Développement de la **v1.2.0 (images)**. Étape 2 : liens Gallica.
- **Nouvel outil `impresso_gallica`** (13 outils) : à partir d'une URL IIIF Gallica (aperçu d'image Impresso, page, `info.json`), d'un lien `gallica.bnf.fr/ark:/12148/…` ou d'un ARK seul, donne le **lien permanent** (ARK, à citer), la visionneuse et le zoom à la bonne page, l'image seule (réduite à 800 px et en pleine résolution, si l'URL contient la zone), la page entière, le document, le manifeste IIIF et la notice. Sans quota, sans appel réseau.
- **`impresso_article`** : bloc `gallica` pour les titres BnF (document, notice, manifeste, et liens de chaque page du fac-similé).
- `impresso_passages` : le lien `gallica` est calculé par la même fonction (`liens_gallica`) ; sortie inchangée.
- Guide intégré : citer les titres BnF avec le lien permanent Gallica.
- Les liens s'ouvrent dans un navigateur. **Le serveur ne télécharge rien depuis Gallica** : constaté le 03/12, Gallica refuse toute requête d'un programme (protection Cloudflare, HTTP 403 « Sorry, you have been blocked »), quels que soient les en-têtes, alors que la même adresse s'affiche dans un navigateur.

## 1.1.01 — 2026-12-03 (développement)

Développement de la **v1.2.0 (images)**. Étape 1 : exploration de l'API images (scripts `exploration/explorer_images.py` et `explorer_images_2.py`, hors dépôt), sans changement du serveur. Constats principaux :
- classification : seuls `visualContent` et `visualContentType` (20 valeurs) sont remplis ; `technique` et `communicationGoal` sont vides ;
- recherche par vecteur avec filtres : les filtres sont appliqués **après** la sélection des k plus proches voisins (dates 1939–1945 : 0 résultat pour k = 10, 7 pour 100, 61 pour 500, 110 pour 1000, 184 pour 2000) ;
- `similar_to_image_id` fonctionne (voisins DINOv2) ; SigLIP2 absent en production ;
- filtre « une seule » : seule la présence du filtre compte (`true`, `false` ou exclusion donnent le même total) ; `images.find(is_front=True)` d'impresso-py plante (type `isFront`) ;
- titres BnF : légende et aperçu Gallica, pas de lien vers l'article ; titres suisses : lien vers l'article, ni légende ni aperçu.

## 1.1.0 — 2026-11-07

Version publique. Elle regroupe les versions de développement 1.0.01 à 1.0.19 (détail ci-dessous) et les finitions de la 1.1.0. Thème : **traitement des textes et embeddings**.

### Nouveautés
- **Nouvel outil `impresso_depeches`** (12 outils) : propagation des dépêches d'un journal à l'autre, d'après la réutilisation de texte détectée par Impresso — taille des groupes, recouvrement, délais, agences et communiqués officiels cités, reprises par date, journaux parus en premier. Sans quota.
- **`impresso_similaires`, mode hybride** (`term`, `variantes`) : tous les articles qui contiennent les mots (jusqu'à 1000) classés par le serveur au cosinus réel ; **classement par passage** des articles longs (`par_passage`) ; liste `sans_embedding` des articles absents de l'index sémantique ; tri par pertinence et paramètre `candidats` en mode sens seul.
- **`impresso_passages`** : jusqu'à 500 articles, `offset`, **sortie compacte**, export unique et complet ; **regroupement des dépêches reprises** ; position (`debut`, `fin`) de chaque passage.
- **`impresso_facet`** : facette **`agence`** (agences de presse) avec `par_journal` (journaux qui citent chaque agence) ; filtre `entity_id` ; **pays et langues** de chaque titre pour la facette `newspaper`.
- **`impresso_entites`** : dates de naissance et de décès, mentions antérieures à la naissance écartées, répartition par **décennie**, **vérification des homonymes** (`verifier_formes`), comptage de l'index des entités comparé aux articles accessibles.
- **`impresso_journaux`** : `couverture` signale l'écart entre la période annoncée et les dates numérisées.
- **Jeu de test de référence** `tests/bir_hakeim.py` (recherche sémantique, prisonniers de Bir Hakeim, juin–juillet 1942).
- **Tutoriels** (dossier `tutorial/`, PDF) : étude de cas *Bir Hakeim (juin 1942) et le sort des prisonniers français dans la presse d'Impresso*, et *Guide : mener une recherche sur Impresso avec le serveur MCP* (un événement, Bir Hakeim ; une personne, Henri Guisan), avec sa version anglaise.

### Corrections
- Erreurs HTTP 422 sous Python 3.10 à 3.12 (bug d'`impresso-py`, contourné).
- Recherche sémantique : rend la main avant la coupure de 60 s (arrière-plan et cache) ; délai de 180 s sans réessai inutile.
- Blocage possible du serveur (verrous) dans les téléchargements et la recherche sémantique.
- `par_journal` (agences) : filtre `nag` de l'API, qu'`impresso-py` n'expose pas.
- **`impresso_facet` renvoyait les valeurs les MOINS fréquentes** quand le nombre de valeurs dépassait `limite` (défaut présent depuis la 1.0.0) : le tri `count` de l'API est croissant ; le serveur demande maintenant `-count`. Constaté le 07/11 : facette `newspaper` sur Hakeim, juin 1942 — 26 articles dans 8 petits titres au lieu des grands titres suisses.

### Dans les finitions de la 1.1.0
- `impresso_facet(facet="agence", par_journal=True)` : les journaux de chaque agence sont obtenus avec le filtre `nag` (le filtre `entity_id` renvoyait 0) ;
- pays et langues des titres dans la facette `newspaper` (pays déduits des facettes par pays, en cache 7 jours) ;
- `impresso_journaux` : champ `couverture` ;
- guide intégré, README et documentation mis à jour.

*Détail des versions de développement 1.0.01 à 1.0.19 :*

## 1.0.19 — 2026-11-07 (développement)

- **`impresso_entites`, vérification des homonymes** (test réel 1939–1945) : les grades composés ne sont plus pris pour des prénoms (« colonel commandant de corps Guisan » donnait le prénom « corps » ; ajout de corps, armée, chef de l'armée, brigade, division…) ; une initiale ne compte que si elle s'écrit en majuscule suivie d'un point (« L. Guisan ») — une lettre isolée sans point (« e général », OCR de « le ») est ignorée.

## 1.0.18 — 2026-11-07 (développement)

- **`impresso_entites`, vérification des homonymes corrigée** après le test réel (10 exemples de 1822–1825, 5 faux `confirme`) :
  - seules les formes qui contiennent le **nom** sont gardées (« Henri Court » ou « Isaac-Henri Ltquin » étaient rattachés à Henri Guisan par le seul prénom commun) ;
  - les prénoms sont cherchés **avant** le nom ; les mots qui suivent (« Guisan, président », « greffier ») ne servent qu'à repérer un titre ;
  - **initiales** : « H. Guisan » = `initiale_compatible`, « L. Guisan » = `autre_prenom` ; l'article élidé (« L’ingénieur ») n'est pas pris pour une initiale ;
  - **avant la naissance** : remarque « homonyme certain » (au lieu de « enfant » avec un âge négatif), et nombre d'exemples concernés dans `exemples.avant_la_naissance` ;
  - liste des titres et fonctions complétée (greffier, assesseur, notaire, syndic…).

## 1.0.17 — 2026-11-07 (développement)

- **`impresso_entites`** :
  - **écart des comptages expliqué** (`comptage`) : l'index des entités d'Impresso annonce plus d'articles que la recherche n'en atteint (Guisan : 13 560 contre 10 979 ; recherche, facettes type, droits, année et pays concordent toutes à 10 979). La réponse donne les deux nombres et l'écart ; cause non documentée, question à poser à Impresso ;
  - **répartition par décennie** (`repartition="decade"`) ; la répartition demande maintenant jusqu'à 500 valeurs (Guisan : 189 années) ;
  - **homonymes** (`verifier_formes=True`, avec `exemples`) : lecture de chaque exemple (cache ou quota) et formes sous lesquelles la personne est citée, avec un verdict (`confirme`, `autre_prenom`, `nom_avec_titre`, `nom_seul`, `non_trouve`), l'âge de la personne à la date de l'article et une remarque pour l'enfance ou une mention posthume. Synthèse dans `exemples.verdicts`. Remplace l'idée d'un âge minimum (écartée).

## 1.0.16 — 2026-11-07 (développement)

- **`impresso_passages`** :
  - jusqu'à **500 articles** par appel (au lieu de 100), recherche paginée automatiquement par pages de 50 ; nouveau paramètre **`offset`** pour lire la suite (la réponse donne `suite.offset` et le nombre d'articles restants) ;
  - **sortie compacte** (`compact`, automatique au-delà de 30 articles) : date, journal, titre une seule fois, lien et texte des passages, sans liens d'image, rubriques ni positions ; contexte de 200 caractères et 2 passages par article par défaut. Test : 27 % de la taille complète pour 200 articles ;
  - **export unique et complet** : avec `exporter=True`, l'export n'est écrit que lorsque tous les articles sont chargés (sinon : « relancer le même appel »).
- `impresso_entites_articles` accepte aussi jusqu'à 500 articles.

## 1.0.15 — 2026-11-07 (développement)

- **`tests/bir_hakeim.py` : référence mise à jour** d'après le test de la v1.0.14 (184 articles longs réévalués) : huit articles, dont *L'Impartial* 15/06 (« La Journée des Alliés », rang 1) ; attentes fixées pour les articles longs dilués (*Die Tat* 15/06 et *Confédéré* 15/06 dans les 10 premiers, au lieu des rangs 284 et 226 sans passage). Avec `--sans-passage`, ces trois articles sont mesurés sans attente.

## 1.0.14 — 2026-11-07 (développement)

- **Classement par passage : tous les articles longs** (jusqu'à 200 par défaut, `articles_longs_max`, au lieu des 50 mieux classés). Test du 07/11 : le critère « mieux classés » écartait justement les articles dilués (*Die Tat* 15/06 au rang 284 sur 284, *Confédéré* 15/06 au rang 226), puisqu'un article dilué est mal classé par construction. Encodages en parallèle (3 à la fois), durée maximale de l'étape portée à 600 s (arrière-plan).
- **`meilleur_passage` centré sur le mot cherché** (400 caractères), au lieu des 400 premiers caractères du passage.

## 1.0.13 — 2026-11-07 (développement)

- **Description de `impresso_similaires` réécrite** : les deux modes (sens seul, hybride), le classement par passage, la liste `sans_embedding` et une section **Limites** (articles non encodés, mots déformés par l'OCR, requêtes filtrées qui renvoient toujours des résultats, articles longs, dépêches répétées, durée).
- **Jeu de test de référence `tests/bir_hakeim.py`** : rejoue la recherche hybride sur les prisonniers de Bir Hakeim (juin–juillet 1942) et donne le rang des sept articles connus (*Die Tat* 15 et 16/06, NZZ 13/06, *Journal de Genève* 17/06, *Le Peuple* 15/06, *Gazette de Lausanne* 15/06, *Confédéré* 15/06). Code de sortie 1 si les résultats de référence du 07/11/2026 se dégradent. Interroge l'API (quota limité).

## 1.0.12 — 2026-11-07 (développement)

- **`impresso_similaires`, classement par passage** (`par_passage`, activé par défaut en mode hybride) : pour les articles longs (au moins 500 mots) qui ont un embedding chez Impresso, les passages autour des mots cherchés (2 au plus, 400 caractères de contexte) sont encodés avec `tools.embed_text` ; le score devient le meilleur cosinus entre l'article entier et son meilleur passage. Au plus `articles_longs_max` articles (défaut 50, les mieux classés) ; leur lecture compte dans le quota (sauf cache). Rapport dans `par_passage` (articles longs, réévalués, lus). Corrige le cas des sommaires et chroniques qui traitent du sujet en un paragraphe (*Die Tat*, *Confédéré*, pages NZZ).
- Les articles sans embedding chez Impresso ne sont pas encodés (décision du 07/11/2026, voir la note de concept sur l'OCR).

## 1.0.11 — 2026-11-07 (développement)

- **`impresso_facet`** :
  - nouvelle facette **`agence`** (facette `nag` d'Impresso) : agences de presse reconnues dans les articles (Havas, Reuters, ATS, DNB, Stefani, AFP…), avec une remarque sur les chiffres minimaux ;
  - **`par_journal=True`** (avec `agence`) : pour les 10 premières agences, les journaux qui les citent (une facette `newspaper` par agence, en parallèle, dans la limite de `MCP_BUDGET_S`) ;
  - nouveau filtre **`entity_id`** pour toutes les facettes (ne compter que les articles qui citent une entité).

## 1.0.10 — 2026-11-07 (développement)

- **`impresso_passages` regroupe les dépêches reprises** (`regrouper_depeches`, activé par défaut) : les passages sont croisés avec la réutilisation de texte détectée par Impresso (groupes de 2 à 100 reprises contenant les termes, sur la période et les journaux des résultats). Quand une même dépêche se trouve dans plusieurs articles, seule la première occurrence par date garde son texte ; les autres passages deviennent `{meme_depeche_que, groupe_id}`. Récapitulatif dans `depeches_reprises` (groupe, nombre d'articles, journaux, dates, article qui porte le texte). L'export JSON/CSV garde tous les textes. Index des reprises mis en cache ; calcul borné dans le temps (sinon : « relancer le même appel »).
- Chaque passage indique sa position dans le texte de l'article (`debut`, `fin`).

## 1.0.09 — 2026-11-07 (développement)

- **`impresso_depeches`** : les mots coupés en fin de ligne par l'OCR (« com- muniqué », « for- ces armées italiennes ») sont recollés avant la détection des sources (le communiqué italien du 16/06/1942 n'était pas reconnu). La remarque de la synthèse précise qu'elle porte sur les reprises affichées.

## 1.0.08 — 2026-11-06 (développement)

- **`impresso_depeches`** :
  - le nombre de groupes demandé est atteint : l'API renvoyant souvent le même groupe plusieurs fois dans une page, le serveur demande une marge (3 × `limite`) et, si besoin, jusqu'à 3 pages par mot (test du 06/11 : 7 groupes au lieu de 10) ;
  - `sources_citees` remplace `agences_citees` : agences et **communiqués officiels** (allemand / OKW, italien, britannique / GQG du Moyen-Orient, soviétique, France libre, américain, japonais), en français et en allemand, avec tolérance aux erreurs d'OCR courantes.

## 1.0.07 — 2026-11-06 (développement)

- **Nouvel outil `impresso_depeches`** (propagation des dépêches) : s'appuie sur la réutilisation de texte détectée par Impresso (`text_reuse`). Pour chaque groupe (un même texte repris d'un journal à l'autre) : nombre de reprises, recouvrement, première et dernière date, délai en jours, agences citées dans l'extrait, extrait lisible, reprises par date avec journal, article et lien. Synthèse : journaux qui reprennent le plus et journaux parus en premier. Filtres : mots et variantes, dates, journaux, langue, pays, taille du groupe (2 à 100 par défaut, pour écarter les groupes de bruit), délai, recouvrement ; détail d'un groupe par `groupe_id`. Reprises chargées en parallèle dans la limite de `MCP_BUDGET_S`, mises en cache. Sans quota.
- Documentation des outils (français et anglais) : `impresso_depeches`, mode hybride et durée de `impresso_similaires`. Guide : nouvelles étapes de méthode. `tests/verifier.py` : 12 outils.

## 1.0.06 — 2026-11-06 (développement)

- **Mode hybride : pagination stable.** Le tri par date n'était pas stable entre articles du même jour : d'une page à l'autre, un article pouvait revenir (doublons dans `sans_embedding`) et un autre être sauté. Tri par identifiant (unique) et dédoublonnage ; les résultats de la 1.0.05 en cache ne sont plus servis.

## 1.0.05 — 2026-11-06 (développement)

- **Mode hybride d'`impresso_similaires` refait.** Test du 06/11 : avec `term` et `embedding` dans le même appel, Impresso ne classait pas les articles contenant les mots ; il croisait seulement les 100 plus proches voisins avec ces mots (1 article sur 312 pour « Hakeim », juin–juillet 1942, en 171 s). Désormais le serveur récupère par mots-clés TOUS les articles qui contiennent les mots (jusqu'à 1000, par pages de 50, avec leur embedding : `include_embeddings=True`) et les classe lui-même selon le **cosinus réel** avec la requête. Le classement est exhaustif, le score est comparable d'une requête à l'autre, et les articles sans embedding (OCR faible, texte court) sont listés à part (`sans_embedding`).

## 1.0.04 — 2026-11-06 (développement)

- **`impresso_similaires` : mode hybride mots-clés + sens.** Nouveaux paramètres `term`, `variantes` et `tous_les_mots`, comme dans `impresso_search`. Seuls les articles qui contiennent ces mots (les filtres sont appliqués par Impresso avant la similarité) sont classés par proximité de sens avec le texte ou l'article de départ. La réponse indique le nombre d'articles qui contiennent les mots et si le classement est exhaustif ou partiel ; quand aucun article ne les contient, la recherche par le sens n'est pas lancée.
- **Blocage possible corrigé** : quand une recherche sémantique (ou un téléchargement d'article) se terminait avant d'être enregistrée, le nettoyage s'exécutait dans le fil qui tenait déjà le verrou et le serveur se figeait. Les deux verrous sont maintenant réentrants.

## 1.0.03 — 2026-11-06 (développement)

- **`impresso_similaires` sans filtre de dates** : le client Impresso abandonnait toute lecture au bout de 45 s, et le serveur réessayait trois fois la même recherche (échec `ReadTimeout` après environ 150 s). Les recherches sémantiques en arrière-plan utilisent maintenant un client HTTP à part, avec un délai de lecture de 180 s (`MCP_DELAI_SEMANTIQUE_S`) ; le délai de 45 s des autres appels ne change pas. Un délai dépassé n'est plus réessayé (ce n'est pas une coupure réseau) et donne un message clair (`RechercheTropLongue`) qui conseille d'ajouter un filtre.

## 1.0.02 — 2026-11-06 (développement)

- **`impresso_similaires` rend la main avant la coupure de 60 s** : la recherche par embedding (souvent 25 à 60 s chez Impresso) tourne dans un pool à part. Après `MCP_BUDGET_S` (40 s par défaut), l'outil répond `incomplet: true` ; la recherche continue en arrière-plan et son résultat est mis en cache. Le même appel relancé 20 à 30 s plus tard le sert aussitôt (`resultat_depuis_cache`), sans nouvel appel à l'API. Deux appels identiques simultanés partagent une seule recherche. `impresso_status` indique les recherches en cours (`recherches_semantiques_en_cours`).

## 1.0.01 — 2026-11-06 (développement)

Version intermédiaire de développement, vers la 1.1.0. Trois correctifs.

- **Erreurs HTTP 422 sous Python 3.10 à 3.12** : `impresso-py` teste `HTTPStatus.UNPROCESSABLE_CONTENT`, nom apparu dans Python 3.13 ; toute réponse 422 de l'API provoquait un `AttributeError`. Le serveur crée l'alias vers `UNPROCESSABLE_ENTITY` au démarrage ; l'API renvoie désormais son propre message. État visible dans `impresso_status` (`correctif_http_422`).
- **`impresso_entites`** : pour une personne, les dates de naissance et de décès (Wikidata) sont ajoutées à l'entité ; `repartition` et `exemples` commencent à la naissance, et le nombre d'articles antérieurs écartés est indiqué (`filtre_naissance`). Nouveau paramètre `depuis_naissance` (défaut `True`).
- **`impresso_similaires`** : résultats triés par pertinence (`order_by="-relevance"`, obligatoire d'après la documentation Impresso) ; tous les candidats sont demandés en un seul appel (nouveau paramètre `candidats`, défaut 50, max 100), puis découpés localement selon `limite` et `offset`. La réponse indique les candidats demandés et reçus, et précise que le score est relatif au meilleur résultat de la requête.

## 1.0.0 — 2026-10-31

Première version publique. Elle regroupe les versions de développement 0.2 à 0.16.

**API et compte**
- API publique Impresso (`https://impresso-project.ch/public-api/v1`), bibliothèque officielle `impresso` épinglée sur le commit `dd335e8`.
- Valeurs d'énumération inconnues tolérées (59 énumérations) et lecture directe de `/media-sources` quand la bibliothèque échoue.
- Compte Impresso enregistré une fois dans le coffre du système (Gestionnaire d'identification Windows, Trousseau macOS, GNOME Keyring / KWallet, ou fichier protégé). Le serveur demande lui-même un jeton neuf 5 minutes avant l'expiration (8 h).
- Plan d'abonnement lu dans le jeton ; estimation du quota (200 000 documents distincts par fenêtre de 30 jours) à partir d'un journal local des lectures ; articles caviardés signalés et non mis en cache.

**Outils** : `impresso_status`, `impresso_search`, `impresso_facet`, `impresso_passages`, `impresso_entites_articles`, `impresso_ner`, `impresso_similaires`, `impresso_article`, `impresso_journaux`, `impresso_entites`, `impresso_instance`.
- Graphies combinées en OU (`variantes`), extraction des seuls passages utiles, mise en page des numéros BnF (titre, intertitre, rubrique, liens IIIF et Gallica), export JSON / CSV.
- Entités nommées liées à Wikidata, résolution des identifiants Impresso (`2-50-…`) en QID.

**Prompts** : `recherche_presse`, `personne_dans_la_presse` (avec contrôle de cohérence des dates), `revue_de_presse`.
**Ressources** : `impresso://guide`, `journaux`, `quota`, `cache`, `exports`, et les modèles `impresso://article/{identifiant}`, `impresso://exports/{fichier}` avec autocomplétion.

**Cache** : SQLite local ; chaque article est étiqueté par instance et par compte, et n'est servi qu'au compte qui l'a lu.

**Transports**
- stdio (Claude Desktop) et HTTP (MCP « streamable HTTP ») avec route `/sante` et clé d'accès facultative.
- Un client HTTP de la même machine est traité comme stdio (même compte, même jeton) ; les clients distants sont refusés par défaut.
- `lancer_http.py` affiche la version active et remplace un serveur périmé (`--remplacer`).

**MCP Inspector** : `inspecteur.py` ouvre l'inspecteur avec deux connexions (stdio et HTTP). Version modifiée 2.13.0-impresso.1 incluse : le formulaire des prompts défile comme celui des outils.

**Systèmes** : Windows, macOS, Linux, WSL.

---

<a id="english"></a>

## 1.2.0 — 2026-12-04

Public release. It brings together development versions 1.1.01 to 1.1.10 (details below). Theme: **press images**. Image searches use no quota.

### New
- **New tool `impresso_gallica`** (13 tools): from a Gallica IIIF URL (Impresso image preview, page, `info.json`), a `gallica.bnf.fr/ark:/12148/…` link or a bare ARK, gives the **permanent link** (ARK, to cite), the viewer and zoom at the right page, the image alone (reduced and full resolution), the whole page, the document, the IIIF manifest and the catalogue record. Computed locally, no network call. `impresso_article` also gives these links for BnF titles.
- **New tool `impresso_images`** (14 tools): search in **captions** (phrase, OR variants, compound place names treated as a phrase), **image type** in French (portrait, scene, carte, carte_geopolitique, caricature, paysage, bande_dessinee, graphique, plan, meteo…), newspapers, dates, **front page**, **issue** (all images of an issue); **breakdowns** by type, newspaper, year; for each image: date, newspaper, page, caption, type, Gallica links (BnF titles) or link to the article (Swiss and Luxembourg titles).
- **New tool `impresso_images_similaires`** (15 tools): images close to a **description**, a **corpus image** or a **personal image** (file on the server's computer, `images` folder by default); **`sujet`** mode (OpenCLIP: same subject) or **`apparence`** mode (DINOv2: the same photo reprinted elsewhere, cropped); same filters as `impresso_images`; true cosine of each image; `meme_photo_probable` flag (≥ 0.92) and, for a personal image, `meme_photo_candidate` (≥ 0.88, to be checked by eye); background search with cache.
- **Exact ranking up to 2,000 images** (`MCP_IMAGES_EXHAUSTIF_MAX`): the API applies filters after selecting the nearest neighbours; the server then reads the whole filtered subset, **without pagination** (split by dates, newspaper by newspaper on busy days), and ranks it itself. Beyond that, approximate search with a growing number of neighbours.
- **Sending a personal image**: automatic reduction before sending (1,024 pixels on the long side, JPEG of at most 700 KB), phone photo orientation fixed, TIFF, WebP, PNG, GIF and BMP converted; files read up to 50 MB. Pillow added to `requirements.txt`. The `images` folder is ignored by Git.
- **New prompt `iconographie`** ("Iconography of a subject", 4 prompts): a guided six-step method, from captions to reprints of the same photo, with agency credits, summary and limits.
- **`inspecteur.py --cli --cli-complet`**: full test through MCP Inspector, no quota, in 12 steps (tools, prompts, resources and templates, quota, `iconographie` prompt, `impresso_status`, `impresso_gallica`, `impresso_images`, `impresso_images_similaires` including sending a generated image of about 6 MB), with **expected results**: an empty or incomplete result is reported as "RÉSULTAT INATTENDU" (unexpected result).
- Built-in guide: "Images" and "Images by meaning" sections; cite BnF titles with the permanent Gallica link.
- `tests/verifier.py` checks the 4 prompts, including `iconographie`.
- Tutorials: the research guide (English and French) adds a third case, an image — the photo of the May 1941 cabinet meeting found from a print.

### API limits worked around by the server
- `term` combined with the exclusion of non-images, and the issue filter combined with that exclusion: empty list; filtered through the caption (`title`) filter or by the server.
- Compound names split into words joined by OR: wrapped in quotes.
- Unstable image order from one page to the next (duplicates and missing images): reading without pagination.
- Images over about 1 MB refused (HTTP 413): reduced before sending.
- Gallica refuses requests from programs (Cloudflare protection): links are computed locally and open in a browser; the server downloads nothing from Gallica.

### Things to keep in mind
- Impresso only classifies the visual content and the image type; the classification remains approximate.
- BnF titles: caption and Gallica preview, no link to the article. Swiss and Luxembourg titles: link to the article, neither caption nor preview (rights).
- A personal print compared with a press reproduction gives lower cosines (halftone, paper): at the candidate threshold (0.88), a different photo with the same composition may appear; check by eye.

*Details of development versions 1.1.01 to 1.1.10:*

## 1.1.10 — 2026-12-04 (development)

- Automatic reduction of a personal image before sending (the API refused a 1.6 MB JPEG with HTTP 413); default `images` folder; `meme_photo_candidate` threshold (0.88) in `apparence` mode; new Inspector step sending a generated image of about 6 MB; Pillow in `requirements.txt`.

## 1.1.09 — 2026-12-04 (development)

- `impresso_images` with an issue (`numero=...`) returned nothing with `images_seulement=True` (0 images instead of 9): non-images now filtered by the server. `inspecteur.py --cli --cli-complet` checks expected results.

## 1.1.08 — 2026-12-04 (development)

- New `iconographie` prompt; full MCP Inspector test (`inspecteur.py --cli --cli-complet`) with a per-step summary.

## 1.1.07 — 2026-12-04 (development)

- Exact ranking of `impresso_images_similaires` fixed: unstable API pagination had missed the reprint of the May 1941 cabinet meeting photo in the *Gazette de Lausanne*. New reading without pagination (date bisection); number of images actually read and `manquantes` reported.

## 1.1.06 — 2026-12-03 (development)

- Compound names in captions searched as a phrase; exact ranking up to 2,000 images; `apparence` approximate search limited to 300 neighbours.

## 1.1.05 — 2026-12-03 (development)

- New tool `impresso_images_similaires` (15 tools): description, corpus image or personal image; `sujet` and `apparence` modes; workaround for the API's late filtering.

## 1.1.04 — 2026-12-03 (development)

- `impresso_images` returned 0 images for a caption search with the default setting: single words and variants now go through the caption (`title`) filter.

## 1.1.03 — 2026-12-03 (development)

- New tool `impresso_images` (14 tools): captions, image types in French, newspapers, dates, front page, issue, breakdowns, Gallica links.

## 1.1.02 — 2026-12-03 (development)

- New tool `impresso_gallica` (13 tools); Gallica block in `impresso_article`.

## 1.1.01 — 2026-12-03 (development)

- Exploration of the images API (scripts outside the repository), no server change.

## 1.1.0 — 2026-11-07

Public release. It brings together development versions 1.0.01 to 1.0.19 (details below) and the 1.1.0 finishing touches. Theme: **text processing and embeddings**.

### New
- **New tool `impresso_depeches`** (12 tools): how dispatches spread from one newspaper to another, from the text reuse detected by Impresso — group size, overlap, delays, agencies and official communiqués cited, reprints by date, newspapers that published first. No quota.
- **`impresso_similaires`, hybrid mode** (`term`, `variantes`): all articles containing the words (up to 1,000) ranked by the server by true cosine similarity; **passage-level ranking** of long articles (`par_passage`); `sans_embedding` list of articles missing from the semantic index; relevance sorting and `candidats` parameter in meaning-only mode.
- **`impresso_passages`**: up to 500 articles, `offset`, **compact output**, single complete export; **grouping of reprinted dispatches**; position (`debut`, `fin`) of each passage.
- **`impresso_facet`**: **`agence`** (news agency) facet with `par_journal` (newspapers citing each agency); `entity_id` filter; **country and languages** of each title for the `newspaper` facet.
- **`impresso_entites`**: birth and death dates, mentions before birth left out, distribution by **decade**, **namesake check** (`verifier_formes`), entity index count compared with reachable articles.
- **`impresso_journaux`**: `couverture` flags the gap between the announced period and the digitised dates.
- **Reference test set** `tests/bir_hakeim.py` (semantic search, Bir Hakeim prisoners, June–July 1942).
- **Tutorials** (`tutorial/` folder, PDF): *Guide: researching Impresso with the MCP server* (an event, Bir Hakeim; a person, Henri Guisan), in English and French, and a case study on Bir Hakeim (June 1942) and the fate of the French prisoners in the Impresso press (in French).

### Fixes
- HTTP 422 errors on Python 3.10 to 3.12 (`impresso-py` bug, worked around).
- Semantic search: returns before the 60 s cut-off (background and cache); 180 s timeout without useless retries.
- Possible server deadlock (locks) in downloads and semantic search.
- `par_journal` (agencies): uses the API's `nag` filter, which `impresso-py` does not expose.
- **`impresso_facet` returned the LEAST frequent values** when there were more values than `limite` (bug present since 1.0.0): the API's `count` sort is ascending; the server now asks for `-count`. Found on 7 Nov: `newspaper` facet on Hakeim, June 1942 — 26 articles in 8 small titles instead of the main Swiss titles.

### In the 1.1.0 finishing touches
- `impresso_facet(facet="agence", par_journal=True)`: each agency's newspapers are obtained with the `nag` filter (the `entity_id` filter returned 0);
- country and languages of titles in the `newspaper` facet (countries derived from per-country facets, cached 7 days);
- `impresso_journaux`: `couverture` field;
- built-in guide, README and documentation updated.

*Details of development versions 1.0.01 to 1.0.19:*

## 1.0.19 — 2026-11-07 (development)

- **`impresso_entites`, namesake check** (live test 1939–1945): compound ranks are no longer taken for first names ("colonel commandant de corps Guisan" gave the first name "corps"; added corps, armée, chef de l'armée, brigade, division…); an initial only counts when written as a capital followed by a full stop ("L. Guisan") — a stray letter without a full stop ("e général", OCR of "le") is ignored.

## 1.0.18 — 2026-11-07 (development)

- **`impresso_entites`, namesake check fixed** after the live test (10 examples from 1822–1825, 5 false `confirme`):
  - only forms containing the **surname** are kept ("Henri Court" or "Isaac-Henri Ltquin" were linked to Henri Guisan by the shared first name alone);
  - first names are looked for **before** the surname; words after it ("Guisan, président", "greffier") only signal a title;
  - **initials**: "H. Guisan" = `initiale_compatible`, "L. Guisan" = `autre_prenom`; an elided article ("L’ingénieur") is not taken for an initial;
  - **before birth**: note "certain namesake" (instead of "child" with a negative age), and the number of such examples in `exemples.avant_la_naissance`;
  - list of titles and functions extended (greffier, assesseur, notaire, syndic…).

## 1.0.17 — 2026-11-07 (development)

- **`impresso_entites`**:
  - **count gap explained** (`comptage`): Impresso's entity index reports more articles than search can reach (Guisan: 13,560 vs 10,979; search and the type, copyright, year and country facets all agree on 10,979). The response gives both numbers and the gap; cause undocumented, a question for Impresso;
  - **distribution by decade** (`repartition="decade"`); the distribution now asks for up to 500 values (Guisan: 189 years);
  - **namesakes** (`verifier_formes=True`, with `exemples`): each example is read (cache or quota) and the forms under which the person is cited are listed, with a verdict (`confirme`, `autre_prenom`, `nom_avec_titre`, `nom_seul`, `non_trouve`), the person's age at the article date and a note for childhood or posthumous mentions. Summary in `exemples.verdicts`. Replaces the minimum-age idea (dropped).

## 1.0.16 — 2026-11-07 (development)

- **`impresso_passages`**:
  - up to **500 articles** per call (instead of 100), search paginated automatically in pages of 50; new **`offset`** parameter to read on (the response gives `suite.offset` and the number of remaining articles);
  - **compact output** (`compact`, automatic beyond 30 articles): date, newspaper, title once, link and passage text, without image links, sections or positions; 200 characters of context and 2 passages per article by default. Test: 27 % of the full size for 200 articles;
  - **single, complete export**: with `exporter=True`, the export is written only once all articles are loaded (otherwise: "run the same call again").
- `impresso_entites_articles` also accepts up to 500 articles.

## 1.0.15 — 2026-11-07 (development)

- **`tests/bir_hakeim.py`: reference updated** from the v1.0.14 test (184 long articles re-ranked): eight articles, including *L'Impartial* 15/06 ("La Journée des Alliés", rank 1); expectations set for long diluted articles (*Die Tat* 15/06 and *Confédéré* 15/06 in the top 10, instead of ranks 284 and 226 without passages). With `--sans-passage`, these three articles are measured without expectation.

## 1.0.14 — 2026-11-07 (development)

- **Passage ranking: all long articles** (up to 200 by default, `articles_longs_max`, instead of the 50 best-ranked). Test of 7 Nov: the "best-ranked" criterion left out precisely the diluted articles (*Die Tat* 15/06 ranked 284 of 284, *Confédéré* 15/06 ranked 226), since a diluted article ranks low by construction. Embeddings in parallel (3 at a time), maximum duration of the step raised to 600 s (background).
- **`meilleur_passage` centred on the searched word** (400 characters), instead of the first 400 characters of the passage.

## 1.0.13 — 2026-11-07 (development)

- **`impresso_similaires` description rewritten**: the two modes (meaning only, hybrid), passage ranking, the `sans_embedding` list and a **Limits** section (non-embedded articles, words garbled by OCR, filtered queries always returning results, long articles, repeated dispatches, duration).
- **Reference test set `tests/bir_hakeim.py`**: replays the hybrid search on the Bir Hakeim prisoners (June–July 1942) and gives the rank of the seven known articles. Exit code 1 if the reference results of 7 Nov 2026 degrade. Calls the API (limited quota).

## 1.0.12 — 2026-11-07 (development)

- **`impresso_similaires`, passage-level ranking** (`par_passage`, on by default in hybrid mode): for long articles (at least 500 words) that have an embedding at Impresso, the passages around the searched words (up to 2, 400 characters of context) are embedded with `tools.embed_text`; the score becomes the best cosine between the whole article and its best passage. At most `articles_longs_max` articles (default 50, the best ranked); reading them counts against the quota (unless cached). Report in `par_passage` (long articles, re-ranked, read). Fixes news digests and columns that cover the topic in one paragraph (*Die Tat*, *Confédéré*, NZZ pages).
- Articles with no embedding at Impresso are not embedded (decision of 7 Nov 2026, see the OCR concept note).

## 1.0.11 — 2026-11-07 (development)

- **`impresso_facet`**:
  - new **`agence`** facet (Impresso's `nag` facet): news agencies recognised in the articles (Havas, Reuters, ATS, DNB, Stefani, AFP…), with a note that figures are minimums;
  - **`par_journal=True`** (with `agence`): for the top 10 agencies, the newspapers citing them (one `newspaper` facet per agency, in parallel, within `MCP_BUDGET_S`);
  - new **`entity_id`** filter for all facets (only count articles citing an entity).

## 1.0.10 — 2026-11-07 (development)

- **`impresso_passages` groups reprinted dispatches** (`regrouper_depeches`, on by default): passages are matched against the text reuse detected by Impresso (groups of 2 to 100 reprints containing the terms, over the period and newspapers of the results). When the same dispatch appears in several articles, only the first occurrence by date keeps its text; the other passages become `{meme_depeche_que, groupe_id}`. Summary in `depeches_reprises` (group, number of articles, newspapers, dates, article carrying the text). The JSON/CSV export keeps all texts. Reprint index cached; time-bounded (otherwise: "run the same call again").
- Each passage gives its position in the article text (`debut`, `fin`).

## 1.0.09 — 2026-11-07 (development)

- **`impresso_depeches`**: words hyphenated at line ends in the OCR ("com- muniqué", "for- ces armées italiennes") are joined before source detection (the Italian communiqué of 16 June 1942 was missed). The summary note states that it covers the reprints shown.

## 1.0.08 — 2026-11-06 (development)

- **`impresso_depeches`**:
  - the requested number of groups is reached: as the API often returns the same group several times in a page, the server asks for a margin (3 × `limite`) and, if needed, up to 3 pages per word (test of 6 Nov: 7 groups instead of 10);
  - `sources_citees` replaces `agences_citees`: agencies and **official communiqués** (German / OKW, Italian, British / Middle East GHQ, Soviet, Free French, American, Japanese), in French and German, tolerant of common OCR errors.

## 1.0.07 — 2026-11-06 (development)

- **New tool `impresso_depeches`** (spread of news dispatches): builds on the text reuse detected by Impresso (`text_reuse`). For each group (the same text reprinted from one newspaper to another): number of reprints, overlap, first and last date, delay in days, agencies named in the sample, readable sample, reprints by date with newspaper, article and link. Summary: newspapers that reprint the most and newspapers that published first. Filters: words and variants, dates, newspapers, language, country, group size (2 to 100 by default, to leave out noise groups), delay, overlap; one group in detail with `groupe_id`. Reprints loaded in parallel within `MCP_BUDGET_S` and cached. No quota.
- Tool documentation (French and English): `impresso_depeches`, hybrid mode and duration of `impresso_similaires`. Guide: new method steps. `tests/verifier.py`: 12 tools.

## 1.0.06 — 2026-11-06 (development)

- **Hybrid mode: stable pagination.** Sorting by date was not stable between articles of the same day: from one page to the next, an article could come back (duplicates in `sans_embedding`) and another be skipped. Now sorted by identifier (unique) and de-duplicated; cached 1.0.05 results are no longer served.

## 1.0.05 — 2026-11-06 (development)

- **`impresso_similaires` hybrid mode rebuilt.** Test of 6 Nov: with `term` and `embedding` in the same call, Impresso did not rank the articles containing the words; it only intersected the 100 nearest neighbours with those words (1 article out of 312 for "Hakeim", June–July 1942, in 171 s). The server now fetches ALL articles containing the words by keyword search (up to 1000, in pages of 50, with their embeddings: `include_embeddings=True`) and ranks them itself by **true cosine similarity** with the query. The ranking is exhaustive, the score is comparable across queries, and articles without an embedding (poor OCR, short text) are listed separately (`sans_embedding`).

## 1.0.04 — 2026-11-06 (development)

- **`impresso_similaires`: hybrid keyword + meaning mode.** New parameters `term`, `variantes` and `tous_les_mots`, as in `impresso_search`. Only articles that contain these words (Impresso applies the filters before the similarity search) are ranked by closeness in meaning to the starting text or article. The response reports how many articles contain the words and whether the ranking is exhaustive or partial; when no article contains them, the meaning search is skipped.
- **Possible deadlock fixed**: when a semantic search (or an article download) finished before being registered, the clean-up ran in the thread that already held the lock and the server froze. Both locks are now re-entrant.

## 1.0.03 — 2026-11-06 (development)

- **`impresso_similaires` without a date filter**: the Impresso client gave up any read after 45 s, and the server retried the same search three times (`ReadTimeout` after about 150 s). Background semantic searches now use a separate HTTP client with a 180 s read timeout (`MCP_DELAI_SEMANTIQUE_S`); the 45 s timeout of other calls is unchanged. A timeout is no longer retried (it is not a network drop) and gives a clear message (`RechercheTropLongue`) suggesting a filter.

## 1.0.02 — 2026-11-06 (development)

- **`impresso_similaires` returns before the 60 s cut-off**: the embedding search (often 25 to 60 s on Impresso's side) runs in a separate pool. After `MCP_BUDGET_S` (40 s by default) the tool answers `incomplet: true`; the search goes on in the background and its result is cached. The same call made again 20 to 30 s later returns it at once (`resultat_depuis_cache`), with no new API call. Two identical simultaneous calls share a single search. `impresso_status` shows the searches in progress (`recherches_semantiques_en_cours`).

## 1.0.01 — 2026-11-06 (development)

Intermediate development version, towards 1.1.0. Three fixes.

- **HTTP 422 errors on Python 3.10 to 3.12**: `impresso-py` checks `HTTPStatus.UNPROCESSABLE_CONTENT`, a name added in Python 3.13; any 422 response from the API raised an `AttributeError`. The server now creates the alias to `UNPROCESSABLE_ENTITY` at startup, so the API's own message comes through. Status shown in `impresso_status` (`correctif_http_422`).
- **`impresso_entites`**: for a person, birth and death dates (Wikidata) are added to the entity; `repartition` and `exemples` start at the birth date, and the number of earlier articles left out is reported (`filtre_naissance`). New parameter `depuis_naissance` (default `True`).
- **`impresso_similaires`**: results sorted by relevance (`order_by="-relevance"`, required according to the Impresso documentation); all candidates are requested in a single call (new parameter `candidats`, default 50, max 100), then sliced locally by `limite` and `offset`. The response reports the candidates requested and received, and states that the score is relative to the best match of the query.

## 1.0.0 — 2026-10-31

First public release. It brings together development versions 0.2 to 0.16.

**API and account**
- Public Impresso API (`https://impresso-project.ch/public-api/v1`), official `impresso` library pinned to commit `dd335e8`.
- Unknown enumeration values are tolerated (59 enumerations), and `/media-sources` is read directly when the library fails.
- The Impresso account is stored once in the system vault (Windows Credential Manager, macOS Keychain, GNOME Keyring / KWallet, or a protected file). The server requests a fresh token 5 minutes before expiry (8 h).
- Subscription plan read from the token; quota estimate (200,000 distinct documents per 30-day window) from a local reading log; redacted articles are reported and not cached.

**Tools**: `impresso_status`, `impresso_search`, `impresso_facet`, `impresso_passages`, `impresso_entites_articles`, `impresso_ner`, `impresso_similaires`, `impresso_article`, `impresso_journaux`, `impresso_entites`, `impresso_instance`.
- Spelling variants combined with OR (`variantes`), extraction of the relevant passages only, layout recovery for BnF issues (headline, subheading, section, IIIF and Gallica links), JSON / CSV export.
- Named entities linked to Wikidata; Impresso entity ids (`2-50-…`) resolved to QIDs.

**Prompts**: `recherche_presse`, `personne_dans_la_presse` (with a date-consistency check), `revue_de_presse`.
**Resources**: `impresso://guide`, `journaux`, `quota`, `cache`, `exports`, and the templates `impresso://article/{identifiant}`, `impresso://exports/{fichier}` with completion.

**Cache**: local SQLite; each article is tagged by instance and by account, and is only served to the account that read it.

**Transports**
- stdio (Claude Desktop) and HTTP (MCP streamable HTTP) with a `/sante` health route and an optional access key.
- An HTTP client on the same machine is treated like stdio (same account, same token); remote clients are refused by default.
- `lancer_http.py` shows the running version and replaces a stale server (`--remplacer`).

**MCP Inspector**: `inspecteur.py` opens the Inspector with two connections (stdio and HTTP). A modified 2.13.0-impresso.1 build is included: the prompt form scrolls like the tool form.

**Systems**: Windows, macOS, Linux, WSL.
