# Installation

[English](../en/installation.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

## Prérequis

| Logiciel | Version | Utilisé pour |
|---|---|---|
| Python | 3.10 ou plus récent (3.12 conseillé) | le serveur |
| Node.js | **22.19 ou plus récent** (LTS) | MCP Inspector seulement (`inspecteur.py`) |
| Git | facultatif | cloner le dépôt ; les dépendances s'installent sans Git |

Vérifier : `python --version` (ou `py -3.12 --version` sous Windows), `node --version`.

## Windows

```powershell
cd C:\chemin\vers\mcp_impresso_datathon_bnf
install.bat
```

`install.bat` :
1. crée l'environnement `.venv` avec `py -3.12`, sinon avec `python` ;
2. installe les dépendances de `requirements.txt` ;
3. en cas d'échec du téléchargement de `impresso-py` par archive zip, réessaie via Git ;
4. vérifie les imports et affiche les étapes suivantes.

Installation manuelle équivalente :

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
```

**Toujours utiliser `.venv\Scripts\python`** : le Python global de Windows n'a pas les bonnes bibliothèques.

## Linux, macOS

```bash
cd /chemin/vers/mcp_impresso_datathon_bnf
bash install.sh
```

`install.sh` vérifie la version de Python (`PYTHON=python3.12 bash install.sh` pour en imposer une), crée `.venv`, installe les dépendances, vérifie les imports et indique le **coffre des comptes** qui sera utilisé.

Sous Ubuntu / Debian, si `venv` manque : `sudo apt install python3 python3-venv`.

## WSL (Linux sous Windows)

- **Placer le serveur dans le système de fichiers Linux** (`~/mcp_impresso_datathon_bnf`), pas sous `/mnt/c/...` : les accès au disque Windows sont lents et le cache SQLite n'y est pas fiable. `install.sh` prévient si le dossier est sur un disque Windows.
- **Ne pas reprendre le `.venv` de Windows** : il ne fonctionne pas sous Linux ; `install.sh` en crée un.
- WSL a son propre dossier personnel : le jeton, le compte et le cache y sont **distincts** de ceux de Windows. Le quota Impresso, lui, est celui du compte, commun aux deux.
- Sans bureau Linux, le compte est rangé dans un fichier protégé (voir [Compte, jeton et quota](compte-et-jeton.md#coffre-des-identifiants)).

## Dépendances

| Paquet | Rôle |
|---|---|
| `impresso` (impresso-py) | bibliothèque officielle de l'API Impresso, **épinglée sur le commit `dd335e8`**, la révision testée avec ce serveur |
| `fastmcp` (≥ 3.2, < 5) | cadre du serveur MCP (stdio et HTTP) ; testé avec 4.1.4 |
| `truststore` | certificats du système (réseaux d'entreprise ou d'université) |
| `platformdirs` | dossiers de configuration propres à chaque système |
| `pillow` | réduction des images personnelles avant l'envoi (`impresso_images_similaires`) |
| `pywin32` (Windows) | Gestionnaire d'identification Windows |
| `keyring` (macOS, Linux) | trousseau du système |

## Où le serveur range ses données

| Donnée | Emplacement |
|---|---|
| Cache des articles, journal des lectures | `cache_impresso.sqlite`, dans le dossier du serveur |
| Exports JSON / CSV | `exports/`, dans le dossier du serveur |
| Images personnelles à comparer au corpus | `images/`, dans le dossier du serveur (à créer) |
| Jeton en cours | `~/.impresso_py.yml` (fichier de la bibliothèque `impresso-py`) |
| Compte Impresso | coffre du système (voir [Compte, jeton et quota](compte-et-jeton.md#coffre-des-identifiants)) |

Ces fichiers ne sont jamais publiés (`.gitignore`). Pour repartir de zéro, supprimer `cache_impresso.sqlite` et `exports/`.

## Mettre à jour

1. Remplacer les fichiers du dépôt par la nouvelle version (ou `git pull`).
2. Relancer `install.bat` / `install.sh` si `requirements.txt` a changé (c'est le cas en 1.2.0 : Pillow).
3. **Relancer les serveurs déjà démarrés** : un serveur en cours d'exécution garde l'ancien code en mémoire (voir [Dépannage](depannage.md#version-active-des-serveurs)).
