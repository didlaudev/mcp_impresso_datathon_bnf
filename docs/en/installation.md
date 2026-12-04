# Installation

**English** · [Français](../fr/installation.md) · [Contents](../../README.md#documentation)

## Requirements

| Software | Version | Used for |
|---|---|---|
| Python | 3.10 or later (3.12 recommended) | the server |
| Node.js | **22.19 or later** (LTS) | MCP Inspector only (`inspecteur.py`) |
| Git | optional | cloning the repository; dependencies install without Git |

Check: `python --version` (or `py -3.12 --version` on Windows), `node --version`.

## Windows

```powershell
cd C:\path\to\mcp_impresso_datathon_bnf
install.bat
```

`install.bat`:
1. creates the `.venv` environment with `py -3.12`, otherwise with `python`;
2. installs the dependencies from `requirements.txt`;
3. if downloading `impresso-py` as a zip archive fails, retries through Git;
4. checks the imports and shows the next steps.

Equivalent manual installation:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
```

**Always use `.venv\Scripts\python`**: the global Windows Python does not have the right libraries.

## Linux, macOS

```bash
cd /path/to/mcp_impresso_datathon_bnf
bash install.sh
```

`install.sh` checks the Python version (`PYTHON=python3.12 bash install.sh` to force one), creates `.venv`, installs the dependencies, checks the imports and reports which **account vault** will be used.

On Ubuntu / Debian, if `venv` is missing: `sudo apt install python3 python3-venv`.

## WSL (Linux on Windows)

- **Put the server in the Linux file system** (`~/mcp_impresso_datathon_bnf`), not under `/mnt/c/...`: access to the Windows disk is slow and the SQLite cache is not reliable there. `install.sh` warns if the folder is on a Windows disk.
- **Do not reuse the Windows `.venv`**: it does not work on Linux; `install.sh` creates its own.
- WSL has its own home folder: the token, account and cache there are **separate** from Windows ones. The Impresso quota belongs to the account and is shared by both.
- Without a Linux desktop, the account is stored in a protected file (see [Account, token and quota](account-and-token.md#credential-vault)).

## Dependencies

| Package | Role |
|---|---|
| `impresso` (impresso-py) | official Impresso API library, **pinned to commit `dd335e8`**, the revision tested with this server |
| `fastmcp` (≥ 3.2, < 5) | MCP server framework (stdio and HTTP); tested with 4.1.4 |
| `truststore` | system certificates (corporate or university networks) |
| `platformdirs` | per-system configuration folders |
| `pillow` | reduces personal images before sending (`impresso_images_similaires`) |
| `pywin32` (Windows) | Windows Credential Manager |
| `keyring` (macOS, Linux) | system keyring |

## Where the server keeps its data

| Data | Location |
|---|---|
| Article cache, reading log | `cache_impresso.sqlite`, in the server folder |
| JSON / CSV exports | `exports/`, in the server folder |
| Personal images to compare with the corpus | `images/`, in the server folder (to be created) |
| Current token | `~/.impresso_py.yml` (file of the `impresso-py` library) |
| Impresso account | system vault (see [Account, token and quota](account-and-token.md#credential-vault)) |

These files are never published (`.gitignore`). To start from scratch, delete `cache_impresso.sqlite` and `exports/`.

## Updating

1. Replace the repository files with the new version (or `git pull`).
2. Re-run `install.bat` / `install.sh` if `requirements.txt` changed (it did in 1.2.0: Pillow).
3. **Restart servers that are already running**: a running server keeps the old code in memory (see [Troubleshooting](troubleshooting.md#running-server-versions)).
