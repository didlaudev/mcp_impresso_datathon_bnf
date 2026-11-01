# Serveur MCP Impresso

[English](README.md) · **Français**

Serveur MCP **non officiel** qui donne accès, depuis Claude ou tout autre client MCP, à l'**API publique [Impresso](https://impresso-project.ch)** : la presse historique numérisée suisse et luxembourgeoise, ainsi que des titres français partenaires (XVIIIe–XXe siècle).

Il s'appuie sur la bibliothèque officielle [`impresso-py`](https://github.com/impresso/impresso-py). Il n'est ni développé ni soutenu par le projet Impresso.

## Ce que permet le serveur

- **Chercher et mesurer** : recherche plein texte avec graphies multiples (OCR, accents, translittérations), comptages par journal, année, mois ou langue, **sans consommer de quota**.
- **Lire l'essentiel** : extraction des seuls passages utiles d'une série d'articles, avec mise en page retrouvée pour les pages BnF non découpées et liens vers Gallica.
- **Exploiter les entités nommées** : personnes, lieux et organisations reliés à Wikidata, répartition des mentions, contrôle des homonymes et des dates.
- **Recherche sémantique** et **reconnaissance d'entités** sur un texte libre.
- **Prompts guidés** (recherche, personne, revue de presse) et **ressources** (guide, quota, cache, exports).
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
| [Outils](docs/fr/outils.md) | Les 11 outils, leurs paramètres, des exemples de demandes |
| [Prompts et ressources](docs/fr/prompts-et-ressources.md) | Demandes guidées, ressources, exemples de test |
| [MCP Inspector](docs/fr/inspecteur.md) | Tester le serveur dans le navigateur ; version modifiée incluse |
| [Dépannage](docs/fr/depannage.md) | Problèmes courants et solutions |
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
| `exemples/` | configurations de clients MCP à adapter |
| `inspector/` | **version modifiée** de MCP Inspector 2.13.0 ([détails](inspector/README.md)) |

Ne sont jamais publiés (voir `.gitignore`) : l'environnement `.venv`, le cache `cache_impresso.sqlite`, le dossier `exports/`, les jetons et les identifiants.

## État et limites

- Testé sous **Windows 11** (Claude Desktop, stdio et HTTP) et **Linux** ; macOS et WSL sont pris en charge mais n'ont pas encore été testés en conditions réelles.
- Le quota Impresso n'est pas fourni par l'API : le serveur l'**estime** à partir de ses propres lectures.
- Les descriptions des outils et des prompts sont en français ; les assistants les comprennent sans difficulté.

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
