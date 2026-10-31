@echo off
REM Installation du serveur MCP Impresso dans un environnement isole (.venv)
REM A lancer depuis le dossier du serveur : install.bat
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Creation de l'environnement .venv ...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
    echo ERREUR : impossible de creer .venv. Python 3.10+ est-il installe ?
    exit /b 1
)

.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo Installation par archive zip impossible, essai via Git ...
    .venv\Scripts\python -m pip install --upgrade "impresso @ git+https://github.com/impresso/impresso-py.git@dd335e8ee53107bd7fe2b5a65ece60c734b9ecd0" "fastmcp>=3.2,<5" "truststore>=0.10" "platformdirs>=3" "pywin32>=306"
)
.venv\Scripts\python -m pip check

echo.
echo Verification des imports :
.venv\Scripts\python -c "import fastmcp, impresso; print('fastmcp', fastmcp.__version__, '| impresso', impresso.__version__)"

echo.
echo Etapes suivantes :
echo   .venv\Scripts\python setup_token.py --compte   (compte Impresso : jetons renouveles automatiquement)
echo   .venv\Scripts\python setup_token.py --etat
echo   .venv\Scripts\python tests\verifier.py         (verification du serveur, sans quota)
echo   .venv\Scripts\python lancer_http.py             (serveur HTTP : http://127.0.0.1:8000/mcp)
