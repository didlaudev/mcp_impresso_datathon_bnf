# Démarrage rapide

[English](../en/quickstart.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

De zéro à la première recherche, en une dizaine de minutes.

## 1. Ce qu'il faut

- **Python 3.10 ou plus récent** : https://www.python.org/downloads/ (sous Windows, cocher *Add python.exe to PATH*).
- **Un compte Impresso** : à créer sur https://impresso-project.ch (application Impresso, bouton d'inscription). Le plan *Basic* suffit pour commencer.
- **Claude Desktop** (ou un autre client MCP).
- Pour tester dans le navigateur avec MCP Inspector seulement : **Node.js 22.19 ou plus récent** (https://nodejs.org, version LTS).

## 2. Récupérer le serveur

Télécharger le dépôt (bouton *Code* → *Download ZIP* sur GitHub, puis décompresser), ou :

```bash
git clone https://github.com/didlaudev/mcp_impresso_datathon_bnf.git
cd mcp_impresso_datathon_bnf
```

Sous WSL, placer le dossier dans le système de fichiers Linux (par exemple `~/mcp_impresso_datathon_bnf`), pas sous `/mnt/c/...`.

## 3. Installer

| Windows | Linux, macOS, WSL |
|---|---|
| double-cliquer sur `install.bat`, ou dans un terminal ouvert dans le dossier : `install.bat` | `bash install.sh` |

Le script crée un environnement isolé `.venv`, installe les dépendances et vérifie les imports. **Toujours lancer les scripts avec le Python de `.venv`** (`.venv\Scripts\python` sous Windows, `.venv/bin/python` ailleurs), jamais avec `python` seul.

## 4. Enregistrer le compte Impresso

```powershell
.venv\Scripts\python setup_token.py --compte        # Windows
```
```bash
.venv/bin/python setup_token.py --compte            # Linux, macOS, WSL
```

Saisir l'e-mail et le mot de passe du compte (saisie masquée). Le mot de passe est **testé auprès de l'API**, puis rangé dans le coffre du système (Gestionnaire d'identification Windows, Trousseau macOS…). Le serveur demandera ensuite lui-même un jeton neuf toutes les 8 heures.

## 5. Vérifier

```powershell
.venv\Scripts\python tests\verifier.py              # Windows
```
```bash
.venv/bin/python tests/verifier.py                  # Linux, macOS, WSL
```

Tous les contrôles doivent afficher `OK`, avec `jeton : valid`. Aucun article n'est lu : le quota n'est pas touché.

## 6. Brancher dans Claude Desktop

Dans Claude Desktop : *Paramètres* → *Développeur* → *Modifier la configuration*. Le fichier `claude_desktop_config.json` s'ouvre. Ajouter l'entrée `impresso` dans `mcpServers`, avec les chemins **absolus** de votre dossier (modèles dans [`exemples/`](../../exemples)) :

```json
{
  "mcpServers": {
    "impresso": {
      "command": "C:\\Users\\VOTRE_NOM\\mcp_impresso_datathon_bnf\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\VOTRE_NOM\\mcp_impresso_datathon_bnf\\server.py"]
    }
  }
}
```

Sous Windows, doubler les barres obliques inverses (`\\`). Quitter complètement Claude Desktop (icône de la barre des tâches → *Quitter*), puis le rouvrir.

## 7. Premières demandes

- *« Vérifie l'état du serveur Impresso. »*
- *« Combien d'articles parlent de la grippe espagnole par année, de 1915 à 1922 ? »*
- *« Dans quels journaux parle-t-on de Bir Hakeim en juin 1942 ? Graphies : Hakeim, Hacheim, Hakim. »*
- *« Cherche les images dont la légende parle de goumiers. »* (images de presse, sans quota)
- Menu **+** de la zone de saisie → `impresso` → prompt **Une personne dans la presse**, avec par exemple `nom` = Guisan, `prenom` = Henri, `periode` = 1874-1960, `wikidata_id` = Q123497.

Bonne pratique : **mesurer d'abord** (comptages, gratuits), **lire ensuite** les seuls passages utiles. Voir [Compte, jeton et quota](compte-et-jeton.md).

## Et ensuite

- [Les outils en détail](outils.md)
- [Prompts et ressources](prompts-et-ressources.md)
- [Tester avec MCP Inspector](inspecteur.md)
- [Dépannage](depannage.md)
