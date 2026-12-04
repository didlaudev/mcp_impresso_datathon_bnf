# Testing with MCP Inspector

**English** · [Français](../fr/inspecteur.md) · [Contents](../../README.md#documentation)

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) is the MCP server testing tool of the Model Context Protocol project. It lets you call tools, prompts and resources from the browser, without an assistant. `inspecteur.py` opens it already configured for this server.

## Requirement: Node.js 22.19 or later

MCP Inspector 2.x requires **Node.js 22.19 or later**. Install the LTS release from https://nodejs.org, then check:

```bash
node --version      # v22.19.0 or later
```

`inspecteur.py` checks the version and stops with a clear message if Node.js is missing or too old. The first launch downloads the Inspector's dependencies (about thirty seconds).

## ⚠️ Modified build included

The [`inspector/`](../../inspector) folder contains a **modified build** of MCP Inspector 2.13.0 (`2.13.0-impresso.1`), which is **not** the official release.

- **Fixed defect**: in the published 2.13.0, the form in the *Prompts* tab does not scroll; with several fields, the bottom of the form and the **Get Prompt** button are cut off and cannot be reached. The modified build gives this form the same layout as the *Tools* tab: pinned title, scrolling fields, button always visible. Nothing else changes.
- `inspecteur.py` launches it **automatically** when the archive `inspector/modelcontextprotocol-inspector-2.13.0-impresso.1.tgz` is present. The console shows "MCP Inspector : version corrigée …" and the interface footer "v2.13.0-impresso.1".
- `python inspecteur.py --officiel` launches the official 2.13.0 (downloaded by npm).
- Details, source patch and licence: [inspector/README.md](../../inspector/README.md).

## Launching

```bash
inspecteur.py                       # both connections (default)
inspecteur.py --mode stdio          # stdio only, no HTTP server
inspecteur.py --mode http --demarrer --cle a-long-key
inspecteur.py --cli                 # no browser: list the tools of each connection
inspecteur.py --cli --cli-complet   # full test without a browser (12 steps, no quota)
inspecteur.py --officiel            # official Inspector release
```

(With the `.venv` Python. Stop: Ctrl+C; the Inspector stops with the script. `--demarrer` = start the HTTP server if it is not running; `--cle` = HTTP access key.)

The interface opens in the browser (`http://127.0.0.1:6274`). The home page offers **two connections**:

| Connection | What the Inspector does | Requirement |
|---|---|---|
| `impresso-stdio` | starts `server.py` itself, like Claude Desktop | none |
| `impresso-http` | connects to the HTTP server | `lancer_http.py` running, or the `--demarrer` option |

Choose a connection, then **Connect**. In both cases the server sees a **local client**: same Impresso account, same token, same cache as Claude Desktop.

- The connections are described in a **temporary session file**, passed to the Inspector read-only and **deleted on exit**.
- **No password or token** is passed to the stdio connection: the server finds the account in its vault. Only settings are passed (`IMPRESSO_INSTANCE`, `IMPRESSO_COFFRE`, quota…).
- The HTTP key, if any (`--cle`), is in the session file while the script runs.
- `inspecteur.py` reports a **stale** HTTP server (started before an update) before opening the interface.

## Full test without a browser

`inspecteur.py --cli --cli-complet` runs the following 12 steps through MCP Inspector on the command line, for each connection, **without using any quota**:

| Step | Expected result |
|---|---|
| tool list | 15 tools |
| prompt list | `iconographie` prompt present |
| resource list and resource templates | 5 resources, 2 templates |
| reading `impresso://quota` | quota readable |
| `iconographie` prompt | request generated |
| `impresso_status` | valid token |
| `impresso_gallica` (no network) | exact permanent Gallica link |
| `impresso_images`: images of an issue | 9 images (*Le Matin*, 15 March 1905) |
| `impresso_images`: caption "goumiers" | 28 images |
| `impresso_images_similaires` without filters | 3 images |
| `impresso_images_similaires` sending an image | image generated on the fly (3,000 × 2,000 pixels, about 6 MB, no rights issue), reduced by the server before sending |

Each step prints a one-line summary; the final report distinguishes "réussi" (passed), "RÉSULTAT INATTENDU" (unexpected result: empty or incomplete), "ERREUR DE L'OUTIL" (tool error returned in the response, which the exit code does not show) and "ÉCHEC" (failure). Expected results depend on Impresso's corpus: a difference may come from an update on their side. `--cli` alone keeps its behaviour (tool list).

## In the interface

- **Tools**: choose a tool, fill in the parameters, *Run Tool*. Start with `impresso_status`.
- **Prompts**: choose a prompt, fill in the fields, *Get Prompt* (see the [test examples](prompts-and-resources.md#test-example-personne_dans_la_presse), including the one for [`iconographie`](prompts-and-resources.md#test-example-iconographie)).
- **Resources**: *List Resources* or *List Templates*; in a template, type the start of a value to see suggestions.
- After updating `server.py`: *Disconnect* then *Connect* to restart the stdio server.

`MCP_INSPECTOR_VERSION` variable: another official Inspector version (default 2.13.0).
