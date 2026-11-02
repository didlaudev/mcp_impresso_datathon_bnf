# Notes de release / Release notes

Ce dossier contient le texte des releases GitHub, **un fichier par version** (`v1.0.0.md`, `v1.1.0.md`…). Chaque fichier est autonome : il se colle tel quel dans le formulaire de release, sans renvoyer aux README.

This folder holds the text of the GitHub releases, **one file per version**. Each file is self-contained and is pasted as is into the release form.

## Publier une release

1. Vérifier que la ligne `VERSION` de `server.py` et `CHANGELOG.md` portent le nouveau numéro.
2. Sur GitHub : *Releases* → *Draft a new release*.
3. *Choose a tag* : saisir `vX.Y.Z` et choisir *Create new tag on publish*, avec `main` comme cible.
4. *Release title* : reprendre la ligne « Titre » du commentaire en tête du fichier.
5. *Description* : coller le fichier **sans le commentaire d'en-tête** (`<!-- … -->`).
6. Publier.

Avec l'outil `gh` (le commentaire d'en-tête est invisible dans la page publiée) :

```
gh release create vX.Y.Z --target main --title "vX.Y.Z — …" --notes-file releases/vX.Y.Z.md
```

## Différence avec `CHANGELOG.md`

- `CHANGELOG.md` : historique détaillé et technique de toutes les versions, dans le dépôt.
- `releases/vX.Y.Z.md` : présentation d'une version pour ceux qui la téléchargent (statut, contenu, installation, conditions d'utilisation, limites connues).

## Modèle pour une nouvelle version

```markdown
<!--
Release GitHub
  Étiquette (tag) : vX.Y.Z
  Cible : main
  Titre : vX.Y.Z — <résumé court> / <short summary>
  Corps : tout ce qui suit ce commentaire.
-->

**Français** · [English below](#english)

## Serveur MCP Impresso X.Y.Z — <date>

<Une ou deux phrases sur ce qui change.>

### Nouveautés
- …

### Corrections
- …

### Mise à jour
`git pull`, puis relancer `install.bat` ou `bash install.sh` si `requirements.txt` a changé, et redémarrer le client MCP.

### Limites connues
- …

Conditions d'utilisation : [Impresso Terms of Use](https://impresso-project.ch/app/terms-of-use). Licence AGPL-3.0.

---

<a id="english"></a>

## Impresso MCP server X.Y.Z — <date>

<One or two sentences on what changes.>

### New
- …

### Fixes
- …

### Upgrading
`git pull`, then run `install.bat` or `bash install.sh` again if `requirements.txt` changed, and restart the MCP client.

### Known limitations
- …

Terms of use: [Impresso Terms of Use](https://impresso-project.ch/app/terms-of-use). Licence AGPL-3.0.
```
