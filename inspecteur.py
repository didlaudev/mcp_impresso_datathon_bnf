"""
Ouvre MCP Inspector (interface web) sur le serveur Impresso, avec le choix du
mode de connexion sur la page d'accueil : stdio OU HTTP.

    python inspecteur.py                  les deux connexions proposées (défaut)
    python inspecteur.py --mode stdio     seulement stdio (aucun serveur HTTP nécessaire)
    python inspecteur.py --mode http      seulement HTTP (serveur sur http://127.0.0.1:8000/mcp)
    python inspecteur.py --demarrer       démarre aussi le serveur HTTP s'il ne répond pas
    python inspecteur.py --cle ma-cle     si le serveur HTTP exige une clé (MCP_CLE)
    python inspecteur.py --url http://127.0.0.1:8080/mcp
    python inspecteur.py --cli            test en ligne de commande (liste des outils de chaque connexion)
    python inspecteur.py --cli --cli-complet
                                          test complet : outils, prompts, ressources, outils d'images
                                          (aucune lecture de texte : pas de quota), puis un bilan

Dans l'interface, la liste des serveurs propose :
  « impresso-stdio » : l'inspecteur lance lui-même server.py, comme Claude Desktop ;
  « impresso-http »  : l'inspecteur se connecte au serveur HTTP (lancer_http.py).
Choisir l'un ou l'autre puis « Connect ». Dans les deux cas le serveur reconnaît
un client LOCAL : même compte Impresso, même jeton, même cache que Claude Desktop.

Prérequis : Node.js 22.19 ou plus récent (https://nodejs.org, version LTS).
MCP Inspector (v2) est téléchargé par npx au premier lancement ; sa version est
figée (INSPECTOR_VERSION) pour que l'outil ne change pas sans prévenir.
Si le dossier « inspector » contient la version corrigée (fichier
modelcontextprotocol-inspector-2.13.0-impresso.1.tgz), c'est elle qui est lancée :
dans l'onglet Prompts, le bouton « Get Prompt » reste visible et les champs
défilent, comme dans l'onglet Tools. --officiel force la version publiée.
L'interface s'ouvre dans le navigateur (http://127.0.0.1:6274). Arrêt : Ctrl+C.

Les connexions sont décrites dans un fichier de session temporaire, passé à
l'inspecteur en LECTURE SEULE (--config) et supprimé à l'arrêt : la clé HTTP
éventuelle n'est pas laissée sur le disque.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
INSPECTOR_VERSION = os.getenv("MCP_INSPECTOR_VERSION", "2.13.0")
PAQUET = f"@modelcontextprotocol/inspector@{INSPECTOR_VERSION}"
# Version corrigée localement (formulaire des prompts : même disposition que celui
# des outils). Correctif : inspector/CORRECTIF-PROMPTS.diff.
PAQUET_CORRIGE = DOSSIER / "inspector" / f"modelcontextprotocol-inspector-{INSPECTOR_VERSION}-impresso.1.tgz"


def commande_inspecteur(npx: str, officiel: bool) -> list[str]:
    """Début de la commande npx : version corrigée locale si présente, sinon la version publiée."""
    if not officiel and PAQUET_CORRIGE.exists():
        return [npx, "-y", "--package", str(PAQUET_CORRIGE), "mcp-inspector"]
    return [npx, "-y", PAQUET]
NODE_MIN = (22, 19)

# Étapes du test en ligne de commande (--cli : la première ; --cli --cli-complet :
# toutes). Aucune ne lit de texte d'article : pas de quota. Les recherches
# d'images interrogent l'API (quelques secondes) ; impresso_gallica ne fait aucun
# appel réseau.
def _au_moins(cle: str, n: int, libelle: str):
    """Vérification : la réponse contient au moins n éléments sous `cle`."""
    def verifier(j: dict) -> str | None:
        v = j.get(cle)
        if isinstance(v, dict):                       # répartition : {"valeurs": [...]}
            v = v.get("valeurs")
        nb = len(v) if isinstance(v, list) else (v if isinstance(v, int) else 0)
        return None if nb >= n else f"{libelle} : {nb} (au moins {n} attendu(s))"
    return verifier


def _contient(cle: str, valeur: str, libelle: str):
    def verifier(j: dict) -> str | None:
        noms = [x.get("name") for x in j.get(cle) or []]
        return None if valeur in noms else f"{libelle} absent"
    return verifier


def _valeur(cle: str, attendu: str, libelle: str):
    def verifier(j: dict) -> str | None:
        return None if str(j.get(cle, "")).startswith(attendu) else f"{libelle} : {j.get(cle)!r}"
    return verifier


ETAPES_CLI = [   # (titre, arguments de l'inspecteur, vérification du résultat ou None)
    ("liste des outils (tools/list)", ["--method", "tools/list"],
     _au_moins("tools", 15, "outils")),
    ("liste des prompts (prompts/list)", ["--method", "prompts/list"],
     _contient("prompts", "iconographie", "prompt « iconographie »")),
    ("liste des ressources (resources/list)", ["--method", "resources/list"],
     _au_moins("resources", 5, "ressources")),
    ("modèles de ressources (resources/templates/list)",
     ["--method", "resources/templates/list"], _au_moins("resourceTemplates", 2, "modèles")),
    ("ressource impresso://quota (resources/read)",
     ["--method", "resources/read", "--uri", "impresso://quota"], None),
    ("prompt « iconographie » (prompts/get)",
     ["--method", "prompts/get", "--prompt-name", "iconographie",
      "--prompt-args", "sujet=goumiers", "date_debut=1907-01-01", "date_fin=1925-12-31"],
     _au_moins("messages", 1, "messages")),
    ("outil impresso_status", ["--method", "tools/call", "--tool-name", "impresso_status"],
     _valeur("jeton", "valid", "jeton")),
    ("outil impresso_gallica (sans réseau)",
     ["--method", "tools/call", "--tool-name", "impresso_gallica", "--tool-args-json",
      json.dumps({"source": "https://gallica.bnf.fr/iiif/ark:/12148/bpt6k567544t/f1/"
                            "1837,1821,1375,868/max/0/default.jpg"})],
     _valeur("lien_permanent", "https://gallica.bnf.fr/ark:/12148/bpt6k567544t/f1",
             "lien permanent")),
    ("outil impresso_images (images d'un numéro : 9 attendues)",
     ["--method", "tools/call", "--tool-name", "impresso_images", "--tool-args-json",
      json.dumps({"numero": "lematin-1905-03-15-a", "limite": 3})],
     _au_moins("total", 9, "images du numéro")),
    ("outil impresso_images (légende « goumiers » : 28 attendues)",
     ["--method", "tools/call", "--tool-name", "impresso_images", "--tool-args-json",
      json.dumps({"term": "goumiers", "repartition": "type", "limite": 3})],
     _au_moins("total", 28, "images « goumiers »")),
    ("outil impresso_images_similaires (sans filtre, rapide)",
     ["--method", "tools/call", "--tool-name", "impresso_images_similaires",
      "--tool-args-json", json.dumps({"image_id": "lematin-1905-03-15-a-i0115", "limite": 3})],
     _au_moins("images", 3, "images semblables")),
    ("outil impresso_images_similaires (envoi d'une image d'environ 6 Mo, réduite par le serveur)",
     ["--method", "tools/call", "--tool-name", "impresso_images_similaires",
      "--tool-args-json", "__IMAGE_TEST__"],
     lambda j: (_au_moins("images", 3, "images semblables")(j)
                or (None if "envoyee" in (j.get("source") or {})
                    else "image non réduite avant l'envoi"))),
]


def creer_image_test(dossier: Path) -> Path | None:
    """Image de test générée (aucune question de droits) : 3000×2000 pixels, JPEG
    d'environ 6 Mo, pour vérifier l'envoi ET la réduction avant l'envoi."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    im = Image.effect_noise((3000, 2000), 60).convert("RGB")
    d = ImageDraw.Draw(im)
    for x in range(0, 3000, 250):                   # quadrillage : une « carte » sommaire
        d.line([(x, 0), (x, 2000)], fill=(20, 20, 20), width=6)
    for y in range(0, 2000, 250):
        d.line([(0, y), (3000, y)], fill=(20, 20, 20), width=6)
    chemin = dossier / "image_test_inspecteur.jpg"
    im.save(chemin, quality=97)
    return chemin
NOM_STDIO = "impresso-stdio"
NOM_HTTP = "impresso-http"

# Réglages transmis au serveur lancé en stdio par l'inspecteur. Le SDK MCP ne
# transmet par défaut qu'un environnement réduit (PATH, HOME, APPDATA…) : sans
# eux, le serveur ne retrouverait pas l'instance choisie, ni le trousseau Linux.
# Liste EXPLICITE : jamais de mot de passe ni de jeton (IMPRESSO_PASSWORD*,
# IMPRESSO_TOKEN…), car la description des connexions est visible dans
# l'interface de l'inspecteur. Le serveur retrouve le compte dans son coffre.
A_TRANSMETTRE = (
    "IMPRESSO_INSTANCE", "IMPRESSO_API_URL", "IMPRESSO_COFFRE", "IMPRESSO_CONFIG_DIR",
    "IMPRESSO_QUOTA", "IMPRESSO_QUOTA_JOURS", "MCP_BUDGET_S",
    "DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR",
    "APPDATA", "LOCALAPPDATA",
)


def verifier_node() -> str:
    """Chemin de npx ; quitte avec un message clair si Node manque ou est trop ancien."""
    node, npx = shutil.which("node"), shutil.which("npx")
    if not node or not npx:
        sys.exit("ERREUR : Node.js est introuvable. Installer la version LTS depuis https://nodejs.org "
                 "puis rouvrir la fenêtre de commande.")
    v = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    try:
        version = tuple(int(x) for x in v.split(".")[:2])
    except ValueError:
        version = (0, 0)
    if version < NODE_MIN:
        sys.exit(f"ERREUR : Node.js {v} trop ancien ; MCP Inspector demande {NODE_MIN[0]}.{NODE_MIN[1]} "
                 "ou plus. Mettre à jour depuis https://nodejs.org (version LTS).")
    return npx


def sante(url_mcp: str) -> dict | None:
    """Réponse de /sante, ou None si le serveur ne répond pas."""
    base = url_mcp.rstrip("/").rsplit("/", 1)[0]
    try:
        ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # jamais de proxy en local
        with ouvreur.open(f"{base}/sante", timeout=3) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def demarrer_serveur(url_mcp: str, cle: str) -> subprocess.Popen:
    """Lance server.py en HTTP (directement, pour pouvoir l'arrêter à la fin)
    et attend que /sante réponde."""
    from urllib.parse import urlparse

    from lancer_http import python_venv

    u = urlparse(url_mcp)
    cmd = [python_venv(), str(DOSSIER / "server.py"), "--http",
           "--host", u.hostname or "127.0.0.1", "--port", str(u.port or 8000), "--path", u.path or "/mcp"]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if cle:
        env["MCP_CLE"] = cle
    print("Démarrage du serveur HTTP…", flush=True)
    proc = subprocess.Popen(cmd, cwd=DOSSIER, env=env)
    for _ in range(60):
        if sante(url_mcp):
            return proc
        if proc.poll() is not None:
            sys.exit("ERREUR : le serveur s'est arrêté au démarrage (voir les messages ci-dessus).")
        time.sleep(1)
    proc.terminate()
    sys.exit("ERREUR : le serveur ne répond pas après 60 s.")


def config_session(modes: list[str], url: str, cle: str) -> dict:
    """Fichier de session MCP Inspector : une entrée par mode de connexion."""
    from lancer_http import python_venv

    serveurs: dict[str, dict] = {}
    if "stdio" in modes:
        env = {"PYTHONIOENCODING": "utf-8"}
        env.update({k: os.environ[k] for k in A_TRANSMETTRE if os.environ.get(k)})
        serveurs[NOM_STDIO] = {
            "type": "stdio",
            "command": python_venv(),
            "args": [str(DOSSIER / "server.py")],
            "cwd": str(DOSSIER),
            "env": env,
            "connectionTimeout": 60000,   # premier démarrage : import des bibliothèques
            "requestTimeout": 120000,     # recherches et passages peuvent être longs
        }
    if "http" in modes:
        entree = {"type": "http", "url": url, "requestTimeout": 120000}
        if cle:
            entree["headers"] = {"Authorization": f"Bearer {cle}"}
        serveurs[NOM_HTTP] = entree
    return {"mcpServers": serveurs}


def ecrire_session(config: dict) -> Path:
    """Écrit le fichier de session (lisible par le seul utilisateur) et renvoie son chemin."""
    fd, chemin = tempfile.mkstemp(prefix="impresso-inspecteur-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    if os.name != "nt":
        os.chmod(chemin, 0o600)
    return Path(chemin)


def env_inspecteur() -> dict:
    env = dict(os.environ)
    # un catalogue par défaut exporté empêcherait l'usage d'un fichier de session
    env.pop("MCP_CATALOG_PATH", None)
    # les connexions vers le serveur local ne passent jamais par un proxy d'entreprise
    locaux = "localhost,127.0.0.1,::1"
    for nom in ("NO_PROXY", "no_proxy"):
        env[nom] = f"{env[nom]},{locaux}" if env.get(nom) else locaux
    return env


def arreter(proc: subprocess.Popen) -> None:
    """Arrête un processus et ses enfants (npx lance node, qui lance l'inspecteur)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":  # Windows : tout l'arbre de processus
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       capture_output=True, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)  # groupe créé au lancement (start_new_session)
        except (ProcessLookupError, PermissionError, OSError):
            proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def evaluer_reponse(donnees: dict) -> tuple[str, str, dict]:
    """État d'une réponse MCP et résumé d'une ligne. Un outil signale ses erreurs
    DANS sa réponse (isError, ou un champ « erreur » dans le JSON renvoyé), pas par
    le code de sortie de l'inspecteur : on les lit donc."""
    for cle, libelle in (("tools", "outil(s)"), ("prompts", "prompt(s)"),
                         ("resources", "ressource(s)"), ("resourceTemplates", "modèle(s)")):
        if isinstance(donnees.get(cle), list):
            noms = [x.get("name") or x.get("uriTemplate") or x.get("uri") for x in donnees[cle]]
            return "réussi", f"{len(noms)} {libelle} : " + ", ".join(str(n) for n in noms), donnees
    if donnees.get("isError"):
        return ("ERREUR DE L'OUTIL", json.dumps(donnees.get("content"), ensure_ascii=False)[:200],
                donnees)
    if isinstance(donnees.get("messages"), list):                       # prompts/get
        texte = " ".join(str((m.get("content") or {}).get("text", ""))
                         for m in donnees["messages"])
        return ("réussi", f"{len(donnees['messages'])} message(s), {len(texte)} caractères : "
                f"{texte[:120]}…", donnees)
    blocs = donnees.get("content") or donnees.get("contents") or []
    texte = " ".join(str(b.get("text", "")) for b in blocs if isinstance(b, dict))
    try:
        j = json.loads(texte)
    except (ValueError, TypeError):
        j = None
    if isinstance(j, dict):
        if j.get("erreur"):
            return ("ERREUR DE L'OUTIL", f"{j.get('erreur')} : {str(j.get('message', ''))[:150]}",
                    j)
        resume = []
        for cle in ("version", "total", "methode", "lien_permanent", "visibles_sur_gallica",
                    "jeton", "documents_lus"):
            if cle in j:
                resume.append(f"{cle} = {str(j[cle])[:80]}")
        if isinstance(j.get("images"), list):
            resume.append(f"{len(j['images'])} image(s)")
        if isinstance(j.get("source"), dict) and j["source"].get("envoyee"):
            resume.append(f"envoyée : {j['source']['envoyee']} "
                          f"(origine {j['source'].get('taille_origine')})")
        if isinstance(j.get("repartition"), dict):
            resume.append(f"{len(j['repartition'].get('valeurs') or [])} valeur(s) de répartition")
        return "réussi", " ; ".join(resume) or texte[:160], j
    return "réussi", texte[:160], {}


def test_complet(base: list[str], session: Path, env: dict, modes: list[str]) -> int:
    """--cli --cli-complet : toutes les étapes de ETAPES_CLI pour chaque connexion,
    un résumé d'une ligne par étape, puis un bilan."""
    bilan, code_final = [], 0
    with tempfile.TemporaryDirectory(prefix="inspecteur-") as dossier:
        sortie = Path(dossier) / "reponse.json"
        image_test = creer_image_test(Path(dossier))
        for nom in ([NOM_STDIO] if "stdio" in modes else []) + ([NOM_HTTP] if "http" in modes else []):
            for titre, args, verifier in ETAPES_CLI:
                if "__IMAGE_TEST__" in args:
                    if image_test is None:
                        print(f"- {nom} : {titre} … ignoré (Pillow absent)")
                        continue
                    args = [json.dumps({"fichier": str(image_test), "limite": 3})
                            if x == "__IMAGE_TEST__" else x for x in args]
                print(f"- {nom} : {titre} … ", end="", flush=True)
                sortie.unlink(missing_ok=True)
                t0 = time.time()
                code = subprocess.call(base + ["--cli", "--config", str(session), "--server", nom,
                                               "-q", "--output", str(sortie)] + args,
                                       cwd=DOSSIER, env=env,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                duree = round(time.time() - t0, 1)
                if code != 0 or not sortie.exists():
                    etat, resume = f"ÉCHEC (code {code})", "pas de réponse (voir la console)"
                else:
                    try:
                        etat, resume, objet = evaluer_reponse(
                            json.loads(sortie.read_text(encoding="utf-8")))
                    except ValueError:
                        etat, resume, objet = "réussi", sortie.read_text(encoding="utf-8")[:160], {}
                    probleme = verifier(objet) if (verifier and etat == "réussi") else None
                    if probleme:
                        etat, resume = "RÉSULTAT INATTENDU", f"{probleme} — {resume}"
                print(f"{etat} [{duree} s]\n    {resume}", flush=True)
                bilan.append((nom, titre, etat))
                if etat != "réussi":
                    code_final = code_final or 1
    print("\n=== Bilan ===")
    for nom, titre, etat in bilan:
        print(f"  {etat:<19} {nom} : {titre}")
    ok = sum(1 for *_, e in bilan if e == "réussi")
    print(f"\n{ok}/{len(bilan)} étapes réussies. Aucune lecture de texte d'article : pas de quota.")
    return code_final


def _sigterm_en_interruption(*_):
    raise KeyboardInterrupt


def main() -> int:
    if os.name != "nt":  # « kill » ou fermeture du terminal : même nettoyage que Ctrl+C
        signal.signal(signal.SIGTERM, _sigterm_en_interruption)
        signal.signal(signal.SIGHUP, _sigterm_en_interruption)
    p = argparse.ArgumentParser(description="Ouvre MCP Inspector sur le serveur Impresso (stdio et/ou HTTP).")
    p.add_argument("--mode", choices=["les-deux", "stdio", "http"], default="les-deux",
                   help="connexions proposées sur la page d'accueil (défaut : les deux)")
    p.add_argument("--url", default=os.getenv("MCP_URL", "http://127.0.0.1:8000/mcp"),
                   help="adresse MCP du serveur HTTP (défaut http://127.0.0.1:8000/mcp)")
    p.add_argument("--cle", default=os.getenv("MCP_CLE", ""), help="clé d'accès du serveur HTTP, si définie")
    p.add_argument("--demarrer", action="store_true", help="démarrer le serveur HTTP s'il ne répond pas")
    p.add_argument("--cli", action="store_true",
                   help="test en ligne de commande (liste des outils) au lieu de l'interface web")
    p.add_argument("--cli-complet", action="store_true",
                   help="avec --cli : teste aussi les prompts, les ressources et les outils "
                        "d'images (aucune lecture de texte : pas de quota)")
    p.add_argument("--officiel", action="store_true",
                   help="lancer la version publiée de l'inspecteur, sans le correctif local")
    a = p.parse_args()

    modes = ["stdio", "http"] if a.mode == "les-deux" else [a.mode]
    npx = verifier_node()
    base = commande_inspecteur(npx, a.officiel)
    print("MCP Inspector : " + (f"version corrigée {PAQUET_CORRIGE.name}" if len(base) > 3
                                else f"version publiée {INSPECTOR_VERSION}"))

    serveur = None
    if "http" in modes:
        etat = sante(a.url)
        if etat is None and a.demarrer:
            serveur = demarrer_serveur(a.url, a.cle)
            etat = sante(a.url)
        if etat is None:
            if a.mode == "http":
                sys.exit(f"ERREUR : aucun serveur ne répond sur {a.url}. Lancer d'abord "
                         "« python lancer_http.py », ou relancer avec --demarrer.")
            print(f"Remarque : aucun serveur HTTP ne répond sur {a.url}. La connexion "
                  f"« {NOM_HTTP} » échouera tant que « python lancer_http.py » n'est pas lancé "
                  f"(ou relancer avec --demarrer). La connexion « {NOM_STDIO} » fonctionne sans lui.\n")
        else:
            from lancer_http import numero, version_fichier
            sur_disque = version_fichier()
            print(f"Serveur HTTP joint : version {numero(etat.get('version'))}"
                  + (f" (processus {etat['pid']})" if etat.get("pid") else ""))
            if etat.get("version") != sur_disque:
                print(f"ATTENTION : ce serveur HTTP est PÉRIMÉ (server.py sur le disque : version "
                      f"{numero(sur_disque)}). La connexion « {NOM_HTTP} » montrera l'ancienne "
                      "version. "
                      + ("Le remplacer : « python lancer_http.py --remplacer »."
                         if etat.get("pid") else
                         "L'arrêter (Ctrl+C dans la fenêtre où il tourne), puis « python lancer_http.py ».")
                      + "\n"
                      f"La connexion « {NOM_STDIO} », elle, lance toujours la version du disque.\n")

    session = ecrire_session(config_session(modes, a.url, a.cle))
    env = env_inspecteur()
    try:
        if a.cli:
            if not a.cli_complet:      # comportement historique : la liste des outils, en entier
                code_final = 0
                for nom in ([NOM_STDIO] if "stdio" in modes else []) + ([NOM_HTTP] if "http" in modes else []):
                    print(f"\n=== {nom} : tools/list ===", flush=True)
                    code = subprocess.call(base + ["--cli", "--config", str(session),
                                                   "--server", nom, "--method", "tools/list"],
                                           cwd=DOSSIER, env=env)
                    print(f"--> {nom} : {'réussi' if code == 0 else f'échec (code {code})'}")
                    code_final = code_final or code
                return code_final
            return test_complet(base, session, env, modes)

        print("Ouverture de MCP Inspector (premier lancement : téléchargement, ~30 s)…\n"
              "Sur la page d'accueil, choisir la connexion :\n"
              + (f"  « {NOM_STDIO} » : l'inspecteur lance server.py (comme Claude Desktop)\n" if "stdio" in modes else "")
              + (f"  « {NOM_HTTP} »  : connexion au serveur HTTP {a.url}\n" if "http" in modes else "")
              + "puis « Connect » : onglets « Tools » (15 outils, dont les outils d'images), « Prompts »\n"
                "(dont « iconographie ») et « Resources ». Arrêt : Ctrl+C.\n", flush=True)
        inspecteur = subprocess.Popen(base + ["--web", "--config", str(session)],
                                      cwd=DOSSIER, env=env, start_new_session=(os.name != "nt"))
        try:
            return inspecteur.wait()
        finally:  # arrêt du script (Ctrl+C, fermeture, SIGTERM) : l'inspecteur s'arrête aussi
            arreter(inspecteur)
    except KeyboardInterrupt:
        return 0
    finally:
        try:
            session.unlink()
        except OSError:
            pass
        if serveur is not None:
            serveur.terminate()
            print("Serveur HTTP arrêté.")


if __name__ == "__main__":
    sys.exit(main())
