#!/usr/bin/env bash
# Installation du serveur MCP Impresso sous Linux, macOS ou WSL, dans un
# environnement isolé (.venv). À lancer depuis le dossier du serveur :
#     bash install.sh
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "ERREUR : $PY introuvable. Installer Python 3.10 ou plus récent." >&2
  echo "  Ubuntu / Debian / WSL : sudo apt install python3 python3-venv" >&2
  echo "  macOS : https://www.python.org/downloads/ ou brew install python" >&2
  exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "ERREUR : Python 3.10 ou plus récent est nécessaire ($("$PY" --version))." >&2
  echo "  Indiquer un autre Python : PYTHON=python3.12 bash install.sh" >&2
  exit 1
fi

case "$(pwd)" in
  /mnt/[a-z]/*)
    echo "ATTENTION : le dossier est sur un disque Windows ($(pwd))."
    echo "  Sous WSL, mieux vaut copier le serveur dans le système de fichiers Linux"
    echo "  (ex. ~/mcp-impresso) : accès bien plus rapides et cache SQLite fiable."
    echo ;;
esac

if [ ! -x .venv/bin/python ]; then
  echo "Création de l'environnement .venv ..."
  if ! "$PY" -m venv .venv; then
    echo "ERREUR : impossible de créer .venv." >&2
    echo "  Ubuntu / Debian / WSL : sudo apt install python3-venv" >&2
    exit 1
  fi
fi

.venv/bin/python -m pip install --upgrade pip
if ! .venv/bin/python -m pip install --upgrade -r requirements.txt; then
  echo "Installation par archive zip impossible, essai via Git ..."
  .venv/bin/python -m pip install --upgrade \
    "impresso @ git+https://github.com/impresso/impresso-py.git@dd335e8ee53107bd7fe2b5a65ece60c734b9ecd0"
  grep -v '^impresso @' requirements.txt > .requirements-sans-impresso.txt
  .venv/bin/python -m pip install --upgrade -r .requirements-sans-impresso.txt
  rm -f .requirements-sans-impresso.txt
fi
.venv/bin/python -m pip check || true

echo
echo "Vérification des imports :"
.venv/bin/python -c "import fastmcp, impresso, platformdirs; print('fastmcp', fastmcp.__version__, '| impresso', impresso.__version__)"
.venv/bin/python -c "import impresso_auth as A; print('Coffre des comptes :', A.description_coffre())"

echo
echo "Étapes suivantes :"
echo "  .venv/bin/python setup_token.py --compte     (compte Impresso : jetons renouvelés automatiquement)"
echo "  .venv/bin/python setup_token.py --etat"
echo "  .venv/bin/python tests/verifier.py           (vérification du serveur, sans quota)"
echo "  .venv/bin/python lancer_http.py              (serveur HTTP : http://127.0.0.1:8000/mcp)"
