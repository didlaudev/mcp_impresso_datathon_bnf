"""
Jetons et comptes Impresso, à lancer dans un terminal depuis le dossier du serveur.

RECOMMANDÉ — enregistrer le compte une fois, les jetons se renouvellent seuls :

    .venv\\Scripts\\python setup_token.py --compte          enregistrer le compte Impresso
    .venv\\Scripts\\python setup_token.py --etat            état des comptes et des jetons
    .venv\\Scripts\\python setup_token.py --oublier         supprimer le compte production

  Le mot de passe est testé auprès de l'API (POST /authentication) puis rangé
  dans le coffre du système :
    Windows : Gestionnaire d'identification Windows (chiffré) ;
    macOS / Linux avec bureau : trousseau du système (bibliothèque keyring) ;
    Linux sans bureau (WSL, serveur) : ~/.config/impresso-mcp/comptes.json,
      lisible par vous seul (droits 600) mais NON chiffré.
  IMPRESSO_COFFRE=windows|trousseau|fichier impose un coffre.
  Le serveur demande ensuite lui-même un jeton neuf 5 minutes avant
  l'expiration du précédent (les jetons durent 8 heures).

  Sous Linux / macOS : .venv/bin/python setup_token.py --compte

ANCIENNE MÉTHODE — coller un jeton (à refaire toutes les 8 heures) :

    .venv\\Scripts\\python setup_token.py                   coller un jeton

  1. la page du jeton de l'instance s'ouvre ;
  2. copier le jeton affiché EN ENTIER (bouton « copier ») ;
  3. le coller ici : il est nettoyé, testé auprès de l'API, puis seulement
     enregistré dans ~/.impresso_py.yml s'il est accepté.

Un jeton et un compte par instance (si d'autres instances sont déclarées dans
impresso_auth.INSTANCES : setup_token.py <instance> --compte).
"""

import argparse
import datetime as dt
import getpass
import os
import re
import webbrowser

import httpx

from impresso.config_file import ImpressoPyConfig
from impresso.util.token import get_jwt_status

import impresso_auth as A


def nettoyer(brut: str) -> str:
    # retire guillemets, préfixe "Bearer", espaces et retours à la ligne
    s = brut.strip().strip("'\"")
    s = re.sub(r"^Bearer\s+", "", s, flags=re.I)
    return re.sub(r"\s+", "", s)


def tester(url: str, jeton: str) -> int:
    r = httpx.get(f"{url}/media-sources", params={"limit": 1},
                  headers={"Authorization": f"Bearer {jeton}"}, timeout=30)
    return r.status_code


def expiration(jeton: str) -> str:
    _, payload = get_jwt_status(jeton)
    if payload and payload.get("exp"):
        return f"{dt.datetime.fromtimestamp(payload['exp']):%d/%m/%Y à %H:%M}"
    return "inconnue"


def coller_jeton(nom: str, url: str) -> None:
    print(f"Ouverture de la page du jeton : {A.token_page(url)}")
    try:
        webbrowser.open(A.token_page(url))
    except Exception:
        pass

    visible = input("Afficher la saisie ? (o/N) : ").strip().lower() == "o"
    brut = input("Coller le jeton puis Entrée : ") if visible else getpass.getpass(
        "Coller le jeton (saisie masquée) puis Entrée : ")
    jeton = nettoyer(brut)

    parts = jeton.split(".")
    print(f"Jeton reçu : {len(jeton)} caractères, segments {[len(p) for p in parts]}")
    if len(parts) != 3:
        raise SystemExit("Un jeton doit avoir 3 segments séparés par des points. Rien n'a été enregistré.")

    statut, payload = get_jwt_status(jeton)
    if statut != "valid":
        raise SystemExit(f"Jeton {statut}. Rien n'a été enregistré.")

    aud = ((payload or {}).get("aud") or "").rstrip("/")
    if aud and aud != url:
        print(f"Attention : jeton émis pour {aud} (et non {url}).")

    code = tester(url, jeton)
    print(f"  {url} -> HTTP {code}")
    if code != 200:
        raise SystemExit(f"Jeton refusé par l'instance {nom}. Rien n'a été enregistré. "
                         f"Générer un jeton neuf sur {A.token_page(url)} et le copier en entier.")
    ImpressoPyConfig().set_token(jeton, url)
    print(f"Jeton accepté par l'API et enregistré dans ~/.impresso_py.yml (expire le {expiration(jeton)}).")
    print("Conseil : `setup_token.py --compte` évite de recommencer toutes les 8 heures.")


def enregistrer_compte(nom: str, url: str) -> None:
    actuel = A.compte_pour(nom)
    defaut = actuel[0] if actuel else ""
    email = input(f"E-mail du compte Impresso ({nom}){f' [{defaut}]' if defaut else ''} : ").strip() or defaut
    if not email:
        raise SystemExit("Aucun e-mail saisi. Rien n'a été enregistré.")
    mdp = getpass.getpass("Mot de passe (saisie masquée) : ")
    if not mdp:
        raise SystemExit("Aucun mot de passe saisi. Rien n'a été enregistré.")

    print(f"Connexion à {url}/authentication …")
    try:
        jeton = A.demander_jeton(url, email, mdp)
    except A.CompteRefuse as e:
        raise SystemExit(f"Refus : {e}. Rien n'a été enregistré.")
    code = tester(url, jeton)
    print(f"  jeton obtenu, test de l'API -> HTTP {code}")
    if code != 200:
        raise SystemExit("Le compte se connecte mais l'API refuse ses jetons sur cette instance "
                         "(droits insuffisants ?). Rien n'a été enregistré.")

    ou = A.enregistrer_compte(nom, email, mdp)
    ImpressoPyConfig().set_token(jeton, url)
    champs = sorted(k for k in (get_jwt_status(jeton)[1] or {}) if k not in ("iss", "aud", "iat", "exp"))
    print(f"Compte enregistré : {ou}.")
    if A.coffre() == "fichier":
        print("  (fichier non chiffré, lisible par votre seul utilisateur. Pour un trousseau chiffré :\n"
              "   installer un trousseau du système, ou passer par les variables d'environnement.)")
    print(f"Premier jeton rangé dans ~/.impresso_py.yml, expire le {expiration(jeton)} ; "
          "les suivants seront demandés automatiquement par le serveur.")
    print(f"Champs du jeton (noms seulement) : {champs}")
    print("Relancer Claude Desktop n'est pas nécessaire : le serveur lit le compte à la prochaine demande.")


def oublier(nom: str) -> None:
    if A.oublier_compte(nom):
        print(f"Compte {nom} supprimé ({A.description_coffre()}). "
              "Le jeton en cours reste valable jusqu'à son expiration.")
    else:
        print(f"Aucun compte {nom} enregistré ({A.description_coffre()}).")


def etat() -> None:
    print(f"Coffre des comptes : {A.description_coffre()}")
    for nom, url in A.INSTANCES.items():
        jeton = ImpressoPyConfig().get_token(url=url)
        info = A.etat_compte(nom)
        print(f"\n[{nom}] {url}")
        print(f"  renouvellement : {info['renouvellement']}"
              + (f" — compte {info['compte']} ({info['compte_origine']})" if info.get("compte") else ""))
        print(f"  jeton : {'valide, expire le ' + expiration(jeton) if jeton else 'absent ou expiré'}")


def main() -> None:
    p = argparse.ArgumentParser(description="Jetons et comptes Impresso du serveur MCP.")
    p.add_argument("instance", nargs="?", default="production", choices=list(A.INSTANCES))
    g = p.add_mutually_exclusive_group()
    g.add_argument("--compte", action="store_true",
                   help="enregistrer le compte (renouvellement automatique des jetons)")
    g.add_argument("--oublier", action="store_true", help="supprimer le compte enregistré")
    g.add_argument("--etat", action="store_true", help="état des comptes et des jetons")
    args = p.parse_args()

    if args.etat:
        etat()
        return
    os.environ["IMPRESSO_INSTANCE"] = args.instance
    url = A.INSTANCES[args.instance]
    print(f"Instance : {args.instance}  ({url})")
    if args.oublier:
        oublier(args.instance)
    elif args.compte:
        enregistrer_compte(args.instance, url)
    else:
        coller_jeton(args.instance, url)


if __name__ == "__main__":
    main()
