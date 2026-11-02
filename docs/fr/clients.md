# Clients : Claude Desktop, HTTP, sécurité

[English](../en/clients.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

Le serveur parle MCP de deux façons :

| Transport | Lancé par | Pour qui |
|---|---|---|
| **stdio** | le client lui-même (Claude Desktop, MCP Inspector…) | un client sur la même machine ; le plus simple |
| **HTTP** (MCP « streamable HTTP ») | `lancer_http.py` | plusieurs clients, WSL, un serveur sur une autre machine |

## Claude Desktop (stdio)

Fichier de configuration : *Paramètres* → *Développeur* → *Modifier la configuration*, ou directement :

| Système | Fichier |
|---|---|
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |

Ajouter l'entrée `impresso` dans `mcpServers` (modèles dans [`exemples/`](../../exemples)) :

```json
"impresso": {
  "command": "C:\\Users\\VOTRE_NOM\\mcp_impresso_datathon_bnf\\.venv\\Scripts\\python.exe",
  "args": ["C:\\Users\\VOTRE_NOM\\mcp_impresso_datathon_bnf\\server.py"]
}
```

- `command` : le Python **de `.venv`**, en chemin absolu (macOS / Linux : `…/.venv/bin/python`).
- Sous Windows, doubler les barres obliques inverses.
- **Aucun identifiant dans ce fichier** : le serveur retrouve le compte dans le coffre du système.
- Réglages facultatifs dans `"env": { … }` : voir les [variables](compte-et-jeton.md#variables-denvironnement).
- Après une modification, **quitter complètement** Claude Desktop puis le rouvrir.

D'autres clients MCP en stdio (Claude Code, éditeurs…) prennent la même commande : voir [`exemples/mcp_stdio.linux.json`](../../exemples/mcp_stdio.linux.json).

## Serveur HTTP

```bash
lancer_http.py                          # http://127.0.0.1:8000/mcp
lancer_http.py --port 8080
lancer_http.py --cle une-cle-longue     # clé exigée : en-tête Authorization: Bearer <clé>
lancer_http.py --etat                   # version du serveur actif, sans rien lancer
lancer_http.py --remplacer              # arrêter le serveur actif (périmé ou non) et relancer
```

(Avec le Python de `.venv`. Arrêt : Ctrl+C.)

`lancer_http.py` utilise automatiquement le Python de `.venv`. Au démarrage, il interroge l'adresse :
- si un serveur y tourne déjà, il affiche sa **version**, son numéro de processus et son heure de lancement, et indique s'il est **à jour** ou **PÉRIMÉ** par rapport à `server.py` sur le disque ; il ne lance pas un second serveur ;
- sinon, il lance le serveur et affiche un bandeau avec la version active, l'adresse MCP et l'adresse de supervision.

Supervision sans authentification : `http://127.0.0.1:8000/sante` (version, processus, heure de lancement).

Options et variables : `--host` / `MCP_HOST` (défaut `127.0.0.1`), `--port` / `MCP_PORT` (défaut 8000), `--path` / `MCP_PATH` (défaut `/mcp`), `--cle` / `MCP_CLE`, `--budget` / `MCP_BUDGET_S` (temps maximal d'un appel `impresso_passages`, défaut 40 s).

Configuration d'un client HTTP : [`exemples/mcp_http.json`](../../exemples/mcp_http.json).

Claude Desktop ne se branche pas directement sur un serveur MCP HTTP **local** : pour lui, garder le stdio, ou passer par un relais stdio → HTTP comme `npx mcp-remote http://127.0.0.1:8000/mcp` (Node.js requis).

## Clients locaux et distants

**Un client HTTP qui tourne sur la même machine que le serveur est traité comme un client stdio** : même compte Impresso, même jeton renouvelé, même cache, même estimation de quota. C'est le cas de MCP Inspector ou d'un relais `mcp-remote`.

Un client est **local** si :
- la connexion vient de la boucle locale (`127.0.0.1`, `::1`) ou d'un réseau déclaré dans `MCP_CLIENTS_LOCAUX` ;
- **et** l'en-tête `Origin` est absent ou lui-même local. Une page web ouverte dans le navigateur ne peut donc pas utiliser le serveur à votre insu (protection contre le « DNS rebinding »).

Les **clients distants** dépendent de `MCP_CLIENTS_DISTANTS` :

| Valeur | Effet |
|---|---|
| `refuser` (défaut) | outils Impresso refusés (`acces_distant`) ; `impresso_status` répond et explique pourquoi |
| `compte_serveur` | ils utilisent le compte du serveur : quota et droits sont ceux de ce compte (usage personnel uniquement) |

`impresso_status` affiche le client tel que le serveur le voit (`client` : transport, local ou non, adresse, origine, compte utilisé).

## Sécurité

- Par défaut, le serveur HTTP n'écoute que sur `127.0.0.1` : il n'est pas joignable depuis le réseau.
- Pour l'ouvrir au réseau (`--host 0.0.0.0`), **toujours** fixer une clé (`--cle`) et laisser `MCP_CLIENTS_DISTANTS=refuser`, sauf usage strictement personnel. Le compte Impresso du serveur ne doit pas être partagé : son quota et ses droits sont personnels.
- Les [conditions d'utilisation d'Impresso](../../README.fr.md#conditions-dutilisation-dimpresso) s'appliquent aux textes obtenus : ne pas redistribuer le cache ni les exports.

## WSL et Docker

WSL 2 relaie par défaut `localhost` vers Windows : un serveur lancé dans WSL sur `127.0.0.1:8000` est joignable depuis Windows à `http://localhost:8000/mcp`.

Selon la configuration réseau, une connexion venue de Windows ou de l'hôte Docker peut arriver avec une adresse du réseau virtuel plutôt que `127.0.0.1`. Si `impresso_status` indique `"local": false` pour un client de votre propre machine, déclarer ce réseau :

```bash
MCP_CLIENTS_LOCAUX=172.16.0.0/12 .venv/bin/python lancer_http.py --cle une-cle-longue
```
