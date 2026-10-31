# MCP Inspector — version modifiée / modified build

Français ci-dessous — [English below](#english).

## ⚠️ Version modifiée de MCP Inspector

Ce dossier contient une **version modifiée** de [MCP Inspector](https://github.com/modelcontextprotocol/inspector) 2.13.0, l'outil de test des serveurs MCP publié par le projet Model Context Protocol. Ce n'est **pas** la version officielle.

| Fichier | Rôle |
|---|---|
| `modelcontextprotocol-inspector-2.13.0-impresso.1.tgz` | MCP Inspector 2.13.0 recompilé avec le correctif (version `2.13.0-impresso.1`) |
| `CORRECTIF-PROMPTS.diff` | le correctif, sur un seul fichier source : `clients/web/src/components/groups/PromptArgumentsForm/PromptArgumentsForm.tsx` |
| `LICENSE-mcp-inspector` | licence de MCP Inspector (Apache-2.0 / MIT), qui s'applique à cette version modifiée |

**Ce qui change.** Dans la version 2.13.0 publiée, le formulaire de l'onglet *Prompts* ne défile pas : quand les champs dépassent la hauteur du cadre, le bas du formulaire et le bouton **Get Prompt** sont coupés et inaccessibles. La version modifiée donne à ce formulaire la même disposition que celui de l'onglet *Tools* : titre fixe en haut, champs qui défilent, bouton toujours visible en bas. Rien d'autre ne change. Un signalement est prévu sur le dépôt officiel ; une fois le défaut corrigé dans une version publiée, ce dossier deviendra inutile.

**Base** : commit `e3217388c8590bcf6796fd8d0528a875ade1ac1f` du dépôt officiel (version 2.13.0). Seuls les fichiers compilés de l'interface web diffèrent de l'archive publiée sur npm.

**Utilisation.** `inspecteur.py` (à la racine du dépôt) lance automatiquement cette version quand l'archive `.tgz` est présente. La console affiche « MCP Inspector : version corrigée … » et le pied de page de l'interface « v2.13.0-impresso.1 ». Pour lancer la version officielle : `python inspecteur.py --officiel`.

**Prérequis : Node.js 22.19 ou plus récent** (version LTS conseillée, https://nodejs.org). C'est la version minimale exigée par MCP Inspector 2.x ; `inspecteur.py` la vérifie et s'arrête avec un message clair si Node.js manque ou est trop ancien. Vérifier avec `node --version`.

**Reconstruire l'archive soi-même** (facultatif). L'archive est le paquet npm officiel 2.13.0 dont seul le dossier `clients/web/dist` (interface web compilée) a été remplacé :

```bash
# 1. compiler l'interface web corrigée
git clone https://github.com/modelcontextprotocol/inspector.git
cd inspector
git checkout e3217388c8590bcf6796fd8d0528a875ade1ac1f
git apply /chemin/vers/CORRECTIF-PROMPTS.diff
cd clients/web && npm ci && npx vite build && cd ../..

# 2. remplacer l'interface dans le paquet officiel
npm pack @modelcontextprotocol/inspector@2.13.0
tar -xzf modelcontextprotocol-inspector-2.13.0.tgz
rm -rf package/clients/web/dist && cp -r clients/web/dist package/clients/web/dist
#    dans package/package.json : "version": "2.13.0-impresso.1"
tar -czf modelcontextprotocol-inspector-2.13.0-impresso.1.tgz package
```

---

<a id="english"></a>

## ⚠️ Modified build of MCP Inspector

This folder contains a **modified build** of [MCP Inspector](https://github.com/modelcontextprotocol/inspector) 2.13.0, the MCP server testing tool published by the Model Context Protocol project. It is **not** the official release.

| File | Purpose |
|---|---|
| `modelcontextprotocol-inspector-2.13.0-impresso.1.tgz` | MCP Inspector 2.13.0 rebuilt with the fix (version `2.13.0-impresso.1`) |
| `CORRECTIF-PROMPTS.diff` | the fix, on a single source file: `clients/web/src/components/groups/PromptArgumentsForm/PromptArgumentsForm.tsx` |
| `LICENSE-mcp-inspector` | MCP Inspector licence (Apache-2.0 / MIT), which applies to this modified build |

**What changes.** In the published 2.13.0, the form in the *Prompts* tab does not scroll: when the fields are taller than the panel, the bottom of the form and the **Get Prompt** button are cut off and cannot be reached. The modified build gives this form the same layout as the *Tools* tab: pinned title, scrolling fields, button always visible at the bottom. Nothing else changes. An issue is planned on the official repository; once a published release fixes it, this folder will no longer be needed.

**Base**: commit `e3217388c8590bcf6796fd8d0528a875ade1ac1f` of the official repository (version 2.13.0). Only the compiled web-client files differ from the archive published on npm.

**Usage.** `inspecteur.py` (at the repository root) automatically launches this build when the `.tgz` archive is present. The console shows "MCP Inspector : version corrigée …" and the interface footer "v2.13.0-impresso.1". To launch the official release: `python inspecteur.py --officiel`.

**Requirement: Node.js 22.19 or later** (LTS recommended, https://nodejs.org). This is the minimum required by MCP Inspector 2.x; `inspecteur.py` checks it and stops with a clear message if Node.js is missing or too old. Check with `node --version`.

**Rebuilding the archive yourself** (optional). The archive is the official npm package 2.13.0 in which only the `clients/web/dist` folder (compiled web interface) has been replaced:

```bash
# 1. build the fixed web interface
git clone https://github.com/modelcontextprotocol/inspector.git
cd inspector
git checkout e3217388c8590bcf6796fd8d0528a875ade1ac1f
git apply /path/to/CORRECTIF-PROMPTS.diff
cd clients/web && npm ci && npx vite build && cd ../..

# 2. swap the interface inside the official package
npm pack @modelcontextprotocol/inspector@2.13.0
tar -xzf modelcontextprotocol-inspector-2.13.0.tgz
rm -rf package/clients/web/dist && cp -r clients/web/dist package/clients/web/dist
#    in package/package.json: "version": "2.13.0-impresso.1"
tar -czf modelcontextprotocol-inspector-2.13.0-impresso.1.tgz package
```
