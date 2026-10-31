"""
Gestion de l'instance de l'API et du jeton Impresso, sans aucune saisie interactive.

Un serveur MCP en stdio ne doit jamais appeler impresso.connect() : cette
fonction affiche un message sur stdout (ce qui casse le protocole MCP) puis
attend une saisie au clavier (ce qui bloque le serveur).

Choix de l'instance, du plus prioritaire au moins prioritaire :
  1. bascule à chaud par l'outil impresso_instance (set_instance) ;
  2. variable IMPRESSO_INSTANCE : production | auto ;
  3. variable IMPRESSO_API_URL : une URL connue vaut le nom de l'instance
     correspondante ; une autre URL (instance de test, miroir…) est utilisée
     telle quelle, avec son propre jeton et son propre cache ;
  4. par défaut : production.

  production  https://impresso-project.ch/public-api/v1      API publique
  auto        la première instance de ORDRE_AUTO pour laquelle un jeton valide
              existe ET est accepté par l'API (test de /media-sources) ;
              à défaut, production.

Pour déclarer une autre instance nommée, l'ajouter à INSTANCES, DESCRIPTIONS
et, si besoin, ORDRE_AUTO (du corpus le plus large au plus restreint).

Ordre de recherche du jeton :
  1. variable d'environnement IMPRESSO_TOKEN (jamais renouvelée) ;
  2. fichier ~/.impresso_py.yml (un jeton par instance) ;
  3. v0.9 : si ce jeton manque ou expire dans moins de 5 minutes et qu'un
     COMPTE est enregistré pour l'instance, un jeton neuf est demandé à l'API
     et rangé dans ~/.impresso_py.yml (voir « Comptes Impresso » plus bas).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from impresso.client import ImpressoClient
from impresso.config_file import ImpressoPyConfig
from impresso.util.token import get_jwt_status

INSTANCES = {
    "production": "https://impresso-project.ch/public-api/v1",
}
DESCRIPTIONS = {
    "production": "API publique Impresso",
}
# Mode auto : du corpus le plus large au plus restreint.
ORDRE_AUTO = ["production"]
MODES = (*INSTANCES, "auto")
AUTO_VALIDITE_S = 600  # le choix automatique est revérifié toutes les 10 minutes

# Compatibilité : ancien nom de la constante (instance par défaut)
INSTANCE_DEFAUT = INSTANCES["production"]


class TokenManquant(RuntimeError):
    """Aucun jeton valide n'a été trouvé."""


_verrou = threading.Lock()
_instance_forcee: str | None = None            # bascule à chaud
_auto: tuple[str, float] | None = None         # (instance choisie, horodatage)


# --------------------------------------------------------------------------
# Instance active
# --------------------------------------------------------------------------

def nom_instance(url: str) -> str:
    """'production' (ou autre instance déclarée), ou l'URL elle-même si elle n'est pas connue."""
    u = (url or "").rstrip("/")
    for nom, ref in INSTANCES.items():
        if u == ref:
            return nom
    return u


def mode_demande() -> str:
    """Mode voulu : production, auto, ou une URL (IMPRESSO_API_URL inconnue)."""
    if _instance_forcee:
        return _instance_forcee
    env = (os.getenv("IMPRESSO_INSTANCE") or "").strip().lower()
    if env in MODES:
        return env
    url = (os.getenv("IMPRESSO_API_URL") or "").strip().rstrip("/")
    if url:
        return nom_instance(url)
    return "production"


def origine_mode() -> str:
    if _instance_forcee:
        return "bascule à chaud (impresso_instance)"
    if (os.getenv("IMPRESSO_INSTANCE") or "").strip().lower() in MODES:
        return "variable IMPRESSO_INSTANCE"
    if (os.getenv("IMPRESSO_API_URL") or "").strip():
        return "variable IMPRESSO_API_URL"
    return "défaut"


def api_url() -> str:
    mode = mode_demande()
    if mode == "auto":
        return INSTANCES[_resoudre_auto()]
    return INSTANCES.get(mode, mode).rstrip("/")


def instance_courante() -> str:
    """Nom de l'instance active (étiquette du cache) : production ou URL."""
    return nom_instance(api_url())


def token_page(url: str | None = None) -> str:
    """Page où générer un jeton pour une instance (par défaut l'instance active)."""
    return f"https://{urlparse(url or api_url()).netloc}/datalab/token"


def set_instance(mode: str | None) -> str:
    """Bascule à chaud. mode=None : revenir au réglage de la configuration."""
    global _instance_forcee, _auto
    if mode is not None and mode not in MODES:
        raise ValueError(f"Instance inconnue : {mode}. Choix : {', '.join(MODES)}.")
    with _verrou:
        _instance_forcee = mode
        _auto = None
    reset_client()
    return api_url()


# --------------------------------------------------------------------------
# Comptes Impresso : renouvellement automatique des jetons
# --------------------------------------------------------------------------
#
# Les jetons Impresso durent 8 heures. Plutôt que de coller un jeton à la main
# à chaque session, le serveur peut garder les IDENTIFIANTS DU COMPTE (e-mail +
# mot de passe) et demander lui-même un jeton neuf :
#     POST <instance>/authentication  {"strategy": "local", "email", "password"}
#     -> {"accessToken": "..."}
# (méthode reprise du serveur impresso-mcp de N. Demeure, adaptée à Windows et
# aux instances multiples).
#
# Un compte PAR INSTANCE : le mot de passe d'une instance n'est jamais envoyé
# à une autre.
#
# Stockage, du plus prioritaire au moins prioritaire (multi-plateforme) :
#   1. variables IMPRESSO_EMAIL_<INSTANCE> / IMPRESSO_PASSWORD_<INSTANCE>
#      (ex. IMPRESSO_EMAIL_PRODUCTION) ; pour la production seulement, aussi
#      IMPRESSO_EMAIL / IMPRESSO_PASSWORD ;
#   2. le COFFRE du système, rempli par `setup_token.py --compte` :
#      - windows   : Gestionnaire d'identification Windows (cible
#                    « impresso-mcp:<instance> »), chiffré par Windows ;
#      - trousseau : trousseau du système via la bibliothèque `keyring`
#                    (Trousseau macOS, GNOME Keyring / KWallet sous Linux) ;
#      - fichier   : <config>/impresso-mcp/comptes.json, lisible par le seul
#                    utilisateur (droits 600). NON chiffré : solution de repli
#                    pour Linux sans bureau (WSL, serveur, conteneur).
#      Choix automatique dans cet ordre, ou imposé par IMPRESSO_COFFRE.
#
# Le jeton obtenu est rangé dans ~/.impresso_py.yml comme un jeton collé :
# le reste du serveur (cache par utilisateur, diagnostic) ne voit pas la différence.

RENOUVELER_AVANT_S = 300      # renouveler 5 min avant l'expiration
PAUSE_APRES_ECHEC_S = 300     # après un refus, ne pas réessayer avant 5 min
CIBLE_CREDENTIAL = "impresso-mcp:{}"

_verrou_jeton = threading.Lock()
_echecs: dict[str, tuple[str, float]] = {}   # url -> (message, horodatage)
_renouvellements: dict[str, str] = {}        # url -> date du dernier jeton obtenu


class CompteRefuse(RuntimeError):
    """L'API a refusé les identifiants du compte (ou la connexion)."""


def _restant_s(jeton: str | None) -> float:
    """Secondes avant l'expiration du jeton (0 si absent ou illisible)."""
    p = _payload(jeton)
    return float(p["exp"]) - time.time() if p.get("exp") else 0.0


def _masquer(email: str) -> str:
    nom, _, dom = email.partition("@")
    return (nom[:2] + "***@" + dom) if dom else "***"


def _win32cred():
    try:
        import win32cred  # pywin32, installé avec le serveur sous Windows
        return win32cred
    except ImportError:
        return None


def dossier_config() -> Path:
    """Dossier de configuration de l'outil, selon le système :
    Windows %APPDATA%\\impresso-mcp, macOS ~/Library/Application Support/impresso-mcp,
    Linux ~/.config/impresso-mcp (ou $XDG_CONFIG_HOME). IMPRESSO_CONFIG_DIR l'impose."""
    impose = os.getenv("IMPRESSO_CONFIG_DIR")
    if impose:
        d = Path(impose).expanduser()
    else:
        try:
            from platformdirs import user_config_dir
            d = Path(user_config_dir("impresso-mcp", appauthor=False, roaming=True))
        except ImportError:
            d = Path(os.getenv("APPDATA") or os.getenv("XDG_CONFIG_HOME") or "~/.config").expanduser() / "impresso-mcp"
    d.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
    return d


def _keyring_utilisable():
    """Le module keyring s'il dispose d'un vrai trousseau qui répond, sinon None
    (cas courant sous WSL ou sur un serveur Linux sans session graphique)."""
    try:
        import keyring
        from keyring.backends import fail
        k = keyring.get_keyring()
        if isinstance(k, fail.Keyring) or "null" in type(k).__name__.lower():
            return None
        if getattr(k, "priority", 1) <= 0:
            return None
        keyring.get_password(CIBLE_CREDENTIAL.format("_test"), "compte")  # répond-il ?
        return keyring
    except Exception:
        return None


def coffre() -> str:
    """Coffre utilisé pour les comptes : windows, trousseau ou fichier."""
    impose = (os.getenv("IMPRESSO_COFFRE") or "").strip().lower()
    if impose in ("windows", "trousseau", "fichier"):
        return impose
    if _win32cred() is not None:
        return "windows"
    if _keyring_utilisable() is not None:
        return "trousseau"
    return "fichier"


LIBELLES_COFFRE = {
    "windows": "Gestionnaire d'identification Windows",
    "trousseau": "trousseau du système (keyring)",
    "fichier": "fichier comptes.json protégé (droits 600, non chiffré)",
}


def description_coffre() -> str:
    c = coffre()
    if c == "fichier":
        return f"{LIBELLES_COFFRE[c]} : {dossier_config() / 'comptes.json'}"
    if c == "trousseau":
        k = _keyring_utilisable()
        return f"{LIBELLES_COFFRE[c]} : {type(k.get_keyring()).__name__ if k else '?'}"
    return LIBELLES_COFFRE[c]


def _fichier_comptes() -> Path:
    return dossier_config() / "comptes.json"


def _lire_fichier() -> dict:
    try:
        return json.loads(_fichier_comptes().read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def _ecrire_fichier(donnees: dict) -> None:
    f = _fichier_comptes()
    tmp = f.with_suffix(".json.tmp")
    # créé directement avec les droits 600 (jamais lisible par d'autres, même un instant)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        json.dump(donnees, h, ensure_ascii=False, indent=1)
    if os.name != "nt":
        os.chmod(tmp, 0o600)
    os.replace(tmp, f)


def compte_pour(nom: str) -> tuple[str, str, str] | None:
    """(email, mot_de_passe, origine) du compte de l'instance, ou None."""
    suffixe = nom.upper()
    noms = [(f"IMPRESSO_EMAIL_{suffixe}", f"IMPRESSO_PASSWORD_{suffixe}")]
    if nom == "production":
        noms.append(("IMPRESSO_EMAIL", "IMPRESSO_PASSWORD"))
    for v_mail, v_mdp in noms:
        mail, mdp = (os.getenv(v_mail) or "").strip(), os.getenv(v_mdp) or ""
        if mail and mdp:
            return mail, mdp, f"variables {v_mail} / {v_mdp}"
    c = coffre()
    cible = CIBLE_CREDENTIAL.format(nom)
    if c == "windows":
        w = _win32cred()
        try:
            cr = w.CredRead(cible, w.CRED_TYPE_GENERIC)
        except Exception:  # aucun identifiant enregistré
            cr = None
        if cr and cr.get("UserName"):
            blob = cr.get("CredentialBlob") or b""
            mdp = blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)
            if mdp:
                return cr["UserName"], mdp, LIBELLES_COFFRE[c]
    elif c == "trousseau":
        k = _keyring_utilisable()
        brut = k.get_password(cible, "compte") if k else None
        if brut:
            try:
                d = json.loads(brut)
                if d.get("email") and d.get("mot_de_passe"):
                    return d["email"], d["mot_de_passe"], LIBELLES_COFFRE[c]
            except ValueError:
                pass
    else:
        d = _lire_fichier().get(nom) or {}
        if d.get("email") and d.get("mot_de_passe"):
            return d["email"], d["mot_de_passe"], LIBELLES_COFFRE[c]
    return None


def enregistrer_compte(nom: str, email: str, mot_de_passe: str) -> str:
    """Range le compte dans le coffre ; renvoie la description du coffre utilisé."""
    c = coffre()
    cible = CIBLE_CREDENTIAL.format(nom)
    if c == "windows":
        w = _win32cred()
        w.CredWrite({
            "Type": w.CRED_TYPE_GENERIC,
            "TargetName": cible,
            "UserName": email,
            "CredentialBlob": mot_de_passe,
            "Comment": f"Compte Impresso ({nom}) pour le serveur MCP Impresso",
            "Persist": w.CRED_PERSIST_LOCAL_MACHINE,
        }, 0)
    elif c == "trousseau":
        k = _keyring_utilisable()
        if k is None:
            raise RuntimeError("Trousseau du système indisponible. Utiliser IMPRESSO_COFFRE=fichier.")
        k.set_password(cible, "compte", json.dumps({"email": email, "mot_de_passe": mot_de_passe}))
    else:
        d = _lire_fichier()
        d[nom] = {"email": email, "mot_de_passe": mot_de_passe}
        _ecrire_fichier(d)
    return description_coffre()


def oublier_compte(nom: str) -> bool:
    c = coffre()
    cible = CIBLE_CREDENTIAL.format(nom)
    try:
        if c == "windows":
            w = _win32cred()
            w.CredDelete(cible, w.CRED_TYPE_GENERIC)
            return True
        if c == "trousseau":
            k = _keyring_utilisable()
            if k and k.get_password(cible, "compte"):
                k.delete_password(cible, "compte")
                return True
            return False
        d = _lire_fichier()
        if nom in d:
            del d[nom]
            _ecrire_fichier(d)
            return True
        return False
    except Exception:
        return False


def demander_jeton(url: str, email: str, mot_de_passe: str) -> str:
    """Échange les identifiants du compte contre un jeton neuf (POST /authentication)."""
    import httpx
    try:
        r = httpx.post(f"{url.rstrip('/')}/authentication", timeout=30,
                       json={"strategy": "local", "email": email, "password": mot_de_passe})
    except Exception as e:
        raise CompteRefuse(f"connexion impossible à {url} ({type(e).__name__})") from e
    if r.status_code == 429:
        raise CompteRefuse("trop de connexions (HTTP 429) : attendre quelques minutes")
    if r.status_code in (400, 401, 403):
        raise CompteRefuse(
            f"identifiants refusés (HTTP {r.status_code}) : e-mail ou mot de passe faux, "
            "compte inactif, ou compte sans accès à cette instance")
    if r.status_code >= 400:
        raise CompteRefuse(f"l'API a répondu HTTP {r.status_code} (instance en maintenance ?)")
    try:
        jeton = (r.json() or {}).get("accessToken")
    except ValueError:
        jeton = None
    if not jeton:
        raise CompteRefuse("réponse sans accessToken (l'API a changé ?)")
    return jeton


class _VerrouFichier:
    """Verrou entre processus (Claude Desktop, scripts de test, serveur HTTP) :
    un seul demande un jeton, les autres réutilisent le sien."""

    def __init__(self) -> None:
        self.chemin = dossier_config() / "jeton.lock"
        self.f = None

    def __enter__(self):
        self.f = open(self.chemin, "a+")
        try:
            import msvcrt
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_LOCK, 1)  # réessaie ~10 s
        except ImportError:
            import fcntl
            fcntl.flock(self.f.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        try:
            try:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            except ImportError:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
        finally:
            self.f.close()


def _renouveler(url: str, forcer: bool = False) -> str | None:
    """Jeton neuf obtenu avec le compte de l'instance, ou None si impossible.
    forcer=True : après un refus du jeton par l'API (révoqué avant expiration)."""
    url = url.rstrip("/")
    compte = compte_pour(nom_instance(url))
    if not compte:
        return None
    echec = _echecs.get(url)
    if echec and not forcer and time.time() - echec[1] < PAUSE_APRES_ECHEC_S:
        return None  # ne pas marteler l'API (ni verrouiller le compte)
    with _verrou_jeton, _VerrouFichier():
        if not forcer:  # un autre processus a peut-être renouvelé entre-temps
            actuel = ImpressoPyConfig().get_token(url=url)
            if actuel and _restant_s(actuel) > RENOUVELER_AVANT_S:
                return actuel
        try:
            jeton = demander_jeton(url, compte[0], compte[1])
        except CompteRefuse as e:
            _echecs[url] = (str(e), time.time())
            return None
        ImpressoPyConfig().set_token(jeton, url)
        _echecs.pop(url, None)
        _renouvellements[url] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        return jeton


def forcer_renouvellement() -> bool:
    """Après un HTTP 401 : jeton neuf pour l'instance active. True si obtenu."""
    if os.getenv("IMPRESSO_TOKEN", "").strip():
        return False  # jeton imposé par variable : on n'y touche pas
    ok = _renouveler(api_url(), forcer=True) is not None
    if ok:
        reset_client()
    return ok


def etat_compte(nom: str) -> dict:
    """Résumé du renouvellement pour une instance (sans jamais le mot de passe)."""
    url = INSTANCES.get(nom, nom)
    c = compte_pour(nom)
    info = {"renouvellement": "automatique" if c else "manuel (setup_token.py)"}
    if c:
        info["compte"] = _masquer(c[0])
        info["compte_origine"] = c[2]
    else:
        info["coffre_disponible"] = description_coffre()
    if url in _renouvellements:
        info["dernier_jeton_obtenu"] = _renouvellements[url]
    if url in _echecs:
        info["derniere_erreur_compte"] = _echecs[url][0]
    return info


# --------------------------------------------------------------------------
# Jetons
# --------------------------------------------------------------------------

def _jeton_pour(url: str) -> tuple[str | None, str]:
    env = os.getenv("IMPRESSO_TOKEN", "").strip()
    if env:
        return env, "variable IMPRESSO_TOKEN"
    url = url.rstrip("/")
    # get_token() renvoie None si le jeton du fichier est expiré
    jeton = ImpressoPyConfig().get_token(url=url)
    if jeton and _restant_s(jeton) > RENOUVELER_AVANT_S:
        return jeton, "~/.impresso_py.yml"
    neuf = _renouveler(url)
    if neuf:
        return neuf, "~/.impresso_py.yml (renouvelé avec le compte)"
    return jeton, "~/.impresso_py.yml"


def lire_jeton() -> tuple[str | None, str]:
    """Retourne (jeton, origine) pour l'instance active. None si absent ou périmé."""
    return _jeton_pour(api_url())


def _payload(jeton: str | None) -> dict:
    if not jeton:
        return {}
    _, payload = get_jwt_status(jeton)
    return payload or {}


def utilisateur() -> str:
    """Identifiant du compte, tiré du jeton de l'instance active (champ 'sub').
    Chaîne vide si aucun jeton : le cache ne sert alors que les entrées
    sans propriétaire (antérieures à la v0.8) en mode local."""
    p = _payload(lire_jeton()[0])
    for champ in ("sub", "userId", "user_id", "id", "email"):
        if p.get(champ):
            return str(p[champ])
    return ""


# Plans d'abonnement Impresso (champ « groups » du jeton)
PLANS = {
    "plan-basic": "Basic",
    "plan-educational": "Student / Educational",
    "plan-researcher": "Academic / Researcher",
}


def plan_compte() -> dict:
    """Plan d'abonnement du compte, lu dans le jeton de l'instance active
    (champs 'groups' et 'isStaff' ajoutés par Impresso). Ne coûte aucun appel."""
    p = _payload(lire_jeton()[0])
    groupes = p.get("groups") or []
    plans = [g for g in groupes if str(g).startswith("plan-")]
    info = {"plan": plans[0] if plans else None,
            "plan_libelle": PLANS.get(plans[0], plans[0]) if plans else None}
    autres = [g for g in groupes if g not in plans]
    if autres:
        info["groupes"] = autres
    if p.get("isStaff"):
        info["equipe_impresso"] = True
    return info


# En-tête RateLimit (« limit=…, remaining=… ») : limite de DÉBIT par minute,
# prévue par l'API mais désactivée par défaut. Noté s'il apparaît un jour.
DERNIER_RATELIMIT: dict = {}


def noter_ratelimit(reponse) -> None:
    valeur = reponse.headers.get("RateLimit")
    if valeur:
        DERNIER_RATELIMIT.update(valeur=valeur, le=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


def _tester(url: str, jeton: str) -> int | str:
    """Code HTTP de GET /media-sources?limit=1 (200 = accès accordé)."""
    try:
        import httpx
        r = httpx.get(f"{url}/media-sources", params={"limit": 1},
                      headers={"Authorization": f"Bearer {jeton}"}, timeout=10)
        noter_ratelimit(r)
        return r.status_code
    except Exception as e:  # réseau, certificat…
        return f"{type(e).__name__}"


_acces: dict[tuple[str, str], tuple[bool, float]] = {}


def acces_verifie() -> bool:
    """Le compte a-t-il ACTUELLEMENT des droits sur l'instance active ?
    Jeton valide, puis test réel de l'API (résultat gardé 10 minutes).
    Un refus explicite (401/403) ferme l'accès ; une panne réseau ne le ferme
    pas (pour garder le cache utilisable hors ligne avec un jeton valide)."""
    url = api_url()
    jeton, _ = _jeton_pour(url)
    if not jeton or get_jwt_status(jeton)[0] != "valid":
        return False
    cle = (url, jeton)
    with _verrou:
        memo = _acces.get(cle)
        if memo and time.time() - memo[1] < AUTO_VALIDITE_S:
            return memo[0]
    code = _tester(url, jeton)
    ok = code not in (401, 403)
    with _verrou:
        _acces[cle] = (ok, time.time())
    return ok


def _resoudre_auto() -> str:
    """Instance au corpus le plus large dont le jeton est valide ET accepté."""
    global _auto
    with _verrou:
        if _auto and time.time() - _auto[1] < AUTO_VALIDITE_S:
            return _auto[0]
    choix = "production"
    for nom in ORDRE_AUTO:
        jeton, _ = _jeton_pour(INSTANCES[nom])
        if jeton and get_jwt_status(jeton)[0] == "valid" and _tester(INSTANCES[nom], jeton) == 200:
            choix = nom
            break
    with _verrou:
        _auto = (choix, time.time())
    return choix


def instances_accessibles(tester: bool = False) -> list[dict]:
    """État de chaque instance connue : jeton, expiration, et (tester=True)
    réponse réelle de l'API. 'accessible' n'est certain qu'avec tester=True."""
    sortie = []
    active = instance_courante()
    for nom, url in INSTANCES.items():
        jeton, origine = _jeton_pour(url)
        info = {"instance": nom, "url": url, "description": DESCRIPTIONS.get(nom),
                "active": nom == active, **etat_compte(nom)}
        if not jeton:
            info.update(jeton="absent ou expiré", accessible=False,
                        test_api="non testé (pas de jeton)",
                        page_jeton=token_page(url))
        else:
            statut, payload = get_jwt_status(jeton)
            info["jeton"] = statut
            if payload and payload.get("exp"):
                info["expire_le"] = dt.datetime.fromtimestamp(payload["exp"]).strftime("%Y-%m-%d %H:%M")
            if tester and statut == "valid":
                code = _tester(url, jeton)
                info["test_api"] = code
                info["accessible"] = code == 200
                if code in (401, 403):
                    info["remarque"] = "jeton valide mais refusé : compte sans droits sur cette instance"
            else:
                info["accessible"] = None if statut == "valid" else False
        sortie.append(info)
    return sortie


def etat_jeton() -> dict:
    """Diagnostic lisible : présence, validité, date d'expiration."""
    jeton, origine = lire_jeton()
    if not jeton:
        return {
            "jeton": "absent ou expiré",
            "origine_cherchee": origine,
            "solution": f"Lancer `python setup_token.py` (jeton à copier depuis {token_page()})",
        }
    statut, payload = get_jwt_status(jeton)
    info = {"jeton": statut, "origine": origine}
    if payload and payload.get("exp"):
        exp = dt.datetime.fromtimestamp(payload["exp"])
        info["expire_le"] = exp.strftime("%Y-%m-%d %H:%M")
        info["jours_restants"] = round((exp - dt.datetime.now()).total_seconds() / 86400, 1)
    return info


# --------------------------------------------------------------------------
# Client partagé
# --------------------------------------------------------------------------

_client: ImpressoClient | None = None
_client_cle: tuple[str, str] | None = None   # (url, jeton) du client courant


def get_client() -> ImpressoClient:
    """Client partagé, recréé automatiquement si l'instance ou le jeton change."""
    global _client, _client_cle
    url = api_url()
    jeton, origine = _jeton_pour(url)
    if not jeton:
        raise TokenManquant(
            f"Aucun jeton Impresso valide pour l'instance {nom_instance(url)} ({origine}). "
            f"Lancer `python setup_token.py` dans le dossier du serveur, "
            f"ou définir IMPRESSO_TOKEN. Page du jeton : {token_page(url)}"
        )
    statut, _ = get_jwt_status(jeton)
    if statut != "valid":
        raise TokenManquant(f"Jeton Impresso {statut} ({origine}). Relancer `python setup_token.py`.")
    if _client is None or _client_cle != (url, jeton):
        _client = ImpressoClient(api_url=url, api_bearer_token=jeton)
        # délai de lecture ramené de 300 s à 45 s : un appel bloqué échoue vite
        # et peut être réessayé, au lieu de figer le serveur
        try:
            import httpx
            _client._api_client = _client._api_client.with_timeout(
                httpx.Timeout(connect=15.0, read=45.0, write=10.0, pool=10.0)
            )
        except Exception:
            pass
        # v0.10 : lecture de l'en-tête RateLimit sur chaque réponse
        try:
            api = _client._api_client
            if getattr(api, "_client", None) is None:
                args = dict(getattr(api, "_httpx_args", {}) or {})
                hooks = dict(args.get("event_hooks") or {})
                hooks["response"] = [*hooks.get("response", []), noter_ratelimit]
                args["event_hooks"] = hooks
                api._httpx_args = args
        except Exception:
            pass
        _client_cle = (url, jeton)
    return _client


def reset_client() -> None:
    """Oublie le client partagé (coupure réseau, changement d'instance) : le
    prochain get_client() en recréera un neuf."""
    global _client, _client_cle
    _client = None
    _client_cle = None
