# Impresso MCP server

**English** · [Français](README.fr.md)

An **unofficial** MCP server that gives Claude, or any other MCP client, access to the **public [Impresso](https://impresso-project.ch) API**: digitised historical newspapers from Switzerland and Luxembourg, plus partner French titles (18th–20th century).

It builds on the official [`impresso-py`](https://github.com/impresso/impresso-py) library. It is not developed or endorsed by the Impresso project.

## What the server does

- **Search and measure**: full-text search with multiple spellings (OCR errors, accents, transliterations), counts by newspaper (with country and languages), year, month, language or news agency, **without using any quota**.
- **Read only what matters**: extracts just the relevant passages from a set of articles (up to 500, compact output), recovers the layout of unsegmented BnF pages, links to Gallica, and **groups dispatches reprinted** by several newspapers.
- **Follow how dispatches spread**: the same text reprinted from one newspaper to another, delays, agencies and official communiqués cited.
- **Use named entities**: people, places and organisations linked to Wikidata, mention distribution by year or decade, checks on namesakes (forms read, age at the date) and dates.
- **Semantic search**: by meaning only, or **hybrid** (articles containing a word, ranked by meaning, long articles assessed on their passages); **entity recognition** on free text.
- **Press images**, without quota: search in captions, by image type (portrait, map, cartoon…), newspaper, date, front page or issue; permanent Gallica links for BnF titles; **similar images** to a description, a corpus image or a **personal photo** (same subject, or the same photo reprinted from one newspaper to another).
- **Guided prompts** (topic search, person, press review, iconography of a subject) and **resources** (guide, quota, cache, exports).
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
| [Tools](docs/en/tools.md) | The 15 tools, their parameters, example requests |
| [Prompts and resources](docs/en/prompts-and-resources.md) | Guided requests, resources, test examples |
| [MCP Inspector](docs/en/inspector.md) | Test the server in the browser; modified build included |
| [Troubleshooting](docs/en/troubleshooting.md) | Common problems and fixes |
| [Tutorials](tutorial/) | PDF: [Guide: researching Impresso with the MCP server](tutorial/guide-researching-impresso-bir-hakeim-guisan.pdf) (an event, Bir Hakeim; a person, Henri Guisan; an image, the May 1941 cabinet meeting); case study [Bir Hakeim (June 1942) and the fate of the French prisoners in the press](tutorial/bir-hakeim-1942-prisonniers-presse-impresso.pdf) (in French) |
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
| `tests/bir_hakeim.py` | reference test set for semantic search (calls the API, limited quota) |
| `exemples/` | MCP client configurations to adapt |
| `tutorial/` | tutorials and case studies (PDF) |
| `releases/` | GitHub release notes, one file per version |
| `inspector/` | **modified build** of MCP Inspector 2.13.0 ([details](inspector/README.md)) |

Never published (see `.gitignore`): the `.venv` environment, the `cache_impresso.sqlite` cache, the `exports/` folder, the `images/` folder (personal images to compare with the corpus), tokens and credentials.

## Language

The code, command-line messages, tool descriptions and prompts are in **French**. Assistants understand them without difficulty and answer in the language you write in. Script and option names are French too (`setup_token.py --compte` = "account", `--etat` = "status", `--oublier` = "forget", `lancer_http.py` = "start HTTP", `inspecteur.py` = "inspector").

## Status and limitations

### Experimental project

This server is an **experimental project**. It has not undergone a complete testing campaign and may malfunction, in particular through:

- programming errors (bugs) not yet identified;
- failed or refused calls to the Impresso API: service unavailability, HTTP errors, authentication refusals, rate limiting;
- long response times: semantic search can take from a few seconds to three minutes on Impresso's side; the server then returns an "incomplet" (incomplete) answer and finishes in the background, and the same call must be made again;
- incomplete or approximate results: semantic search relies on an approximate index, and articles with insufficient OCR quality or too short a text are not included in it (hybrid mode lists them separately); the namesake check and source detection rely on heuristics;
- for images: an approximate classification (Impresso only fills in the visual content and the image type), Swiss and Luxembourg titles with neither caption nor preview, and similar images to be checked by eye (a different photo with the same composition may pass the "candidate" threshold);
- a gap between the number of articles reported for an entity and the number search can reach (Impresso's entity index);
- a gap between the estimated quota and actual consumption: the API does not report the quota, and the server estimates it from its own reads only;
- large responses that may exceed the capacity of the client or the model.

### Tested environments

Installation and operation have been validated on **Windows 11** (Claude Desktop, stdio and HTTP) and on **Ubuntu**, in a WSL virtual machine. macOS and other Linux distributions are supported but have not yet been tested in real conditions.

### Liability

The server is provided "as is", without warranty of any kind. It is neither developed nor endorsed by the Impresso project. Its use, and the use of the data obtained, is the **sole responsibility of the user**, not of the author of the code. The author cannot be held liable for the consequences of such use, including data loss, quota consumption or any breach of the Impresso Terms of Use.

## Impresso Terms of Use

This server is an **unofficial** client of the Impresso Public API. It does not change Impresso's rules: every user remains bound by the [Impresso Terms of Use](https://impresso-project.ch/app/terms-of-use), which they accept when creating their account. The summary below is based on version 1.0.3 of 4 February 2025. It has no legal value: only Impresso's text is authoritative, and it may change.

### One account per person

- Each user needs **their own Impresso account** and registers it with `setup_token.py --compte` (see [Account, token and quota](docs/en/account-and-token.md)).
- Passwords and API tokens are **personal**: do not share them with anyone, and never put them in a shared file or a Git repository.
- **Do not share a server running with your account.** In HTTP mode, remote clients are refused by default; do not remove this protection to give access to other people. In a workshop, each participant installs the server and uses their own account.
- Choose the plan (Basic, Student, Academic) that matches your actual situation: it determines which content you can access.

### Permitted use

- **Public Domain**: no restrictions.
- **Protected Domain**: research use and, depending on the title, educational or personal use. The API indicates the status of each item; when in doubt, treat the item as protected.
- You may save and print items for your research. The server's cache and exports stay on your computer and are excluded from the repository by `.gitignore`.
- Metadata is licensed under CC0 1.0. Semantic enrichments (entities, topics, embeddings…) are licensed under CC BY-SA 4.0: give credit and share alike if you redistribute them.

### Prohibited use

- **Mass downloading**, including Public Domain content. The API quota is a technical limit, not permission to retrieve everything. For large volumes, contact Impresso, which offers complete datasets.
- **Redistributing media archives** (OCR text, images, facsimiles): do not publish exports, caches or raw results containing article text.
- **Training foundation models** on Protected Domain media archives.
- **Any commercial use** of the media archives.

### Use with an AI assistant

Text read by the server's tools is sent to the provider of the model you use (Anthropic for Claude, Mistral, etc.). The Impresso Terms of Use prohibit training models on protected media archives. Before working with protected titles:

- **turn off, in your provider account's privacy settings, the option that allows your conversations to be used to train or improve its models**;
- if you work extensively with protected content, prefer an offer where such use is contractually excluded (business plans or API);
- when in doubt, contact the Impresso team (info [at] impresso-project [dot] ch).

### Citing sources

According to the Impresso Terms of Use, a citation includes:

- the data owner (the originating library or institution);
- the Impresso interface URL, if the item was accessed through it;
- the permanent link to the record, if available.

Citations must remain brief and respect the applicable right of quotation.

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
