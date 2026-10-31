"""
Lance le serveur MCP Impresso en HTTP et affiche la version du serveur actif.

    python lancer_http.py                         http://127.0.0.1:8000/mcp
    python lancer_http.py --port 8080
    python lancer_http.py --host 0.0.0.0 --cle une-cle-longue
    python lancer_http.py --etat                  version du serveur actif, sans rien lancer
    python lancer_http.py --remplacer             arrête le serveur actif (périmé ou non) et relance

Avant de démarrer, le script interroge l'adresse : si un serveur y tourne déjà,
il affiche sa version, son numéro de processus et son heure de lancement, et la
compare à celle de server.py sur le disque. Un serveur lancé AVANT une mise à
jour garde l'ancien code en mémoire : il est signalé comme périmé, et
--remplacer l'arrête puis lance la version à jour.

Le script utilise automatiquement le Python de l'environnement .venv du
dossier (inutile de l'activer). Arrêt : Ctrl+C.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
SERVEUR = DOSSIER / "server.py"


def python_venv() -> str:
    """Python de .venv (Windows ou Linux) s'il existe, sinon le Python courant."""
    for chemin in (DOSSIER / ".venv" / "Scripts" / "python.exe",
                   DOSSIER / ".venv" / "bin" / "python"):
        if chemin.exists():
            return str(chemin)
    return sys.executable


def version_fichier() -> str | None:
    """Version écrite dans server.py sur le disque (sans l'importer)."""
    try:
        m = re.search(r'^VERSION = "([^"]+)"', SERVEUR.read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def numero(version: str | None) -> str:
    """« impresso-mcp 0.15 | … » -> « 0.15 »."""
    m = re.search(r"impresso-mcp\s+([\w.]+)", version or "")
    return m.group(1) if m else "?"


def sante(hote: str, port: int) -> dict | None:
    """Réponse de /sante du serveur qui écoute à cette adresse, ou None."""
    try:
        ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # jamais de proxy en local
        with ouvreur.open(f"http://{hote}:{port}/sante", timeout=3) as r:
            d = json.loads(r.read().decode("utf-8"))
        return d if str(d.get("version", "")).startswith("impresso-mcp") else None
    except Exception:
        return None


def decrire(etat: dict) -> str:
    return (f"version {numero(etat.get('version'))}"
            + (f", processus {etat['pid']}" if etat.get("pid") else "")
            + (f", lancé le {etat['demarre_le'].replace('T', ' à ')}" if etat.get("demarre_le") else ""))


def arreter_processus(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def _signal_en_interruption(*_):
    raise KeyboardInterrupt


def main() -> int:
    if os.name != "nt":  # « kill » ou fermeture du terminal : arrêter aussi le serveur lancé
        signal.signal(signal.SIGTERM, _signal_en_interruption)
        signal.signal(signal.SIGHUP, _signal_en_interruption)
    p = argparse.ArgumentParser(description="Lance le serveur MCP Impresso en HTTP.")
    p.add_argument("--host", default=os.getenv("MCP_HOST", "127.0.0.1"),
                   help="adresse d'écoute (défaut 127.0.0.1 ; 0.0.0.0 pour le réseau)")
    p.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8000")))
    p.add_argument("--path", default=os.getenv("MCP_PATH", "/mcp"), help="chemin MCP (défaut /mcp)")
    p.add_argument("--cle", default=os.getenv("MCP_CLE", ""),
                   help="clé d'accès exigée sur /mcp (en-tête Authorization: Bearer <clé>)")
    p.add_argument("--budget", type=float, default=None,
                   help="temps maximal d'un appel impresso_passages, en secondes (défaut 40)")
    p.add_argument("--etat", action="store_true", help="afficher la version du serveur actif, sans rien lancer")
    p.add_argument("--remplacer", action="store_true",
                   help="arrêter le serveur qui tourne déjà sur ce port, puis lancer la version à jour")
    a = p.parse_args()

    if not SERVEUR.exists():
        print(f"ERREUR : {SERVEUR} introuvable.", file=sys.stderr)
        return 1

    hote = "127.0.0.1" if a.host in ("0.0.0.0", "::") else a.host
    sur_disque = version_fichier()
    print(f"server.py sur le disque : version {numero(sur_disque)}")

    # --- un serveur tourne-t-il déjà à cette adresse ? ---
    actif = sante(hote, a.port)
    if actif:
        perime = actif.get("version") != sur_disque
        print(f"Serveur ACTIF sur http://{hote}:{a.port}{a.path} : {decrire(actif)}"
              + ("  ->  PÉRIMÉ (lancé avant la dernière mise à jour)" if perime else "  ->  à jour"))
        if a.etat:
            return 0
        if not a.remplacer:
            if perime:
                print("\nCe serveur fait encore tourner l'ancien code. Pour passer à la version à jour :\n"
                      "  python lancer_http.py --remplacer\n"
                      "(ou Ctrl+C dans la fenêtre où il tourne, puis relancer ce script).")
                return 1
            print("Rien à faire : le serveur actif est déjà à jour.")
            return 0
        if not actif.get("pid"):
            print("Ce serveur ne donne pas son numéro de processus (version antérieure à 0.15) : "
                  "l'arrêter avec Ctrl+C dans sa fenêtre, ou dans le Gestionnaire des tâches "
                  "(processus python.exe), puis relancer ce script.")
            return 1
        print(f"Arrêt du serveur actif (processus {actif['pid']})…")
        arreter_processus(int(actif["pid"]))
        for _ in range(20):
            if sante(hote, a.port) is None:
                break
            time.sleep(0.5)
        else:
            print("ERREUR : le serveur actif ne s'arrête pas.", file=sys.stderr)
            return 1
        print("Serveur précédent arrêté.\n")
    elif a.etat:
        print(f"Aucun serveur ne répond sur http://{hote}:{a.port}.")
        return 0

    # --- lancement ---
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if a.cle:
        env["MCP_CLE"] = a.cle
    else:
        env.pop("MCP_CLE", None)
    if a.budget is not None:
        env["MCP_BUDGET_S"] = str(a.budget)

    cmd = [python_venv(), str(SERVEUR), "--http",
           "--host", a.host, "--port", str(a.port), "--path", a.path]
    proc = subprocess.Popen(cmd, cwd=DOSSIER, env=env)
    try:
        etat = None
        for _ in range(120):  # premier lancement : import des bibliothèques
            etat = sante(hote, a.port)
            if etat or proc.poll() is not None:
                break
            time.sleep(0.5)
        if not etat:
            print("ERREUR : le serveur ne répond pas (voir les messages ci-dessus).", file=sys.stderr)
            if proc.poll() is None:
                proc.terminate()
            return 1
        print("\n" + "=" * 72)
        print(f"Serveur MCP Impresso ACTIF : {decrire(etat)}")
        print(f"  {etat.get('version')}")
        print(f"  Adresse MCP  : http://{hote}:{a.port}{a.path}")
        print(f"  Supervision  : http://{hote}:{a.port}/sante")
        print(f"  Clé d'accès  : {'oui' if a.cle else 'non'}")
        print("  Arrêt : Ctrl+C")
        print("=" * 72 + "\n", flush=True)
        return proc.wait()
    except KeyboardInterrupt:
        print("\nServeur arrêté.")
        return 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())
