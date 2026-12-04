# Tester avec MCP Inspector

[English](../en/inspector.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) est l'outil de test des serveurs MCP du projet Model Context Protocol. Il permet d'appeler les outils, les prompts et les ressources depuis le navigateur, sans assistant. `inspecteur.py` l'ouvre déjà configuré pour ce serveur.

## Prérequis : Node.js 22.19 ou plus récent

MCP Inspector 2.x exige **Node.js 22.19 ou plus récent**. Installer la version LTS depuis https://nodejs.org, puis vérifier :

```bash
node --version      # v22.19.0 ou plus
```

`inspecteur.py` vérifie la version et s'arrête avec un message clair si Node.js manque ou est trop ancien. Le premier lancement télécharge les dépendances de l'inspecteur (une trentaine de secondes).

## ⚠️ Version modifiée incluse

Le dossier [`inspector/`](../../inspector) contient une **version modifiée** de MCP Inspector 2.13.0 (`2.13.0-impresso.1`), qui n'est **pas** la version officielle.

- **Défaut corrigé** : dans la version 2.13.0 publiée, le formulaire de l'onglet *Prompts* ne défile pas ; avec plusieurs champs, le bas du formulaire et le bouton **Get Prompt** sont coupés et inaccessibles. La version modifiée donne à ce formulaire la même disposition que celui de l'onglet *Tools* : titre fixe, champs qui défilent, bouton toujours visible. Rien d'autre ne change.
- `inspecteur.py` la lance **automatiquement** quand l'archive `inspector/modelcontextprotocol-inspector-2.13.0-impresso.1.tgz` est présente. La console affiche « MCP Inspector : version corrigée … » et le pied de page de l'interface « v2.13.0-impresso.1 ».
- `python inspecteur.py --officiel` lance la version officielle 2.13.0 (téléchargée par npm).
- Détails, correctif source et licence : [inspector/README.md](../../inspector/README.md).

## Lancer

```bash
inspecteur.py                       # les deux connexions (défaut)
inspecteur.py --mode stdio          # stdio seulement, sans serveur HTTP
inspecteur.py --mode http --demarrer --cle une-cle-longue
inspecteur.py --cli                 # test sans navigateur : liste des outils de chaque connexion
inspecteur.py --cli --cli-complet   # test complet sans navigateur (12 étapes, sans quota)
inspecteur.py --officiel            # version officielle de l'inspecteur
```

(Avec le Python de `.venv`. Arrêt : Ctrl+C ; l'inspecteur s'arrête avec le script.)

L'interface s'ouvre dans le navigateur (`http://127.0.0.1:6274`). La page d'accueil propose **deux connexions** :

| Connexion | Ce que fait l'inspecteur | Prérequis |
|---|---|---|
| `impresso-stdio` | lance lui-même `server.py`, comme Claude Desktop | aucun |
| `impresso-http` | se connecte au serveur HTTP | `lancer_http.py` lancé, ou option `--demarrer` |

Choisir une connexion, puis **Connect**. Dans les deux cas le serveur voit un **client local** : même compte Impresso, même jeton, même cache que Claude Desktop.

- Les connexions sont décrites dans un **fichier de session temporaire**, passé à l'inspecteur en lecture seule et **supprimé à l'arrêt**.
- **Aucun mot de passe ni jeton** n'est transmis à la connexion stdio : le serveur retrouve le compte dans son coffre. Seuls des réglages le sont (`IMPRESSO_INSTANCE`, `IMPRESSO_COFFRE`, quota…).
- La clé HTTP éventuelle (`--cle`) figure dans le fichier de session le temps de l'exécution.
- `inspecteur.py` signale un serveur HTTP **périmé** (lancé avant une mise à jour) avant d'ouvrir l'interface.

## Test complet sans navigateur

`inspecteur.py --cli --cli-complet` passe par MCP Inspector en ligne de commande, pour chaque connexion, les 12 étapes suivantes, **sans consommer de quota** :

| Étape | Résultat attendu |
|---|---|
| liste des outils | 15 outils |
| liste des prompts | prompt `iconographie` présent |
| liste des ressources et modèles de ressources | 5 ressources, 2 modèles |
| lecture de `impresso://quota` | quota lisible |
| prompt `iconographie` | demande produite |
| `impresso_status` | jeton valide |
| `impresso_gallica` (sans réseau) | lien permanent Gallica exact |
| `impresso_images` : images d'un numéro | 9 images (*Le Matin*, 15/03/1905) |
| `impresso_images` : légende « goumiers » | 28 images |
| `impresso_images_similaires` sans filtre | 3 images |
| `impresso_images_similaires` avec envoi d'image | image générée à la volée (3 000 × 2 000 pixels, environ 6 Mo, sans question de droits), réduite par le serveur avant l'envoi |

Chaque étape donne une ligne de résumé ; le bilan distingue « réussi », « RÉSULTAT INATTENDU » (résultat vide ou incomplet), « ERREUR DE L'OUTIL » (erreur renvoyée dans la réponse, que le code de sortie ne montre pas) et « ÉCHEC ». Les résultats attendus dépendent du corpus d'Impresso : un écart peut venir d'une mise à jour de leur côté. `--cli` seul garde son comportement (liste des outils).

## Dans l'interface

- **Tools** : choisir un outil, remplir les paramètres, *Run Tool*. Commencer par `impresso_status`.
- **Prompts** : choisir un prompt, remplir les champs, *Get Prompt* (voir les [exemples de test](prompts-et-ressources.md#exemple-de-test--personne_dans_la_presse), dont celui d'[`iconographie`](prompts-et-ressources.md#exemple-de-test--iconographie)).
- **Resources** : *List Resources* ou *List Templates* ; dans un modèle, taper le début d'une valeur pour voir les suggestions.
- Après une mise à jour de `server.py` : *Disconnect* puis *Connect* pour relancer le serveur stdio.

Variable `MCP_INSPECTOR_VERSION` : autre version officielle de l'inspecteur (défaut 2.13.0).
