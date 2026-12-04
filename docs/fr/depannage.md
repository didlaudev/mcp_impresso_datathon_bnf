# Dépannage

[English](../en/troubleshooting.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

Premier réflexe : demander à l'assistant *« Vérifie l'état du serveur Impresso »* (outil `impresso_status`), ou lancer `tests/verifier.py`.

## Problèmes courants

| Symptôme | Cause et solution |
|---|---|
| `{"erreur": "jeton", …}` ou `jeton : absent ou expiré` | aucun compte enregistré, ou jeton collé à la main expiré → `setup_token.py --compte` |
| `setup_token.py --compte` refuse le compte | e-mail ou mot de passe incorrect, ou compte non activé → vérifier en se connectant sur le site Impresso |
| Erreur 401 `invalid signature` | jeton émis pour une autre instance que celle interrogée → `setup_token.py --compte` (ou coller un jeton neuf en entier) |
| Erreur 429 | trop de requêtes en peu de temps → attendre un peu ; réduire `limite` |
| Article « texte non fourni » | plan du compte sans droit sur cet article, ou quota probablement atteint (voir `quota_estime`) |
| `cannot import name 'FastMCP' from 'fastmcp' (unknown location)` | script lancé avec le Python global → utiliser le Python de `.venv` (lancer d'abord `install.bat` / `install.sh`) |
| Le serveur n'apparaît pas dans Claude Desktop | chemins du JSON (absolus, `\\` sous Windows, Python **de `.venv`**), JSON valide, puis **quitter complètement** Claude Desktop et le rouvrir |
| `acces_distant` | client HTTP vu comme distant → le lancer sur la même machine ; sous WSL / Docker, déclarer le réseau dans `MCP_CLIENTS_LOCAUX` (voir [Clients](clients.md#wsl-et-docker)) |
| `inspecteur.py` : Node.js trop ancien | installer Node.js 22.19 ou plus récent (LTS) |
| Dans l'inspecteur, bouton **Get Prompt** invisible | version officielle 2.13.0 lancée → retirer `--officiel`, vérifier la présence de `inspector/*.tgz` |
| `impresso_images_similaires` : fichier introuvable | l'image doit être sur l'ordinateur **du serveur** : chemin complet, ou nom d'un fichier du dossier `images/` du serveur ; une image collée dans la conversation n'est pas transmise au serveur |
| `impresso_images_similaires` : `Pillow` manquant | dépendance ajoutée en 1.2.0 → relancer `install.bat` / `install.sh` |
| `impresso_images_similaires` répond « incomplet » | recherche en cours en arrière-plan → relancer le même appel 30 à 60 s plus tard ; restreindre la période ou les journaux (moins de 2 000 images) l'accélère |
| Image ou lien Gallica qui ne s'ouvre pas depuis un script (erreur 403) | Gallica refuse les programmes (protection Cloudflare) → ouvrir les liens dans un navigateur |
| Coffre `fichier` alors qu'un trousseau existe (Linux) | pas de session graphique ou trousseau verrouillé → ouvrir une session de bureau, ou imposer `IMPRESSO_COFFRE=trousseau` |

## Version active des serveurs

Un serveur déjà lancé **garde en mémoire le code de son démarrage** : après une mise à jour de `server.py`, il faut le relancer. Trois serveurs distincts peuvent tourner en même temps :

| Serveur | Lancé par | Pour passer à la nouvelle version |
|---|---|---|
| stdio de Claude Desktop | Claude Desktop | quitter complètement Claude Desktop puis le rouvrir |
| stdio de l'inspecteur | `inspecteur.py`, à chaque *Connect* sur `impresso-stdio` | *Disconnect* puis *Connect* |
| HTTP | `lancer_http.py` | `lancer_http.py --remplacer` |

La version active se lit dans `impresso_status` (`version`, `demarre_le`), sur `http://127.0.0.1:8000/sante` (`version`, `pid`, `demarre_le`) et avec `lancer_http.py --etat`.

## Repartir de zéro

- Cache et exports : supprimer `cache_impresso.sqlite` et le dossier `exports/` (serveurs arrêtés). Le dossier `images/` contient vos propres images : le serveur n'y écrit rien.
- Compte : `setup_token.py --oublier`, puis `setup_token.py --compte`.
- Environnement Python : supprimer `.venv`, puis relancer `install.bat` / `install.sh`.

## Bon à savoir

- Le serveur n'appelle jamais `impresso.connect()` : cette fonction affiche un message et attend une saisie, ce qui bloquerait le transport stdio.
- L'OCR des journaux anciens est imparfait : un nom propre peut être mal lu. Toujours passer plusieurs graphies (`variantes`).
- Les libellés Wikidata des entités sont souvent en anglais, et le rattachement automatique peut se tromper : se fier d'abord aux formes lues dans le texte.
