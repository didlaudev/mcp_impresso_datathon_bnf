# Quick start

**English** · [Français](../fr/demarrage-rapide.md) · [Contents](../../README.md#documentation)

From nothing to a first search in about ten minutes.

## 1. What you need

- **Python 3.10 or later**: https://www.python.org/downloads/ (on Windows, tick *Add python.exe to PATH*).
- **An Impresso account**: create one at https://impresso-project.ch (Impresso app, sign-up button). The *Basic* plan is enough to start.
- **Claude Desktop** (or another MCP client).
- Only for testing in the browser with MCP Inspector: **Node.js 22.19 or later** (https://nodejs.org, LTS).

## 2. Get the server

Download the repository (*Code* → *Download ZIP* on GitHub, then unzip), or:

```bash
git clone https://github.com/didlaudev/mcp_impresso_datathon_bnf.git
cd mcp_impresso_datathon_bnf
```

On WSL, put the folder in the Linux file system (for example `~/mcp_impresso_datathon_bnf`), not under `/mnt/c/...`.

## 3. Install

| Windows | Linux, macOS, WSL |
|---|---|
| double-click `install.bat`, or in a terminal opened in the folder: `install.bat` | `bash install.sh` |

The script creates an isolated `.venv` environment, installs the dependencies and checks the imports. **Always run the scripts with the `.venv` Python** (`.venv\Scripts\python` on Windows, `.venv/bin/python` elsewhere), never with plain `python`.

## 4. Store the Impresso account

```powershell
.venv\Scripts\python setup_token.py --compte        # Windows
```
```bash
.venv/bin/python setup_token.py --compte            # Linux, macOS, WSL
```

Enter the account e-mail and password (hidden input). The password is **tested against the API**, then stored in the system vault (Windows Credential Manager, macOS Keychain…). From then on the server requests a fresh token by itself every 8 hours.

## 5. Check

```powershell
.venv\Scripts\python tests\verifier.py              # Windows
```
```bash
.venv/bin/python tests/verifier.py                  # Linux, macOS, WSL
```

Every check should show `OK`, with `jeton / token : valid`. No article is read: the quota is not touched.

## 6. Connect to Claude Desktop

In Claude Desktop: *Settings* → *Developer* → *Edit Config*. The `claude_desktop_config.json` file opens. Add the `impresso` entry under `mcpServers`, with the **absolute** paths of your folder (templates in [`exemples/`](../../exemples)):

```json
{
  "mcpServers": {
    "impresso": {
      "command": "C:\\Users\\YOUR_NAME\\mcp_impresso_datathon_bnf\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\YOUR_NAME\\mcp_impresso_datathon_bnf\\server.py"]
    }
  }
}
```

On Windows, double the backslashes (`\\`). Quit Claude Desktop completely (taskbar icon → *Quit*), then reopen it.

## 7. First requests

- *"Check the status of the Impresso server."*
- *"How many articles mention the Spanish flu per year, from 1915 to 1922?"*
- *"Which newspapers mention Bir Hakeim in June 1942? Spellings: Hakeim, Hacheim, Hakim."*
- *"Find images whose caption mentions goumiers."* (press images, no quota)
- **+** menu in the message box → `impresso` → prompt **Une personne dans la presse** ("A person in the press"), with for example `nom` (surname) = Guisan, `prenom` (first name) = Henri, `periode` = 1874-1960, `wikidata_id` = Q123497.

Good practice: **measure first** (counts are free), **then read** only the relevant passages. See [Account, token and quota](account-and-token.md).

## Next

- [The tools in detail](tools.md)
- [Prompts and resources](prompts-and-resources.md)
- [Testing with MCP Inspector](inspector.md)
- [Troubleshooting](troubleshooting.md)
