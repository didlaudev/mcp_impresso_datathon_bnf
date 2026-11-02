# Clients: Claude Desktop, HTTP, security

**English** · [Français](../fr/clients.md) · [Contents](../../README.md#documentation)

The server speaks MCP in two ways:

| Transport | Started by | For |
|---|---|---|
| **stdio** | the client itself (Claude Desktop, MCP Inspector…) | a client on the same machine; the simplest |
| **HTTP** (MCP streamable HTTP) | `lancer_http.py` | several clients, WSL, a server on another machine |

## Claude Desktop (stdio)

Configuration file: *Settings* → *Developer* → *Edit Config*, or directly:

| System | File |
|---|---|
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |

Add the `impresso` entry under `mcpServers` (templates in [`exemples/`](../../exemples)):

```json
"impresso": {
  "command": "C:\\Users\\YOUR_NAME\\mcp_impresso_datathon_bnf\\.venv\\Scripts\\python.exe",
  "args": ["C:\\Users\\YOUR_NAME\\mcp_impresso_datathon_bnf\\server.py"]
}
```

- `command`: the **`.venv`** Python, as an absolute path (macOS / Linux: `…/.venv/bin/python`).
- On Windows, double the backslashes.
- **No credentials in this file**: the server finds the account in the system vault.
- Optional settings go in `"env": { … }`: see the [variables](account-and-token.md#environment-variables).
- After a change, **quit Claude Desktop completely** and reopen it.

Other stdio MCP clients (Claude Code, editors…) use the same command: see [`exemples/mcp_stdio.linux.json`](../../exemples/mcp_stdio.linux.json).

## HTTP server

```bash
lancer_http.py                          # http://127.0.0.1:8000/mcp
lancer_http.py --port 8080
lancer_http.py --cle a-long-key         # key required: Authorization: Bearer <key> header
lancer_http.py --etat                   # version of the running server, starts nothing
lancer_http.py --remplacer              # stop the running server (stale or not) and restart
```

(With the `.venv` Python. Stop: Ctrl+C.)

`lancer_http.py` automatically uses the `.venv` Python. On start-up it queries the address:
- if a server is already running there, it shows its **version**, process number and start time, and says whether it is **up to date** or **stale** (`PÉRIMÉ`) compared with `server.py` on disk; it does not start a second server;
- otherwise it starts the server and prints a banner with the running version, the MCP address and the health-check address.

Health check, no authentication: `http://127.0.0.1:8000/sante` (version, process, start time).

Options and variables: `--host` / `MCP_HOST` (default `127.0.0.1`), `--port` / `MCP_PORT` (default 8000), `--path` / `MCP_PATH` (default `/mcp`), `--cle` / `MCP_CLE` (access key), `--budget` / `MCP_BUDGET_S` (maximum duration of an `impresso_passages` call, default 40 s).

HTTP client configuration: [`exemples/mcp_http.json`](../../exemples/mcp_http.json).

Claude Desktop does not connect directly to a **local** HTTP MCP server: keep stdio for it, or use a stdio → HTTP bridge such as `npx mcp-remote http://127.0.0.1:8000/mcp` (requires Node.js).

## Local and remote clients

**An HTTP client running on the same machine as the server is treated like a stdio client**: same Impresso account, same renewed token, same cache, same quota estimate. This applies to MCP Inspector or an `mcp-remote` bridge.

A client is **local** if:
- the connection comes from the loopback address (`127.0.0.1`, `::1`) or from a network listed in `MCP_CLIENTS_LOCAUX`;
- **and** the `Origin` header is absent or local too. A web page open in the browser therefore cannot use the server behind your back (DNS-rebinding protection).

**Remote clients** depend on `MCP_CLIENTS_DISTANTS`:

| Value | Effect |
|---|---|
| `refuser` (default, "refuse") | Impresso tools refused (`acces_distant`); `impresso_status` answers and explains why |
| `compte_serveur` ("server account") | they use the server's account: quota and rights are those of that account (strictly personal use) |

`impresso_status` shows the client as the server sees it (`client`: transport, local or not, address, origin, account used).

## Security

- By default the HTTP server listens on `127.0.0.1` only: it cannot be reached from the network.
- To open it to the network (`--host 0.0.0.0`), **always** set a key (`--cle`) and keep `MCP_CLIENTS_DISTANTS=refuser`, except for strictly personal use. The server's Impresso account must not be shared: its quota and rights are personal.
- [Impresso's terms of use](../../README.md#impresso-terms-of-use) apply to the texts obtained: do not redistribute the cache or the exports.

## WSL and Docker

By default WSL 2 forwards `localhost` to Windows: a server started in WSL on `127.0.0.1:8000` can be reached from Windows at `http://localhost:8000/mcp`.

Depending on the network setup, a connection from Windows or from the Docker host may arrive with a virtual-network address instead of `127.0.0.1`. If `impresso_status` shows `"local": false` for a client on your own machine, declare that network:

```bash
MCP_CLIENTS_LOCAUX=172.16.0.0/12 .venv/bin/python lancer_http.py --cle a-long-key
```
