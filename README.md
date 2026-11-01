# Impresso MCP server

**English** · [Français](README.fr.md)

An **unofficial** MCP server that gives Claude, or any other MCP client, access to the **public [Impresso](https://impresso-project.ch) API**: digitised historical newspapers from Switzerland and Luxembourg, plus partner French titles (18th–20th century).

It builds on the official [`impresso-py`](https://github.com/impresso/impresso-py) library. It is not developed or endorsed by the Impresso project.

## What the server does

- **Search and measure**: full-text search with multiple spellings (OCR errors, accents, transliterations), counts by newspaper, year, month or language, **without using any quota**.
- **Read only what matters**: extracts just the relevant passages from a set of articles, recovers the layout of unsegmented BnF pages and links to Gallica.
- **Use named entities**: people, places and organisations linked to Wikidata, mention distribution, checks on namesakes and dates.
- **Semantic search** and **entity recognition** on free text.
- **Guided prompts** (topic search, person, press review) and **resources** (guide, quota, cache, exports).
- **Impresso account stored once** in the system vault: the token (8 h) renews itself, and the monthly quota is estimated.
- **Local cache**: an article already read does not count against the quota again.
- **stdio** (Claude Desktop) or **HTTP**; Windows, macOS, Linux, WSL.

## Quick start

**Requirements**: Python 3.10 or later, an [Impresso account](https://impresso-project.ch), and, for the Inspector only, Node.js 22.19 or later.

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

Then connect the server to Claude Desktop (see [clients](docs/en/clients.md)) and ask: *"Check the status of the Impresso server."*

Full walkthrough: [docs/en/quickstart.md](docs/en/quickstart.md).

## Documentation

| Page | Contents |
|---|---|
| [Quick start](docs/en/quickstart.md) | From nothing to a first search in ten minutes |
| [Installation](docs/en/installation.md) | Windows, macOS, Linux, WSL; Python and Node.js |
| [Account, token and quota](docs/en/account-and-token.md) | Credential vault, automatic renewal, quota, plans, cache |
| [Clients](docs/en/clients.md) | Claude Desktop, HTTP server, local and remote clients, security |
| [Tools](docs/en/tools.md) | The 11 tools, their parameters, example requests |
| [Prompts and resources](docs/en/prompts-and-resources.md) | Guided requests, resources, test examples |
| [MCP Inspector](docs/en/inspector.md) | Test the server in the browser; modified build included |
| [Troubleshooting](docs/en/troubleshooting.md) | Common problems and fixes |
| [Changelog](CHANGELOG.md) | |

## Repository contents

| File | Purpose |
|---|---|
| `server.py` | the MCP server (FastMCP) |
| `impresso_auth.py` | API instance, tokens, account vault |
| `setup_token.py` | store the Impresso account, token status |
| `lancer_http.py` | run the server over HTTP and show the running version |
| `inspecteur.py` | open MCP Inspector (stdio or HTTP) |
| `install.bat`, `install.sh` | install into an isolated `.venv` environment |
| `requirements.txt` | dependencies (including `impresso-py` pinned to a commit) |
| `tests/verifier.py` | server check that uses no quota |
| `exemples/` | MCP client configurations to adapt |
| `inspector/` | **modified build** of MCP Inspector 2.13.0 ([details](inspector/README.md)) |

Never published (see `.gitignore`): the `.venv` environment, the `cache_impresso.sqlite` cache, the `exports/` folder, tokens and credentials.

## Language

The code, command-line messages, tool descriptions and prompts are in **French**. Assistants understand them without difficulty and answer in the language you write in. Script and option names are French too (`setup_token.py --compte` = "account", `--etat` = "status", `--oublier` = "forget", `lancer_http.py` = "start HTTP", `inspecteur.py` = "inspector").

## Status and limitations

- Tested on **Windows 11** (Claude Desktop, stdio and HTTP) and **Linux**; macOS and WSL are supported but have not yet been tested in real conditions.
- The Impresso quota is not reported by the API: the server **estimates** it from its own reads.

## Author

**Didier Lauret** — Université Paris 8 Vincennes Saint-Denis, [Laboratoire Paragraphe](https://paragraphe.univ-paris8.fr/).

## Acknowledgements

- The [Impresso project](https://impresso-project.ch) and [its team](https://impresso-project.ch/consortium/team/).
- The BnF, Bibliothèque nationale de France ([François-Mitterrand site](https://www.bnf.fr/fr/le-site-francois-mitterrand)), and the [BnF DataLab](https://www.bnf.fr/fr/bnf-datalab) for hosting us and providing the evaluation data.
- [Marie Puren](https://github.com/mpuren/) and [Joseph Chazalon](https://github.com/jchazalon) of the [EPITA](https://www.epita.fr/) computer engineering school, for the test data produced as part of the [ANR DECIDON project](https://anr.fr/Projet-ANR-25-CE38-4063) (AAPG 2025) — *Débats parlementaires et Espace médiatique (1870-1940) : comprendre la CIrculation du discours politique grâce à des méthodes à forte intensité de DONnées* (Parliamentary debates and the media space, 1870–1940: understanding the circulation of political discourse through data-intensive methods).
- Automatic token renewal follows the approach of N. Demeure's [impresso-mcp](https://github.com/nestordemeure/impresso-mcp) server.
- [FastMCP](https://gofastmcp.com) and [MCP Inspector](https://github.com/modelcontextprotocol/inspector).

## Development tools

Produced with Claude Opus 5.5.

## Licence

DR, Droits Réservés - Didier Lauret (Université Paris 8 Vincennes Saint-Denis, [Laboratoire Paragraphe](https://paragraphe.univ-paris8.fr/)), 2026

[GNU AGPL v3 or later](LICENSE), like the `impresso-py` library the server builds on. The `inspector/` folder is covered by the MCP Inspector licence ([LICENSE-mcp-inspector](inspector/LICENSE-mcp-inspector)).
