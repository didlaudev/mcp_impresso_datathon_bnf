# Serveur MCP Impresso

[English](README.md) · **Français**

Serveur MCP **non officiel** qui donne accès, depuis Claude ou tout autre client MCP, à l'**API publique [Impresso](https://impresso-project.ch)** : la presse historique numérisée suisse et luxembourgeoise, ainsi que des titres français partenaires (XVIIIe–XXe siècle).

Il s'appuie sur la bibliothèque officielle [`impresso-py`](https://github.com/impresso/impresso-py). Il n'est ni développé ni soutenu par le projet Impresso.

## Ce que permet le serveur

- **Chercher et mesurer** : recherche plein texte avec graphies multiples (OCR, accents, translittérations), comptages par journal (avec pays et langues), année, mois, langue ou agence de presse, **sans consommer de quota**.
- **Lire l'essentiel** : extraction des seuls passages utiles d'une série d'articles (jusqu'à 500, sortie compacte), avec mise en page retrouvée pour les pages BnF non découpées, liens vers Gallica, et **regroupement des dépêches reprises** par plusieurs journaux.
- **Suivre la propagation des dépêches** : même texte repris d'un journal à l'autre, délais, agences et communiqués officiels cités.
- **Exploiter les entités nommées** : personnes, lieux et organisations reliés à Wikidata, répartition des mentions par année ou décennie, contrôle des homonymes (formes lues, âge à la date) et des dates.
- **Recherche sémantique** : par le sens seul, ou **hybride** (articles qui contiennent un mot, classés par le sens, articles longs évalués sur leurs passages) ; **reconnaissance d'entités** sur un texte libre.
- **Images de presse**, sans quota : recherche dans les légendes, par type d'image (portrait, carte, caricature…), journal, date, une ou numéro ; liens Gallica permanents pour les titres BnF ; **images semblables** à une description, à une image du corpus ou à une **photo personnelle** (même sujet, ou même photo reprise d'un journal à l'autre).
- **Prompts guidés** (recherche, personne, revue de presse, iconographie d'un sujet) et **ressources** (guide, quota, cache, exports).
- **Compte Impresso enregistré une fois** dans le coffre du système : le jeton (8 h) se renouvelle seul ; le quota mensuel est estimé.
- **Cache local** : un article déjà lu ne repasse pas sur le quota.
- **stdio** (Claude Desktop) ou **HTTP** ; Windows, macOS, Linux, WSL.

## Démarrage rapide

**Prérequis** : Python 3.10 ou plus récent, un [compte Impresso](https://impresso-project.ch), et, pour l'inspecteur seulement, Node.js 22.19 ou plus récent.

```powershell
# Windows
install.bat
.venv\Scripts\python setup_token.py --compte
.venv\Scripts\python tests\verifier.py
```

```bash
# Linux, macOS, WSL
bash install.sh
.venv/bin/python setup_token.py --compte
.venv/bin/python tests/verifier.py
```

Puis brancher le serveur dans Claude Desktop (voir [les clients](docs/fr/clients.md)) et demander : *« Vérifie l'état du serveur Impresso »*.

Pas à pas complet : [docs/fr/demarrage-rapide.md](docs/fr/demarrage-rapide.md).

## Documentation

| Page | Contenu |
|---|---|
| [Démarrage rapide](docs/fr/demarrage-rapide.md) | De zéro à la première recherche en dix minutes |
| [Installation](docs/fr/installation.md) | Windows, macOS, Linux, WSL ; Python et Node.js |
| [Compte, jeton et quota](docs/fr/compte-et-jeton.md) | Coffre des identifiants, renouvellement automatique, quota, plans, cache |
| [Clients](docs/fr/clients.md) | Claude Desktop, serveur HTTP, clients locaux et distants, sécurité |
| [Outils](docs/fr/outils.md) | Les 15 outils, leurs paramètres, des exemples de demandes |
| [Prompts et ressources](docs/fr/prompts-et-ressources.md) | Demandes guidées, ressources, exemples de test |
| [MCP Inspector](docs/fr/inspecteur.md) | Tester le serveur dans le navigateur ; version modifiée incluse |
| [Dépannage](docs/fr/depannage.md) | Problèmes courants et solutions |
| [Tutoriels](tutorial/) | Deux études de cas en PDF : [Bir Hakeim (juin 1942) et le sort des prisonniers français dans la presse](tutorial/bir-hakeim-1942-prisonniers-presse-impresso.pdf) ; [Guide : mener une recherche sur Impresso](tutorial/guide-recherche-impresso-bir-hakeim-guisan.pdf) (un événement, Bir Hakeim ; une personne, Henri Guisan ; une image, le conseil des ministres de mai 1941 ; [version anglaise](tutorial/guide-researching-impresso-bir-hakeim-guisan.pdf)) |
| [Historique des versions](CHANGELOG.md) | |

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `server.py` | le serveur MCP (FastMCP) |
| `impresso_auth.py` | instance de l'API, jetons, coffre des comptes |
| `setup_token.py` | enregistrer le compte Impresso, état des jetons |
| `lancer_http.py` | lancer le serveur en HTTP et afficher la version active |
| `inspecteur.py` | ouvrir MCP Inspector (stdio ou HTTP) |
| `install.bat`, `install.sh` | installation dans un environnement isolé `.venv` |
| `requirements.txt` | dépendances (dont `impresso-py` épinglé sur un commit) |
| `tests/verifier.py` | vérification du serveur, sans consommer de quota |
| `tests/bir_hakeim.py` | jeu de test de référence de la recherche sémantique (interroge l'API, quota limité) |
| `exemples/` | configurations de clients MCP à adapter |
| `tutorial/` | tutoriels et études de cas (PDF) |
| `releases/` | texte des releases GitHub, un fichier par version |
| `inspector/` | **version modifiée** de MCP Inspector 2.13.0 ([détails](inspector/README.md)) |

Ne sont jamais publiés (voir `.gitignore`) : l'environnement `.venv`, le cache `cache_impresso.sqlite`, le dossier `exports/`, le dossier `images/` (images personnelles à comparer au corpus), les jetons et les identifiants.

## État et limites

### Projet expérimental

Le présent serveur est un **projet expérimental**. Il n'a pas fait l'objet d'une campagne de tests complète et peut présenter des dysfonctionnements, notamment :

- des erreurs de programmation (bugs) non encore identifiées ;
- des échecs ou des refus d'appel à l'API Impresso : indisponibilité du service, erreurs HTTP, refus d'authentification, limitation du nombre de requêtes ;
- des délais de réponse importants : la recherche sémantique peut prendre de quelques secondes à trois minutes chez Impresso ; le serveur rend alors la main avec une réponse « incomplet » et termine en arrière-plan, et il faut relancer le même appel ;
- des résultats incomplets ou approximatifs : la recherche sémantique repose sur un index approché, et les articles dont la qualité d'OCR est insuffisante ou le texte trop court n'y figurent pas (le mode hybride les liste à part) ; la vérification des homonymes et la détection des sources reposent sur des heuristiques ;
- pour les images : une classification approximative (seuls le contenu visuel et le type d'image sont renseignés par Impresso), des titres suisses et luxembourgeois sans légende ni aperçu, et des images semblables à vérifier à l'œil (une photo différente de même composition peut dépasser le seuil « candidate ») ;
- un écart entre le nombre d'articles annoncé pour une entité et celui que la recherche atteint (index des entités d'Impresso) ;
- un écart entre le quota estimé et la consommation réelle : l'API ne communique pas ce quota, et le serveur l'estime à partir de ses seules lectures ;
- des réponses volumineuses, susceptibles de dépasser les capacités du client ou du modèle.

### Environnements testés

L'installation et le fonctionnement ont été validés sous **Windows 11** (Claude Desktop, en stdio et en HTTP) et sous **Ubuntu**, dans une machine virtuelle WSL. macOS et les autres distributions Linux sont pris en charge, mais n'ont pas encore été testés en conditions réelles.

### Responsabilité

Le serveur est fourni « en l'état », sans garantie d'aucune sorte. Il n'est ni développé ni validé par le projet Impresso. Son utilisation, comme celle des données obtenues, relève de la **seule responsabilité de l'utilisateur**, et non de celle de l'auteur du code. L'auteur ne saurait être tenu responsable des conséquences de cette utilisation, notamment d'une perte de données, d'une consommation de quota ou d'un manquement aux conditions d'utilisation d'Impresso.

### Langue

Les descriptions des outils et des prompts sont rédigées en français ; les assistants d'IA les interprètent sans difficulté.

## Conditions d'utilisation d'Impresso

Ce serveur est un client **non officiel** de l'API publique Impresso. Il ne change rien aux règles d'Impresso : chaque utilisateur reste lié par les [conditions d'utilisation d'Impresso](https://impresso-project.ch/app/terms-of-use), qu'il accepte en créant son compte. Le résumé ci-dessous s'appuie sur la version 1.0.3 du 4 février 2025. Il n'a pas de valeur juridique : seul le texte d'Impresso fait foi, et il peut évoluer.

### Un compte par personne

- Chaque utilisateur doit avoir **son propre compte Impresso** et l'enregistrer avec `setup_token.py --compte` (voir [Compte, jeton et quota](docs/fr/compte-et-jeton.md)).
- Le mot de passe et le jeton d'API sont **personnels** : ne les communiquez à personne, ne les mettez dans aucun fichier partagé ni dans un dépôt Git.
- **Ne partagez pas un serveur lancé avec votre compte.** En mode HTTP, les clients distants sont refusés par défaut ; ne levez pas cette protection pour donner accès à d'autres personnes. Lors d'un atelier, chaque participant installe le serveur et utilise son compte.
- Choisissez le plan (Basic, Student, Academic) qui correspond à votre situation réelle : il détermine les contenus auxquels vous avez accès.

### Usages permis

- **Domaine public** : pas de restriction.
- **Domaine protégé** : usage de recherche, et selon les titres usage pédagogique ou personnel. Le statut de chaque document est indiqué par l'API ; en cas de doute, traitez le document comme protégé.
- Vous pouvez enregistrer et imprimer des documents pour votre recherche. Le cache et les exports du serveur restent sur votre machine et sont exclus du dépôt par `.gitignore`.
- Les métadonnées sont sous licence CC0 1.0. Les enrichissements sémantiques (entités, sujets, embeddings…) sont sous licence CC BY-SA 4.0 : citez la source et partagez à l'identique si vous les rediffusez.

### Usages interdits

- **Le téléchargement massif**, y compris de contenus du domaine public. Le quota de l'API est une limite technique, pas une autorisation de tout récupérer. Pour un grand volume, contactez Impresso, qui propose des jeux de données complets.
- **La redistribution des archives** (textes OCR, images, fac-similés) : ne publiez pas d'exports, de caches ou de résultats bruts contenant des textes d'articles.
- **L'entraînement de modèles de fondation** avec des archives du domaine protégé.
- **Tout usage commercial** des archives.

### Utilisation avec un assistant d'IA

Les textes lus par les outils du serveur sont transmis au fournisseur du modèle que vous utilisez (Anthropic pour Claude, Mistral, etc.). Les conditions d'Impresso interdisent d'entraîner des modèles avec les archives protégées. Avant de travailler sur des titres protégés :

- **désactivez, dans les paramètres de confidentialité de votre compte chez le fournisseur, l'option qui autorise l'utilisation de vos conversations pour entraîner ou améliorer ses modèles** ;
- préférez une offre où cette utilisation est exclue par contrat (offres professionnelles ou API) si vous travaillez beaucoup sur des contenus protégés ;
- en cas de doute, contactez l'équipe Impresso (info [at] impresso-project [dot] ch).

### Citer les sources

Selon les conditions d'Impresso, une citation comprend :

- le propriétaire des données (la bibliothèque ou l'institution d'origine) ;
- l'URL de l'interface Impresso si le document y a été consulté ;
- le lien permanent de la notice, s'il existe.

Les citations restent brèves et respectent le droit de citation applicable.

## Auteur

**Didier Lauret** — Université Paris 8 Vincennes Saint-Denis, [Laboratoire Paragraphe](https://paragraphe.univ-paris8.fr/).

## Remerciements

- Le [projet Impresso](https://impresso-project.ch) et [son équipe](https://impresso-project.ch/consortium/team/).
- La BnF ([site François-Mitterrand](https://www.bnf.fr/fr/le-site-francois-mitterrand)) et le [BnF DataLab](https://www.bnf.fr/fr/bnf-datalab) pour leur accueil et la mise à disposition des données d'évaluation.
- [Marie Puren](https://github.com/mpuren/) et [Joseph Chazalon](https://github.com/jchazalon) de l'école en informatique [EPITA](https://www.epita.fr/), pour les données de test produites dans le cadre du [projet ANR DECIDON](https://anr.fr/Projet-ANR-25-CE38-4063) (AAPG 2025) — *Débats parlementaires et Espace médiatique (1870-1940) : comprendre la CIrculation du discours politique grâce à des méthodes à forte intensité de DONnées*.
- Le renouvellement automatique des jetons reprend la méthode du serveur [impresso-mcp](https://github.com/nestordemeure/impresso-mcp) de N. Demeure.
- [FastMCP](https://gofastmcp.com) et [MCP Inspector](https://github.com/modelcontextprotocol/inspector).

## Outils de développement

Produit avec Claude Opus 5.5.

## Licence

DR, Droits Réservés - Didier Lauret (Université Paris 8 Vincennes Saint-Denis, [Laboratoire Paragraphe](https://paragraphe.univ-paris8.fr/)), 2026

[GNU AGPL v3 ou ultérieure](LICENSE), comme la bibliothèque `impresso-py` sur laquelle le serveur s'appuie. Le dossier `inspector/` relève de la licence de MCP Inspector ([LICENSE-mcp-inspector](inspector/LICENSE-mcp-inspector)).
