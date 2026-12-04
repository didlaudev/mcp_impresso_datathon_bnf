# Troubleshooting

**English** · [Français](../fr/depannage.md) · [Contents](../../README.md#documentation)

First step: ask the assistant *"Check the status of the Impresso server"* (`impresso_status` tool), or run `tests/verifier.py`.

## Common problems

| Symptom | Cause and fix |
|---|---|
| `{"erreur": "jeton", …}` or `jeton : absent ou expiré` (token missing or expired) | no stored account, or a hand-pasted token has expired → `setup_token.py --compte` |
| `setup_token.py --compte` rejects the account | wrong e-mail or password, or account not activated → check by logging in on the Impresso website |
| 401 error `invalid signature` | token issued for another instance than the one queried → `setup_token.py --compte` (or paste a fresh token in full) |
| 429 error | too many requests in a short time → wait a little; lower `limite` |
| Article "texte non fourni" (text not provided) | the account's plan has no right to this article, or the quota is probably reached (see `quota_estime`) |
| `cannot import name 'FastMCP' from 'fastmcp' (unknown location)` | script run with the global Python → use the `.venv` Python (run `install.bat` / `install.sh` first) |
| The server does not appear in Claude Desktop | JSON paths (absolute, `\\` on Windows, **`.venv`** Python), valid JSON, then **quit Claude Desktop completely** and reopen it |
| `acces_distant` (remote access) | HTTP client seen as remote → run it on the same machine; with WSL / Docker, declare the network in `MCP_CLIENTS_LOCAUX` (see [Clients](clients.md#wsl-and-docker)) |
| `inspecteur.py`: Node.js too old | install Node.js 22.19 or later (LTS) |
| In the Inspector, **Get Prompt** button not visible | official 2.13.0 launched → drop `--officiel`, check that `inspector/*.tgz` is present |
| `impresso_images_similaires`: file not found | the image must be on the **server's** computer: full path, or the name of a file in the server's `images/` folder; an image pasted into the conversation is not passed to the server |
| `impresso_images_similaires`: `Pillow` missing | dependency added in 1.2.0 → re-run `install.bat` / `install.sh` |
| `impresso_images_similaires` answers "incomplet" (incomplete) | search running in the background → re-run the same call 30 to 60 s later; narrowing the period or the newspapers (under 2,000 images) speeds it up |
| Gallica image or link that does not open from a script (error 403) | Gallica refuses programs (Cloudflare protection) → open the links in a browser |
| `fichier` (file) vault although a keyring exists (Linux) | no graphical session or locked keyring → open a desktop session, or force `IMPRESSO_COFFRE=trousseau` |

## Running server versions

A server that is already running **keeps the code it started with in memory**: after updating `server.py`, it must be restarted. Three separate servers can run at the same time:

| Server | Started by | To switch to the new version |
|---|---|---|
| Claude Desktop stdio | Claude Desktop | quit Claude Desktop completely and reopen it |
| Inspector stdio | `inspecteur.py`, on each *Connect* to `impresso-stdio` | *Disconnect* then *Connect* |
| HTTP | `lancer_http.py` | `lancer_http.py --remplacer` |

The running version is shown in `impresso_status` (`version`, `demarre_le`), at `http://127.0.0.1:8000/sante` (`version`, `pid`, `demarre_le`) and with `lancer_http.py --etat`.

## Starting from scratch

- Cache and exports: delete `cache_impresso.sqlite` and the `exports/` folder (with servers stopped). The `images/` folder holds your own images: the server writes nothing there.
- Account: `setup_token.py --oublier`, then `setup_token.py --compte`.
- Python environment: delete `.venv`, then re-run `install.bat` / `install.sh`.

## Good to know

- The server never calls `impresso.connect()`: that function prints a message and waits for input, which would block the stdio transport.
- OCR of old newspapers is imperfect: a proper name may be misread. Always pass several spellings (`variantes`).
- Wikidata labels of entities are often in English, and automatic linking can be wrong: trust the forms read in the text first.
