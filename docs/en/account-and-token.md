# Account, token and quota

**English** · [Français](../fr/compte-et-jeton.md) · [Contents](../../README.md#documentation)

## The Impresso account

The public Impresso API requires an account (sign up at https://impresso-project.ch). Each account has a **plan** that sets its reading rights: *Basic*, *Student / Educational*, *Academic / Researcher*. The server reads the plan from the token (no API call) and shows it in `impresso_status` (`plan`, `plan_libelle`).

## Automatically renewed tokens

An Impresso token lasts **8 hours**. Instead of pasting a token every session, you store the account (e-mail and password) **once**. The server then requests a fresh token by itself (`POST /authentication`) **5 minutes before** the previous one expires.

```bash
setup_token.py --compte     # store the account (password tested before it is kept)
setup_token.py --etat       # account and token status
setup_token.py --oublier    # remove the stored account
setup_token.py              # old method: paste a token by hand (every 8 h)
```

(Run with the `.venv` Python: `.venv\Scripts\python` on Windows, `.venv/bin/python` elsewhere.)

- The password is **tested against the API before it is stored**; a rejected account is not kept.
- If the API rejects a token mid-session (HTTP 401), the server requests a new one **once**, then retries.
- After the credentials are rejected, it waits **5 minutes** before trying again, so the account does not get locked.
- The token obtained is stored in `~/.impresso_py.yml`, like a token pasted by hand.
- No restart is needed after `--compte`: the server reads the account on the next request.

### Credential vault

The account is **never written in plain text in a script or in the client configuration**. It is kept in the system vault, chosen automatically:

| System | Vault | Protection |
|---|---|---|
| Windows | Windows Credential Manager (target `impresso-mcp:production`) | encrypted by Windows |
| macOS | Keychain (`keyring` library) | encrypted |
| Linux with a desktop | GNOME Keyring / KWallet (`keyring` library) | encrypted |
| Linux without a desktop, WSL, server, container | `comptes.json` file in `~/.config/impresso-mcp/` | readable by the user only (mode 600), **not encrypted** |

`impresso_status` shows the vault in use (`coffre_comptes`).

### Environment variables

| Variable | Effect |
|---|---|
| `IMPRESSO_EMAIL`, `IMPRESSO_PASSWORD` | account supplied through variables, **takes precedence over the vault** (for servers and containers) |
| `IMPRESSO_TOKEN` | fixed token, **never renewed** |
| `IMPRESSO_COFFRE` | `windows`, `trousseau` (keyring) or `fichier` (file): forces the vault |
| `IMPRESSO_CONFIG_DIR` | configuration folder (`comptes.json` file) |
| `IMPRESSO_API_URL` | another API instance (full URL); it gets its own token, account and cache |
| `IMPRESSO_INSTANCE` | `production` (default) or `auto` |
| `IMPRESSO_QUOTA`, `IMPRESSO_QUOTA_JOURS` | quota and window length used for the estimate (defaults 200000 and 30 days) |

## The quota

What Impresso counts, according to its server code (`impresso-middle-layer`):

- **200,000 distinct documents per account per 30-day window.** The window opens with the first read; when it ends, the next one opens with the following read.
- Only **reading an article's full text** counts, including fetching its embedding. Searches, facets, corpus entities, NER on free text, free-text embeddings, the newspaper list and **all image searches** (`impresso_images`, `impresso_images_similaires`, including sending a personal image) do not count.
- **Re-reading** a document already read in the window does not count.
- Beyond the quota there is no error: **new** articles come back **without text**.
- **The API does not report the counter.**

What the server does:

- It keeps a **local reading log** (`lectures` table in the cache) and shows an **estimate** in `impresso_status`, `impresso_instance` and the `impresso://quota` resource: documents read, limit, percentage, window, days left.
- This is a **lower bound**: reads made with the same account on the Impresso website or in a notebook do not go through the server.
- An article without text is explained: insufficient **plan rights**, or **quota probably reached** when the estimate exceeds 95%.

**Quota-friendly method**: measure first with `impresso_facet` (free), then read only the relevant passages with `impresso_passages`, in small batches.

## Redacted articles

When the account is not allowed to read an article, the API returns it **without text**. The server reports it ("texte non fourni…", with a link to the facsimile) and **does not cache it**: it will be read normally if the account's rights change.

## The cache

- Texts that have been read are kept in `cache_impresso.sqlite`: an article already read is served **without an API call or quota**.
- Each article is tagged by **instance** and by **account** (`sub` field of the token). It is served only to the account that read it, on the instance it came from, and only while that account still has valid rights (checked every 10 minutes).
- Nothing is deleted automatically. The `impresso://cache` resource lists the available articles.
- Computation results (NER, embeddings, Wikidata resolution) are cached too.
