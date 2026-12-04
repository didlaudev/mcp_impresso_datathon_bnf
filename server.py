"""
Serveur MCP Impresso 1.2.0 — serveur MCP non officiel pour l'API publique Impresso

Auteur : Didier Lauret — Université Paris 8 Vincennes Saint-Denis, Laboratoire Paragraphe.
DR, Droits Réservés - Didier Lauret (Université Paris 8 Vincennes Saint-Denis, Laboratoire Paragraphe), 2026.
Licence : GNU AGPL v3 ou ultérieure (fichier LICENSE).

Interroge l'API publique Impresso (presse historique suisse, luxembourgeoise,
française…) via la bibliothèque officielle `impresso` (impresso-py, révision
épinglée dans requirements.txt). Instance : impresso-project.ch (production) ;
variable IMPRESSO_API_URL pour une autre instance.

Outils :
  impresso_status      état du serveur, du jeton, du quota et du cache
  impresso_search      recherche d'articles (plein texte + filtres)
  impresso_facet       comptages par journal, année, mois, langue, pays… (sans quota)
  impresso_passages    recherche + extraction des seuls passages utiles (en lot) ;
                       pour les numéros BnF non découpés, un « article » est
                       souvent une page entière
  impresso_entites_articles  entités citées dans un ensemble d'articles (cache)
  impresso_ner         reconnaissance d'entités sur un texte ou un passage
  impresso_similaires  recherche sémantique (embeddings) à partir d'un texte ou d'un passage
  impresso_article     texte complet d'un article par son identifiant
  impresso_journaux    liste des titres de presse disponibles
  impresso_entites     personnes et lieux reconnus dans le corpus (liens Wikidata)
  impresso_instance    instance utilisée, droits du compte, bascule à chaud
  impresso_depeches    propagation des dépêches : textes repris d'un journal à l'autre
  impresso_gallica     liens Gallica (ARK, visionneuse, image IIIF) d'une image ou d'une page BnF
  impresso_images      images de presse : légende, type (portrait, carte…), journal, date,
                       une, numéro ; répartitions ; liens Gallica (titres BnF)
  impresso_images_similaires  images proches d'une description, d'une image du corpus
                       ou d'une image personnelle (même sujet ou même apparence)

Prompts : recherche_presse, personne_dans_la_presse, revue_de_presse, iconographie
Ressources : impresso://guide, impresso://journaux, impresso://quota,
  impresso://cache, impresso://article/{identifiant}, impresso://exports,
  impresso://exports/{fichier}

Autres fonctions : graphies combinées en OU (paramètre `variantes`), cache
SQLite des textes (un article n'est lu qu'une fois sur le quota), nouvelle
tentative en cas de coupure réseau, export JSON + CSV (dossier exports/),
transport HTTP (MCP « streamable HTTP ») avec route GET /sante et clé d'accès
facultative. Historique des versions : CHANGELOG.md.

Lancement :
  python server.py                                 stdio (Claude Desktop, inchangé)
  python server.py --http                          HTTP sur http://127.0.0.1:8000/mcp
  python server.py --http --host 0.0.0.0 --port 8080
Variables équivalentes : MCP_TRANSPORT=http, MCP_HOST, MCP_PORT, MCP_PATH,
MCP_CLE (clé d'accès : en-tête « Authorization: Bearer <clé> »),
MCP_BUDGET_S (temps maximal d'un appel impresso_passages ou impresso_similaires,
défaut 40 s), MCP_DELAI_SEMANTIQUE_S (délai accordé à Impresso pour une
recherche sémantique en arrière-plan, défaut 180 s).
"""

from __future__ import annotations

import argparse
import contextlib
import contextvars
import ipaddress
import copy
import csv
import hmac
import os
import platform
import datetime as dt
import functools
import json
import re
import sqlite3
import sys
import threading
import time
import unicodedata
from concurrent.futures import Future, ThreadPoolExecutor, wait
from concurrent.futures import TimeoutError as DelaiDepasse  # ≠ TimeoutError sous Python 3.10
from pathlib import Path
from typing import Any, Literal

# Windows : utiliser le magasin de certificats du système (celui de Windows),
# qui contient les autorités racines ajoutées par un antivirus ou un proxy.
# Sans cela, Python ne connaît que la liste certifi et échoue avec
# « CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate ».
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:  # pip install truststore
    pass

from fastmcp import FastMCP
from impresso import AND, OR, DateRange, __version__ as impresso_version

from impresso_auth import (TokenManquant, api_url, etat_jeton, get_client, reset_client,
                           instance_courante, instances_accessibles, mode_demande,
                           origine_mode, set_instance, utilisateur, acces_verifie, MODES,
                           forcer_renouvellement, etat_compte, plan_compte,
                           DERNIER_RATELIMIT, noter_ratelimit, description_coffre)

# La bibliothèque réessaie seule jusqu'à 5 fois (429, 5xx) avec des pauses de
# 16 s : un appel pouvait rester bloqué plusieurs minutes. On raccourcit.
try:
    import impresso.util.retry as _retry
    _retry.MAX_RETRIES = 2
    _retry.MAX_ATTEMPTS = 3
    _retry.MAX_BACKOFF_SECONDS = 6.0
except Exception:
    pass


# La bibliothèque impresso-py (révision épinglée) refuse les valeurs d'énumération
# que l'API de production renvoie mais qu'elle ne connaît pas (ex. type de
# texte « page » : « 'page' is not a valid ContentItemTextEntretien »). On rend
# toutes ses énumérations tolérantes : une valeur inconnue est conservée telle
# quelle au lieu de faire échouer toute la réponse.
def _enums_tolerantes() -> int:
    import enum
    import impresso.api_client.models as _modeles

    def _missing_(cls, value):
        if not isinstance(value, str):
            return None
        membre = cls._value2member_map_.get(value)
        if membre is not None:
            return membre
        membre = str.__new__(cls, value)
        membre._name_ = value.upper()
        membre._value_ = value
        cls._value2member_map_[value] = membre
        return membre

    n = 0
    for obj in vars(_modeles).values():
        if (isinstance(obj, type) and issubclass(obj, enum.Enum)
                and issubclass(obj, str) and "_missing_" not in obj.__dict__):
            obj._missing_ = classmethod(_missing_)
            n += 1
    return n


try:
    ENUMS_TOLERANTES = _enums_tolerantes()
except Exception as _e:  # le serveur doit démarrer quoi qu'il arrive
    ENUMS_TOLERANTES = f"échec : {_e}"


# v1.0.01 — Le client généré d'impresso-py teste les réponses HTTP 422 avec
# HTTPStatus.UNPROCESSABLE_CONTENT, nom apparu dans Python 3.13. Sous Python
# 3.10 à 3.12, toute réponse 422 de l'API provoquait donc un AttributeError au
# lieu du message d'erreur d'Impresso. On crée l'alias vers l'ancien nom
# (UNPROCESSABLE_ENTITY, même code 422) s'il manque.
def _alias_http_422() -> str:
    from http import HTTPStatus
    if hasattr(HTTPStatus, "UNPROCESSABLE_CONTENT"):
        return "inutile (Python 3.13 ou plus récent)"
    setattr(HTTPStatus, "UNPROCESSABLE_CONTENT", HTTPStatus.UNPROCESSABLE_ENTITY)
    return "actif (alias UNPROCESSABLE_CONTENT -> UNPROCESSABLE_ENTITY)"


try:
    CORRECTIF_422 = _alias_http_422()
except Exception as _e:  # le serveur doit démarrer quoi qu'il arrive
    CORRECTIF_422 = f"échec : {_e}"

VERSION = "impresso-mcp 1.2.0 | 2026-12-04 | Windows / macOS / Linux | stdio + HTTP | entités, NER, similarité hybride, dépêches | images et images semblables | liens Gallica | cache par compte | jetons renouvelés automatiquement | quota estimé | HTTP local = stdio | prompts et ressources"
APP = "https://impresso-project.ch/app"
DEMARRE_LE = dt.datetime.now().isoformat(timespec="seconds")  # heure de lancement du processus
LIMITE_MAX = 50          # par appel : protège le quota mensuel (200 000 items)
LIMITE_PASSAGES = 500    # articles traités au maximum par impresso_passages (v1.0.16 : 100 → 500)
COMPACT_AUTO = 30        # au-delà de 30 articles, sortie compacte par défaut (v1.0.16)
TEXTE_MAX_DEFAUT = 8000  # caractères renvoyés par impresso_article
PARALLELE = 2            # téléchargements simultanés (au-delà, l'API peut limiter le débit : 429)
ESSAIS = 3               # tentatives en cas de coupure réseau
BUDGET_S = float(os.getenv("MCP_BUDGET_S", "40"))
                         # au-delà, on rend la main (le pont Claude coupe à 60 s) ;
                         # les téléchargements continuent en arrière-plan
TRANSPORT = "stdio"      # fixé au lancement (voir __main__)

DOSSIER = Path(__file__).resolve().parent
CACHE_DB = DOSSIER / "cache_impresso.sqlite"
EXPORTS = DOSSIER / "exports"

mcp = FastMCP("impresso")


# --------------------------------------------------------------------------
# Utilitaires : protection, nouvelles tentatives
# --------------------------------------------------------------------------

def protege(fn):
    """Redirige stdout vers stderr (stdout est réservé au protocole MCP)
    et transforme les erreurs en message lisible au lieu d'un plantage."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        # En HTTP, stdout ne transporte pas le protocole : pas de redirection
        # (redirect_stdout est global au processus et mal adapté aux threads).
        garde = contextlib.redirect_stdout(sys.stderr) if TRANSPORT == "stdio" else contextlib.nullcontext()
        with garde:
            try:
                return fn(*args, **kwargs)
            except TokenManquant as e:
                return {"erreur": "jeton", "message": str(e)}
            except Exception as e:  # erreurs API : 401, 429 (quota), 5xx…
                return {"erreur": type(e).__name__, "message": str(e)[:1000]}

    return wrapper


_ERREURS_RESEAU = {
    "RemoteProtocolError", "ConnectError", "ReadError", "WriteError",
    "ReadTimeout", "ConnectTimeout", "PoolTimeout", "ProtocolError",
}


def _statut_http(e: Exception) -> int | None:
    """Code HTTP d'une erreur de l'API (bibliothèque impresso ou httpx)."""
    for attr in ("status", "status_code"):
        v = getattr(e, attr, None)
        if isinstance(v, int):
            return v
    reponse = getattr(e, "response", None)
    if reponse is not None and isinstance(getattr(reponse, "status_code", None), int):
        return reponse.status_code
    m = re.search(r"status[=:\s]+(\d{3})\b", str(e))
    return int(m.group(1)) if m else None


def _appel(fn, *args, reessayer_delai: bool = True, **kwargs):
    """Appelle l'API ; en cas de coupure réseau, recrée le client et réessaie.
    v0.9 : un HTTP 401 (jeton révoqué ou expiré entre-temps) déclenche UNE
    demande de jeton neuf avec le compte enregistré, puis un seul réessai :
    des identifiants faux échouent donc vite, sans boucler."""
    deja_renouvele = False
    essai = 0
    while True:
        try:
            return fn(get_client(), *args, **kwargs)
        except Exception as e:
            if _statut_http(e) == 401 and not deja_renouvele:
                deja_renouvele = True
                if forcer_renouvellement():
                    continue
                raise
            essai += 1
            if type(e).__name__ not in _ERREURS_RESEAU or essai >= ESSAIS:
                raise
            # v1.0.03 : un délai de lecture dépassé sur une requête longue (recherche
            # sémantique) n'est pas une coupure réseau : la réessayer refait le même
            # calcul coûteux chez Impresso.
            if not reessayer_delai and type(e).__name__ == "ReadTimeout":
                raise
            reset_client()
            time.sleep(0.5 * essai)


# --------------------------------------------------------------------------
# Client de la requête : local (même machine) ou distant (v0.12)
# --------------------------------------------------------------------------
#
# Un client HTTP qui tourne SUR LA MÊME MACHINE que le serveur (MCP Inspector
# sur http://127.0.0.1:6274, relais mcp-remote, scripts de test…) est traité
# exactement comme Claude Desktop en stdio : même compte Impresso, même jeton
# renouvelé automatiquement, même cache, même compteur de quota.
#
# « Local » = adresse de la connexion en boucle locale (127.0.0.1, ::1) ou dans
# MCP_CLIENTS_LOCAUX, ET en-tête Origin absent ou lui-même local (une page web
# ouverte dans le navigateur ne peut donc pas se faire passer pour un client
# local : protection contre le « DNS rebinding »).
#
# Clients DISTANTS : MCP_CLIENTS_DISTANTS
#   refuser        (défaut) : outils Impresso refusés, impresso_status répond ;
#   compte_serveur : ils utilisent le compte du serveur (à réserver à un usage
#                    personnel : quota et droits sont ceux de ce compte).
# Un jeton Impresso propre à chaque client distant viendra à l'étape suivante.

CLIENT: contextvars.ContextVar[dict | None] = contextvars.ContextVar("client_mcp", default=None)
POLITIQUE_DISTANTS = (os.getenv("MCP_CLIENTS_DISTANTS") or "refuser").strip().lower()
_HOTES_LOCAUX = {"localhost", "127.0.0.1", "::1", "[::1]"}


def _reseaux_locaux() -> list:
    reseaux = [ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128")]
    for brut in (os.getenv("MCP_CLIENTS_LOCAUX") or "").split(","):
        brut = brut.strip()
        if brut:
            try:
                reseaux.append(ipaddress.ip_network(brut, strict=False))
            except ValueError:
                print(f"MCP_CLIENTS_LOCAUX : valeur ignorée « {brut} »", file=sys.stderr)
    return reseaux


RESEAUX_LOCAUX = _reseaux_locaux()


def _adresse_locale(adresse: str | None) -> bool:
    if not adresse:
        return False
    try:
        ip = ipaddress.ip_address(adresse.split("%")[0])
    except ValueError:
        return adresse in _HOTES_LOCAUX
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return any(ip in r for r in RESEAUX_LOCAUX)


def _origine_locale(origine: str | None) -> bool:
    if not origine or origine == "null":
        return True  # client hors navigateur (script, relais, proxy de l'inspecteur)
    from urllib.parse import urlparse
    hote = (urlparse(origine).hostname or "").lower()
    return hote in _HOTES_LOCAUX or _adresse_locale(hote)


def _decrire_client() -> dict:
    """Client de la requête en cours (appelé dans la boucle MCP, avant le thread)."""
    if TRANSPORT == "stdio":
        return {"transport": "stdio", "local": True}
    try:
        from fastmcp.server.dependencies import get_http_request
        req = get_http_request()
    except Exception:
        return {"transport": "http", "local": False, "raison": "requête HTTP introuvable"}
    adresse = req.client.host if req.client else None
    origine = req.headers.get("origin")
    local = _adresse_locale(adresse) and _origine_locale(origine)
    info = {"transport": "http", "local": local, "adresse": adresse}
    if origine:
        info["origine"] = origine
    if not local:
        info["raison"] = ("origine non locale" if _adresse_locale(adresse) else "adresse non locale")
    return info


def _client() -> dict:
    """Client courant ; à défaut de contexte : local en stdio, distant en HTTP."""
    return CLIENT.get() or {"transport": TRANSPORT, "local": TRANSPORT == "stdio"}


def _client_local() -> bool:
    return bool(_client().get("local"))


# --------------------------------------------------------------------------
# Cache local des articles (SQLite)
# --------------------------------------------------------------------------

_cache_lock = threading.Lock()
_cache_conn: sqlite3.Connection | None = None


# Cache : chaque entrée est étiquetée par l'INSTANCE d'origine
# (production, ou URL d'une autre instance) et, pour les articles, par l'UTILISATEUR (champ 'sub' du
# jeton). Règle de lecture : un article n'est servi que s'il vient de
# l'instance active ET appartient à l'utilisateur courant. Les entrées sans
# propriétaire (antérieures à la v0.8, utilisateur '') ne sont servies qu'en
# mode local (stdio), jamais par le serveur HTTP partagé.
# Rien n'est supprimé : les articles d'une autre instance restent en base,
# invisibles, et redeviennent utilisables si l'on rebascule sur cette instance.


def _colonnes(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _migrer_cache(conn: sqlite3.Connection) -> None:
    """Passage du schéma v0.7 (clé = id) au schéma v0.8 (clé = id + instance
    + utilisateur). Les entrées existantes sont attribuées à la production."""
    regle = "'production'"
    migre = False
    if "instance" not in _colonnes(conn, "articles"):
        migre = True
        conn.executescript(f"""
            CREATE TABLE articles_v08 (
                id TEXT NOT NULL, instance TEXT NOT NULL, utilisateur TEXT NOT NULL DEFAULT '',
                data TEXT NOT NULL, ajoute_le TEXT NOT NULL,
                PRIMARY KEY (id, instance, utilisateur));
            INSERT INTO articles_v08 (id, instance, utilisateur, data, ajoute_le)
                SELECT id, {regle}, '', data, ajoute_le FROM articles;
            DROP TABLE articles;
            ALTER TABLE articles_v08 RENAME TO articles;
        """)
    if "instance" not in _colonnes(conn, "calculs"):
        migre = True
        conn.executescript(f"""
            CREATE TABLE calculs_v08 (
                cle TEXT NOT NULL, instance TEXT NOT NULL,
                data TEXT NOT NULL, ajoute_le TEXT NOT NULL,
                PRIMARY KEY (cle, instance));
            INSERT INTO calculs_v08 (cle, instance, data, ajoute_le)
                SELECT cle, {regle}, data, ajoute_le FROM calculs;
            DROP TABLE calculs;
            ALTER TABLE calculs_v08 RENAME TO calculs;
        """)
    conn.commit()
    if migre:
        conn.execute("VACUUM")  # récupère la place des anciennes tables


def _cache() -> sqlite3.Connection:
    global _cache_conn
    if _cache_conn is None:
        conn = sqlite3.connect(CACHE_DB, check_same_thread=False)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS articles (id TEXT NOT NULL, instance TEXT NOT NULL, "
            "utilisateur TEXT NOT NULL DEFAULT '', data TEXT NOT NULL, ajoute_le TEXT NOT NULL, "
            "PRIMARY KEY (id, instance, utilisateur))"
        )
        # résultats de calculs API (NER, embeddings, Wikidata) : clé = empreinte de la demande
        conn.execute(
            "CREATE TABLE IF NOT EXISTS calculs (cle TEXT NOT NULL, instance TEXT NOT NULL, "
            "data TEXT NOT NULL, ajoute_le TEXT NOT NULL, PRIMARY KEY (cle, instance))"
        )
        _migrer_cache(conn)
        _creer_journal_lectures(conn)
        _cache_conn = conn
    return _cache_conn


# --------------------------------------------------------------------------
# Quota : journal local des lectures de texte (v0.10)
# --------------------------------------------------------------------------
#
# Impresso compte 200 000 DOCUMENTS DISTINCTS par compte et par fenêtre de
# 30 jours ; la fenêtre s'ouvre à la première lecture et, à son terme, la
# suivante s'ouvre à la lecture d'après (quotaChecker de impresso-middle-layer).
# Seule la lecture du texte intégral compte (content-items/<id>, y compris avec
# les embeddings) ; recherches, facettes, entités, NER, embeddings de texte
# libre et liste des journaux ne comptent pas. Une relecture dans la fenêtre ne
# compte pas. Au-delà du quota, les NOUVEAUX articles reviennent sans texte.
#
# L'API ne donne pas le compteur : on l'ESTIME en notant chaque texte obtenu de
# l'API par ce serveur. C'est un MINIMUM : les lectures faites avec le même
# compte sur le site Impresso ou dans un notebook ne passent pas par ici.

QUOTA_LIMITE = int(os.getenv("IMPRESSO_QUOTA", "200000"))
QUOTA_FENETRE_J = int(os.getenv("IMPRESSO_QUOTA_JOURS", "30"))


def _creer_journal_lectures(conn: sqlite3.Connection) -> None:
    existait = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lectures'").fetchone()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS lectures (instance TEXT NOT NULL, utilisateur TEXT NOT NULL, "
        "id TEXT NOT NULL, horodatage TEXT NOT NULL)")
    conn.execute("CREATE INDEX IF NOT EXISTS lectures_compte ON lectures (instance, utilisateur, horodatage)")
    if not existait:
        # amorçage : chaque article du cache a été lu une fois depuis l'API
        conn.execute("INSERT INTO lectures (instance, utilisateur, id, horodatage) "
                     "SELECT instance, utilisateur, id, ajoute_le FROM articles")
    conn.commit()


def _noter_lecture(item_id: str, instance: str, proprietaire: str) -> None:
    try:
        with _cache_lock:
            _cache().execute("INSERT INTO lectures (instance, utilisateur, id, horodatage) VALUES (?, ?, ?, ?)",
                             (instance, proprietaire, item_id, _maintenant()))
            _cache().commit()
    except Exception as e:  # le journal ne doit jamais bloquer une lecture
        print(f"journal des lectures : {e}", file=sys.stderr)


def _estimation_quota(instance: str | None = None, proprietaire: str | None = None) -> dict:
    """Fenêtre courante et nombre de documents distincts lus (estimation)."""
    instance = instance or instance_courante()
    u = utilisateur() if proprietaire is None else proprietaire
    comptes = [u] + ([""] if _client_local() and u != "" else [])
    marques = ",".join("?" * len(comptes))
    with _cache_lock:
        rows = _cache().execute(
            f"SELECT id, horodatage FROM lectures WHERE instance = ? AND utilisateur IN ({marques}) "
            "ORDER BY horodatage", (instance, *comptes)).fetchall()
    duree = dt.timedelta(days=QUOTA_FENETRE_J)
    maintenant = dt.datetime.now()
    debut = None
    for _, h in rows:  # même logique que le serveur : fenêtres successives
        t = dt.datetime.fromisoformat(h)
        if debut is None or t >= debut + duree:
            debut = t
    if debut is None or maintenant >= debut + duree:
        return {"documents_lus": 0, "limite": QUOTA_LIMITE, "pourcentage": 0.0,
                "fenetre": "aucune fenêtre ouverte (la prochaine lecture en ouvrira une)",
                "remarque": "estimation minimale : les lectures faites ailleurs avec le même compte "
                            "(site Impresso, notebooks) ne sont pas comptées"}
    lus = {i for i, h in rows if dt.datetime.fromisoformat(h) >= debut}
    fin = debut + duree
    return {"documents_lus": len(lus), "limite": QUOTA_LIMITE,
            "pourcentage": round(100 * len(lus) / QUOTA_LIMITE, 3),
            "fenetre_debut": debut.strftime("%Y-%m-%d %H:%M"),
            "fenetre_fin": fin.strftime("%Y-%m-%d %H:%M"),
            "jours_restants": round((fin - maintenant).total_seconds() / 86400, 1),
            "remarque": "estimation minimale : les lectures faites ailleurs avec le même compte "
                        "(site Impresso, notebooks) ne sont pas comptées"}


def _maintenant() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _calcul_lire(cle: str):
    with _cache_lock:
        row = _cache().execute("SELECT data FROM calculs WHERE cle = ? AND instance = ?",
                               (cle, instance_courante())).fetchone()
    return json.loads(row[0]) if row else None


def _calcul_ecrire(cle: str, data, instance: str | None = None) -> None:
    with _cache_lock:
        _cache().execute(
            "INSERT OR REPLACE INTO calculs (cle, instance, data, ajoute_le) VALUES (?, ?, ?, ?)",
            (cle, instance or instance_courante(), json.dumps(data, ensure_ascii=False), _maintenant()),
        )
        _cache().commit()


def _cle(*parties: str) -> str:
    import hashlib
    return hashlib.sha256("\x1f".join(parties).encode("utf-8")).hexdigest()


def _proprietaires_admis() -> tuple[str, ...]:
    """Utilisateurs dont les entrées peuvent être servies à l'utilisateur courant."""
    if not acces_verifie():  # pas de droits actuels sur l'instance : rien
        return ()
    u = utilisateur()
    admis = [u] if u else []
    if _client_local():  # poste local (stdio ou HTTP local) : entrées antérieures à la v0.8
        admis.append("")
    return tuple(dict.fromkeys(admis))


def _cache_lire(item_id: str) -> dict | None:
    admis = _proprietaires_admis()
    if not admis:
        return None
    marques = ",".join("?" * len(admis))
    with _cache_lock:
        row = _cache().execute(
            f"SELECT data FROM articles WHERE id = ? AND instance = ? AND utilisateur IN ({marques}) "
            "ORDER BY ajoute_le DESC LIMIT 1",
            (item_id, instance_courante(), *admis)).fetchone()
    return json.loads(row[0]) if row else None


def _cache_ailleurs(item_id: str) -> list[str]:
    """Instances (autres que l'active) pour lesquelles une copie est en cache.
    Sert uniquement à l'information : ces copies ne sont jamais servies."""
    with _cache_lock:
        rows = _cache().execute(
            "SELECT DISTINCT instance FROM articles WHERE id = ? AND instance != ?",
            (item_id, instance_courante())).fetchall()
    return [r[0] for r in rows]


def _cache_ecrire(item_id: str, data: dict, instance: str | None = None,
                  proprietaire: str | None = None) -> None:
    with _cache_lock:
        _cache().execute(
            "INSERT OR REPLACE INTO articles (id, instance, utilisateur, data, ajoute_le) "
            "VALUES (?, ?, ?, ?, ?)",
            (item_id, instance or instance_courante(),
             utilisateur() if proprietaire is None else proprietaire,
             json.dumps(data, ensure_ascii=False), _maintenant()),
        )
        _cache().commit()


def _reserves(ids: list[str]) -> list[dict]:
    """Pour les articles non servis : copies existant pour une autre instance."""
    out = []
    for i in ids:
        autres = _cache_ailleurs(i)
        if autres:
            out.append({"id": i, "en_cache_pour": autres})
    return out


def _cache_stats(verifier: bool = True) -> dict:
    try:
        with _cache_lock:
            par_inst = dict(_cache().execute(
                "SELECT instance, COUNT(DISTINCT id) FROM articles GROUP BY instance").fetchall())
            k = dict(_cache().execute(
                "SELECT instance, COUNT(*) FROM calculs GROUP BY instance").fetchall())
        taille = CACHE_DB.stat().st_size if CACHE_DB.exists() else 0
        active = instance_courante()
        return {"articles_en_cache": sum(par_inst.values()),
                "articles_par_instance": par_inst,
                "articles_utilisables_ici": (par_inst.get(active, 0)
                                             if not verifier or acces_verifie() else 0),
                "calculs_par_instance": k,
                "taille_cache_mo": round(taille / 1e6, 1)}
    except Exception as e:
        return {"cache": f"indisponible ({e})"}


class TexteNonFourni(RuntimeError):
    """L'API a renvoyé l'article sans son texte (droits insuffisants)."""

    def __init__(self, item_id: str, d: dict):
        acces = d.get("access") or {}
        meta = d.get("meta") or {}
        self.item_id = item_id
        try:
            q = _estimation_quota()
        except Exception:
            q = {"pourcentage": 0}
        plan = (plan_compte().get("plan_libelle") or "inconnu")
        if q.get("pourcentage", 0) >= 95:
            cause = (f"QUOTA PROBABLEMENT ATTEINT : environ {q['documents_lus']} documents lus sur "
                     f"{q['limite']} dans la fenêtre ouverte le {q.get('fenetre_debut')} (fin le "
                     f"{q.get('fenetre_fin')}). Les articles déjà lus restent accessibles")
        else:
            cause = (f"droits du compte (plan {plan}) insuffisants pour ce document (statut : "
                     f"{acces.get('copyrightLabel') or acces.get('copyright') or 'inconnu'})")
        super().__init__(
            f"Texte de {item_id} non fourni par l'API ({instance_courante()}) : {cause}. "
            f"Article non mis en cache. Les extraits de la recherche et le fac-similé restent "
            f"consultables : {APP}/issue/{d.get('issueId') or item_id.rsplit('-i', 1)[0]}/view?articleId="
            f"{item_id.rsplit('-', 1)[-1]}"
            + (f" ({meta.get('mediaTitle')}, {str(meta.get('date'))[:10]})" if meta.get('mediaTitle') else ""))


def _texte_retenu(d: dict) -> bool:
    """Vrai si l'article est revenu sans texte : contenu absent ou null.
    (Une chaîne vide reste un texte vide légitime.)"""
    return (d.get("text") or {}).get("content") is None


def _article_brut(item_id: str) -> tuple[dict, bool]:
    """Article complet (dict API). Renvoie (données, venait_du_cache)."""
    d = _cache_lire(item_id)
    if d is not None:
        return d, True
    # étiquettes figées AVANT l'appel : une bascule d'instance pendant le
    # téléchargement ne doit pas ranger l'article sous la mauvaise instance
    inst, proprio = instance_courante(), utilisateur()
    try:
        d = _appel(lambda c: c.content_items.get(item_id).raw)
    except Exception as e:
        autres = _cache_ailleurs(item_id)
        if autres:
            raise RuntimeError(
                f"{type(e).__name__}: {str(e)[:300]} | Une copie de cet article existe en "
                f"cache pour l'instance {', '.join(autres)}, mais elle n'est pas servie : "
                f"l'instance active ({inst}) ne la fournit pas avec vos droits actuels."
            ) from e
        raise
    if _texte_retenu(d):
        # Article que le compte n'a pas le droit de lire : l'API le renvoie
        # avec un texte vide (caviardé). On ne le met PAS en cache : sinon il
        # resterait vide même après une évolution des droits.
        raise TexteNonFourni(item_id, d)
    _cache_ecrire(item_id, d, instance=inst, proprietaire=proprio)
    _noter_lecture(item_id, inst, proprio)
    return d, False


# Pool permanent : un téléchargement lancé continue même si l'outil a déjà
# rendu la main ; le résultat atterrit dans le cache pour l'appel suivant.
_pool = ThreadPoolExecutor(max_workers=PARALLELE, thread_name_prefix="impresso")
_en_cours: dict[str, Future] = {}
_en_cours_lock = threading.RLock()  # v1.0.04 : réentrant (add_done_callback peut rappeler tout de suite)


def _telecharger(item_id: str) -> Future:
    """Future partagée par id : jamais deux téléchargements du même article."""
    with _en_cours_lock:
        f = _en_cours.get(item_id)
        if f is None or (f.done() and f.exception() is not None):
            f = _pool.submit(contextvars.copy_context().run, _article_brut, item_id)
            _en_cours[item_id] = f
            f.add_done_callback(lambda _f, i=item_id: _oublier(i, _f))
        return f


def _oublier(item_id: str, f: Future) -> None:
    if f.exception() is None:  # réussi : il est en cache, on libère
        with _en_cours_lock:
            if _en_cours.get(item_id) is f:
                del _en_cours[item_id]


def _nb_en_cours() -> int:
    with _en_cours_lock:
        return sum(1 for f in _en_cours.values() if not f.done())


# v1.0.02 — Recherches sémantiques en arrière-plan. Une recherche par
# embedding peut durer 25 à 60 s chez Impresso, et le lien Claude Desktop
# coupe à 60 s. Elle tourne donc dans un pool à part (pour ne pas bloquer les
# téléchargements d'articles) ; l'outil rend la main après BUDGET_S. La
# recherche continue, son résultat est mis en cache, et l'appel suivant avec
# les mêmes paramètres le sert aussitôt.
_pool_semantique = ThreadPoolExecutor(max_workers=2, thread_name_prefix="impresso-sem")
_sem_en_cours: dict[str, tuple[Future, float]] = {}
_sem_lock = threading.RLock()  # v1.0.04 : réentrant (add_done_callback peut rappeler tout de suite)


DELAI_SEMANTIQUE_S = float(os.getenv("MCP_DELAI_SEMANTIQUE_S", "180"))


class RechercheTropLongue(Exception):
    """Impresso n'a pas répondu à temps à une recherche sémantique. (Pas un
    TimeoutError : sous Python 3.11+, c'est aussi l'exception de
    Future.result(timeout=…), qui signifie « encore en cours ».)"""


def _client_lent(c):
    """Vue du client Impresso avec un délai de lecture long (recherches
    sémantiques). attrs.evolve crée un client HTTP neuf : le délai de 45 s des
    autres appels n'est pas modifié (with_timeout, lui, modifierait le client
    partagé)."""
    import attrs
    import httpx
    from impresso.client_base import ImpressoApiResourcesBase
    api = attrs.evolve(c._api_client, timeout=httpx.Timeout(
        connect=15.0, read=DELAI_SEMANTIQUE_S, write=10.0, pool=10.0))
    return ImpressoApiResourcesBase(api)


def _recherche_semantique(cle: str, appel, comptage=None, calcul=None) -> tuple[Future, float]:
    """Future partagée par clé : jamais deux fois la même recherche en parallèle.
    `comptage` (mode hybride) : recherche par mots-clés seule, pour connaître
    la taille du sous-ensemble ; s'il est vide, la recherche par le sens est
    évitée. Renvoie (future, heure de lancement)."""
    def tache():
        t = time.time()
        if calcul is not None:  # v1.0.05 : mode hybride calculé par le serveur
            data = {**calcul(), "duree_recherche_s": round(time.time() - t, 1), "le": _maintenant()}
            _calcul_ecrire(cle, data)
            return data
        sous_ensemble = None
        if comptage is not None:
            sous_ensemble = _appel(lambda c: comptage(c)).total
            if not sous_ensemble:
                data = {"data": [], "total": 0, "sous_ensemble": 0,
                        "duree_recherche_s": round(time.time() - t, 1), "le": _maintenant()}
                _calcul_ecrire(cle, data)
                return data
        try:
            res = _appel(lambda c: appel(_client_lent(c)), reessayer_delai=False)
        except Exception as e:
            if type(e).__name__ == "ReadTimeout":
                raise RechercheTropLongue(
                    f"Impresso n'a pas répondu en {DELAI_SEMANTIQUE_S:.0f} s à cette recherche "
                    "sémantique. Ajouter un filtre (date_debut / date_fin, journal_id, langue) "
                    "pour réduire le corpus, ou diminuer `candidats`.") from e
            raise
        data = {"data": res.raw.get("data", []), "total": res.total,
                "sous_ensemble": sous_ensemble,
                "duree_recherche_s": round(time.time() - t, 1), "le": _maintenant()}
        _calcul_ecrire(cle, data)
        return data

    with _sem_lock:
        f, debut = _sem_en_cours.get(cle, (None, 0.0))
        if f is None or (f.done() and f.exception() is not None):
            debut = time.time()
            f = _pool_semantique.submit(contextvars.copy_context().run, tache)
            _sem_en_cours[cle] = (f, debut)
            f.add_done_callback(lambda _f, k=cle: _sem_oublier(k, _f))
        return f, debut


HYBRIDE_PAGE = 50       # articles par page de recherche par mots-clés
HYBRIDE_MAX = 1000      # articles classés au plus en mode hybride


def _vecteurs_gte(obj, profondeur: int = 0) -> list[str]:
    """Embeddings textuels (« gte-768:… ») trouvés dans un résultat de recherche,
    quel que soit le nom du champ qui les porte."""
    if isinstance(obj, str):
        return [obj] if obj.startswith("gte-") and ":" in obj else []
    if profondeur > 3:
        return []
    if isinstance(obj, dict):
        return [v for x in obj.values() for v in _vecteurs_gte(x, profondeur + 1)]
    if isinstance(obj, list):
        return [v for x in obj for v in _vecteurs_gte(x, profondeur + 1)]
    return []


def _sans_vecteurs(obj, profondeur: int = 0):
    """Copie d'un résultat sans ses embeddings (pour le cache)."""
    if profondeur > 3:
        return obj
    if isinstance(obj, dict):
        return {k: _sans_vecteurs(v, profondeur + 1) for k, v in obj.items() if not _vecteurs_gte(v)}
    return obj


def _cosinus(a: list[float], b: list[float]) -> float | None:
    if not a or len(a) != len(b):
        return None
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else None


PASSAGE_SEUIL_MOTS = 500   # article « long » : au moins 500 mots (contentLength)
PASSAGE_ARTICLES_MAX = 200  # articles longs réévalués par passage, au plus (v1.0.14 : 50 → 200)
PASSAGE_CONTEXTE = 400     # caractères autour du mot pour le passage encodé
PASSAGE_PAR_ARTICLE = 2    # passages encodés par article, au plus
PASSAGE_DUREE_MAX = 600    # secondes au plus pour cette étape (arrière-plan)
PASSAGE_PARALLELE = 3      # encodages simultanés chez Impresso
PASSAGE_EXTRAIT = 400      # caractères de meilleur_passage affichés, centrés sur le mot


def _extrait_centre(texte: str, motif: re.Pattern, n: int) -> str:
    """Extrait de n caractères centré sur la première occurrence du mot (v1.0.14)."""
    texte = texte.strip("…").strip()
    m = motif.search(_normalise(texte))
    if len(texte) <= n:
        return texte
    centre = m.start() if m else 0
    g = max(0, min(centre - n // 2, len(texte) - n))
    if g > 0:
        g = texte.find(" ", g) + 1 or g
    fin = min(len(texte), g + n)
    if fin < len(texte):
        fin = texte.rfind(" ", g, fin) if texte.rfind(" ", g, fin) > centre else fin
    return ("…" if g > 0 else "") + texte[g:fin].strip() + ("…" if fin < len(texte) else "")


def _reclasser_par_passage(classes: list[dict], vq: list[float], a_surligner: list[str],
                           seuil: int, nb_max: int) -> dict:
    """v1.0.12 — Classement par passage des articles longs. Un article long n'a
    qu'un vecteur pour tous ses sujets : celui qui traite du thème en un
    paragraphe descend dans le classement. Pour les articles longs (qui ONT un
    embedding chez Impresso), on encode les passages autour du mot cherché
    (tools.embed_text, même espace gte-768) et l'on garde le meilleur cosinus :
    score = max(cosinus de l'article, cosinus du meilleur passage)."""
    from impresso.util.embeddings import embedding_to_vector
    t0 = time.time()
    longs = [d for d in classes if ((d.get("text") or {}).get("contentLength") or 0) >= seuil]
    choisis = longs[:nb_max]
    motif = _motif(a_surligner)
    futures = {d["id"]: _telecharger(d["id"]) for d in choisis if d.get("id")}
    wait(list(futures.values()), timeout=PASSAGE_DUREE_MAX)
    lus, traites, sans_passage, erreurs = 0, 0, 0, 0
    a_encoder: list[tuple[dict, str]] = []   # (article, passage)
    for d in choisis:
        f = futures.get(d.get("id"))
        if f is None or not f.done() or f.exception() is not None:
            erreurs += 1
            continue
        brut, du_cache = f.result()
        lus += 0 if du_cache else 1
        texte = (brut.get("text") or {}).get("content") or ""
        _, passages = _passages(texte, motif, PASSAGE_CONTEXTE, PASSAGE_PAR_ARTICLE)
        if not passages:
            sans_passage += 1
            continue
        a_encoder += [(d, ps["passage"]) for ps in passages]

    def cosinus_passage(texte_passage: str):
        if time.time() - t0 > PASSAGE_DUREE_MAX:
            return None
        try:
            e, _ = _embedding_texte(texte_passage.strip("…")[:EMB_MAX])
            return _cosinus(vq, embedding_to_vector(e))
        except Exception:
            return None

    # v1.0.14 : encodages en parallèle (PASSAGE_PARALLELE à la fois)
    with ThreadPoolExecutor(max_workers=PASSAGE_PARALLELE, thread_name_prefix="impresso-pass") as ex:
        cosinus = list(ex.map(lambda x: contextvars.copy_context().run(cosinus_passage, x[1]), a_encoder))
    meilleurs: dict[str, tuple[float, str]] = {}
    for (d, texte_passage), cos in zip(a_encoder, cosinus):
        if cos is not None and (d["id"] not in meilleurs or cos > meilleurs[d["id"]][0]):
            meilleurs[d["id"]] = (cos, texte_passage)
    avec_passages = {d["id"] for d, _ in a_encoder}
    for d in choisis:
        if d.get("id") not in meilleurs:
            if d.get("id") in avec_passages:
                erreurs += 1
            continue
        cos, extrait = meilleurs[d["id"]]
        traites += 1
        d["cosinus_article"] = d["cosinus"]
        d["cosinus_passage"] = round(cos, 4)
        d["meilleur_passage"] = _extrait_centre(extrait, motif, PASSAGE_EXTRAIT)
        d["cosinus"] = max(d["cosinus"], d["cosinus_passage"])
    classes.sort(key=lambda d: -d["cosinus"])
    return {"articles_longs": len(longs), "reevalues": traites, "sans_passage_trouve": sans_passage,
            "non_traites": erreurs + max(0, len(longs) - len(choisis)),
            "articles_lus": lus, "seuil_mots": seuil, "duree_s": round(time.time() - t0, 1)}


def _classement_hybride(emb: str, mots, filtres: dict, a_surligner: list[str] | None = None,
                        par_passage: bool = False, seuil: int = PASSAGE_SEUIL_MOTS,
                        nb_max: int = PASSAGE_ARTICLES_MAX) -> dict:
    """v1.0.05 — Mode hybride exact : tous les articles qui contiennent les mots
    (recherche par mots-clés, avec leurs embeddings), classés par le serveur
    selon le vrai cosinus avec la requête. (Le couple term + embedding chez
    Impresso ne fait que croiser les K plus proches voisins avec les mots.)"""
    from impresso.util.embeddings import embedding_to_vector
    modele = emb.split(":", 1)[0]
    vq = embedding_to_vector(emb)
    classes, sans, total, offset, vus = [], [], None, 0, set()
    while offset < HYBRIDE_MAX:
        r = _appel(lambda c, o=offset: c.search.find(
            term=mots, include_embeddings=True, order_by="id",  # ordre stable (unique)
            limit=HYBRIDE_PAGE, offset=o, **filtres))
        if total is None:
            total = r.total or 0
        page = r.raw.get("data", [])
        for d in page:
            if d.get("id") in vus:  # sécurité : la pagination peut répéter un article
                continue
            vus.add(d.get("id"))
            vs = [v for v in _vecteurs_gte(d) if v.split(":", 1)[0] == modele]
            cos = _cosinus(vq, embedding_to_vector(vs[0])) if vs else None
            propre = _sans_vecteurs(d)
            if cos is None:
                sans.append(propre)
            else:
                propre["cosinus"] = round(cos, 4)
                classes.append(propre)
        offset += len(page)
        if not page or offset >= total:
            break
    classes.sort(key=lambda d: -d["cosinus"])
    passage = _reclasser_par_passage(classes, vq, a_surligner or [], seuil, nb_max) \
        if par_passage and a_surligner else None
    return {"data": classes, "total": total or 0, "sous_ensemble": total or 0,
            "examines": len(vus), "sans_embedding": sans[:200], "nb_sans_embedding": len(sans),
            "par_passage": passage}


def _sem_oublier(cle: str, f: Future) -> None:
    if f.exception() is None:  # réussi : en cache
        with _sem_lock:
            if _sem_en_cours.get(cle, (None,))[0] is f:
                del _sem_en_cours[cle]


def _nb_semantiques_en_cours() -> int:
    with _sem_lock:
        return sum(1 for f, _ in _sem_en_cours.values() if not f.done())


# --------------------------------------------------------------------------
# Construction des requêtes
# --------------------------------------------------------------------------

def _liste(valeur: str | list[str] | None, mode: Literal["OR", "AND"] = "OR"):
    """'GDL' -> 'GDL' ; ['GDL','JDG'] -> OR('GDL','JDG') ; 'GDL, JDG' idem."""
    if valeur is None or valeur == "" or valeur == []:
        return None
    if isinstance(valeur, str):
        valeur = [v.strip() for v in valeur.split(",") if v.strip()]
    if len(valeur) == 1:
        return valeur[0]
    return AND(*valeur) if mode == "AND" else OR(*valeur)


def _variantes(term: str | None, variantes: str | list[str] | None) -> list[str]:
    """Liste dédoublonnée : terme principal + graphies alternatives."""
    vus, out = set(), []
    extra = variantes.split(",") if isinstance(variantes, str) else (variantes or [])
    for t in [term, *extra]:
        t = (t or "").strip()
        if t and t.lower() not in vus:
            vus.add(t.lower())
            out.append(t)
    return out


def _terme(term: str | None, tous_les_mots: bool, variantes: str | list[str] | None = None):
    """Avec tous_les_mots=True, 'grippe espagnole' -> AND('grippe','espagnole').
    Avec des variantes, toutes les graphies sont combinées en OU."""
    termes = _variantes(term, variantes)
    if not termes:
        return None
    if len(termes) > 1:
        return OR(*termes)
    t = termes[0]
    if tous_les_mots and " " in t.strip() and not t.strip().startswith('"'):
        return AND(*t.split())
    return t


def _dates(date_debut: str | None, date_fin: str | None):
    if not date_debut and not date_fin:
        return None
    return DateRange(date_debut or None, date_fin or None)


def _lien_article(item_id: str) -> str:
    parts = item_id.split("-")
    return f"{APP}/issue/{'-'.join(parts[:-1])}/view?articleId={parts[-1]}"


def _resume_article(d: dict) -> dict:
    meta, text = d.get("meta") or {}, d.get("text") or {}
    access = d.get("access") or {}
    return {
        "id": d.get("id"),
        "date": (meta.get("date") or "")[:10] or None,
        "journal": meta.get("mediaTitle"),
        "journal_id": meta.get("mediaId"),
        "pays": meta.get("countryCode"),
        "langue": text.get("langCode"),
        "type": text.get("itemTypeLabel") or text.get("itemType"),
        "titre": text.get("title"),
        "extrait": text.get("snippet"),
        "longueur": text.get("contentLength"),
        "droits": access.get("copyright"),
        "lien": _lien_article(d["id"]) if d.get("id") else None,
    }


def _pagination(res) -> dict:
    return {"total": res.total, "offset": res.offset, "taille_page": res.size}


# --------------------------------------------------------------------------
# Extraction des passages
# --------------------------------------------------------------------------

def _normalise(texte: str) -> str:
    """Minuscules sans accents, MÊME LONGUEUR que le texte d'origine
    (les positions trouvées dans le texte normalisé valent pour l'original)."""
    return "".join(unicodedata.normalize("NFD", c.lower())[0] for c in texte)


def _motif(termes: list[str]) -> re.Pattern:
    """Motif tolérant : accents, casse, tirets/espaces/points entre les mots
    ('Bir Hakeim' trouve aussi 'Bir-Hakeim', 'BirHakeim', 'Bir. Hakeim')."""
    alternatives = []
    for t in termes:
        mots = re.findall(r"\w+", _normalise(t.strip('"')))
        if mots:
            alternatives.append(r"[\W_]{0,3}".join(re.escape(m) for m in mots))
    return re.compile("|".join(alternatives))


_MAJ = r"[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ'’\-]+"
_RUN_MAJ = re.compile(rf"(?:\b{_MAJ}\b[ ,.:]*){{3,}}")
_SOUS_TITRES = ("COMMUNIQUE", "SITUATION", "ENVOY", "REDACTION", "RÉDACTION")


def _rubrique_et_titre(texte: str, pos: int) -> tuple[str | None, str | None]:
    """Heuristique pour la presse OCR sans découpage : dernière ligne en
    capitales avant le passage (ex. « LA GUERRE EN AFRIQUE ») et le texte qui
    la suit (titre probable de l'article)."""
    debut = max(0, pos - 3000)
    rubrique = None
    for m in _RUN_MAJ.finditer(texte, debut, pos):
        bloc = m.group(0).strip(" ,.:")
        if not any(s in bloc for s in _SOUS_TITRES):
            rubrique = m
    if rubrique is None:
        return None, None
    suite = texte[rubrique.end(): rubrique.end() + 260]
    coupe = len(suite)
    for s in ("COMMUNIQUE", "LA SITUATION", "(DE NOTRE"):
        i = suite.find(s)
        if 0 <= i < coupe:
            coupe = i
    titre = suite[:coupe].strip()
    if coupe == len(suite):
        titre = titre.rsplit(" ", 1)[0] + "…"
    return rubrique.group(0).strip(" ,.:"), (titre or None)


# --- Mise en page : blocs (régions) fournis par Impresso -------------------
#
# Pour les pages non découpées (BnF), Impresso livre les coupures de blocs
# (facsimile.regionBreaks), de lignes (lineBreaks) et les coordonnées de chaque
# bloc sur l'image (regionCoordinates). La hauteur de ligne d'un bloc
# (hauteur / nombre de lignes) rapportée à la médiane de la page distingue les
# titres (gros caractères) du texte courant.

SEUIL_TITRE = 1.4        # hauteur de ligne ≥ 1,4 × médiane : titre ou intertitre
SEUIL_GRAND_TITRE = 2.3  # ≥ 2,3 × médiane : titre principal d'article
RECUL_MAX = 8000         # caractères parcourus en arrière pour trouver le titre


def _blocs(d: dict) -> list[dict] | None:
    """Liste des blocs de la page (début, fin, coordonnées, taille relative)."""
    import bisect
    import statistics

    texte = (d.get("text") or {}).get("content") or ""
    fac = d.get("facsimile") or {}
    coupures = fac.get("regionBreaks") or []
    lignes = fac.get("lineBreaks") or []
    coords, pages = [], []
    for p in fac.get("pages") or []:
        iiif = ((p.get("iiif") or {}).get("manifestUrl") or "").removesuffix("/info.json")
        for c in p.get("regionCoordinates") or []:
            coords.append(c)
            pages.append((iiif, p.get("number")))
    if not texte or not coupures or len(coords) < len(coupures):
        return None
    debuts, fins = [0] + coupures, coupures + [len(texte)]
    blocs = []
    for k, (a, b) in enumerate(zip(debuts, fins)):
        if k >= len(coords) or len(coords[k]) < 4:
            break
        x, y, w, h = coords[k][:4]
        n = max(1, bisect.bisect_left(lignes, b) - bisect.bisect_left(lignes, a))
        blocs.append({"k": k, "a": a, "b": b, "x": x, "y": y, "w": w, "h": h,
                      "lh": h / n, "iiif": pages[k][0], "page": pages[k][1],
                      "txt": texte[a:b].strip()})
    if not blocs:
        return None
    med = statistics.median(bl["lh"] for bl in blocs) or 1
    for bl in blocs:
        bl["r"] = bl["lh"] / med
        lettres = sum(ch.isalpha() for ch in bl["txt"])
        bl["titre"] = bl["r"] >= SEUIL_TITRE and lettres >= 6  # exclut lettrines, « jou/i »…
        bl["caps"] = lettres >= 6 and bl["txt"].upper() == bl["txt"]
    return blocs


def _image(bls: list[dict]) -> str | None:
    """Lien IIIF vers le découpage de l'image couvrant ces blocs (BnF/Gallica)."""
    bls = [b for b in bls if b.get("iiif")]
    if not bls or len({b["iiif"] for b in bls}) > 1:
        return None
    x0, y0 = min(b["x"] for b in bls), min(b["y"] for b in bls)
    x1 = max(b["x"] + b["w"] for b in bls)
    y1 = max(b["y"] + b["h"] for b in bls)
    return f"{bls[0]['iiif']}/{x0},{y0},{x1 - x0},{y1 - y0}/max/0/default.jpg"


# --------------------------------------------------------------------------
# Liens Gallica (v1.1.02). Calculés localement à partir d'une URL IIIF, d'un lien
# Gallica ou d'un ARK, SANS appel à Gallica : Gallica refuse les programmes
# (protection Cloudflare, HTTP 403), mais ces liens s'ouvrent dans un navigateur.

GALLICA = "https://gallica.bnf.fr"
_RE_ARK = re.compile(r"ark:/12148/([a-z0-9]+)", re.I)
_RE_ARK_SEUL = re.compile(r"(?:bpt6k|btv1b|cb)[a-z0-9]{5,}", re.I)
_RE_VUE = re.compile(r"^/f(\d+)")      # « /f1/… », « /f12.item »
_RE_ZONE = re.compile(r"^/f\d+/(\d+,\d+,\d+,\d+)/")


def liens_gallica(source: str | None, vue: int | str | None = None) -> dict | None:
    """Liens Gallica tirés d'une URL IIIF (image, page, info.json), d'un lien
    gallica.bnf.fr/ark:/12148/… ou d'un identifiant ARK seul (bpt6k…).

    `vue` (numéro de vue, en général la page) remplace celle de l'URL.
    Renvoie None si la source n'est pas un document Gallica (titres suisses et
    luxembourgeois : aperçu « not-allowed.png »).
    """
    s = (source or "").strip()
    m = _RE_ARK.search(s)
    if m:
        ident, reste = m.group(1), s[m.end():]
    elif _RE_ARK_SEUL.fullmatch(s):
        ident, reste = s, ""
    else:
        return None
    mv = _RE_VUE.match(reste)
    if vue is None and mv:
        vue = mv.group(1)
    mz = _RE_ZONE.match(reste) if "/iiif/" in s else None
    ark = f"ark:/12148/{ident}"
    doc = f"{GALLICA}/{ark}"
    iiif = f"{GALLICA}/iiif/{ark}"
    liens: dict = {"ark": ark}
    if vue is not None:
        v = int(vue)
        liens.update({
            "vue": v,
            "lien_permanent": f"{doc}/f{v}",
            "visionneuse": f"{doc}/f{v}.item",
            "zoom": f"{doc}/f{v}.item.zoom",
        })
        if mz:
            zone = mz.group(1)
            liens.update({
                "zone": zone,
                "image": f"{iiif}/f{v}/{zone}/!800,800/0/default.jpg",
                "image_pleine_resolution": f"{iiif}/f{v}/{zone}/max/0/default.jpg",
            })
        liens["page_entiere"] = f"{iiif}/f{v}/full/!1000,1000/0/default.jpg"
    else:
        liens["lien_permanent"] = doc
    liens.update({
        "document": doc,
        "manifeste_iiif": f"{iiif}/manifest.json",
        "notice": f"{GALLICA}/services/OAIRecord?ark={ident}",
    })
    return liens


def _gallica(bls: list[dict]) -> str | None:
    """Page Gallica (visionneuse) du premier bloc d'un passage."""
    liens = liens_gallica(bls[0].get("iiif")) if bls else None
    return (liens or {}).get("visionneuse")


def _gallica_article(d: dict) -> dict | None:
    """Liens Gallica d'un article BnF : document, notice, et chaque page du fac-similé."""
    pages, vues = [], set()
    commun = None
    for p in ((d.get("facsimile") or {}).get("pages") or []):
        url = (p.get("iiif") or {}).get("manifestUrl") or ""
        liens = liens_gallica(url)
        if not liens or liens.get("vue") in vues:
            continue
        vues.add(liens.get("vue"))
        commun = commun or {k: liens[k] for k in ("ark", "document", "notice", "manifeste_iiif")}
        pages.append({"page": p.get("number"), "vue": liens.get("vue"),
                      "lien_permanent": liens.get("lien_permanent"),
                      "visionneuse": liens.get("visionneuse"),
                      "page_entiere": liens.get("page_entiere")})
    if not commun:
        return None
    return {**commun, "pages": pages,
            "note": "liens à ouvrir dans un navigateur ; le lien permanent (ARK) sert à citer"}


def _groupe_titre(blocs: list[dict], j: int, pas: int) -> tuple[list[dict], int]:
    """Groupe de blocs-titres consécutifs à partir de j (pas = -1 : en remontant,
    +1 : en descendant), en sautant les lettrines. Renvoie (groupe, indice suivant)."""
    g: list[dict] = []
    while 0 <= j < len(blocs):
        bl = blocs[j]
        if bl["titre"]:
            g.append(bl)
        elif g and len(bl["txt"]) <= 3:
            pass  # lettrine
        else:
            break
        j += pas
    if pas < 0:
        g.reverse()
    return g, j


def _est_rubrique(g: list[dict]) -> bool:
    return all(b["caps"] and b["r"] < SEUIL_GRAND_TITRE for b in g)


def _decrire(g: list[dict]) -> tuple[str, str | None, list[dict]]:
    """Sépare dans un groupe la rubrique (capitales, taille moyenne) du titre."""
    caps = [b for b in g if b["caps"] and b["r"] < SEUIL_GRAND_TITRE]
    corps = [b for b in g if b not in caps] or g
    return " ".join(b["txt"] for b in corps), (" ".join(b["txt"] for b in caps) or None), corps


def _contexte_mise_en_page(blocs: list[dict], pos: int) -> dict:
    """Pour une position dans le texte : bloc qui la contient, intertitre le
    plus proche, titre principal de l'article et rubrique."""
    k = next((bl["k"] for bl in blocs if bl["a"] <= pos < bl["b"]), len(blocs) - 1)
    bloc = blocs[k]
    est_grand = lambda g: bool(g) and max(b["r"] for b in g) >= SEUIL_GRAND_TITRE

    # 1. le passage est-il lui-même dans un titre ? (groupe autour de k)
    groupes: list[list[dict]] = []
    if bloc["titre"]:
        avant, j = _groupe_titre(blocs, k, -1)
        apres, _ = _groupe_titre(blocs, k + 1, +1)
        groupes.append(avant + apres)
    else:
        j = k - 1
    # 2. en remontant : intertitres, puis titre principal
    while j >= 0 and pos - blocs[j]["a"] <= RECUL_MAX and not (groupes and est_grand(groupes[-1])):
        if blocs[j]["titre"]:
            g, j = _groupe_titre(blocs, j, -1)
            groupes.append(g)
        else:
            j -= 1

    intertitre = titre = rubrique = None
    blocs_titre: list[dict] = []
    for g in groupes:
        if est_grand(g):
            titre, rubrique, blocs_titre = _decrire(g)
            break
        if _est_rubrique(g):
            rubrique = " ".join(b["txt"] for b in g)
            break  # une rubrique au-dessus : on est en tête d'une nouvelle section
        if intertitre is None:
            intertitre = " ".join(b["txt"] for b in g)
    # 3. ordre de lecture rompu (titre placé après le texte dans l'OCR) :
    #    si on est sous une rubrique sans titre, chercher le titre juste après
    if titre is None:
        j = k + 1
        while j < len(blocs) and blocs[j]["a"] - pos <= 2500:
            if blocs[j]["titre"]:
                g, j = _groupe_titre(blocs, j, +1)
                if est_grand(g):
                    titre, rub2, blocs_titre = _decrire(g)
                    rubrique = rubrique or rub2
                    break
            else:
                j += 1
    sortie = {
        "titre": titre,
        "intertitre": intertitre,
        "rubrique": rubrique,
        "bloc": k,
        "image_passage": _image([bloc]),
        "image_titre": _image(blocs_titre) if blocs_titre else None,
        "gallica": _gallica([bloc]),
    }
    return {c: v for c, v in sortie.items() if v is not None}


def _passages(texte: str, motif: re.Pattern, contexte: int, max_passages: int,
              blocs: list[dict] | None = None,
              mentions: list[dict] | None = None) -> tuple[int, list[dict]]:
    norm = _normalise(texte)
    positions = [(m.start(), m.end()) for m in motif.finditer(norm)]
    if not positions:
        return 0, []
    # fenêtres autour de chaque mention, fusionnées si elles se chevauchent
    fenetres: list[list[int]] = []
    for a, b in positions:
        g, d = max(0, a - contexte), min(len(texte), b + contexte)
        if fenetres and g <= fenetres[-1][1]:
            fenetres[-1][1] = max(fenetres[-1][1], d)
            fenetres[-1][2] += 1
        else:
            fenetres.append([g, d, 1, a])
    sortie = []
    for g, d, n, a in fenetres[:max_passages]:
        # couper proprement sur des mots
        if g > 0:
            g = texte.find(" ", g) + 1 or g
        if d < len(texte):
            d = texte.rfind(" ", g, d) if texte.rfind(" ", g, d) > a else d
        extrait = ("…" if g > 0 else "") + texte[g:d].strip() + ("…" if d < len(texte) else "")
        if blocs:
            # titres réels, d'après la taille des caractères sur la page
            p = _contexte_mise_en_page(blocs, a)
            p.update({"mentions": n, "passage": extrait, "source_titre": "mise_en_page"})
        else:
            rubrique, titre = _rubrique_et_titre(texte, a)
            p = {"rubrique": rubrique, "titre": titre, "mentions": n, "passage": extrait,
                 "source_titre": "heuristique_majuscules"}
            p = {c: v for c, v in p.items() if v is not None}
        if mentions is not None:
            p["entites"] = _entites_fenetre(mentions, g, d)
        p["debut"], p["fin"] = g, d  # v1.0.10 : position du passage dans le texte de l'article
        sortie.append(p)
    return len(positions), sortie


# --------------------------------------------------------------------------
# Sélection et chargement des articles (communs à plusieurs outils)
# --------------------------------------------------------------------------

def _selection(term, variantes, tous_les_mots, date_debut, date_fin, journal_id, langue,
               pays, ids, order_by, limite, depart: int = 0) -> tuple[list[str], dict[str, dict], int | None]:
    """Identifiants à traiter : ceux fournis, ou le résultat d'une recherche
    (pages de 50, à partir de `depart`). Renvoie (ids, résumés issus de la
    recherche, total trouvé)."""
    infos: dict[str, dict] = {}
    if ids:
        liste = [i.strip() for i in (ids.split(",") if isinstance(ids, str) else ids) if i.strip()]
        return list(dict.fromkeys(liste))[depart:depart + limite], infos, None
    liste_ids, offset, total = [], max(0, depart), None
    while len(liste_ids) < limite:
        n = min(LIMITE_MAX, limite - len(liste_ids))
        res = _appel(lambda c: c.search.find(
            term=_terme(term, tous_les_mots, variantes),
            date_range=_dates(date_debut, date_fin),
            newspaper_id=_liste(journal_id),
            language=_liste(langue),
            country=_liste(pays),
            order_by=order_by,
            limit=n,
            offset=offset,
        ))
        total = res.total
        data = res.raw.get("data", [])
        for d in data:
            if d.get("id") and d["id"] not in infos:
                infos[d["id"]] = _resume_article(d)
                liste_ids.append(d["id"])
        offset += len(data)
        if not data or offset >= (total or 0):
            break
    return liste_ids, infos, total


def _charger(liste_ids: list[str], cache_seul: bool, t0: float):
    """Articles complets : cache d'abord, sinon téléchargement en arrière-plan
    dans la limite de BUDGET_S. Renvoie (chargés [(id, données, du_cache)] dans
    l'ordre de liste_ids, erreurs, hors_cache, non_finis)."""
    charges, attente, hors_cache = {}, {}, []
    for item_id in liste_ids:
        d = _cache_lire(item_id)
        if d is not None:
            charges[item_id] = (item_id, d, True)
        elif cache_seul:
            hors_cache.append(item_id)
        else:
            attente[item_id] = _telecharger(item_id)
    if attente:
        wait(list(attente.values()), timeout=max(1.0, BUDGET_S - (time.time() - t0)))
    erreurs, non_finis = [], []
    for item_id, f in attente.items():
        if not f.done():
            non_finis.append(item_id)
        elif f.exception() is not None:
            e = f.exception()
            erreurs.append({"id": item_id, "erreur": f"{type(e).__name__}: {str(e)[:200]}"})
        else:
            charges[item_id] = (item_id, f.result()[0], False)
    ordonnes = [charges[i] for i in liste_ids if i in charges]
    return ordonnes, erreurs, hors_cache, non_finis


def _message_incomplet(non_finis: list[str]) -> str:
    return (f"{len(non_finis)} articles encore en téléchargement (API lente). "
            "Ils continuent en arrière-plan : relancer le MÊME appel dans une minute, "
            "ils viendront du cache.")


# --------------------------------------------------------------------------
# Entités nommées fournies par Impresso dans chaque article
# --------------------------------------------------------------------------
#
# semanticEnrichments.namedEntities : entités RATTACHÉES (id Wikidata, libellé
#   souvent en anglais, nombre d'occurrences) ;
# semanticEnrichments.mentions : MENTIONS repérées dans le texte (forme lue,
#   position, confiance), sans lien explicite vers l'entité.
# On rapproche les deux par les mots communs (« maréchal Pétain » ->
# Philippe Pétain). Le rattachement automatique d'Impresso peut se tromper
# (ex. nom de rue postérieur à 1962) : toujours garder la forme lue.

TYPES_NE = {"persons": "personnes", "locations": "lieux",
            "organisations": "organisations", "newsagencies": "agences"}
TYPES_ALIAS = {"person": "personnes", "personne": "personnes", "personnes": "personnes",
               "location": "lieux", "lieu": "lieux", "lieux": "lieux",
               "organisation": "organisations", "organisations": "organisations",
               "organization": "organisations", "agence": "agences", "agences": "agences",
               "newsagency": "agences"}


def _mots(s: str) -> set[str]:
    return {w for w in re.findall(r"\w+", _normalise(s or "")) if len(w) >= 3}


def _score_mots(a: set[str], b: set[str]) -> int:
    """Mots communs (exacts, sans accents ni casse) entre une forme lue et un
    libellé. Volontairement strict : un rapprochement par préfixe relierait
    « Alger » à « Algeria ». Les libellés en anglais (Algiers, Tobruk, London)
    restent donc souvent sans forme : elles apparaissent alors dans
    « formes_non_rattachees »."""
    return len(a & b)


def _wikidata(eid: str | None) -> str | None:
    return eid if eid and re.fullmatch(r"Q\d+", eid) else None


ERREUR_WIKIDATA: str | None = None  # dernière erreur de résolution (voir impresso_status)


def _qids_impresso(eids) -> dict[str, str | None]:
    """Identifiant Wikidata de chaque entité.

    L'id d'une entité d'article est un id Impresso (« 2-50-Pierre_Kœnig ») : le QID se
    demande à /entities, par lots, et se garde dans le cache « calculs »
    (aucun quota d'articles consommé). En cas d'échec, renvoie ce qu'on a."""
    sortie: dict[str, str | None] = {}
    a_demander = []
    for eid in dict.fromkeys(e for e in eids if e):
        if _wikidata(eid):
            sortie[eid] = eid
            continue
        en_cache = _calcul_lire(_cle("wikidata_entite", eid))
        if en_cache is not None:
            sortie[eid] = en_cache.get("q")
        else:
            a_demander.append(eid)
    for i in range(0, len(a_demander), 50):
        lot = a_demander[i:i + 50]
        try:
            res = _appel(lambda c: c.entities.find(entity_id=_liste(list(lot)), limit=len(lot)))
            trouves = {e.get("id"): e.get("wikidataId") for e in res.raw.get("data", [])}
        except Exception as e:
            global ERREUR_WIKIDATA
            ERREUR_WIKIDATA = f"{type(e).__name__}: {str(e)[:200]}"
            print(f"résolution Wikidata impossible : {e}", file=sys.stderr)
            continue
        for eid in lot:
            q = trouves.get(eid)
            sortie[eid] = q
            if eid in trouves:  # entité connue (avec ou sans QID) : on mémorise
                _calcul_ecrire(_cle("wikidata_entite", eid), {"q": q})
    return sortie


def _types_demandes(types) -> list[str]:
    if not types:
        return list(TYPES_NE.values())
    if isinstance(types, str):
        types = types.split(",")
    out = [TYPES_ALIAS.get(t.strip().lower()) for t in types]
    return [t for t in dict.fromkeys(out) if t]


def _mentions_article(d: dict) -> list[dict]:
    """Mentions de l'article, chacune rattachée si possible à une entité :
    [{type, debut, fin, forme, confiance, id, libelle}] triées par position."""
    se = d.get("semanticEnrichments") or {}
    ne = se.get("namedEntities") or {}
    me = se.get("mentions") or {}
    sortie = []
    for cle, typ in TYPES_NE.items():
        entites = [(e, _mots(e.get("label"))) for e in (ne.get(cle) or [])]
        for m in me.get(cle) or []:
            forme = (m.get("surfaceForm") or "").strip()
            if not forme:
                continue
            mots = _mots(forme)
            choix, score = None, 0
            for e, mots_e in entites:
                s = _score_mots(mots, mots_e)
                if s > score or (s == score and s and (e.get("count") or 0) > (choix.get("count") or 0)):
                    choix, score = e, s
            sortie.append({
                "type": typ, "debut": m.get("startOffset") or 0, "fin": m.get("endOffset") or 0,
                "forme": forme, "confiance": m.get("mentionConfidence"),
                "id": choix.get("id") if choix else None,
                "libelle": choix.get("label") if choix else None,
            })
    sortie.sort(key=lambda m: m["debut"])
    return sortie


def _entites_fenetre(mentions: list[dict], debut: int, fin: int) -> dict:
    """Entités dont la mention tombe dans [debut, fin], groupées par type."""
    groupes: dict[str, dict[str, dict]] = {}
    for m in mentions:
        if m["debut"] < debut or m["fin"] > fin:
            continue
        g = groupes.setdefault(m["type"], {})
        e = g.get(m["forme"])
        if e is None:
            e = {"forme": m["forme"], "n": 0}
            if m["id"]:
                e.update({"_id": m["id"], "libelle": m["libelle"]})
            g[m["forme"]] = e
        e["n"] += 1
    qids = _qids_impresso(e["_id"] for v in groupes.values() for e in v.values() if e.get("_id"))
    for v in groupes.values():
        for e in v.values():
            eid = e.pop("_id", None)
            if eid and qids.get(eid):
                e["wikidata"] = qids[eid]
            elif eid:
                e.pop("libelle", None)
    return {t: list(v.values()) for t, v in groupes.items()}


def _texte_entites(ent: dict | None) -> str:
    """Résumé d'une liste d'entités de passage pour le CSV."""
    if not ent:
        return ""
    morceaux = []
    for t, liste in ent.items():
        for e in liste:
            s = e["forme"] + (f" [{e['wikidata']} {e['libelle']}]" if e.get("wikidata") else "")
            morceaux.append(f"{t}: {s}" + (f" ×{e['n']}" if e["n"] > 1 else ""))
    return " | ".join(morceaux)


def _exporter(nom: str, resultats: list[dict]) -> dict:
    EXPORTS.mkdir(exist_ok=True)
    base = re.sub(r"[^\w\-]+", "_", nom)[:60].strip("_") or "export"
    horo = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    inst = re.sub(r"[^\w\-]+", "_", instance_courante())[:20]
    fj = EXPORTS / f"{base}_{horo}_{inst}.json"
    fc = EXPORTS / f"{base}_{horo}_{inst}.csv"
    fj.write_text(json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    with fc.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["date", "journal", "id", "mentions", "rubrique", "titre", "intertitre",
                    "passage", "entites", "image_passage", "gallica", "lien"])
        for r in resultats:
            for p in r.get("passages") or [{}]:
                w.writerow([r.get("date"), r.get("journal"), r.get("id"), r.get("mentions"),
                            p.get("rubrique"), p.get("titre"), p.get("intertitre"), p.get("passage"),
                            _texte_entites(p.get("entites")),
                            p.get("image_passage"), p.get("gallica"), r.get("lien")])
    return {"json": str(fj), "csv": str(fc)}


# --------------------------------------------------------------------------
# Outils
# --------------------------------------------------------------------------

@protege
def impresso_status() -> dict:
    """État du serveur : version, URL de l'API, validité du jeton, état du cache local."""
    return {
        "version": VERSION,
        "demarre_le": DEMARRE_LE,
        "impresso_py": impresso_version,
        "systeme": f"{platform.system()} {platform.release()} | Python {platform.python_version()}"
                   + (" | WSL" if "microsoft" in platform.release().lower() else ""),
        "coffre_comptes": description_coffre(),
        "client": {**_client(), "compte_utilise": (
            "compte du serveur (comme stdio)" if _client_local()
            else ("compte du serveur (MCP_CLIENTS_DISTANTS=compte_serveur)"
                  if POLITIQUE_DISTANTS == "compte_serveur" else "aucun : client distant refusé"))},
        "api_url": api_url(),
        "instance": instance_courante(),
        "mode": mode_demande(),
        "mode_origine": origine_mode(),
        "utilisateur": utilisateur() or None,
        "instances": [{k: v for k, v in i.items()
                       if k in ("instance", "jeton", "expire_le", "active", "renouvellement",
                                "compte", "derniere_erreur_compte")}
                      for i in instances_accessibles(tester=False)],
        "enums_tolerantes": ENUMS_TOLERANTES,
        "correctif_http_422": CORRECTIF_422,
        "erreur_wikidata": ERREUR_WIKIDATA,
        **etat_jeton(),
        **etat_compte(instance_courante()),
        **plan_compte(),
        "quota_estime": _estimation_quota(),
        "ratelimit": dict(DERNIER_RATELIMIT) or "pas encore relevé (aucun appel à l'API depuis le démarrage du serveur)",
        **_cache_stats(),
        "telechargements_en_cours": _nb_en_cours(),
        "recherches_semantiques_en_cours": _nb_semantiques_en_cours(),
    }


@protege
def impresso_search(
    term: str | None = None,
    variantes: str | list[str] | None = None,
    tous_les_mots: bool = True,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    langue: str | list[str] | None = None,
    pays: str | list[str] | None = None,
    titre: str | None = None,
    une: bool | None = None,
    mention: str | None = None,
    entity_id: str | list[str] | None = None,
    avec_texte: bool = False,
    order_by: Literal["relevance", "-relevance", "date", "-date", "id", "-id"] | None = None,
    limite: int = 10,
    offset: int = 0,
) -> dict:
    """Recherche d'articles dans le corpus Impresso (métadonnées seulement).

    - term : mot ou expression ("Titanic", '"exposition nationale"').
      Avec tous_les_mots=True (défaut), plusieurs mots sont combinés en ET.
    - variantes : autres graphies combinées en OU avec term,
      ex. term="Hakeim", variantes=["Hacheim", "Hakim"].
    - date_debut / date_fin : 'AAAA-MM-JJ' (l'une ou l'autre peut manquer).
    - journal_id : identifiant(s) Impresso, ex. 'GDL', 'JDG', 'lematin'
      (voir impresso_journaux). Plusieurs valeurs = OU.
    - langue : 'fr', 'de', 'lb'… ; pays : 'CH', 'LU', 'FR'…
    - titre : mot présent dans le titre de l'article ; une : True = en une.
    - mention : nom de personne/lieu reconnu ; entity_id : id d'entité (impresso_entites).
    - order_by : 'date' (chronologique), '-date', 'relevance'…
    - limite : 1 à 50 (défaut 10). Chaque article renvoyé compte dans le quota mensuel.
    Pour lire ce que disent les articles, préférer impresso_passages (un seul appel,
    seulement les passages utiles) à des impresso_article en série.
    """
    limite = max(1, min(limite, LIMITE_MAX))
    res = _appel(lambda c: c.search.find(
        term=_terme(term, tous_les_mots, variantes),
        date_range=_dates(date_debut, date_fin),
        newspaper_id=_liste(journal_id),
        language=_liste(langue),
        country=_liste(pays),
        title=titre or None,
        front_page=une,
        mention=mention or None,
        entity_id=_liste(entity_id),
        with_text_contents=avec_texte,
        order_by=order_by,
        limit=limite,
        offset=offset,
    ))
    return {
        **_pagination(res),
        "lien_recherche": res.url,
        "articles": [_resume_article(d) for d in res.raw.get("data", [])],
    }


@protege
def impresso_facet(
    facet: Literal[
        "newspaper", "year", "month", "language", "country", "type",
        "person", "location", "organisation", "agence", "topic", "partner", "copyright",
    ] = "newspaper",
    term: str | None = None,
    variantes: str | list[str] | None = None,
    tous_les_mots: bool = True,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    langue: str | list[str] | None = None,
    pays: str | list[str] | None = None,
    entity_id: str | list[str] | None = None,
    order_by: Literal["count", "value"] = "count",
    limite: int = 20,
    par_journal: bool = False,
) -> dict:
    """Répartition des résultats d'une recherche, sans télécharger les articles.

    Exemples : nombre d'articles par journal ('newspaper'), par année ('year'),
    par mois ('month'), par langue, ou personnes/lieux les plus cités.
    'agence' : agences de presse reconnues dans les articles (Havas, Reuters,
    ATS, DNB, Stefani, AFP…), d'après les entités d'Impresso ; avec
    par_journal=True, ajoute pour chacune (10 premières) les journaux qui la
    citent : qui reprend quelle agence.
    entity_id : ne compter que les articles qui citent cette entité (id
    d'impresso_entites ou valeur d'une facette 'agence', ex. '4-55-Havas').
    Mêmes filtres que impresso_search (dont `variantes`). Ne consomme pas de quota.
    """
    nom_api = "nag" if facet == "agence" else facet  # v1.0.11
    filtres = dict(
        term=_terme(term, tous_les_mots, variantes),
        date_range=_dates(date_debut, date_fin),
        newspaper_id=_liste(journal_id),
        language=_liste(langue),
        country=_liste(pays),
        entity_id=_liste(entity_id),
    )
    # v1.1.0 : pour l'API, « count » trie par nombre CROISSANT et « -count » par nombre
    # décroissant. Avec une limite, « count » renvoyait les valeurs les MOINS fréquentes
    # (défaut présent depuis la 1.0.0). Les plus fréquentes d'abord : « -count ».
    tri_api = "-count" if order_by == "count" else order_by
    res = _appel(lambda c: c.search.facet(
        facet=nom_api,
        order_by=tri_api,
        limit=max(1, min(limite, 200)),
        **filtres,
    ))
    raw = res.raw
    valeurs = _valeurs_facet(raw)
    if order_by == "value":  # ordre des valeurs (années, mois… dans l'ordre)
        def _cle_valeur(v):
            x = v["valeur"]
            try:
                return (0, float(x), "")
            except (TypeError, ValueError):
                return (1, 0.0, str(x))
        valeurs.sort(key=_cle_valeur)
    else:
        valeurs.sort(key=lambda v: (v["nombre"] or 0), reverse=True)
    if facet == "newspaper" and valeurs:  # v1.1.0 : pays et langues de chaque titre
        try:
            pays = _pays_journaux()
            langues = {j.get("id"): j.get("langues") for j in _journaux_complets().get("journaux", [])}
            for v in valeurs:
                if pays.get(v["valeur"]):
                    v["pays"] = pays[v["valeur"]]
                if langues.get(v["valeur"]):
                    v["langues"] = langues[v["valeur"]]
        except Exception:
            pass
    sortie = {
        "facet": facet,
        "nombre_de_valeurs": raw.get("pagination", {}).get("total"),
        "total_articles": sum(v["nombre"] or 0 for v in valeurs),
        "valeurs": valeurs,
    }
    if facet == "agence":
        sortie["remarque"] = ("articles où Impresso a reconnu l'agence comme entité ; une "
                              "signature non reconnue (OCR, abréviation) n'est pas comptée : "
                              "chiffres minimaux. Le total additionne les agences (un article "
                              "peut en citer plusieurs).")
        if par_journal and valeurs:
            t0 = time.time()

            def journaux_de(nag):
                # v1.1.0 : les agences ne se filtrent pas par entity_id (0 résultat) mais par
                # le filtre « nag » de l'API, que impresso-py n'expose pas : on l'ajoute.
                raw = _appel(lambda c: _facette_avec_agence(c, "newspaper", nag, 15, filtres))
                return [{"journal": v["libelle"] or v["valeur"], "journal_id": v["valeur"], "nombre": v["nombre"]}
                        for v in sorted(_valeurs_facet(raw), key=lambda v: -(v["nombre"] or 0))]
            futures = {v["valeur"]: _pool.submit(contextvars.copy_context().run, journaux_de, v["valeur"])
                       for v in valeurs[:10] if v.get("valeur")}
            wait(list(futures.values()), timeout=max(1.0, BUDGET_S - (time.time() - t0)))
            manquants = 0
            for v in valeurs:
                f = futures.get(v.get("valeur"))
                if f is None:
                    continue
                if f.done() and f.exception() is None:
                    v["journaux"] = f.result()
                else:
                    manquants += 1
            if manquants:
                sortie["incomplet"] = f"journaux non obtenus pour {manquants} agence(s) : relancer l'appel"
    return sortie


def _pays_journaux() -> dict[str, str]:
    """Pays de chaque titre (identifiant -> code pays), d'après les facettes
    `country` puis `newspaper` par pays. Mis en cache 7 jours (v1.1.0)."""
    cle = _cle("pays_journaux")
    memo = _calcul_lire(cle)
    if memo and memo.get("le", "") >= (dt.datetime.now() - dt.timedelta(days=7)).isoformat():
        return memo["pays"]
    r = _appel(lambda c: c.search.facet(facet="country", order_by="-count", limit=50))
    pays: dict[str, str] = {}
    for v in _valeurs_facet(r.raw):
        code = v.get("valeur")
        if not code:
            continue
        rj = _appel(lambda c, code=code: c.search.facet(facet="newspaper", order_by="-count", limit=500,
                                                         country=code))
        for j in _valeurs_facet(rj.raw):
            if j.get("valeur"):
                pays.setdefault(j["valeur"], str(code).upper())
    _calcul_ecrire(cle, {"le": _maintenant(), "pays": pays})
    return pays


def _facette_avec_agence(c, facet: str, nag: str, limite: int, filtres: dict) -> dict:
    """Facette `facet` restreinte aux articles qui citent l'agence `nag`
    (ex. '4-55-Reuters'). Construit les filtres comme impresso-py, en y
    ajoutant le filtre de type « nag » (TYPE_NAG du protocole de l'API)."""
    import impresso.resources.search as RS
    f = c.search._build_filters(
        string=filtres.get("term"), entity_id=filtres.get("entity_id"),
        media_source_id=filtres.get("newspaper_id"), date_range=filtres.get("date_range"),
        language=filtres.get("language"), country=filtres.get("country"),
    ) or []
    f += RS.and_or_filter(nag, "nag")
    resultat = RS.get_search_facet.sync(
        client=c.search._api_client,
        id=RS.get_enum_from_literal(facet, RS.GetSearchFacetId),
        filters=RS.filters_as_protobuf(f),
        limit=limite,
        order_by=RS.get_enum_from_literal("-count", RS.GetSearchFacetOrderBy),
    )
    RS.raise_for_error(resultat)
    return resultat.to_dict()


def _valeurs_facet(raw: dict) -> list[dict]:
    buckets = raw.get("data", [])
    if buckets and isinstance(buckets[0], dict) and "buckets" in buckets[0]:
        buckets = buckets[0]["buckets"]
    return [{"valeur": b.get("value"), "libelle": b.get("label"), "nombre": b.get("count")}
            for b in buckets]


# v1.0.10 — Regroupement des dépêches reprises dans impresso_passages.
_ID_PASSAGE_TR = re.compile(r"^(?P<code>c\d+)-")
TR_PAGE = 100
TR_PAGES_MAX = 4


def _reprises_connues(termes: list[str], debut: str | None, fin: str | None, journaux: list[str]) -> dict:
    """Passages de réutilisation de texte (groupes de 2 à 100 reprises) qui
    contiennent les termes, indexés par article : {article_id: [(groupe, début, fin)]}.
    Mis en cache (clé : termes, dates, journaux)."""
    cle = _cle("tr_index", json.dumps(sorted(termes)), str(debut), str(fin), json.dumps(sorted(journaux)))
    memo = _calcul_lire(cle)
    if memo is not None:
        return memo
    index: dict[str, list] = {}
    for t in termes[:6]:
        offset = 0
        for _ in range(TR_PAGES_MAX):
            r = _appel(lambda c, t=t, o=offset: c.text_reuse.passages.find(
                term=t, cluster_size=(2, DEPECHES_TAILLE_MAX), date_range=_dates(debut, fin),
                newspaper_id=_liste(journaux) if journaux else None, limit=TR_PAGE, offset=o))
            data = r.raw.get("data", [])
            for p in data:
                m = _ID_PASSAGE_TR.match(p.get("id") or "")
                aid, off = p.get("contentItemId"), p.get("offset") or {}
                if m and aid and off.get("start") is not None:
                    entree = ["tr-all-v1-24-" + m.group("code"), off.get("start"), off.get("end")]
                    if entree not in index.setdefault(aid, []):
                        index[aid].append(entree)
            offset += len(data)
            if not data or offset >= (r.total or 0):
                break
    _calcul_ecrire(cle, index)
    return index


def _regrouper_depeches(utiles: list[dict], index: dict) -> list[dict]:
    """Marque les passages qui appartiennent à une dépêche reprise : la première
    occurrence (par date) garde son texte, les suivantes deviennent une
    référence. Renvoie le récapitulatif des dépêches présentes au moins 2 fois."""
    premiers: dict[str, dict] = {}
    for art in sorted(utiles, key=lambda a: (a.get("date") or "9999", a.get("id") or "")):
        segments = index.get(art.get("id")) or []
        if not segments:
            continue
        nouveaux = []
        for p in art.get("passages", []):
            d, f = p.get("debut"), p.get("fin")
            if d is None or f is None or not p.get("passage"):
                nouveaux.append(p)
                continue
            groupe = None
            for g, a, b in segments:
                recouvre = min(f, b or 0) - max(d, a or 0)
                if recouvre > 0 and recouvre >= 0.3 * min(f - d, (b or 0) - (a or 0)):
                    groupe = g
                    break
            if groupe is None:
                nouveaux.append(p)
                continue
            info = premiers.get(groupe)
            if info is None:
                premiers[groupe] = {"groupe_id": groupe, "premier_article": art.get("id"),
                                    "occurrences": [(art.get("date"), art.get("journal"), art.get("id"))]}
                p["depeche"] = {"groupe_id": groupe, "premiere_occurrence": True}
                nouveaux.append(p)
            else:
                if all(o[2] != art.get("id") for o in info["occurrences"]):
                    info["occurrences"].append((art.get("date"), art.get("journal"), art.get("id")))
                nouveaux.append({"debut": d, "fin": f, "meme_depeche_que": info["premier_article"],
                                 "groupe_id": groupe})
        art["passages"] = nouveaux
    recap = []
    for info in premiers.values():
        occ = info["occurrences"]
        if len(occ) < 2:
            # une seule occurrence dans ces résultats : pas de regroupement à signaler
            continue
        dates = [o[0] for o in occ if o[0]]
        recap.append({
            "groupe_id": info["groupe_id"],
            "articles": len(occ),
            "journaux": list(dict.fromkeys(o[1] for o in occ if o[1])),
            "premiere_date": min(dates) if dates else None,
            "derniere_date": max(dates) if dates else None,
            "texte_dans": info["premier_article"],
        })
    # Pour les dépêches vues une seule fois, retirer le marqueur (inutile)
    seuls = {i["groupe_id"] for i in premiers.values() if len(i["occurrences"]) < 2}
    for art in utiles:
        for p in art.get("passages", []):
            if (p.get("depeche") or {}).get("groupe_id") in seuls:
                p.pop("depeche", None)
    recap.sort(key=lambda r: (-r["articles"], r["premiere_date"] or ""))
    return recap


@protege
def impresso_passages(
    term: str | None = None,
    variantes: str | list[str] | None = None,
    tous_les_mots: bool = True,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    langue: str | list[str] | None = None,
    pays: str | list[str] | None = None,
    ids: str | list[str] | None = None,
    surligner: str | list[str] | None = None,
    contexte: int | None = None,
    max_passages: int | None = None,
    order_by: Literal["date", "-date", "relevance"] = "date",
    limite: int = 50,
    exporter: bool = False,
    mise_en_page: bool = True,
    cache_seul: bool = False,
    entites: bool = False,
    regrouper_depeches: bool = True,
    offset: int = 0,
    compact: bool | None = None,
) -> dict:
    """Recherche + lecture en un seul appel : renvoie, pour chaque article trouvé,
    seulement les passages où apparaît le terme (et non la page entière).

    À utiliser de préférence à impresso_article pour savoir CE QUE DISENT les
    articles : les numéros BnF (ex. 'lematin', 'jdpl') sont souvent des pages
    entières de 40 000 caractères dont seules quelques lignes sont utiles.

    - term / variantes / filtres : comme impresso_search (variantes = graphies en OU).
    - ids : à la place d'une recherche, liste d'identifiants d'articles à traiter.
    - surligner : termes à repérer dans le texte s'ils diffèrent de la recherche
      (par défaut : term + variantes). Tolère accents, casse et tirets.
    - contexte : caractères gardés de part et d'autre de la mention (défaut 350 ;
      200 en sortie compacte).
    - max_passages : passages maximum par article (défaut 3 ; 2 en sortie compacte).
    - limite : articles traités, 1 à 500 (défaut 50 ; recherche paginée
      automatiquement par pages de 50). Les textes déjà lus viennent du cache
      local, sans appel API ni quota. Au-delà de ~100 articles, plusieurs
      relances sont souvent nécessaires (« incomplet ») : les téléchargements
      continuent en arrière-plan.
    - offset : rang de départ dans les résultats (pour lire la suite : la
      réponse donne « suite.offset »).
    - compact : sortie réduite (date, journal, titre, lien, texte des passages,
      sans liens d'image ni titres répétés). Par défaut automatique au-delà de
      30 articles. L'export (exporter=True) reste toujours complet.
    - exporter : écrit aussi le résultat complet en JSON et CSV dans exports/.
    - mise_en_page (défaut True) : pour les pages non découpées (BnF), retrouve le
      vrai titre de l'article, l'intertitre et la rubrique d'après la taille des
      caractères sur la page, et donne un lien vers l'image du bloc (IIIF) et vers
      la page sur Gallica.
    - cache_seul : n'utilise que les articles déjà en cache (aucun appel API,
      réponse immédiate) ; les autres sont listés dans « hors_cache ».
    - entites : ajoute à chaque passage les personnes, lieux et organisations
      reconnus par Impresso à l'intérieur du passage (forme lue dans le texte,
      et identifiant Wikidata quand le rattachement est évident). Sans coût API.
    - regrouper_depeches (défaut True) : quand une même dépêche (réutilisation de
      texte détectée par Impresso) apparaît dans plusieurs articles, seule la
      première occurrence (par date) garde son texte ; les suivantes deviennent
      { meme_depeche_que, groupe_id }. Récapitulatif dans « depeches_reprises »
      (détail par impresso_depeches(groupe_id=…)). Sans quota.

    L'outil rend la main après ~40 s : si l'API est lente, la réponse est
    marquée « incomplet » et les téléchargements continuent en arrière-plan ;
    relancer le même appel un peu plus tard pour obtenir le reste (depuis le cache).

    Chaque passage indique titre, intertitre, rubrique, numéro de bloc et liens
    image ; « source_titre » précise la méthode (mise_en_page ou, à défaut,
    heuristique_majuscules). À vérifier sur l'image en cas de doute.
    """
    t0 = time.time()
    limite = max(1, min(limite, LIMITE_PASSAGES))
    if compact is None and not ids:
        compact = limite > COMPACT_AUTO
    elif compact is None:
        compact = len(_variantes(None, ids)) > COMPACT_AUTO
    contexte = max(80, min(contexte if contexte is not None else (200 if compact else 350), 2000))
    max_passages = max(1, min(max_passages if max_passages is not None else (2 if compact else 3), 10))

    termes = _variantes(term, variantes)
    a_surligner = _variantes(None, surligner) or termes
    if not a_surligner:
        return {"erreur": "parametres", "message": "Indiquer term (ou surligner avec ids)."}
    motif = _motif(a_surligner)

    # 1. Liste des articles : identifiants fournis, ou recherche (pages de 50)
    offset = max(0, offset)
    liste_ids, infos, total = _selection(term, variantes, tous_les_mots, date_debut, date_fin,
                                         journal_id, langue, pays, ids, order_by, limite, offset)

    # 2. Textes complets : cache d'abord, sinon téléchargement en arrière-plan
    def analyser(item_id: str, d: dict, du_cache: bool) -> dict:
        r = infos.get(item_id) or _resume_article(d)
        r = {k: v for k, v in r.items() if k not in ("extrait", "type", "pays", "langue", "journal_id")}
        texte = (d.get("text") or {}).get("content") or ""
        try:
            blocs = _blocs(d) if mise_en_page else None
        except Exception:
            blocs = None
        mentions = _mentions_article(d) if entites else None
        n, passages = _passages(texte, motif, contexte, max_passages, blocs, mentions)
        r.update({"mentions": n, "passages": passages, "_cache": du_cache})
        return r

    charges, erreurs, hors_cache, non_finis = _charger(liste_ids, cache_seul, t0)
    resultats = [analyser(i, d, c) for i, d, c in charges]

    depuis_cache = sum(1 for r in resultats if r.pop("_cache", False))
    sans_mention = [r["id"] for r in resultats if not r.get("mentions")]
    utiles = [r for r in resultats if r.get("mentions")]
    resultats += erreurs

    # v1.0.10 : regroupement des dépêches reprises (réutilisation de texte).
    # L'export garde tous les textes : copie prise avant le regroupement.
    a_exporter = copy.deepcopy(resultats) if exporter else None
    regroupement = None
    if regrouper_depeches and len(utiles) >= 2:
        dates = sorted(r["date"] for r in utiles if r.get("date"))
        journaux = sorted({_ID_ARTICLE.match(r["id"]).group("journal") for r in utiles
                           if r.get("id") and _ID_ARTICLE.match(r["id"])})
        if dates:
            f = _pool.submit(contextvars.copy_context().run, _reprises_connues,
                             a_surligner, dates[0], dates[-1], journaux)
            try:
                index = f.result(timeout=max(3.0, 50.0 - (time.time() - t0)))
                recap = _regrouper_depeches(utiles, index)
                regroupement = {"depeches_reprises": recap,
                                "passages_regroupes": sum(1 for r in utiles for p in r.get("passages", [])
                                                          if p.get("meme_depeche_que"))}
            except DelaiDepasse:
                regroupement = {"depeches_reprises": "non calculé faute de temps : relancer le même appel (cache)"}
            except Exception as e:
                regroupement = {"depeches_reprises": f"non calculé ({type(e).__name__})"}

    sortie = {
        "termes_recherches": termes or None,
        "termes_surlignes": a_surligner,
        "total_trouves": total if total is not None else len(liste_ids),
        "articles_traites": len(liste_ids),
        "articles_avec_passages": len(utiles),
        "depuis_cache": depuis_cache,
        "duree_s": round(time.time() - t0, 1),
        **(regroupement or {}),
        "articles": utiles,
    }
    if total is not None and total > offset + len(liste_ids):
        restants = total - offset - len(liste_ids)
        sortie["suite"] = {"offset": offset + len(liste_ids), "articles_restants": restants,
                           "conseil": (f"{restants} articles non traités : relancer avec "
                                       f"offset={offset + len(liste_ids)} (même recherche), "
                                       "augmenter limite (500 au plus) ou affiner.")}
    if offset:
        sortie["offset"] = offset
    if compact:
        sortie["articles"] = [_compacter(a) for a in utiles]
        sortie["format"] = "compact (exporter=True pour tout : liens d'image, titres, rubriques)"
    if hors_cache:
        sortie["hors_cache"] = hors_cache
        reserves = _reserves(hors_cache)
        if reserves:
            sortie["reserves_autre_instance"] = reserves
            sortie["remarque_cache"] = (
                f"{len(reserves)} article(s) en cache pour une autre instance, non servis "
                f"sur l'instance active ({instance_courante()}). Voir impresso_instance.")
    if non_finis:
        sortie["incomplet"] = (
            f"{len(non_finis)} articles encore en téléchargement (API lente). "
            "Ils continuent en arrière-plan : relancer le MÊME appel dans une minute, "
            "ils viendront du cache."
        )
        sortie["en_attente"] = non_finis
    if sans_mention:
        sortie["sans_mention_dans_le_texte"] = sans_mention  # OCR différent, ou terme dans les métadonnées
    if erreurs:
        sortie["erreurs"] = erreurs
    if exporter:
        if non_finis:
            # v1.0.16 : un seul export, complet, quand tous les articles sont chargés
            sortie["export"] = ("non écrit : des articles sont encore en téléchargement ; "
                                "relancer le même appel, l'export complet sera écrit à la fin")
        else:
            sortie["export"] = _exporter("_".join(a_surligner[:3]) + (f"_{offset}" if offset else ""),
                                         a_exporter)
    return sortie


def _compacter(a: dict) -> dict:
    """Sortie compacte d'un article de impresso_passages (v1.0.16) : le titre une
    seule fois, le texte des passages, sans liens d'image ni métadonnées de bloc."""
    passages, titre = [], a.get("titre")
    for p in a.get("passages", []):
        if p.get("meme_depeche_que"):
            passages.append({"meme_depeche_que": p["meme_depeche_que"]})
            continue
        if not titre and p.get("titre"):
            titre = p["titre"]
        c = {"texte": p.get("passage")}
        if p.get("intertitre"):
            c["intertitre"] = p["intertitre"]
        if p.get("depeche"):
            c["depeche"] = p["depeche"]["groupe_id"]
        if p.get("entites"):
            c["entites"] = p["entites"]
        passages.append(c)
    sortie = {"id": a.get("id"), "date": a.get("date"), "journal": a.get("journal"),
              "titre": (titre or "")[:160] or None, "mentions": a.get("mentions"),
              "lien": a.get("lien"), "passages": passages}
    return {k: v for k, v in sortie.items() if v is not None}


def _exporter_entites(nom: str, agregat: dict) -> dict:
    EXPORTS.mkdir(exist_ok=True)
    base = re.sub(r"[^\w\-]+", "_", nom)[:60].strip("_") or "entites"
    horo = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    inst = re.sub(r"[^\w\-]+", "_", instance_courante())[:20]
    fj = EXPORTS / f"entites_{base}_{horo}_{inst}.json"
    fc = EXPORTS / f"entites_{base}_{horo}_{inst}.csv"
    fj.write_text(json.dumps(agregat, ensure_ascii=False, indent=2), encoding="utf-8")
    with fc.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["type", "libelle", "wikidata", "occurrences", "articles", "premiere_date",
                    "derniere_date", "dates", "formes"])
        for typ, liste in (agregat.get("entites") or {}).items():
            for e in liste:
                w.writerow([typ, e.get("libelle"), e.get("wikidata"), e.get("occurrences"),
                            e.get("articles"), e.get("premiere_date"), e.get("derniere_date"),
                            ", ".join(e.get("dates") or []),
                            " | ".join(f"{k} ×{v}" for k, v in (e.get("formes") or {}).items())])
    return {"json": str(fj), "csv": str(fc)}


@protege
def impresso_entites_articles(
    term: str | None = None,
    variantes: str | list[str] | None = None,
    tous_les_mots: bool = True,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    langue: str | list[str] | None = None,
    pays: str | list[str] | None = None,
    ids: str | list[str] | None = None,
    types: str | list[str] | None = None,
    filtre: str | None = None,
    wikidata_id: str | list[str] | None = None,
    min_occurrences: int = 1,
    max_par_type: int = 25,
    par_article: bool = False,
    formes_non_rattachees: bool = True,
    order_by: Literal["date", "-date", "relevance"] = "date",
    limite: int = 50,
    exporter: bool = False,
    cache_seul: bool = False,
) -> dict:
    """Personnes, lieux, organisations et agences cités dans un ensemble
    d'articles, d'après les entités reconnues par Impresso dans chaque article.

    Les articles se choisissent comme dans impresso_passages : `ids` (liste
    d'identifiants), ou une recherche (term, variantes, dates, journal_id…).
    Les articles déjà lus viennent du cache : aucun appel API, aucun quota.

    Pour chaque entité : libellé et identifiant Wikidata, nombre d'occurrences,
    nombre d'articles, première et dernière date, et formes lues dans le texte
    (ex. « maréchal Pétain »). Le libellé Wikidata est souvent en anglais et le
    rattachement peut se tromper : se fier d'abord aux formes lues.

    - types : 'personnes', 'lieux', 'organisations', 'agences' (défaut : tous).
    - filtre : ne garder que les entités dont le libellé ou une forme contient
      ce texte (ex. 'Koenig', 'Rommel'), accents et casse ignorés.
    - wikidata_id : ne garder que ces entités (ex. 'Q14060').
    - min_occurrences : seuil sur le total des occurrences (défaut 1).
    - max_par_type : entités renvoyées au plus par type (défaut 25, triées par
      occurrences).
    - par_article : ajoute, pour chaque article, ses principales entités.
    - formes_non_rattachees : liste aussi les mentions repérées dans le texte
      qu'aucune entité ne rattache de façon évidente (OCR fautif, nom non lié).
    - exporter : écrit le résultat en JSON et CSV dans exports/.
    - cache_seul : uniquement les articles déjà en cache (réponse immédiate).
    """
    t0 = time.time()
    limite = max(1, min(limite, LIMITE_PASSAGES))
    max_par_type = max(1, min(max_par_type, 200))
    if not (ids or term):
        return {"erreur": "parametres", "message": "Indiquer ids, ou term pour une recherche."}
    voulus = _types_demandes(types)
    if not voulus:
        return {"erreur": "parametres", "message": "types : personnes, lieux, organisations ou agences."}
    qids = set(_variantes(None, wikidata_id))
    f_norm = _normalise(filtre.strip()) if filtre and filtre.strip() else None

    liste_ids, infos, total = _selection(term, variantes, tous_les_mots, date_debut, date_fin,
                                         journal_id, langue, pays, ids, order_by, limite)
    charges, erreurs, hors_cache, non_finis = _charger(liste_ids, cache_seul, t0)

    agr: dict[str, dict[str, dict]] = {t: {} for t in voulus}
    sans: dict[str, dict[str, dict]] = {t: {} for t in voulus}
    articles_out = []
    for item_id, d, _ in charges:
        date = ((d.get("meta") or {}).get("date") or "")[:10] or None
        ne = (d.get("semanticEnrichments") or {}).get("namedEntities") or {}
        resume_art: dict[str, list] = {}
        for cle, typ in TYPES_NE.items():
            if typ not in agr:
                continue
            for e in ne.get(cle) or []:
                eid = e.get("id") or e.get("label")
                if not eid:  # entrée vide renvoyée par l'API (agences)
                    continue
                a = agr[typ].setdefault(eid, {
                    "libelle": e.get("label"), "wikidata": _wikidata(e.get("id")),
                    "occurrences": 0, "articles": 0, "_dates": set(), "_formes": {},
                })
                a["occurrences"] += e.get("count") or 0
                a["articles"] += 1
                if date:
                    a["_dates"].add(date)
            if par_article:
                top = sorted((e for e in ne.get(cle) or [] if e.get("id") or e.get("label")),
                             key=lambda e: -(e.get("count") or 0))[:8]
                if top:
                    resume_art[typ] = [f"{e.get('label')} ×{e.get('count')}" for e in top]
        for m in _mentions_article(d):
            if m["type"] not in agr:
                continue
            eid = m["id"]
            if eid and eid in agr[m["type"]]:
                fo = agr[m["type"]][eid]["_formes"]
                fo[m["forme"]] = fo.get(m["forme"], 0) + 1
            else:
                s = sans[m["type"]].setdefault(m["forme"], {"forme": m["forme"], "n": 0, "_dates": set()})
                s["n"] += 1
                if date:
                    s["_dates"].add(date)
        if par_article:
            articles_out.append({"id": item_id, "date": date, "entites": resume_art})

    # QID à demander à /entities (l'id d'entité d'article est un id Impresso)
    qids_res = _qids_impresso(eid for dico in agr.values() for eid in dico)
    for dico in agr.values():
        for eid, a in dico.items():
            a["wikidata"] = a["wikidata"] or qids_res.get(eid)
            a.setdefault("id_impresso", None if _wikidata(eid) else eid)

    def garder(a: dict) -> bool:
        if a["occurrences"] < min_occurrences:
            return False
        if qids and a["wikidata"] not in qids:
            return False
        if f_norm:
            textes = [a["libelle"] or "", *a["_formes"].keys()]
            return any(f_norm in _normalise(t) for t in textes)
        return True

    entites_out, totaux = {}, {}
    for typ, dico in agr.items():
        gardees = [a for a in dico.values() if garder(a)]
        gardees.sort(key=lambda a: (-a["occurrences"], -a["articles"], a["libelle"] or ""))
        totaux[typ] = len(gardees)
        liste = []
        for a in gardees[:max_par_type]:
            dates = sorted(a.pop("_dates"))
            formes = dict(sorted(a.pop("_formes").items(), key=lambda kv: -kv[1])[:6])
            liste.append({k: v for k, v in {
                **a, "premiere_date": dates[0] if dates else None,
                "derniere_date": dates[-1] if dates else None,
                "dates": dates if len(dates) <= 30 else dates[:30] + ["…"],
                "formes": formes or None,
                "lien_wikidata": f"https://www.wikidata.org/wiki/{a['wikidata']}" if a["wikidata"] else None,
            }.items() if v is not None})
        if liste:
            entites_out[typ] = liste

    sortie = {
        "articles_demandes": len(liste_ids),
        "articles_analyses": len(charges),
        "total_trouves": total if total is not None else len(liste_ids),
        "periode": None,
        "entites_par_type": totaux,
        "entites": entites_out,
    }
    dates_art = sorted(((d.get("meta") or {}).get("date") or "")[:10] for _, d, _ in charges)
    dates_art = [x for x in dates_art if x]
    sortie["periode"] = f"{dates_art[0]} → {dates_art[-1]}" if dates_art else None
    if formes_non_rattachees:
        nr = {}
        for typ, dico in sans.items():
            liste = [s for s in dico.values() if not f_norm or f_norm in _normalise(s["forme"])]
            liste.sort(key=lambda s: -s["n"])
            if liste:
                nr[typ] = [{"forme": s["forme"], "n": s["n"], "dates": sorted(s["_dates"])[:10]}
                           for s in liste[:15]]
        if nr:
            sortie["formes_non_rattachees"] = nr
    if par_article:
        sortie["par_article"] = articles_out
    if total is not None and total > len(liste_ids):
        sortie["suite"] = f"{total - len(liste_ids)} articles non traités : augmenter limite ou affiner."
    if hors_cache:
        sortie["hors_cache"] = hors_cache
        reserves = _reserves(hors_cache)
        if reserves:
            sortie["reserves_autre_instance"] = reserves
            sortie["remarque_cache"] = (
                f"{len(reserves)} article(s) en cache pour une autre instance, non servis "
                f"sur l'instance active ({instance_courante()}). Voir impresso_instance.")
    if non_finis:
        sortie["incomplet"] = _message_incomplet(non_finis)
        sortie["en_attente"] = non_finis
    if erreurs:
        sortie["erreurs"] = erreurs
    sortie["duree_s"] = round(time.time() - t0, 1)
    if exporter:
        sortie["export"] = _exporter_entites(filtre or term or "selection", sortie)
    return sortie


# --------------------------------------------------------------------------
# Lot 2 : reconnaissance d'entités sur un texte libre, recherche sémantique
# --------------------------------------------------------------------------

NER_MAX = 10000          # caractères envoyés au plus par appel NER
NER_DEFAUT = 4000
CANDIDATS_DEFAUT = 50    # voisins demandés en un appel (recherche sémantique)
CANDIDATS_MAX = 100
EMB_MAX = 2000          # caractères au plus pour un embedding (au-delà, le modèle tronque)
TYPES_NER = {
    "pers": "personne", "loc": "lieu", "org": "organisation", "prod": "production",
    "time": "date", "unk": "inconnu",
    "comp.function": "fonction", "comp.title": "titre", "comp.name": "nom",
    "comp.demonym": "gentilé", "comp.qualifier": "qualificatif",
}
MODES_NER = {"ner": "ner", "ner_nel": "ner_nel", "ner-nel": "ner_nel", "nel": "nel"}


def _type_ner(t: str) -> str:
    """'pers.ind' -> 'personne (pers.ind)' ; 'comp.function' -> 'fonction'."""
    t = t or "unk"
    if t in TYPES_NER:
        return TYPES_NER[t]
    racine = TYPES_NER.get(t.split(".")[0])
    return f"{racine} ({t})" if racine else t


def _fenetres_texte(texte: str, motif: re.Pattern, contexte: int, max_n: int) -> list[tuple[int, int, int]]:
    """Fenêtres [debut, fin) autour des mentions, fusionnées, coupées sur des
    mots. Renvoie [(debut, fin, nb_mentions)]."""
    norm = _normalise(texte)
    fen: list[list[int]] = []
    for m in motif.finditer(norm):
        g, d = max(0, m.start() - contexte), min(len(texte), m.end() + contexte)
        if fen and g <= fen[-1][1]:
            fen[-1][1] = max(fen[-1][1], d)
            fen[-1][2] += 1
        else:
            fen.append([g, d, 1])
    sortie = []
    for g, d, n in fen[:max_n]:
        if g > 0:
            g = (texte.find(" ", g) + 1) or g
        if d < len(texte):
            j = texte.rfind(" ", g, d)
            d = j if j > g else d
        sortie.append((g, d, n))
    return sortie


def _textes_source(texte: str | None, id: str | None, surligner, contexte: int,
                   max_passages: int, max_caracteres: int) -> tuple[list[dict], dict]:
    """Textes à traiter : le texte fourni, ou des passages d'un article (autour
    de `surligner`), ou le début de l'article. Renvoie (textes, infos source)."""
    if texte and texte.strip():
        t = texte.strip()
        return [{"texte": t[:max_caracteres], "tronque": len(t) > max_caracteres}], {"source": "texte"}
    if not id:
        raise ValueError("Indiquer texte, ou id (avec éventuellement surligner).")
    d, du_cache = _article_brut(id)
    contenu = (d.get("text") or {}).get("content") or ""
    info = {"source": "article", "id": id, "date": ((d.get("meta") or {}).get("date") or "")[:10] or None,
            "journal": (d.get("meta") or {}).get("mediaTitle"), "depuis_cache": du_cache}
    termes = _variantes(None, surligner)
    if not termes:
        return ([{"texte": contenu[:max_caracteres], "debut": 0, "tronque": len(contenu) > max_caracteres}],
                info)
    try:
        blocs = _blocs(d)
    except Exception:
        blocs = None
    out = []
    for g, fin, n in _fenetres_texte(contenu, _motif(termes), contexte, max_passages):
        p = {"texte": contenu[g:fin][:max_caracteres], "debut": g, "mentions": n,
             "tronque": fin - g > max_caracteres}
        if blocs:
            ctx = _contexte_mise_en_page(blocs, g)
            p.update({k: ctx[k] for k in ("titre", "intertitre", "rubrique", "image_passage", "gallica") if k in ctx})
        out.append(p)
    if not out:
        info["avertissement"] = f"Aucune occurrence de {termes} dans le texte de l'article."
    return out, info


def _ner(texte: str, mode: str) -> tuple[dict, bool]:
    """Appel NER mis en cache. Renvoie (réponse brute, venait_du_cache)."""
    cle = _cle("ner", mode, texte)
    r = _calcul_lire(cle)
    if r is not None:
        return r, True
    fn = {"ner": "ner", "ner_nel": "ner_nel", "nel": "nel"}[mode]
    r = _appel(lambda c: getattr(c.tools, fn)(texte).raw)
    _calcul_ecrire(cle, r)
    return r, False


def _entites_ner(raw: dict, decalage: int, types_voulus: set[str] | None, conf_min: float) -> list[dict]:
    out = []
    for e in raw.get("entities") or []:
        t = e.get("type") or "unk"
        if types_voulus and not any(t == v or t.startswith(v + ".") for v in types_voulus):
            continue
        conf = e.get("confidence") or {}
        if (conf.get("ner") or 0) < conf_min:
            continue
        off = e.get("offset") or {}
        wd = e.get("wikidata") or {}
        item = {
            "type": _type_ner(t),
            "forme": e.get("surfaceForm"),
            "debut": (off.get("start") or 0) + decalage if off else None,
            "fin": (off.get("end") or 0) + decalage if off else None,
            "imbriquee": e.get("isTypeNested") or None,
            "fonction": e.get("function"),
            "nom": e.get("name"),
            "confiance": round(conf["ner"], 3) if conf.get("ner") is not None else None,
            "confiance_lien": round(conf["nel"], 3) if conf.get("nel") is not None else None,
            "wikidata": _wikidata(wd.get("id")) or (wd.get("id") or None),
            "wikipedia": wd.get("wikipediaPageUrl"),
        }
        out.append({k: v for k, v in item.items() if v not in (None, "", False)})
    out.sort(key=lambda x: x.get("debut") or 0)
    return out


@protege
def impresso_ner(
    texte: str | None = None,
    id: str | None = None,
    surligner: str | list[str] | None = None,
    mode: Literal["ner", "ner_nel", "nel"] = "ner_nel",
    types: str | list[str] | None = None,
    confiance_min: float = 0.0,
    contexte: int = 400,
    max_passages: int = 1,
    max_caracteres: int = NER_DEFAUT,
) -> dict:
    """Reconnaissance d'entités nommées (modèle Impresso) sur un texte libre ou
    sur un passage d'article. Utile quand les entités livrées avec l'article ont
    manqué un nom (OCR fautif, page BnF), ou pour un texte venu d'ailleurs
    (citation recopiée de Gallica, fiche MPF39, JO…).

    Source (au choix) :
    - texte : le texte à analyser ;
    - id (+ surligner) : passages de l'article autour des termes de `surligner`
      (même repérage tolérant que impresso_passages : accents, casse, tirets),
      `contexte` caractères de part et d'autre, `max_passages` passages (1 à 3) ;
      sans surligner : le début de l'article.

    - mode : 'ner_nel' (défaut : repérage + lien Wikidata, plus lent), 'ner'
      (repérage seul, rapide), 'nel' (lien seul : entités déjà balisées
      [START]…[END] dans le texte).
    - types : filtre sur les types, ex. 'pers', 'loc', 'org', 'comp.function'
      (grades, fonctions), 'time'. Le modèle distingue aussi titre, nom, gentilé.
    - confiance_min : seuil de confiance du repérage (0 à 1).
    - max_caracteres : longueur envoyée par appel (défaut 4000, max 10000).
    Les résultats sont mis en cache (un même texte n'est analysé qu'une fois).
    Positions (debut, fin) : dans le texte fourni, ou dans le texte de l'article.
    """
    t0 = time.time()
    mode = MODES_NER.get((mode or "").lower(), "")
    if not mode:
        return {"erreur": "parametres", "message": "mode : ner, ner_nel ou nel."}
    max_caracteres = max(200, min(max_caracteres, NER_MAX))
    max_passages = max(1, min(max_passages, 3))
    contexte = max(80, min(contexte, 3000))
    voulus = {t.strip() for t in (types.split(",") if isinstance(types, str) else (types or [])) if t.strip()}
    try:
        textes, info = _textes_source(texte, id, surligner, contexte, max_passages, max_caracteres)
    except ValueError as e:
        return {"erreur": "parametres", "message": str(e)}

    resultats, restants = [], []
    for k, p in enumerate(textes):
        if k and time.time() - t0 > BUDGET_S * 0.6:
            restants.append(k)  # garder du temps : le pont coupe à 60 s
            continue
        raw, du_cache = _ner(p["texte"], mode)
        ents = _entites_ner(raw, p.get("debut", 0) if id and not texte else 0, voulus or None, confiance_min)
        resume: dict[str, list[str]] = {}
        for e in ents:
            if not e.get("imbriquee"):
                f = e.get("forme") or ""
                lst = resume.setdefault(e["type"].split(" (")[0], [])
                s = f + (f" [{e['wikidata']}]" if e.get("wikidata") else "")
                if s not in lst:
                    lst.append(s)
        r = {k2: v for k2, v in p.items() if k2 != "texte"}
        r.update({"texte": p["texte"], "modele": raw.get("modelId"), "depuis_cache": du_cache,
                  "nb_entites": len(ents), "resume": resume, "entites": ents})
        resultats.append(r)
    sortie = {**info, "mode": mode, "passages": resultats, "duree_s": round(time.time() - t0, 1)}
    if restants:
        sortie["incomplet"] = (f"{len(restants)} passage(s) non analysés faute de temps : relancer le "
                               "même appel (les passages déjà faits viennent du cache).")
    return sortie


def _embedding_texte(texte: str) -> tuple[str, bool]:
    cle = _cle("embed_text", "text", texte)
    e = _calcul_lire(cle)
    if e is not None:
        return e, True
    e = _appel(lambda c: c.tools.embed_text(texte, target="text"))
    _calcul_ecrire(cle, e)
    return e, False


def _embedding_article(item_id: str) -> tuple[str | None, bool]:
    cle = _cle("embedding_article", item_id)
    e = _calcul_lire(cle)
    if e is not None:
        return e, True
    liste = _appel(lambda c: c.content_items.get_embeddings(item_id)) or []
    # content-items/<id> : compte dans le quota (même sans le texte)
    _noter_lecture(item_id, instance_courante(), utilisateur())
    e = liste[0] if liste else None
    if e:
        _calcul_ecrire(cle, e)
    return e, False


@protege
def impresso_similaires(
    texte: str | None = None,
    id: str | None = None,
    surligner: str | list[str] | None = None,
    contexte: int = 500,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    langue: str | list[str] | None = None,
    pays: str | list[str] | None = None,
    limite: int = 10,
    offset: int = 0,
    candidats: int = CANDIDATS_DEFAUT,
    term: str | None = None,
    variantes: str | list[str] | None = None,
    tous_les_mots: bool = True,
    par_passage: bool = True,
    articles_longs_max: int = PASSAGE_ARTICLES_MAX,
) -> dict:
    """Recherche sémantique (embeddings Impresso) : articles PROCHES PAR LE SENS,
    même sans les mots exacts, dans une autre langue ou une autre graphie.

    POINT DE DÉPART (au choix)
    - texte : une phrase ou un paragraphe (envoyé au modèle gte-768 d'Impresso,
      2000 caractères au plus), ex. « les prisonniers français libres risquent
      d'être traités comme francs-tireurs » ;
    - id + surligner : le passage de l'article autour de ces termes (conseillé
      pour les pages BnF) ; contexte = caractères gardés (défaut 500) ;
    - id seul : l'embedding de l'article fourni par Impresso.

    DEUX MODES
    1. Sens seul (sans term) : Impresso renvoie les `candidats` voisins les
       plus proches (défaut 50, max 100) dans un index APPROCHÉ, triés par
       pertinence ; la réponse en garde `limite` (1 à 50) à partir de `offset`.
       Score relatif au meilleur résultat de CETTE requête (1,0 = le plus
       proche), non comparable d'une requête à l'autre.
    2. Hybride (term / variantes / tous_les_mots, comme impresso_search) :
       TOUS les articles qui contiennent les mots (jusqu'à 1000) sont classés
       par le serveur au COSINUS RÉEL avec la requête (de -1 à 1, comparable
       d'une requête à l'autre). Classement exhaustif. Conseillé pour un
       événement daté : le sens seul mélange les époques (prisonniers de 1918,
       de 1942, du FLN…). Ex. term='Hakeim', variantes='Hacheim,Hakim'.
       - par_passage (défaut True) : articles longs (≥ 500 mots : pages,
         sommaires, chroniques) réévalués sur leurs passages autour des mots
         (TOUS, jusqu'à articles_longs_max = 200) ; score = meilleur cosinus entre
         l'article et son passage. Leur lecture compte dans le quota.
       - sans_embedding : articles qui contiennent les mots mais qui n'ont pas
         d'embedding chez Impresso — souvent des dépêches courtes et
         pertinentes : À LIRE directement (impresso_passages(ids=[…])).

    FILTRES : date_debut, date_fin ('AAAA-MM-JJ'), journal_id, langue, pays.

    LIMITES (documentation Impresso et tests du 06–07/11/2026)
    - Articles absents de l'index sémantique : OCR-QA < 0,6 ou moins de 200
      caractères. Ils ne remontent jamais en mode 1 ; le mode 2 les liste.
    - Un article où le mot est déformé par l'OCR (« Vir Hacheim ») n'est pas
      trouvé en mode 2 : ajouter la graphie fautive aux variantes.
    - Une requête filtrée renvoie toujours des résultats, même si aucun n'est
      pertinent : lire les résultats avant de conclure.
    - Un article long n'a qu'un vecteur pour tous ses sujets (d'où par_passage).
    - Le même texte peut apparaître dans plusieurs journaux (dépêches) :
      voir impresso_depeches.
    - Durée : 2 s à 3 min chez Impresso. Après ~40 s, l'outil répond
      incomplet=True ; la recherche continue en arrière-plan : relancer le MÊME
      appel 20 à 30 s plus tard, le résultat vient du cache.

    L'article de départ est retiré des résultats. Pour lire les articles
    trouvés : impresso_passages(ids=[...]) ou impresso_entites_articles(ids=[...]).
    """
    t0 = time.time()
    limite = max(1, min(limite, LIMITE_MAX))
    source: dict[str, Any] = {}
    if texte and texte.strip():
        emb, du_cache = _embedding_texte(texte.strip()[:EMB_MAX])
        source = {"source": "texte", "texte": texte.strip()[:300]}
    elif id:
        termes = _variantes(None, surligner)
        textes, info = _textes_source(None, id, termes or None, contexte, 1, EMB_MAX)
        if termes:
            if info.get("avertissement") or not textes:
                return {"erreur": "parametres", "message": info.get("avertissement")}
            t = textes[0]["texte"]
            source = {**info, "source": "passage", "passage": t[:300] + ("…" if len(t) > 300 else "")}
            for k in ("titre", "gallica"):
                if textes[0].get(k):
                    source[k] = textes[0][k]
            emb, du_cache = _embedding_texte(t)
        else:
            emb, du_cache = _embedding_article(id)
            source = {**info, "source": "article (embedding Impresso)"}
            if not emb:
                emb, du_cache = _embedding_texte(textes[0]["texte"][:EMB_MAX])
                source["source"] = "article (début du texte : pas d'embedding fourni par Impresso)"
    else:
        return {"erreur": "parametres", "message": "Indiquer texte, ou id (avec éventuellement surligner)."}

    # v1.0.01 — Documentation Impresso (« Embeddings & semantic search ») :
    # - order_by="-relevance" est obligatoire, sinon l'ordre est quelconque et
    #   le meilleur résultat peut manquer ;
    # - avec un embedding, `limit` fixe le nombre de voisins cherchés dans
    #   l'index approché, et la pagination par offset est approximative.
    # On demande donc tous les candidats en un seul appel (offset 0), puis on
    # découpe localement.
    offset = max(0, offset)
    candidats = max(1, min(candidats, CANDIDATS_MAX))
    besoin = offset + limite + (1 if id else 0)
    demandes = min(max(candidats, besoin), CANDIDATS_MAX)
    mots = _terme(term, tous_les_mots, variantes)  # v1.0.04 : mode hybride
    filtres_mots = dict(date_range=_dates(date_debut, date_fin), newspaper_id=_liste(journal_id),
                        language=_liste(langue), country=_liste(pays))
    appel = lambda c: c.search.find(  # noqa: E731
        term=mots,
        embedding=emb,
        order_by="-relevance",
        date_range=_dates(date_debut, date_fin),
        newspaper_id=_liste(journal_id),
        language=_liste(langue),
        country=_liste(pays),
        limit=demandes,
        offset=0,
    )
    # v1.0.02 : cache du résultat + recherche en arrière-plan bornée à BUDGET_S.
    cle = _cle(f"similaires-v1.0.14-{par_passage}-{articles_longs_max}" if mots else "similaires", str(emb), str(date_debut), str(date_fin), json.dumps(_liste(journal_id)),
               json.dumps(_liste(langue)), json.dumps(_liste(pays)), str(demandes),
               json.dumps(_variantes(term, variantes)), str(tous_les_mots))
    resultat = _calcul_lire(cle)
    resultat_depuis_cache = resultat is not None
    if resultat is None:
        calcul = (lambda: _classement_hybride(  # noqa: E731
            emb, mots, filtres_mots, _variantes(term, variantes), par_passage,
            PASSAGE_SEUIL_MOTS, max(1, min(articles_longs_max, HYBRIDE_MAX)))) if mots else None
        f, lance = _recherche_semantique(cle, appel, calcul=calcul)
        try:
            resultat = f.result(timeout=max(1.0, BUDGET_S - (time.time() - t0)))
        except DelaiDepasse:
            ecoule = round(time.time() - lance)
            return {
                **source,
                "incomplet": True,
                "etat": "recherche en cours chez Impresso",
                "message": (f"La recherche sémantique tourne depuis {ecoule} s (elle prend souvent "
                            "25 à 60 s). Elle continue en arrière-plan : relancer EXACTEMENT le même "
                            "appel dans 20 à 30 s, le résultat sera servi depuis le cache. Avec une "
                            "période plus courte (date_debut, date_fin) ou moins de candidats, "
                            "la recherche est plus rapide."),
                "candidats_demandes": demandes,
                "duree_s": round(time.time() - t0, 1),
            }
    tous = []
    for d in resultat.get("data", []):
        if id and d.get("id") == id:
            continue
        a = _resume_article(d)
        for k in ("cosinus", "score", "relevanceScore", "similarity"):
            if d.get(k) is not None:
                a["score"] = d[k]
                break
        for k in ("cosinus_article", "cosinus_passage", "meilleur_passage"):  # v1.0.12
            if d.get(k) is not None:
                a[k] = d[k]
        tous.append({k: v for k, v in a.items() if v is not None})
    # Sécurité : tri par score décroissant (stable : garde l'ordre de l'API à égalité).
    tous.sort(key=lambda a: -(a["score"] if isinstance(a.get("score"), (int, float)) else -1))
    for rang, a in enumerate(tous, start=1):
        a["rang"] = rang
    articles = tous[offset:offset + limite]
    hybride = {}
    if mots:
        n = resultat.get("sous_ensemble") or 0
        examines = resultat.get("examines", 0)
        nb_sans = resultat.get("nb_sans_embedding", 0)
        hybride = {"mode": "hybride (mots-clés + sens, classé par le serveur)",
                   "mots": _variantes(term, variantes),
                   "articles_contenant_les_mots": n,
                   "articles_classes": len(tous),
                   "tri": "cosinus réel avec la requête (de -1 à 1 ; comparable d'une requête à l'autre)",
                   "score": "cosinus"}
        if n == 0:
            hybride["message"] = ("Aucun article ne contient ces mots avec ces filtres : essayer "
                                  "d'autres graphies (variantes) ou élargir la période.")
        else:
            hybride["classement"] = (f"exhaustif : les {n} articles contenant les mots ont été examinés"
                                     if examines >= n else
                                     f"partiel : {examines} premiers articles examinés sur {n} (maximum "
                                     f"{HYBRIDE_MAX}) : restreindre la période ou les journaux")
        if nb_sans:
            hybride["sans_embedding"] = {
                "nombre": nb_sans,
                "explication": ("articles qui contiennent les mots mais n'ont pas d'embedding chez "
                                "Impresso (OCR-QA < 0,6 ou moins de 200 caractères) : non classés "
                                "par le sens, à lire directement"),
                "ids": [d.get("id") for d in resultat.get("sans_embedding", [])][:50],
            }
        if resultat.get("par_passage"):
            pp = resultat["par_passage"]
            hybride["par_passage"] = {
                **pp,
                "explication": (f"articles d'au moins {pp.get('seuil_mots')} mots : passages autour des "
                                "mots encodés (tools.embed_text) ; score = meilleur cosinus entre "
                                "l'article entier et son meilleur passage (cosinus_article, "
                                "cosinus_passage, meilleur_passage). articles_lus = lectures comptées "
                                "dans le quota."),
            }
    else:
        hybride = {"mode": "sémantique seule",
                   "tri": "pertinence (order_by=-relevance)",
                   "score": "relatif au meilleur résultat de cette requête (1,0 = le plus proche)"}

    sortie_avert = {}
    if besoin > CANDIDATS_MAX and not mots:
        sortie_avert["avertissement"] = (f"offset + limite dépasse {CANDIDATS_MAX} candidats : "
                                         "la fin de la liste n'est pas disponible.")
    return {
        **source,
        "modele": emb.split(":", 1)[0] if isinstance(emb, str) and ":" in emb else None,
        "embedding_depuis_cache": du_cache,
        **hybride,
        "total": resultat.get("total"),
        "resultat_depuis_cache": resultat_depuis_cache,
        "duree_recherche_impresso_s": resultat.get("duree_recherche_s"),
        **({} if mots else {"candidats_demandes": demandes, "candidats_recus": len(tous)}),
        "offset": offset,
        "articles": articles,
        "ids": [a["id"] for a in articles],
        **sortie_avert,
        "duree_s": round(time.time() - t0, 1),
    }


# --------------------------------------------------------------------------
# v1.0.07 — Propagation des dépêches (réutilisation de texte, text_reuse)
# --------------------------------------------------------------------------
#
# Impresso a repéré les passages de texte repris d'un journal à l'autre
# (dépêches d'agence, communiqués). Un « groupe » (cluster) réunit les
# passages d'un même texte ; chaque passage pointe vers un article.

_ID_ARTICLE = re.compile(r"^(?P<journal>.+)-(?P<date>\d{4}-\d{2}-\d{2})-(?P<edition>[a-z])-i(?P<num>\d+)$")
_AGENCES = [
    ("Reuter", r"\bReuter"), ("Havas", r"\bHavas\b"), ("OFI", r"\bO\.?\s?F\.?\s?I\b"),
    ("DNB", r"\bD\.?\s?N\.?\s?B\b"), ("Stefani", r"\bStefani\b"), ("United Press", r"\bUnited\s+Pre"),
    ("Exchange", r"\bExchange\b"), ("Associated Press", r"\bAssociated\s+Press\b"),
    ("ATS", r"\bA\.?\s?T\.?\s?S\b|\(ag\.?\)|\bag\.\s"), ("Tass", r"\bTass\b"), ("Extel", r"\bExtel\b"),
    ("Domei", r"\bDomei\b"), ("AFP", r"\bA\.?\s?F\.?\s?P\b"),
]
_COMMUNIQUES = [
    ("communiqué allemand", r"communiqu[ée]s?\s+(?:officiels?\s+)?allemands?|\bOKW\b|Oberkommando\s+der\s+Wehrmacht|Wehrmachtsbericht|(?<!italienische )(?<!italienischer )Wehrmachtbericht|deutsche[rn]?\s+Heeresbericht"),
    ("communiqué italien", r"communiqu[ée]s?\s+(?:officiels?\s+)?italiens?|forces\s+armées\s+italiennes|italienische[rn]?\s+(?:Wehrmacht|Heeres)bericht|italienische[rn]?\s+Hauptquartier"),
    ("communiqué britannique", r"communiqu[ée]s?\s+(?:officiels?\s+)?(?:\w?ritanniques?|anglais)|communiqu[ée].{0,30}Moyen[- ]Orient|GQG\s+du\s+Moyen|G\.\s?Q\.\s?G\.\s+du\s+Moyen|britische[rn]?\s+Heeresbericht|Middle\s+East\s+communiqu"),
    ("communiqué soviétique", r"communiqu[ée]s?\s+(?:officiels?\s+)?(?:soviétiques?|russes?)|sowjetische[rn]?\s+Heeresbericht"),
    ("communiqué français", r"communiqu[ée]s?\s+(?:officiels?\s+)?français|Comité\s+national\s+(?:de\s+la\s+)?France\s+libre|Französische[sn]?\s+Nationalkomitee"),
    ("communiqué américain", r"communiqu[ée]s?\s+(?:officiels?\s+)?américains?|amerikanische[rn]?\s+Heeresbericht"),
    ("communiqué japonais", r"communiqu[ée]s?\s+(?:officiels?\s+)?japonais|japanische[rn]?\s+Heeresbericht"),
]
DEPECHES_TAILLE_MAX = 100   # au-delà : groupes de bruit (annonces, emprunts : c307 = 42 220 passages)


def _agences(texte: str) -> list[str]:
    return [nom for nom, motif in _AGENCES if re.search(motif, texte or "")]


def _sources(texte: str) -> list[str]:
    """Agences et communiqués officiels cités dans l'extrait (v1.0.08).
    v1.0.09 : les mots coupés en fin de ligne (« com- muniqué ») sont recollés."""
    texte = re.sub(r"(\w)[-­¬]\s+(\w)", r"\1\2", texte or "")
    return _agences(texte) + [nom for nom, motif in _COMMUNIQUES
                              if re.search(motif, texte, re.IGNORECASE)]


def _noms_journaux() -> dict[str, str]:
    try:
        return {j.get("id"): j.get("nom") for j in _journaux_complets().get("journaux", []) if j.get("id")}
    except Exception:
        return {}


def _passages_groupe(cid: str, n: int) -> dict:
    cle = _cle("tr_passages", cid, str(n))
    memo = _calcul_lire(cle)
    if memo is not None:
        return memo
    r = _appel(lambda c: c.text_reuse.passages.find(cluster_id=cid, order_by="date", limit=n))
    data = {"total": r.total, "data": r.raw.get("data", [])}
    _calcul_ecrire(cle, data)
    return data


def _decrire_groupe(g: dict, passages: dict | None, noms: dict) -> dict:
    tc = g.get("timeCoverage") or {}
    debut, fin = tc.get("startDate"), tc.get("endDate")
    delai = None
    try:
        delai = (dt.date.fromisoformat(fin[:10]) - dt.date.fromisoformat(debut[:10])).days
    except Exception:
        pass
    extrait = (g.get("textSample") or "").replace("\n", " ")
    sortie = {
        "groupe_id": g.get("id"),
        "taille": g.get("clusterSize"),
        "recouvrement_pct": round(g["lexicalOverlap"], 1) if isinstance(g.get("lexicalOverlap"), (int, float)) else None,
        "premiere_date": (debut or "")[:10] or None,
        "derniere_date": (fin or "")[:10] or None,
        "delai_jours": delai,
        "sources_citees": _sources(extrait),
        "extrait": extrait[:500] + ("…" if len(extrait) > 500 else ""),
    }
    if passages is None:
        sortie["reprises"] = "non chargées faute de temps : relancer le même appel (cache)"
        return sortie
    reprises = []
    for p in passages.get("data", []):
        aid = p.get("contentItemId") or ""
        m = _ID_ARTICLE.match(aid)
        jid = m.group("journal") if m else None
        reprises.append({k: v for k, v in {
            "date": m.group("date") if m else None,
            "journal": noms.get(jid) or jid,
            "journal_id": jid,
            "article_id": aid or None,
            "position": ((p.get("offset") or {}).get("start"), (p.get("offset") or {}).get("end")),
            "lien": _lien_article(aid) if aid else None,
        }.items() if v is not None})
    reprises.sort(key=lambda r: (r.get("date") or "9999", r.get("journal_id") or ""))
    journaux = []
    for r in reprises:
        if r.get("journal_id") and r["journal_id"] not in journaux:
            journaux.append(r["journal_id"])
    sortie["journaux"] = [noms.get(j) or j for j in journaux]
    if reprises:
        jour1 = reprises[0].get("date")
        premiers = [r for r in reprises if r.get("date") == jour1]
        sortie["premiere_publication"] = {"date": jour1,
                                          "journaux": list(dict.fromkeys(r.get("journal") for r in premiers)),
                                          "articles": [r.get("article_id") for r in premiers]}
    sortie["reprises"] = reprises
    if (passages.get("total") or 0) > len(reprises):
        sortie["reprises_non_affichees"] = passages["total"] - len(reprises)
    return sortie


@protege
def impresso_depeches(
    term: str | None = None,
    variantes: str | list[str] | None = None,
    groupe_id: str | None = None,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    langue: str | list[str] | None = None,
    pays: str | list[str] | None = None,
    taille_min: int = 2,
    taille_max: int = DEPECHES_TAILLE_MAX,
    delai_max: int | None = None,
    recouvrement_min: float | None = None,
    limite: int = 10,
    reprises_par_groupe: int = 15,
) -> dict:
    """Propagation des dépêches : textes REPRIS d'un journal à l'autre (réutilisation
    de texte détectée par Impresso : dépêches d'agence, communiqués, discours).

    Pour chaque groupe (un même texte repris) : nombre de reprises, recouvrement
    du texte (%), première et dernière date, délai en jours, agences citées dans
    l'extrait (Reuter, Havas, DNB, ATS…, communiqués officiels), extrait lisible, et la liste des
    reprises par date (journal, article, position dans le texte, lien).
    Synthèse : journaux qui reprennent le plus, et journaux qui publient en premier.

    - term / variantes : mot du texte repris (variantes cherchées une à une puis
      fusionnées), ex. term='Hakeim', variantes='Hacheim'.
    - groupe_id : détailler un groupe précis (ex. 'tr-all-v1-24-c34360149249').
    - filtres : date_debut, date_fin, journal_id, langue, pays.
    - taille_min / taille_max : nombre de reprises du groupe (défaut 2 à 100 ;
      au-delà, ce sont surtout des annonces et formules répétées).
    - delai_max : écart maximal en jours entre première et dernière reprise ;
      recouvrement_min : part de texte commun minimale (0 à 100).
    - limite : groupes (1 à 30, défaut 10) ; reprises_par_groupe : 1 à 50.
    Sources citées : agences (Reuter, Havas, DNB, ATS, United Press…) et
    communiqués officiels (allemand / OKW, italien, britannique, soviétique,
    France libre…) repérés dans l'extrait.
    Le texte des reprises n'est pas fourni par l'API (titres sous droits) : pour
    le lire, impresso_passages(ids=[article_id…]). Ne consomme pas de quota.
    """
    t0 = time.time()
    limite = max(1, min(limite, 30))
    reprises_par_groupe = max(1, min(reprises_par_groupe, 50))
    noms = _noms_journaux()
    if groupe_id:
        groupes = []
        p = _passages_groupe(groupe_id, reprises_par_groupe)
        g = {"id": groupe_id, "clusterSize": p.get("total")}
        detail = _decrire_groupe(g, p, noms)
        if detail.get("reprises") and isinstance(detail["reprises"], list):
            dates = [r["date"] for r in detail["reprises"] if r.get("date")]
            if dates:
                detail["premiere_date"], detail["derniere_date"] = min(dates), max(dates)
                detail["delai_jours"] = (dt.date.fromisoformat(max(dates)) - dt.date.fromisoformat(min(dates))).days
        for k in ("recouvrement_pct", "extrait", "sources_citees"):
            detail.pop(k, None)
        return {"groupe": detail, "duree_s": round(time.time() - t0, 1)}

    filtres = dict(
        cluster_size=(max(2, taille_min), max(taille_min, taille_max)),
        date_range=_dates(date_debut, date_fin),
        newspaper_id=_liste(journal_id), language=_liste(langue), country=_liste(pays),
    )
    if delai_max is not None:
        filtres["day_delta"] = (0, max(0, delai_max))
    if recouvrement_min is not None:
        filtres["lexical_overlap"] = (int(recouvrement_min), 100)
    termes = _variantes(term, variantes)[:6] or [None]
    vus: dict[str, dict] = {}
    totaux = {}
    # v1.0.08 : l'API renvoie souvent le même groupe plusieurs fois dans une page.
    # On demande une marge (3 × limite) et, si besoin, jusqu'à 3 pages par mot.
    page = min(max(limite * 3, 10), 90)
    for t in termes:
        uniques_t, offset = set(), 0
        for _ in range(3):
            r = _appel(lambda c, t=t, o=offset: c.text_reuse.clusters.find(
                term=t, order_by="-passages-count", limit=page, offset=o, **filtres))
            totaux[t or "(tous)"] = r.total
            data = r.raw.get("data", [])
            for g in data:
                if g.get("id"):
                    uniques_t.add(g["id"])
                    vus.setdefault(g["id"], g)
            offset += len(data)
            if not data or offset >= (r.total or 0) or len(uniques_t) >= limite:
                break
    groupes = sorted(vus.values(), key=lambda g: -(g.get("clusterSize") or 0))[:limite]

    # Reprises de chaque groupe : en parallèle (2 à la fois), dans la limite de BUDGET_S.
    futures = {g["id"]: _pool.submit(contextvars.copy_context().run, _passages_groupe, g["id"], reprises_par_groupe)
               for g in groupes}
    wait(list(futures.values()), timeout=max(1.0, BUDGET_S - (time.time() - t0)))
    details, erreurs, non_finis = [], [], 0
    for g in groupes:
        f = futures[g["id"]]
        p = None
        if f.done():
            if f.exception() is not None:
                erreurs.append({"groupe_id": g["id"], "erreur": f"{type(f.exception()).__name__}: {str(f.exception())[:200]}"})
            else:
                p = f.result()
        else:
            non_finis += 1
        details.append(_decrire_groupe(g, p, noms))

    reprend, premiers = {}, {}
    for d in details:
        if isinstance(d.get("reprises"), list):
            for j in d.get("journaux", []):
                reprend[j] = reprend.get(j, 0) + 1
            for pj in d.get("premiere_publication", {}).get("journaux", []):
                premiers[pj] = premiers.get(pj, 0) + 1
    sortie = {
        "mots": [t for t in termes if t],
        "groupes_trouves": totaux,
        "filtres": {"taille": f"{filtres['cluster_size'][0]} à {filtres['cluster_size'][1]} reprises",
                    **({"delai_max_jours": delai_max} if delai_max is not None else {}),
                    **({"recouvrement_min_pct": recouvrement_min} if recouvrement_min is not None else {})},
        "groupes": details,
        "synthese": {
            "journaux_qui_reprennent_le_plus": dict(sorted(reprend.items(), key=lambda x: -x[1])[:15]),
            "journaux_premiers_a_publier": dict(sorted(premiers.items(), key=lambda x: -x[1])[:15]),
            "remarque": ("sur les groupes et les reprises AFFICHÉS seulement (augmenter limite et "
                         "reprises_par_groupe pour une synthèse complète) ; les journaux parus le "
                         "même premier jour comptent tous"),
        },
        "duree_s": round(time.time() - t0, 1),
    }
    if non_finis:
        sortie["incomplet"] = (f"reprises de {non_finis} groupe(s) non chargées faute de temps : "
                               "relancer le même appel (les groupes déjà faits viennent du cache).")
    if erreurs:
        sortie["erreurs"] = erreurs
    return sortie


@protege
def impresso_article(id: str, max_caracteres: int = TEXTE_MAX_DEFAUT) -> dict:
    """Métadonnées et texte OCR complet d'un article (ex. 'GDL-1940-06-18-a-i0012').

    max_caracteres tronque le texte (0 = pas de limite). L'OCR peut être bruité.
    Attention : les numéros BnF sont souvent des pages entières très longues ;
    pour n'en lire que l'essentiel, utiliser impresso_passages(ids=[...]).
    """
    d, _ = _article_brut(id)
    texte = (d.get("text") or {}).get("content") or ""
    out = _resume_article(d)
    out.pop("extrait", None)
    gallica = _gallica_article(d)           # v1.1.02 : titres BnF
    if gallica:
        out["gallica"] = gallica
    out["texte_tronque"] = bool(max_caracteres and len(texte) > max_caracteres)
    out["texte"] = texte[:max_caracteres] if max_caracteres else texte
    return out


@protege
def impresso_gallica(source: str, vue: int | None = None) -> dict:
    """Liens Gallica (BnF) d'une image, d'une page ou d'un numéro, sans quota ni appel réseau.

    source : URL IIIF Gallica (aperçu d'image Impresso, page, info.json), lien
    gallica.bnf.fr/ark:/12148/… ou identifiant ARK seul (ex. 'bpt6k567544t').
    vue : numéro de vue à utiliser (en général la page), si la source n'en a pas.

    Renvoie : lien permanent (ARK, à utiliser pour citer), visionneuse et zoom à la
    bonne page, image seule réduite et en pleine résolution (si l'URL contient la
    zone), page entière, document, manifeste IIIF et notice.
    Les liens s'ouvrent dans un navigateur ; le serveur ne télécharge rien depuis
    Gallica (qui refuse les programmes). Titres suisses et luxembourgeois : pas de
    lien Gallica (utiliser le lien Impresso de l'article).
    """
    liens = liens_gallica(source, vue)
    if not liens:
        return {"erreur": "pas_gallica",
                "message": ("Source non reconnue comme document Gallica (URL IIIF ou lien "
                            "gallica.bnf.fr/ark:/12148/…, ou ARK de la forme bpt6k…). Les images "
                            "des titres suisses et luxembourgeois (aperçu not-allowed.png) n'ont "
                            "pas d'équivalent sur Gallica.")}
    return liens


# --------------------------------------------------------------------------
# Images (v1.1.03). Appels HTTP directs : impresso-py n'expose ni les facettes
# images, ni un filtre « une » utilisable (images.find(is_front=True) plante).
# Constats de l'exploration (03/12/2026) : seuls deux niveaux de classification
# sont remplis (image / non-image, et le type d'image) ; titres BnF = légende +
# aperçu Gallica, sans lien vers l'article ; titres suisses = lien vers l'article,
# ni légende ni aperçu ; le filtre « une » ne sait que restreindre à la une.

TYPES_IMAGE = {   # code de l'API -> libellé français
    "human_rep_scene": "scène (personnages)",
    "human_rep_portrait": "portrait",
    "human_rep_fashion_visual": "mode",
    "scenery_landscape": "paysage",
    "caricature_humoristic_drawing": "caricature ou dessin humoristique",
    "comic_strip": "bande dessinée",
    "illustrated_story": "histoire illustrée",
    "game": "jeu",
    "graph": "graphique",
    "technical_drawing": "dessin technique",
    "map_geopolitical": "carte géopolitique",
    "map_physical_or_roadmap": "carte physique ou routière",
    "map_plan": "plan",
    "map_weather": "carte météo",
    "map_geological": "carte géologique",
    "weather_infographic": "infographie météo",
    "non_figurative_visual_content": "contenu non figuratif",
    "object": "objet",
    "ornament_illustrated_title": "ornement ou titre illustré",
    "other": "autre",
}
LIBELLES_IMAGE = {   # libellé anglais renvoyé par l'API -> code
    "Human Representation - Scene": "human_rep_scene",
    "Human Representation - Portrait": "human_rep_portrait",
    "Human Representation - Fashion Visual": "human_rep_fashion_visual",
    "Scenery or Landscape": "scenery_landscape",
    "Caricature or Humoristic Drawing": "caricature_humoristic_drawing",
    "Comic Strip": "comic_strip", "Illustrated Story": "illustrated_story", "Game": "game",
    "Graph": "graph", "Technical Drawing": "technical_drawing",
    "Map - Geopolitical": "map_geopolitical", "Map - Physical or Roadmap": "map_physical_or_roadmap",
    "Map - Plan": "map_plan", "Map - Weather": "map_weather", "Map - Geological": "map_geological",
    "Weather Infographic": "weather_infographic",
    "Non-Figurative Visual Content": "non_figurative_visual_content",
    "Object": "object", "Ornament or Illustrated Title": "ornament_illustrated_title",
    "Other": "other",
}
_ALIAS_IMAGE = {   # mots français acceptés -> code(s)
    "scene": ["human_rep_scene"], "personnages": ["human_rep_scene"],
    "portrait": ["human_rep_portrait"], "portraits": ["human_rep_portrait"],
    "mode": ["human_rep_fashion_visual"], "paysage": ["scenery_landscape"],
    "paysages": ["scenery_landscape"], "caricature": ["caricature_humoristic_drawing"],
    "dessin_humoristique": ["caricature_humoristic_drawing"],
    "bande_dessinee": ["comic_strip"], "bd": ["comic_strip"],
    "histoire_illustree": ["illustrated_story"], "jeu": ["game"], "graphique": ["graph"],
    "dessin_technique": ["technical_drawing"],
    "carte": ["map_geopolitical", "map_physical_or_roadmap", "map_plan", "map_weather",
              "map_geological"],
    "cartes": ["map_geopolitical", "map_physical_or_roadmap", "map_plan", "map_weather",
               "map_geological"],
    "carte_geopolitique": ["map_geopolitical"], "carte_physique": ["map_physical_or_roadmap"],
    "carte_routiere": ["map_physical_or_roadmap"], "plan": ["map_plan"],
    "carte_meteo": ["map_weather"], "carte_geologique": ["map_geological"],
    "meteo": ["map_weather", "weather_infographic"],
    "infographie_meteo": ["weather_infographic"], "non_figuratif": ["non_figurative_visual_content"],
    "objet": ["object"], "ornement": ["ornament_illustrated_title"],
    "titre_illustre": ["ornament_illustrated_title"], "autre": ["other"],
}
_FACETTES_IMAGE = {"type": ("imageContentType", 20, "-count"),
                   "journal": ("newspaper", 100, "-count"),
                   "annee": ("year", 400, "value"),
                   "image": ("imageVisualContent", 2, "-count")}


def _cle_type(v: str) -> str:
    v = unicodedata.normalize("NFD", v.strip().lower())
    v = "".join(c for c in v if unicodedata.category(c) != "Mn")
    return re.sub(r"[\s\-']+", "_", v)


def _types_image(valeur: str | list[str] | None) -> list[str]:
    """'carte' -> 5 codes de cartes ; 'portrait, caricature' -> 2 codes ;
    accepte aussi les codes de l'API et les libellés anglais. Lève ValueError sinon."""
    if not valeur:
        return []
    vals = valeur.split(",") if isinstance(valeur, str) else list(valeur)
    codes: list[str] = []
    inconnus = []
    for v in vals:
        v = (v or "").strip()
        if not v:
            continue
        cle = _cle_type(v)
        trouve = (_ALIAS_IMAGE.get(cle) or ([cle] if cle in TYPES_IMAGE else None)
                  or ([LIBELLES_IMAGE[v]] if v in LIBELLES_IMAGE else None))
        if not trouve:
            inconnus.append(v)
            continue
        codes += [c for c in trouve if c not in codes]
    if inconnus:
        raise ValueError(
            f"type_image inconnu : {', '.join(inconnus)}. Valeurs possibles : "
            + ", ".join(sorted(k for k in _ALIAS_IMAGE)) + " ; ou un code : "
            + ", ".join(TYPES_IMAGE))
    return codes


def _expression_legende(t: str) -> str:
    """v1.1.06 : un nom composé (« Sully-sur-Loire », « Saint-Jean d'Angély »,
    « Beaune la Rolande ») est cherché comme une EXPRESSION. Sans guillemets, l'API
    le découpe en mots reliés par OU : « sur » ou « la » trouvaient alors des milliers
    d'images (constaté le 03/12 : 18 556 au lieu d'une trentaine)."""
    t = t.strip()
    if t.startswith('"') or not re.search(r"[^\w]", t):
        return t
    return '"' + t.replace('"', " ") + '"'


def _legende_par_filtre(termes: list[str], pour_facette: bool) -> bool:
    """v1.1.04 : la légende passe par le filtre « title », sauf pour une expression
    (guillemets ou plusieurs mots), qui garde le paramètre « term » de /images.
    Constat du 03/12 : « term » + filtre d'exclusion (non-images) = 0 résultat,
    alors que le filtre « title » + exclusion fonctionne (goumiers : 28)."""
    if not termes:
        return False
    if pour_facette or len(termes) > 1:
        return True
    t = termes[0].strip()
    return not (t.startswith('"') or " " in t)


def _filtres_images(termes: list[str], types: list[str], images_seulement: bool,
                    date_debut, date_fin, journal_id, une, numero,
                    pour_facette: bool, vecteur: str | None = None) -> str | None:
    """Filtres encodés comme le fait impresso-py (protobuf base64)."""
    from impresso.api_models import Filter, Q, QItem
    from impresso.util.filters import filters_as_protobuf

    def f(type_, valeurs, contexte="include"):
        return Filter(type=type_, q=[QItem(v) for v in valeurs], context=contexte,
                      daterange=None, uids=None)

    filtres = []
    # Légende : filtre « title » (mot seul, variantes, facettes) ou paramètre « term »
    # de /images pour une expression (voir _legende_par_filtre).
    par_filtre = _legende_par_filtre(termes, pour_facette)
    if par_filtre:
        filtres.append(f("title", [_expression_legende(t) for t in termes]))
    if types:
        filtres.append(f("image_content_type", types))
    if images_seulement:
        if termes and not par_filtre:
            # avec « term », l'exclusion vide le résultat : on garde les seules images
            # classées « image » (les rares images sans classification sont écartées)
            filtres.append(f("image_visual_content", ["image"]))
        else:
            filtres.append(f("image_visual_content", ["not_image"], "exclude"))
    plage = _dates(date_debut, date_fin)
    if plage is not None:
        filtres.append(Filter(type="daterange", q=Q(DateRange._as_filter_value(plage)),
                              context="include", daterange=None, uids=None))
    journaux = [j.strip() for j in (journal_id.split(",") if isinstance(journal_id, str)
                                    else journal_id or []) if j and j.strip()]
    if journaux:
        filtres.append(f("newspaper", journaux))
    if une:
        filtres.append(f("is_front", ["true"]))
    if numero:
        filtres.append(f("issue", [numero.strip()]))
    if vecteur:                       # « <modèle>:<base64>:<k> » (k voisins demandés)
        filtres.append(f("embedding", [vecteur]))
    return filters_as_protobuf(filtres)


def _images_http(chemin: str, params: dict | None = None, timeout: float = 60,
                 corps: dict | None = None) -> dict:
    """Appel direct à l'API (images, facettes images ; POST avec `corps` pour le
    calcul de vecteurs), avec renouvellement du jeton."""
    import httpx
    from impresso_auth import lire_jeton

    def appel():
        jeton, _ = lire_jeton()
        entetes = {"Authorization": f"Bearer {jeton}"}
        if corps is not None:
            return httpx.post(f"{api_url()}{chemin}", json=corps, headers=entetes,
                              timeout=timeout)
        return httpx.get(f"{api_url()}{chemin}", params=params, headers=entetes,
                         timeout=timeout)

    r = appel()
    noter_ratelimit(r)
    if r.status_code == 401 and forcer_renouvellement():
        r = appel()
        noter_ratelimit(r)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code} sur {chemin} : {r.text[:400]}")
    return r.json()


def _image_vue(img: dict) -> dict:
    """Vue d'une image pour l'assistant : type en français, liens Gallica ou Impresso."""
    types = img.get("imageTypes") or {}
    code = LIBELLES_IMAGE.get(types.get("visualContentType"))
    legende = (img.get("caption") or "").strip()
    if legende in ("", "Untitled"):
        legende = None
    elif legende == "[REDACTED]":
        legende = "(masquée : droits)"
    apercu = img.get("previewUrl") or ""
    gallica = liens_gallica(apercu)
    vue = {
        "id": img.get("id"),
        "date": str(img.get("date") or "")[:10] or None,
        "journal": (img.get("mediaSourceRef") or {}).get("name"),
        "journal_id": (img.get("mediaSourceRef") or {}).get("id"),
        "page": (img.get("pageNumbers") or [None])[0],
        "legende": legende,
        "type": TYPES_IMAGE.get(code) if code else types.get("visualContentType"),
        "type_code": code,
    }
    if types.get("visualContent") == "Not an Image":
        vue["type"] = "pas une image (classée « non-image »)"
    if gallica:
        vue["gallica"] = {k: gallica[k] for k in ("lien_permanent", "visionneuse", "image")
                          if k in gallica}
    elif "not-allowed" in apercu:
        vue["apercu"] = "non visible (droits)"
    elif apercu:
        vue["apercu"] = apercu
    if img.get("contentItemId"):
        vue["article"] = img["contentItemId"]
        vue["lien_article"] = _lien_article(img["contentItemId"])
    elif img.get("issueId"):
        vue["lien_numero"] = f"{APP}/issue/{img['issueId']}/view"
    return {k: v for k, v in vue.items() if v is not None}


@protege
def impresso_images(
    term: str | None = None,
    variantes: str | list[str] | None = None,
    type_image: str | list[str] | None = None,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    une: bool | None = None,
    numero: str | None = None,
    images_seulement: bool = True,
    repartition: Literal["type", "journal", "annee", "image"] | None = None,
    order_by: Literal["date", "-date"] | None = None,
    limite: int = 10,
    offset: int = 0,
) -> dict:
    """Recherche d'images de presse (photos, dessins, cartes…) — sans quota.

    - term : mot ou expression cherché dans la LÉGENDE ('tirailleurs',
      '"tirailleurs sénégalais"' entre guillemets pour l'expression exacte).
      variantes : autres graphies ou lieux, combinés en OU (ex. ["Hakeim", "Hacheim"] ;
      un nom composé comme "Sully-sur-Loire" est cherché tel quel, comme une expression).
    - type_image : 'portrait', 'scene' (personnages), 'carte' (toutes les cartes),
      'carte_geopolitique', 'caricature', 'paysage', 'bande_dessinee', 'graphique',
      'plan', 'meteo', 'objet', 'ornement', 'mode', 'jeu'… (plusieurs = OU) ; les
      codes de l'API (ex. 'map_geopolitical') sont aussi acceptés.
    - date_debut / date_fin : 'AAAA-MM-JJ' ; journal_id : 'lematin', 'GDL'… (OU) ;
      une : True = images de la une seulement ; numero : identifiant d'un numéro
      (ex. 'lematin-1905-03-15-a') = toutes ses images.
    - images_seulement (défaut True) : écarte les éléments classés « non-image ».
    - repartition : 'type', 'journal', 'annee' ou 'image' = comptage des images
      correspondantes (avec limite=0 pour n'avoir que le comptage).
    - order_by : 'date' ou '-date' ; limite : 0 à 100 ; offset : pagination.

    Ce qu'il faut savoir :
    - Titres BnF (Le Matin, Le Petit Parisien, L'Œuvre, Excelsior, L'Ouest-Éclair…) :
      légende OCR et liens Gallica (lien permanent à citer, image seule) à ouvrir
      dans un navigateur, mais pas de lien vers l'article.
    - Titres suisses et luxembourgeois : pas de légende ni d'aperçu (droits), mais
      lien vers l'article Impresso qui contient l'image. Une recherche par légende
      ne trouve donc que des images BnF.
    - Légendes OCR : prévoir des variantes ; « Untitled » = sans légende.
    - La classification est automatique (approximative). Les recherches d'images
      ne lisent aucun texte d'article : pas de quota.
    """
    from urllib.parse import quote
    termes = _variantes(term, variantes)
    try:
        types = _types_image(type_image)
    except ValueError as e:
        return {"erreur": "type_image", "message": str(e)}
    notes = []
    if une is False:
        notes.append("une=False ignoré : l'API ne sait filtrer que les images de la une (une=True).")
        une = None
    limite = max(0, min(int(limite or 0), 100))
    sortie: dict = {}
    if limite or not repartition:
        # v1.1.09 : avec un numéro, l'exclusion des non-images par l'API vide la liste
        # (constaté le 04/12 : lematin-1905-03-15-a, 0 image au lieu de 9) ; on lit tout
        # le numéro (100 images au plus) et le serveur écarte lui-même les non-images.
        local = bool(numero and images_seulement)
        params = ({"limit": IMAGES_PAGE, "offset": 0} if local
                  else {"limit": max(limite, 1), "offset": max(0, offset)})
        pb = _filtres_images(termes, types, images_seulement and not local, date_debut,
                             date_fin, journal_id, une, numero, pour_facette=False)
        if pb:
            params["filters"] = pb
        if termes and not _legende_par_filtre(termes, pour_facette=False):
            params["term"] = termes[0]
        if order_by:
            params["order_by"] = order_by
        rep = _images_http("/images", params)
        pag = rep.get("pagination") or {}
        brutes = rep.get("data") or []
        total = pag.get("total")
        if local:
            brutes = [i for i in brutes
                      if (i.get("imageTypes") or {}).get("visualContent") != "Not an Image"]
            total = len(brutes)
            brutes = brutes[max(0, offset):max(0, offset) + limite]
        images = [_image_vue(i) for i in brutes][:limite]
        sortie.update({
            "total": total, "offset": offset if local else pag.get("offset", offset),
            "taille_page": len(images),
            "lien_recherche": f"{APP}/images" + (f"?q={quote(termes[0])}" if len(termes) == 1 else ""),
            "images": images,
        })
        if images:
            sortie["visibles_sur_gallica"] = sum(1 for i in images if "gallica" in i)
    if repartition:
        fid, lim, tri = _FACETTES_IMAGE[repartition]
        params = {"limit": lim, "order_by": tri}
        pb = _filtres_images(termes, types, images_seulement and repartition != "image",
                             date_debut, date_fin, journal_id, une, numero, pour_facette=True)
        if pb:
            params["filters"] = pb
        rep = _images_http(f"/search-facets/images/{fid}", params)
        valeurs = []
        for b in rep.get("data") or []:
            v = {"valeur": b.get("value"), "nombre": b.get("count")}
            if repartition == "type":
                v["libelle"] = TYPES_IMAGE.get(b.get("value"), b.get("label"))
            elif b.get("label") and b.get("label") != b.get("value"):
                v["libelle"] = b.get("label")
            valeurs.append(v)
        sortie["repartition"] = {"par": repartition, "valeurs": valeurs,
                                 "nombre_de_valeurs": (rep.get("pagination") or {}).get("total")}
        if "total" not in sortie and repartition in ("journal", "image"):
            sortie["total"] = sum(v["nombre"] or 0 for v in valeurs)
    if notes:
        sortie["notes"] = notes
    return sortie


# --------------------------------------------------------------------------
# Images semblables (v1.1.05). Constats de l'exploration (03/12/2026) :
# - l'API applique les filtres APRÈS la sélection des k plus proches voisins :
#   avec un filtre, k = 10 donne 0 image, k = 100 → 7, 500 → 61, 1000 → 110 ;
# - une recherche filtrée à k élevé prend 30 s à 3 min la première fois ;
# - pas de score renvoyé : le serveur calcule le cosinus réel.
# Stratégie : si le sous-ensemble filtré est petit (≤ IMAGES_EXHAUSTIF_MAX), il est
# parcouru en entier et classé au cosinus (exact, rapide) ; sinon voisins approchés
# avec k croissant (IMAGES_K), en arrière-plan avec la réponse « incomplet ».

IMAGES_EXHAUSTIF_MAX = int(os.getenv("MCP_IMAGES_EXHAUSTIF_MAX", "2000"))  # v1.1.06 : 1000 → 2000
IMAGES_PAGE = 100
IMAGES_K = (100, 500, 1000)
# v1.1.06 : DINOv2 (mode apparence) est beaucoup plus lent en recherche approchée
# filtrée (≈ 160 s pour k = 1000 ; plus de 4 min sans résultat le 03/12) : on s'arrête à 300.
IMAGES_K_APPARENCE = (100, 300)
IMAGES_FICHIER_MAX = 50 * 1024 * 1024        # fichier lu sur le disque (v1.1.10 : 10 → 50 Mo)
IMAGES_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
# v1.1.10 : l'API refuse les images trop lourdes (HTTP 413 constaté le 04/12 pour un JPEG
# de 1,6 Mo, soit 2,1 Mo encodé). Le serveur réduit donc l'image avant l'envoi : les
# modèles travaillent de toute façon sur quelques centaines de pixels.
IMAGES_ENVOI_PX = 1024                        # plus grand côté de l'image envoyée
IMAGES_ENVOI_MAX = 700 * 1024                 # taille visée du JPEG envoyé (avant encodage)
IMAGES_DOSSIER = DOSSIER / "images"           # dossier par défaut des images de l'utilisateur
SEUIL_MEME_PHOTO = 0.92   # DINOv2 : au-delà, même photo probable (reprise, recadrage)
# v1.1.10 : un tirage ou une photo personnelle comparé(e) à une reproduction de presse
# (trame, papier) donne des cosinus plus bas (0,91 à 0,94 constatés pour la même photo).
SEUIL_CANDIDAT_FICHIER = 0.88


def _vecteur_image_source(texte, image_id, fichier, mode) -> tuple[str, dict]:
    """Vecteur de la requête et description de la source."""
    sources = [x for x in (texte, image_id, fichier) if x]
    if len(sources) != 1:
        raise ValueError("Donner UNE source : texte (description), image_id (image du corpus) "
                         "ou fichier (image sur cet ordinateur).")
    if texte:
        if mode == "apparence":
            raise ValueError("mode='apparence' (DINOv2) compare des images entre elles : il ne "
                             "s'applique pas à un texte. Utiliser mode='sujet'.")
        emb = _images_http("/tools/embedder/text",
                           corps={"text": texte, "searchTarget": "multimodal"})["embedding"]
        return emb, {"texte": texte}
    if image_id:
        fiche = _images_http(f"/images/{image_id.strip()}", {"include_embeddings": "true"})
        prefixe = "dinov2" if mode == "apparence" else "openclip"
        emb = next((e for e in fiche.get("embeddings") or [] if e.startswith(prefixe)), None)
        if not emb:
            raise ValueError(f"L'image {image_id} n'a pas de vecteur {prefixe} chez Impresso.")
        return emb, {"image": _image_vue(fiche)}
    chemin = _chemin_image(fichier)
    if chemin.suffix.lower() not in IMAGES_EXTENSIONS:
        raise ValueError(f"Format non pris en charge ({chemin.suffix}) : "
                         + ", ".join(sorted(IMAGES_EXTENSIONS)))
    if chemin.stat().st_size > IMAGES_FICHIER_MAX:
        raise ValueError("Image trop lourde (50 Mo au plus).")
    import base64
    octets, infos = _image_a_envoyer(chemin)
    corps = {"bytes": base64.b64encode(octets).decode("ascii"),
             "searchTarget": "image" if mode == "apparence" else "multimodal"}
    emb = _images_http("/tools/embedder/image", corps=corps, timeout=120)["embedding"]
    return emb, {"fichier": str(chemin), **infos}


def _chemin_image(fichier: str) -> Path:
    """Chemin complet, ou simple nom de fichier cherché dans le dossier « images » du
    serveur (v1.1.10)."""
    chemin = Path(str(fichier).strip().strip('"')).expanduser()
    if chemin.is_file():
        return chemin
    if not chemin.is_absolute():
        candidat = IMAGES_DOSSIER / chemin
        if candidat.is_file():
            return candidat
    raise ValueError(f"Fichier introuvable : {fichier}. Donner un chemin complet sur "
                     f"l'ordinateur du serveur, ou déposer l'image dans {IMAGES_DOSSIER} "
                     "et donner son seul nom.")


def _image_a_envoyer(chemin: Path) -> tuple[bytes, dict]:
    """Image réduite (plus grand côté IMAGES_ENVOI_PX) et réencodée en JPEG pour l'API ;
    renvoie aussi les tailles d'origine et envoyée."""
    brut = chemin.read_bytes()
    infos = {"taille_origine": f"{len(brut) / 1024 / 1024:.1f} Mo".replace(".", ",")}
    try:
        from io import BytesIO
        from PIL import Image, ImageOps
    except ImportError:
        if len(brut) > IMAGES_ENVOI_MAX:
            raise ValueError("Image trop lourde pour l'API Impresso (environ 1 Mo au plus) et "
                             "bibliothèque Pillow absente pour la réduire : "
                             "« pip install pillow » ou réduire l'image avant.")
        return brut, {**infos, "envoyee": "telle quelle (Pillow absent)"}
    with Image.open(BytesIO(brut)) as im:
        im = ImageOps.exif_transpose(im)              # photo de téléphone : bonne orientation
        infos["dimensions_origine"] = f"{im.width}×{im.height}"
        if im.mode not in ("RGB", "L"):
            fond = Image.new("RGB", im.size, "white")  # transparence (PNG, GIF) sur fond blanc
            fond.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
            im = fond
        im = im.convert("RGB")
        im.thumbnail((IMAGES_ENVOI_PX, IMAGES_ENVOI_PX))
        for qualite in (90, 80, 70, 60):
            tampon = BytesIO()
            im.save(tampon, format="JPEG", quality=qualite)
            if tampon.tell() <= IMAGES_ENVOI_MAX:
                break
        octets = tampon.getvalue()
    infos["envoyee"] = f"{im.width}×{im.height}, JPEG {len(octets) // 1024} Ko"
    return octets, infos


def _classer_images(emb: str, images: list[dict], exclure: str | None) -> list[dict]:
    """Cosinus réel entre la requête et chaque image (même modèle), décroissant.
    Renvoie des fiches sans vecteurs (pour le cache)."""
    from impresso.util.embeddings import embedding_to_vector
    modele = emb.rpartition(":")[0]
    vq = embedding_to_vector(emb)
    vus, sortie = set(), []
    for img in images:
        if img.get("id") in vus or (exclure and img.get("id") == exclure):
            continue
        vus.add(img.get("id"))
        cos = None
        for e in img.get("embeddings") or []:
            if e.rpartition(":")[0] == modele:
                cos = _cosinus(vq, embedding_to_vector(e))
                break
        fiche = {k: v for k, v in img.items() if k != "embeddings"}
        sortie.append({"fiche": fiche, "cosinus": round(cos, 4) if cos is not None else None})
    sortie.sort(key=lambda x: -(x["cosinus"] if x["cosinus"] is not None else -2))
    return sortie


def _borne_date(v: str | None, fin: bool) -> "datetime.date":
    """'1941', '1941-05' ou '1941-05-14' -> date (début ou fin de la période)."""
    import calendar
    import datetime as _dt
    v = (v or "").strip()[:10]
    if not v:
        return _dt.date.today() if fin else _dt.date(1700, 1, 1)
    parties = [int(x) for x in v.split("-")]
    if len(parties) == 1:
        return _dt.date(parties[0], 12, 31) if fin else _dt.date(parties[0], 1, 1)
    if len(parties) == 2:
        a, m = parties
        return _dt.date(a, m, calendar.monthrange(a, m)[1] if fin else 1)
    return _dt.date(*parties)


def _parcours_complet(filtres: dict, total: int) -> list[dict]:
    """v1.1.07 : lecture COMPLÈTE d'un sous-ensemble d'images, sans pagination.

    Constat du 04/12/2026 : l'API ne renvoie pas les images dans un ordre stable d'un
    appel à l'autre ; lues page par page (offset), certaines reviennent deux fois et
    d'autres jamais (la reprise de la Gazette de Lausanne du 26/05/1941 manquait sur
    2 000 images). On découpe donc la période en tranches de dates qui tiennent
    chacune en UNE page (100 images au plus), par dichotomie sur le nombre d'images.
    Un seul jour de plus de 100 images (rare) est lu par pages triées dans les deux
    sens. Les doublons sont écartés par identifiant."""
    import datetime as _dt
    vus: dict[str, dict] = {}

    def params(a, b, **extra):
        pb = _filtres_images(**{**filtres, "date_debut": a.isoformat(),
                                "date_fin": b.isoformat()})
        p = {**extra}
        if pb:
            p["filters"] = pb
        return p

    def compter(a, b) -> int:
        rep = _images_http("/images", params(a, b, limit=1))
        return (rep.get("pagination") or {}).get("total") or 0

    def lire(a, b, offset=0, ordre=None):
        p = params(a, b, limit=IMAGES_PAGE, offset=offset, include_embeddings="true")
        if ordre:
            p["order_by"] = ordre
        for img in _images_http("/images", p, timeout=120).get("data") or []:
            if img.get("id"):
                vus.setdefault(img["id"], img)

    def lire_jour_par_journal(jour, n):
        """Un jour de plus de 100 images : une lecture par journal (facette), puis,
        pour un journal qui dépasse encore 100 images ce jour-là, pages triées dans
        les deux sens (meilleur effort)."""
        p = params(jour, jour, limit=200, order_by="-count")
        rep = _images_http("/search-facets/images/newspaper", p)
        for b in rep.get("data") or []:
            jid, c = b.get("value"), b.get("count") or 0
            sous = {**filtres, "journal_id": [jid], "date_debut": jour.isoformat(),
                    "date_fin": jour.isoformat()}
            pbj = _filtres_images(**sous)
            for ordre, off in ([(None, 0)] if c <= IMAGES_PAGE else
                               [(o, x) for o in ("date", "-date")
                                for x in range(0, c, IMAGES_PAGE)]):
                q = {"limit": IMAGES_PAGE, "offset": off, "include_embeddings": "true"}
                if pbj:
                    q["filters"] = pbj
                if ordre:
                    q["order_by"] = ordre
                for img in _images_http("/images", q, timeout=120).get("data") or []:
                    if img.get("id"):
                        vus.setdefault(img["id"], img)

    a0 = _borne_date(filtres.get("date_debut"), fin=False)
    b0 = _borne_date(filtres.get("date_fin"), fin=True)
    pile = [(a0, b0, total)]
    while pile:
        a, b, n = pile.pop()
        if n <= 0:
            continue
        if n <= IMAGES_PAGE:
            lire(a, b)
        elif a >= b:                                   # un jour de plus de 100 images
            lire_jour_par_journal(a, n)
        else:
            m = a + _dt.timedelta(days=(b - a).days // 2)
            n1 = compter(a, m)
            pile += [(a, m, n1), (m + _dt.timedelta(days=1), b, n - n1)]
    if len(vus) < total:
        # filet de sécurité (totaux incohérents, dates manquantes…) : pages triées
        # dans les deux sens sur toute la période ; les doublons sont écartés
        for ordre in ("date", "-date"):
            for off in range(0, total, IMAGES_PAGE):
                if len(vus) >= total:
                    break
                lire(a0, b0, off, ordre)
    return list(vus.values())


def _calcul_images_similaires(emb: str, filtres: dict, avec_filtres: bool, limite: int,
                              exclure: str | None) -> dict:
    """Recherche complète (exécutée en arrière-plan, résultat mis en cache)."""
    pb = _filtres_images(**filtres)
    # Recherche par vecteur : les non-images sont écartées par le serveur, pas par le
    # filtre d'exclusion de l'API (combinaisons peu fiables, cf. v1.1.04).
    seulement = filtres.get("images_seulement")
    filtres_k = {**filtres, "images_seulement": False}

    def garder(images):
        if not seulement:
            return images
        return [i for i in images
                if (i.get("imageTypes") or {}).get("visualContent") != "Not an Image"]
    if avec_filtres:
        params = {"limit": 1}
        if pb:
            params["filters"] = pb
        sous_ensemble = (_images_http("/images", params).get("pagination") or {}).get("total") or 0
        if not sous_ensemble:
            return {"methode": "aucune image ne correspond aux filtres", "sous_ensemble": 0,
                    "candidats": 0, "classees": []}
        if sous_ensemble <= IMAGES_EXHAUSTIF_MAX:
            images = _parcours_complet(filtres, sous_ensemble)
            manquantes = sous_ensemble - len(images)
            methode = (f"exhaustive : {len(images)} images lues sur les {sous_ensemble} qui "
                       "correspondent aux filtres, classées par le serveur au cosinus réel")
            if manquantes > 0:
                methode += f" ({manquantes} image(s) non obtenue(s) de l'API)"
            return {"methode": methode, "sous_ensemble": sous_ensemble,
                    "candidats": len(images), "manquantes": max(0, manquantes),
                    "classees": _classer_images(emb, images, exclure)[:limite]}
        images, k = [], 0
        for k in (IMAGES_K_APPARENCE if emb.startswith("dinov2") else IMAGES_K):
            pbk = _filtres_images(**filtres_k, vecteur=f"{emb}:{k}")
            images = garder(_images_http("/images", {"limit": IMAGES_PAGE, "filters": pbk,
                                                     "include_embeddings": "true"},
                                         timeout=DELAI_SEMANTIQUE_S).get("data") or [])
            if len(images) >= limite + (1 if exclure else 0):
                break
        return {"methode": (f"voisins approchés : les {k} images les plus proches de tout le corpus, "
                            f"puis les filtres (Impresso filtre après la recherche) ; sous-ensemble "
                            f"de {sous_ensemble} images, trop grand pour un parcours complet"),
                "sous_ensemble": sous_ensemble, "candidats": len(images), "k": k,
                "classees": _classer_images(emb, images, exclure)[:limite]}
    k = 2 * limite + 1                 # marge : non-images écartées, image source
    pbk = _filtres_images(**filtres_k, vecteur=f"{emb}:{k}")
    images = garder(_images_http("/images", {"limit": min(k, IMAGES_PAGE), "filters": pbk,
                                             "include_embeddings": "true"},
                                 timeout=DELAI_SEMANTIQUE_S).get("data") or [])
    return {"methode": f"voisins approchés dans tout le corpus ({k} demandés)",
            "candidats": len(images), "k": k,
            "classees": _classer_images(emb, images, exclure)[:limite]}


@protege
def impresso_images_similaires(
    texte: str | None = None,
    image_id: str | None = None,
    fichier: str | None = None,
    mode: Literal["sujet", "apparence"] = "sujet",
    term: str | None = None,
    variantes: str | list[str] | None = None,
    type_image: str | list[str] | None = None,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    une: bool | None = None,
    images_seulement: bool = True,
    limite: int = 10,
) -> dict:
    """Images proches d'une description, d'une image du corpus ou d'une image personnelle.

    Source (une seule) :
    - texte : description de l'image cherchée ('tirailleurs sénégalais en défilé',
      'carte du front en Libye'). L'anglais donne souvent de meilleurs résultats.
    - image_id : identifiant d'une image Impresso (ex. 'lematin-1905-03-15-a-i0115',
      donné par impresso_images).
    - fichier : image sur l'ordinateur du serveur (jpg, png, tif, webp…) : chemin complet,
      ou simple nom d'une image déposée dans le dossier « images » du serveur
      (ex. 'photo_test_1.jpg'). Elle est réduite automatiquement avant l'envoi.
    mode : 'sujet' (OpenCLIP, défaut) = images sur le même sujet ; 'apparence'
    (DINOv2, images seulement) = images qui se ressemblent visuellement : même photo
    reprise ailleurs, recadrée, même mise en page.

    Filtres (facultatifs) : term / variantes (mots de la légende), type_image,
    date_debut / date_fin, journal_id, une, images_seulement — comme impresso_images.
    limite : 1 à 50 images (défaut 10).

    Fonctionnement : avec des filtres qui laissent au plus 2000 images, toutes sont
    classées au cosinus réel (résultat exact). Au-delà, recherche approchée : Impresso
    filtre APRÈS avoir pris les plus proches voisins de tout le corpus, il peut donc
    en manquer ; resserrer les filtres (période, journal, mots de la légende) pour
    passer en classement exact. Une recherche longue continue en arrière-plan
    (« incomplet ») : relancer le MÊME appel 30 à 60 s plus tard. Sans quota.

    Lire le cosinus : texte → image, 0,25 à 0,35 = bonne correspondance (échelle propre
    à ce modèle) ; image → image en mode sujet, > 0,9 = très proche ; en mode
    apparence, > 0,92 = même photo probable ; pour une image personnelle (tirage, photo
    d'un document), comparée à une reproduction de presse, > 0,88 = même photo candidate
    (meme_photo_candidate) : la trame et le papier abaissent le cosinus.
    """
    t0 = time.time()
    limite = max(1, min(int(limite or 10), 50))
    try:
        types = _types_image(type_image)
        emb, source = _vecteur_image_source(texte, image_id, fichier, mode)
    except ValueError as e:
        return {"erreur": "parametres", "message": str(e)}
    notes = []
    if une is False:
        notes.append("une=False ignoré : l'API ne sait filtrer que les images de la une (une=True).")
        une = None
    termes = _variantes(term, variantes)
    filtres = dict(termes=termes, types=types, images_seulement=images_seulement,
                   date_debut=date_debut, date_fin=date_fin, journal_id=journal_id, une=une,
                   numero=None, pour_facette=True)   # légende toujours par le filtre « title »
    avec_filtres = bool(termes or types or date_debut or date_fin or journal_id or une)
    exclure = image_id.strip() if image_id else None
    cle = _cle("images-similaires-v1.1.07", emb, json.dumps(filtres, sort_keys=True, default=str),
               str(limite), str(exclure))
    resultat = _calcul_lire(cle)
    depuis_cache = resultat is not None
    if resultat is None:
        f, lance = _recherche_semantique(cle, None, calcul=lambda: _calcul_images_similaires(
            emb, filtres, avec_filtres, limite, exclure))
        try:
            resultat = f.result(timeout=max(1.0, BUDGET_S - (time.time() - t0)))
        except DelaiDepasse:
            return {"source": source, "mode": mode, "incomplet": True,
                    "etat": "recherche en cours chez Impresso",
                    "message": (f"La recherche tourne depuis {round(time.time() - lance)} s (une "
                                "recherche filtrée sur un grand ensemble prend 30 s à 3 min). Elle "
                                "continue en arrière-plan : relancer EXACTEMENT le même appel dans "
                                "30 à 60 s. Pour aller plus vite : resserrer la période, le journal "
                                "ou ajouter un mot de la légende (classement exact jusqu'à "
                                f"{IMAGES_EXHAUSTIF_MAX} images)."),
                    "duree_s": round(time.time() - t0, 1)}
    images = []
    for x in resultat.get("classees") or []:
        vue = _image_vue(x["fiche"])
        vue["cosinus"] = x.get("cosinus")
        if mode == "apparence" and (x.get("cosinus") or 0) >= SEUIL_MEME_PHOTO:
            vue["meme_photo_probable"] = True
        elif (mode == "apparence" and fichier
              and (x.get("cosinus") or 0) >= SEUIL_CANDIDAT_FICHIER):
            vue["meme_photo_candidate"] = True
        images.append(vue)
    sortie = {
        "source": source,
        "mode": mode,
        "modele": emb.rpartition(":")[0],
        "methode": resultat.get("methode"),
        "sous_ensemble": resultat.get("sous_ensemble"),
        "candidats_examines": resultat.get("candidats"),
        "manquantes": resultat.get("manquantes") or None,
        "images": images,
        "visibles_sur_gallica": sum(1 for i in images if "gallica" in i),
        "depuis_cache": depuis_cache,
        "duree_recherche_s": resultat.get("duree_recherche_s"),
    }
    if avec_filtres and resultat.get("k") and len(images) < limite:
        notes.append(f"Seulement {len(images)} image(s) trouvée(s) en recherche approchée : "
                     "resserrer les filtres pour un classement exact.")
    if fichier and mode == "apparence":
        notes.append("Image personnelle : la trame d'impression et le papier abaissent le cosinus "
                     f"par rapport à la presse ; au-delà de {str(SEUIL_CANDIDAT_FICHIER).replace('.', ',')} "
                     "la même photo "
                     "est candidate, à confirmer à l'œil.")
    if notes:
        sortie["notes"] = notes
    return {k: v for k, v in sortie.items() if v is not None}


@protege
def impresso_journaux(
    term: str | None = None,
    order_by: Literal["name", "-name", "firstIssue", "-firstIssue",
                      "lastIssue", "-lastIssue", "countIssues", "-countIssues"] = "name",
    limite: int = 50,
    offset: int = 0,
) -> dict:
    """Titres de presse disponibles (identifiant à réutiliser dans journal_id).

    term filtre sur le nom (ex. 'gazette', 'wort', 'temps').
    """
    limite = max(1, min(limite, 100))
    try:
        res = _appel(lambda c: c.media_sources.find(
            term=term or None, order_by=order_by, with_properties=True,
            limit=limite, offset=offset,
        ))
        brut, pagination = res.raw, _pagination(res)
    except KeyError:
        # La bibliothèque impresso-py (révision épinglée) attend des champs
        # (ex. « medium ») que l'API de production ne renvoie pas : on lit
        # alors directement la réponse JSON de /media-sources.
        brut = _media_sources_http(term, order_by, limite, offset)
        pagination = {"total": brut.get("pagination", {}).get("total", brut.get("total")),
                      "offset": offset, "taille_page": len(brut.get("data", []))}
    journaux = []
    for m in brut.get("data", []):
        j = {
            "id": m.get("id"),
            "nom": m.get("name"),
            "langues": m.get("languageCodes"),
            "periode": m.get("publishedPeriodYears"),
            "dates_disponibles": m.get("availableDatesRange"),
        }
        c = _couverture(j["periode"], j["dates_disponibles"])
        if c:
            j["couverture"] = c
        journaux.append(j)
    return {**pagination, "journaux": journaux}


def _couverture(periode, disponibles) -> str | None:
    """v1.1.0 — Écart entre la période de publication annoncée et les dates
    réellement numérisées (ex. Gazette du Valais : publiée 1855–1922,
    numérisée jusqu'en 1896)."""
    try:
        p0, p1 = int(periode[0]), int(periode[1])
        d0, d1 = int(str(disponibles[0])[:4]), int(str(disponibles[1])[:4])
    except (TypeError, ValueError, IndexError):
        return None
    manques = []
    if d0 > p0 + 1:
        manques.append(f"numérisé seulement à partir de {d0} (publié depuis {p0})")
    if d1 < p1 - 1:
        manques.append(f"numérisé seulement jusqu'en {d1} (publié jusqu'en {p1})")
    if manques:
        return "partielle : " + " ; ".join(manques)
    if d0 < p0 - 1 or d1 > p1 + 1:
        return f"dates numérisées {d0}–{d1}, au-delà de la période annoncée {p0}–{p1}"
    return None


def _media_sources_http(term, order_by, limite, offset) -> dict:
    """Appel direct de GET /media-sources (sans les modèles de la bibliothèque)."""
    import httpx
    from impresso_auth import lire_jeton
    jeton, _ = lire_jeton()
    params = {"limit": limite, "offset": offset, "order_by": order_by,
              "include_properties": "true"}
    if term:
        params["term"] = term
    r = httpx.get(f"{api_url()}/media-sources", params=params,
                  headers={"Authorization": f"Bearer {jeton}"}, timeout=45)
    noter_ratelimit(r)
    if r.status_code == 401 and forcer_renouvellement():
        jeton, _ = lire_jeton()
        r = httpx.get(f"{api_url()}/media-sources", params=params,
                      headers={"Authorization": f"Bearer {jeton}"}, timeout=45)
    r.raise_for_status()
    return r.json()


def _dates_vie(brut: dict, eid: str) -> dict:
    """Dates de naissance et de décès (Wikidata) d'une entité : celles déjà
    reçues (wikidata=True), sinon un appel entities.get (rapide, hors quota)."""
    details = (brut or {}).get("wikidataDetails")
    if not details:
        try:
            details = (_appel(lambda c: c.entities.get(eid)).raw or {}).get("wikidataDetails")
        except Exception:
            return {}
    vie = {}
    for cle, nom in (("birthDate", "naissance"), ("deathDate", "deces")):
        v = str((details or {}).get(cle) or "")[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            vie[nom] = v
    return vie


@protege
def impresso_entites(
    term: str | None = None,
    type: Literal["person", "location"] | None = None,
    wikidata_id: str | list[str] | None = None,
    entity_id: str | list[str] | None = None,
    wikidata: bool = False,
    repartition: Literal["year", "decade", "month", "newspaper", "language"] | None = None,
    date_debut: str | None = None,
    date_fin: str | None = None,
    journal_id: str | list[str] | None = None,
    exemples: int = 0,
    limite: int = 10,
    depuis_naissance: bool = True,
    verifier_formes: bool = False,
) -> dict:
    """Personnes et lieux reconnus automatiquement dans tout le corpus Impresso.

    Chercher par nom (term, ex. 'Koenig'), par identifiant Wikidata
    (wikidata_id, ex. 'Q14060' — celui que donne impresso_entites_articles) ou
    par identifiant Impresso (entity_id). Renvoie l'id d'entité (pour
    impresso_search(entity_id=...)), le nombre de mentions et d'articles.
    wikidata=True ajoute les détails Wikidata (plus lent).

    Pour la PREMIÈRE entité trouvée :
    - repartition : nombre d'articles qui la citent par 'year', 'decade'
      (décennie), 'month', 'newspaper' ou 'language' (filtrable par date_debut,
      date_fin, journal_id) ;
    - exemples : n premiers articles qui la citent, par date (0 = aucun ; max 20).
    - depuis_naissance (défaut True) : pour une personne dont Wikidata donne la
      date de naissance, repartition et exemples commencent à cette date ; le
      nombre d'articles antérieurs écartés est indiqué (filtre_naissance).
      Les dates de naissance et de décès sont ajoutées à l'entité.
    - verifier_formes (avec exemples ; lecture des articles = quota) : pour
      chaque exemple, les formes lues dans le texte (« René Guisan »,
      « général Guisan ») et un verdict : 'confirme' (prénom de la personne lu),
      'autre_prenom' (autre prénom lu : homonyme probable), 'nom_avec_titre'
      (« général Guisan », « Guisan, président » : à juger selon le titre),
      'initiale_compatible' (« H. Guisan »), 'nom_seul' (indécidable),
      'non_trouve' ; prénoms cherchés AVANT le nom ; une initiale différente
      (« L. Guisan ») compte comme autre prénom. Avec l'âge de la personne à la
      date de l'article (avant la naissance = homonyme certain). Synthèse des
      verdicts dans exemples.verdicts.
    - comptage : le nombre d'articles de l'entité (index des entités d'Impresso)
      peut dépasser celui que la recherche atteint (Guisan : 13 560 contre
      10 979, toutes facettes concordantes) ; la réponse donne les deux.
    """
    if not (term or wikidata_id or entity_id):
        return {"erreur": "parametres", "message": "Indiquer term, wikidata_id ou entity_id."}
    res = _appel(lambda c: c.entities.find(
        term=term or None, wikidata_id=_liste(wikidata_id), entity_id=_liste(entity_id),
        entity_type=type, resolve=wikidata,
        limit=max(1, min(limite, 50)), order_by="-count-mentions",
    ))
    ents = []
    for e in res.raw.get("data", []):
        item = {
            "id": e.get("id"),
            "libelle": e.get("label"),
            "type": e.get("type"),
            "wikidata_id": e.get("wikidataId"),
            "mentions": e.get("totalMentions"),
            "articles": e.get("totalContentItems"),
        }
        if wikidata and e.get("wikidataDetails"):
            item["wikidata"] = e["wikidataDetails"]
        ents.append(item)
    sortie = {**_pagination(res), "entites": ents}
    if ents and ents[0].get("id") and (repartition or exemples):
        eid = ents[0]["id"]
        # v1.0.01 : une personne ne peut pas être citée avant sa naissance. Les
        # mentions antérieures sont des homonymes ou des erreurs de liaison
        # (Guisan : « premiers articles » de 1822). On part de la naissance.
        debut = date_debut
        vie = _dates_vie(res.raw.get("data", [{}])[0], eid) if ents[0].get("type") == "person" else {}
        if vie:
            ents[0].update(vie)
        naissance = vie.get("naissance")
        if depuis_naissance and naissance and (not date_debut or date_debut < naissance) \
                and (not date_fin or date_fin >= naissance):
            debut = naissance
            note = {"naissance": naissance, "date_debut_appliquee": naissance}
            try:
                veille = (dt.date.fromisoformat(naissance) - dt.timedelta(days=1)).isoformat()
                avant = _appel(lambda c: c.search.find(
                    entity_id=eid, date_range=_dates(date_debut, veille),
                    newspaper_id=_liste(journal_id), limit=1))
                note["articles_avant_naissance_ecartes"] = avant.total
            except Exception as e:
                note["articles_avant_naissance_ecartes"] = f"non compté ({type(e).__name__})"
            note["explication"] = ("Mentions antérieures à la naissance écartées (homonymes ou "
                                   "erreurs de liaison automatique). depuis_naissance=False pour "
                                   "les conserver.")
            sortie["filtre_naissance"] = note
        filtres = dict(entity_id=eid, date_range=_dates(debut, date_fin),
                       newspaper_id=_liste(journal_id))
        # v1.0.17 : écart entre l'index des entités et ce que la recherche atteint
        try:
            ft = _appel(lambda c: c.search.facet(facet="type", order_by="-count", limit=50, entity_id=eid))
            accessibles = sum(v["nombre"] or 0 for v in _valeurs_facet(ft.raw))
            annonces = ents[0].get("articles")
            sortie["comptage"] = {
                "selon_index_entites": annonces,
                "accessibles_par_la_recherche": accessibles,
                **({"ecart": annonces - accessibles,
                    "explication": ("articles comptés dans l'index des entités d'Impresso mais qu'aucune "
                                    "recherche publique n'atteint (toutes les facettes donnent le même "
                                    "total) : cause non documentée (autres médias, droits du compte ou "
                                    "décalage entre index ?). Les répartitions et exemples portent sur "
                                    "les articles accessibles.")}
                   if isinstance(annonces, int) and annonces > accessibles else {}),
            }
        except Exception:
            pass
        if repartition:
            facette = "year" if repartition == "decade" else repartition
            f = _appel(lambda c: c.search.facet(facet=facette, order_by="value", limit=500, **filtres))
            vals = _valeurs_facet(f.raw)
            if repartition == "decade":  # v1.0.17
                par_dec: dict[int, int] = {}
                for v in vals:
                    try:
                        dec = int(v["valeur"]) // 10 * 10
                    except (TypeError, ValueError):
                        continue
                    par_dec[dec] = par_dec.get(dec, 0) + (v["nombre"] or 0)
                vals = [{"valeur": d, "libelle": f"{d}-{d + 9}", "nombre": n} for d, n in sorted(par_dec.items())]
            sortie["repartition"] = {"entite": ents[0].get("libelle"), "par": repartition,
                                     "total_articles": sum(v["nombre"] or 0 for v in vals),
                                     "valeurs": vals}
        if exemples:
            r = _appel(lambda c: c.search.find(order_by="date", limit=max(1, min(exemples, 20)), **filtres))
            articles = [_resume_article(d) for d in r.raw.get("data", [])]
            if verifier_formes and ents[0].get("type") == "person":
                _verifier_formes(articles, eid, ents[0].get("libelle") or "", naissance, vie.get("deces"))
            sortie["exemples"] = {"entite": ents[0].get("libelle"), "total": r.total, "articles": articles}
            if verifier_formes:
                verdicts = {}
                for a in articles:
                    v = (a.get("verification") or {}).get("verdict")
                    if v:
                        verdicts[v] = verdicts.get(v, 0) + 1
                avant = sum(1 for a in articles
                            if (a.get("verification") or {}).get("remarque", "").startswith("avant la naissance"))
                sortie["exemples"]["verdicts"] = verdicts
                if avant:
                    sortie["exemples"]["avant_la_naissance"] = avant
    return sortie


_TITRES = {"m", "mm", "monsieur", "messieurs", "mme", "madame", "mlle", "dr", "docteur", "general",
           "colonel", "commandant", "capitaine", "lieutenant", "major", "marechal", "president",
           "presid", "prisid", "pres", "conseiller", "federal", "herr", "frau", "oberst",
           "oberstkorpskommandant", "korpskommandant", "divisionar", "oberstdivisionar", "divisionnaire",
           "le", "la", "les", "du", "de", "des", "von", "der", "die", "und", "et", "feu", "sieur", "abbe",
           "pasteur", "professeur", "prof", "syndic", "juge", "ingenieur", "greffier", "assesseur",
           "secretaire", "notaire", "avocat", "municipal", "depute", "general", "gen", "col", "cdt",
           "chef", "fils", "pere", "veuve", "vve", "freres", "cie", "ancien", "lieut", "cap", "maj",
           # v1.0.19 : grades composés (« colonel commandant de corps », « chef de l'armée »)
           "corps", "armee", "armees", "en", "brigade", "division", "regiment", "commandement",
           "general", "generalissime", "suisse", "federaux", "notre", "son", "sa", "ses", "kommandant",
           "general", "armeekommandant", "oberbefehlshaber"}


def _verifier_formes(articles: list[dict], eid: str, libelle: str, naissance: str | None,
                     deces: str | None = None) -> None:
    """v1.0.17 — Homonymes : lit chaque article (cache ou quota) et regarde les
    formes sous lesquelles la personne est citée. Ajoute à chaque article
    « verification » : formes lues, verdict, âge à la date de l'article.
    v1.0.18 : seules les formes qui contiennent le NOM sont gardées ; les
    prénoms sont cherchés AVANT le nom (les mots qui suivent ne servent qu'à
    repérer un titre) ; initiales comparées aux prénoms ; avant la naissance =
    homonyme certain."""
    def mots_ordonnes(x: str) -> list[str]:
        return re.findall(r"\w+", _normalise(x or ""))
    mots_libelle = mots_ordonnes(libelle)
    nom = mots_libelle[-1] if mots_libelle else ""
    prenoms = set(mots_libelle[:-1])
    initiales = {p[0] for p in prenoms if p}
    futures = {a["id"]: _telecharger(a["id"]) for a in articles if a.get("id")}
    wait(list(futures.values()), timeout=max(5.0, BUDGET_S - 5))
    for a in articles:
        v: dict[str, Any] = {}
        if naissance and a.get("date"):
            try:
                age = (dt.date.fromisoformat(a["date"]) - dt.date.fromisoformat(naissance)).days // 365
                v["age_a_la_date"] = age
                if a["date"] < naissance:
                    v["remarque"] = "avant la naissance : homonyme certain"
                elif age < 16:
                    v["remarque"] = "enfant à cette date : homonyme probable"
                elif deces and a["date"] > deces:
                    v["remarque"] = "après le décès : mention posthume (ou homonyme)"
            except ValueError:
                pass
        f = futures.get(a.get("id"))
        if f is None or not f.done() or f.exception() is not None:
            v["verdict"] = "non_lu"
            a["verification"] = v
            continue
        brut, _ = f.result()
        formes = []
        for m in _mentions_article(brut):
            if m["type"] == "personnes" and nom and nom in mots_ordonnes(m["forme"]) and m["forme"] not in formes:
                formes.append(m["forme"])
        if not formes and nom:  # mention non reconnue : chercher le nom dans le texte
            texte = (brut.get("text") or {}).get("content") or ""
            for x in re.finditer(r"(?:[A-ZÉÈÀ][\w.'-]*\s+){0,2}" + re.escape(libelle.split()[-1]) + r"\b(?:,?\s+\w+\.?)?",
                                 texte):
                forme = (x.group(0) or "").strip()
                if forme and forme not in formes:
                    formes.append(forme)
                if len(formes) >= 5:
                    break
        verdicts, autres = [], set()
        for forme in formes:
            forme_nette = re.sub(r"\b[LlDd]['’]", " ", forme)  # « L’ingénieur » : article élidé
            mots_f = mots_ordonnes(forme_nette)
            if nom not in mots_f:
                continue
            i = mots_f.index(nom)
            avant, apres = mots_f[:i], mots_f[i + 1:i + 3]
            # v1.0.19 : une initiale s'écrit en majuscule suivie d'un point (« L. Guisan ») ;
            # une lettre isolée sans point (« e général », OCR de « le ») est du bruit.
            vraies_initiales = {x.lower() for x in re.findall(r"\b([A-ZÉÈÀ])\.", forme_nette)}
            noms_avant = [w for w in avant if w not in _TITRES and (len(w) > 1 or w in vraies_initiales)]
            if prenoms & set(noms_avant):
                verdicts.append("confirme")
            elif [w for w in noms_avant if len(w) > 1]:
                verdicts.append("autre_prenom")
                autres |= {w for w in noms_avant if len(w) > 1}
            elif noms_avant:  # initiales seules
                if set(noms_avant) <= initiales:
                    verdicts.append("initiale_compatible")
                else:
                    verdicts.append("autre_prenom")
                    autres |= {w.upper() + "." for w in noms_avant}
            elif any(w in _TITRES for w in avant + apres):
                verdicts.append("nom_avec_titre")
            else:
                verdicts.append("nom_seul")
        v["formes_lues"] = formes[:8]
        ordre = ["confirme", "autre_prenom", "initiale_compatible", "nom_avec_titre", "nom_seul"]
        v["verdict"] = next((x for x in ordre if x in verdicts), "non_trouve")
        if autres:
            v["autres_prenoms"] = sorted(autres)
        a["verification"] = v


@protege
def impresso_instance(
    choisir: Literal["production", "auto", "configuration"] | None = None,
    tester: bool = True,
) -> dict:
    """Instance de l'API Impresso utilisée, droits du compte, et bascule sans redémarrer.

    - production : API publique Impresso (instance par défaut) ;
    - auto : la première instance déclarée dont le jeton est accepté ;
    - configuration : revenir au réglage de Claude Desktop (IMPRESSO_INSTANCE).
    Sans `choisir` : état des instances (jeton, expiration, test réel de l'API
    si tester=True) et répartition du cache.

    Le cache suit l'instance : seuls les articles téléchargés depuis l'instance
    active (et par le même compte) sont servis. Les autres restent en base.
    Attention : en HTTP, la bascule vaut pour tous les clients du serveur.
    """
    avant = instance_courante()
    if choisir:
        set_instance(None if choisir == "configuration" else choisir)
    apres = instance_courante()
    sortie = {
        "instance_active": apres,
        "api_url": api_url(),
        "mode": mode_demande(),
        "mode_origine": origine_mode(),
        "utilisateur": utilisateur() or None,
        **plan_compte(),
        "instances": instances_accessibles(tester=tester),
        "quota_estime": _estimation_quota(),
        **_cache_stats(),
    }
    if choisir:
        sortie["bascule"] = f"{avant} -> {apres}"
        acces = next((i for i in sortie["instances"] if i["instance"] == apres), None)
        if acces and acces.get("accessible") is False:
            sortie["avertissement"] = (
                f"L'instance {apres} n'est pas accessible avec le jeton actuel "
                f"({acces.get('jeton')}, test API : {acces.get('test_api')}). "
                "Les appels échoueront jusqu'à ce qu'un jeton valide soit enregistré "
                "(setup_token.py) ou que l'on rebascule.")
    return sortie


# Enregistrement des outils. Les fonctions restent appelables directement
# (tests/verifier.py), quelle que soit la version de fastmcp.
OUTILS = [
    impresso_status, impresso_search, impresso_facet, impresso_passages,
    impresso_entites_articles, impresso_ner, impresso_similaires,
    impresso_article, impresso_journaux, impresso_entites, impresso_instance,
    impresso_depeches, impresso_gallica, impresso_images, impresso_images_similaires,
]
def _asynchrone(fn):
    """Exécute l'outil dans un thread : la boucle MCP reste libre et plusieurs
    appels peuvent être traités en même temps (statut pendant une longue recherche…)."""
    import anyio

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        info = _decrire_client()
        if not info["local"] and POLITIQUE_DISTANTS != "compte_serveur" and fn is not impresso_status:
            return {"erreur": "acces_distant",
                    "message": ("Ce serveur réserve son compte Impresso aux clients de la machine "
                                f"locale (client : {info.get('adresse')}, {info.get('raison')}). "
                                "Lancer le client sur la même machine, ou (usage personnel) "
                                "MCP_CLIENTS_DISTANTS=compte_serveur ; pour WSL / Docker, déclarer "
                                "le réseau dans MCP_CLIENTS_LOCAUX.")}
        jeton = CLIENT.set(info)
        try:
            ctx = contextvars.copy_context()  # le thread voit le client de la requête
            return await anyio.to_thread.run_sync(ctx.run, functools.partial(fn, *args, **kwargs))
        finally:
            CLIENT.reset(jeton)

    return wrapper


for _f in OUTILS:
    mcp.tool()(_asynchrone(_f))


# --------------------------------------------------------------------------
# Ressources MCP (v0.13) : contenus à lire, sans quota sauf mention
# --------------------------------------------------------------------------
#
# Mêmes règles d'accès que les outils : client local (stdio ou HTTP local) ou
# distant autorisé, droits vérifiés sur l'instance, articles du cache servis
# au seul compte qui les a téléchargés.

from fastmcp.exceptions import ResourceError  # noqa: E402

GUIDE = """# Serveur MCP Impresso — guide d'utilisation pour l'assistant

## Le corpus
- Presse historique numérisée, surtout **suisse et luxembourgeoise** (XVIIIe–XXe s.),
  plus des **titres français** en production : Le Petit Parisien (→1944), L'Œuvre (→1944),
  Journal des débats (→1944), Le Matin (→1942), L'Ouest-Éclair Caen / Rennes (→1942),
  Le Petit Journal (→1920), Excelsior (→1920), Le Gaulois (→1929)…
  Liste complète : ressource `impresso://journaux`.
- La presse d'Algérie et la plupart des titres régionaux français ne sont pas dans
  Impresso : les chercher sur Gallica.
- Certains titres existent AUSSI sur Gallica : ne pas additionner les totaux des deux sources.

## Le quota (compte Impresso)
- 200 000 documents distincts par fenêtre de 30 jours. Seule la LECTURE DU TEXTE compte
  (impresso_article, impresso_passages, impresso_entites_articles, impresso_ner sur un id,
  impresso_similaires sur un id ou en mode hybride avec par_passage, impresso_entites avec
  verifier_formes). Recherches, facettes, entités du corpus, dépêches : gratuites.
- Une relecture ne compte pas ; les articles en cache sont servis sans appel à l'API.
- État : ressource `impresso://quota` ; articles déjà lus : `impresso://cache`.

## Méthode recommandée
1. **Mesurer d'abord, sans quota** : `impresso_facet` (par journal — avec pays et langues —,
   année, mois, langue, agence de presse).
2. **Graphies** : toujours passer les variantes (`variantes=[...]`) — OCR, translittérations
   (Hakeim / Hacheim / Hakheim), accents (Koenig / Kœnig).
3. **Lire l'utile** : `impresso_passages` (extraits autour du terme, en lot) plutôt que
   `impresso_article` (texte entier, parfois une page de 40 000 caractères).
4. **Personnes, lieux** : `impresso_entites_articles` (entités des articles, Wikidata),
   `impresso_entites` (entité dans tout le corpus, répartition par année ou décennie,
   verifier_formes=True pour repérer les homonymes), `impresso_ner` (texte libre).
5. **Par le sens** : `impresso_similaires` (articles proches d'un passage, même sans les mots).
   Pour un événement daté, préférer le MODE HYBRIDE : `term` + `variantes` + `texte` = TOUS
   les articles qui contiennent le mot, classés au cosinus réel (articles longs évalués sur
   leurs passages). Lire aussi la liste `sans_embedding` : dépêches courtes souvent essentielles.
   Si la réponse est « incomplet », relancer le même appel 20 à 30 s plus tard.
6. **Dépêches reprises** : `impresso_depeches` (même texte dans plusieurs journaux : qui,
   quand, avec quel délai, quelle agence). Sans quota.
7. **Citer** : chaque passage donne le lien Impresso et l'image du fac-similé (IIIF).
   Titres BnF : `impresso_article` donne aussi les liens Gallica de chaque page, et
   `impresso_gallica` transforme une URL IIIF ou un ARK en lien permanent (à citer),
   visionneuse et image. Liens à ouvrir dans un navigateur : Gallica refuse les programmes.
8. **Images** : `impresso_images` (sans quota) — légende (`term`, `variantes`), type
   (`type_image` : portrait, scene, carte, caricature, paysage…), journal, dates, une,
   numéro ; `repartition` (type, journal, annee) pour compter. Titres BnF : légende +
   liens Gallica, pas de lien vers l'article. Titres suisses et luxembourgeois : ni
   légende ni aperçu (droits), mais lien vers l'article : une recherche par légende ne
   trouve que des images BnF. Toujours donner le lien permanent Gallica des images citées.
9. **Images par le sens** : `impresso_images_similaires` — à partir d'une description
   (`texte`, l'anglais marche souvent mieux), d'une image du corpus (`image_id`) ou d'un
   fichier ; `mode='sujet'` (même sujet) ou `'apparence'` (même photo reprise ailleurs).
   Avec des filtres laissant au plus 2000 images (période, journal, mots de la légende),
   le classement est exact ; au-delà il est approché. « incomplet » = relancer le même
   appel 30 à 60 s plus tard. Les images suisses trouvées n'ont pas d'aperçu : donner
   le lien vers l'article.
   Image de l'utilisateur : `fichier` = nom d'un fichier du dossier « images » du serveur
   (ou chemin complet), réduit automatiquement avant l'envoi. En mode apparence,
   `meme_photo_probable` (≥ 0,92) est fiable ; `meme_photo_candidate` (≥ 0,88, tirage ou
   photo personnelle) est à confirmer à l'œil : une autre photo de même composition peut
   l'atteindre.

## Ressources et prompts
- Ressources fixes : impresso://guide, impresso://journaux, impresso://quota,
  impresso://cache (articles déjà lus), impresso://exports (fichiers d'export).
- Ressources à paramètre :
  impresso://article/<identifiant> — texte d'un article DÉJÀ LU, sans quota
    (identifiant de la forme EXP-1941-11-24-a-i0005 ; liste : impresso://cache) ;
  impresso://exports/<fichier> — contenu d'un export (liste : impresso://exports).
- Prompts : recherche_presse, personne_dans_la_presse, revue_de_presse, iconographie.

## Pièges connus
- OCR bruité : un nom peut être coupé, mal lu, ou en majuscules ; élargir les variantes.
- Un même article peut apparaître plusieurs fois (éditions différentes d'un même numéro).
- Les libellés Wikidata sont souvent en anglais et le rattachement peut se tromper :
  se fier d'abord aux FORMES LUES dans le texte.
- Texte absent (« non fourni ») : droits du plan insuffisants ou quota atteint —
  le message le précise ; le fac-similé reste consultable via le lien.
- Presse sous censure (Vichy, Occupation) ou neutre (Suisse) : comparer les sources,
  repérer les agences (Havas, OFI, DNB, Reuters, Stefani, United Press) et les communiqués
  officiels (`impresso_depeches` les signale dans `sources_citees`).
- Recherche sémantique : les articles mal OCRisés ou trop courts n'ont pas d'embedding et
  n'y remontent jamais seuls ; une requête filtrée renvoie toujours des résultats, même non
  pertinents : lire avant de conclure.
- Entités : l'index des entités annonce parfois plus d'articles que la recherche n'en atteint
  (bloc `comptage`) ; une personne peut avoir des homonymes (même nom, autre prénom).
"""


async def _ressource(fn, *args, **kwargs):
    """Exécute une ressource avec les mêmes règles que les outils (client, thread)."""
    import anyio
    info = _decrire_client()
    if not info["local"] and POLITIQUE_DISTANTS != "compte_serveur":
        raise ResourceError(
            f"Ressource réservée aux clients locaux (client : {info.get('adresse')}, {info.get('raison')}).")
    jeton = CLIENT.set(info)
    try:
        ctx = contextvars.copy_context()
        return await anyio.to_thread.run_sync(ctx.run, functools.partial(fn, *args, **kwargs))
    finally:
        CLIENT.reset(jeton)


def _json(donnees) -> str:
    return json.dumps(donnees, ensure_ascii=False, indent=2)


@mcp.resource("impresso://guide", name="guide", title="Guide d'utilisation", mime_type="text/markdown",
              description="Mode d'emploi du serveur : corpus, quota, méthode de recherche, pièges connus.")
async def ressource_guide() -> str:
    return GUIDE


def _journaux_complets() -> dict:
    cle = _cle("journaux_complets")
    memo = _calcul_lire(cle)
    if memo and memo.get("le", "") >= (dt.datetime.now() - dt.timedelta(days=1)).isoformat():
        return memo
    titres, offset = [], 0
    while True:
        page = impresso_journaux(limite=100, offset=offset)
        if "erreur" in page:
            raise ResourceError(f"{page['erreur']} : {page.get('message')}")
        titres += page.get("journaux", [])
        offset += 100
        if not page.get("journaux") or offset >= (page.get("total") or 0):
            break
    donnees = {"instance": instance_courante(), "le": _maintenant(), "total": len(titres), "journaux": titres}
    _calcul_ecrire(cle, donnees)
    return donnees


@mcp.resource("impresso://journaux", name="journaux", title="Titres de presse disponibles", mime_type="application/json",
              description="Tous les titres de l'instance active : identifiant, langues, période "
                          "(mis en cache 24 h, sans quota).")
async def ressource_journaux() -> str:
    return _json(await _ressource(_journaux_complets))


def _etat_quota() -> dict:
    return {"instance": instance_courante(), **plan_compte(),
            "jeton": etat_jeton(), "renouvellement": etat_compte(instance_courante()),
            "quota_estime": _estimation_quota()}


@mcp.resource("impresso://quota", name="quota", title="Quota et compte", mime_type="application/json",
              description="Plan d'abonnement, état du jeton, documents lus dans la fenêtre de 30 jours.")
async def ressource_quota() -> str:
    return _json(await _ressource(_etat_quota))


def _liste_cache() -> dict:
    admis = _proprietaires_admis()
    if not admis:
        return {"instance": instance_courante(), "articles": [],
                "remarque": "aucun droit vérifié sur l'instance active : cache non servi"}
    marques = ",".join("?" * len(admis))
    with _cache_lock:
        rows = _cache().execute(
            f"SELECT id, data, ajoute_le FROM articles WHERE instance = ? AND utilisateur IN ({marques}) "
            "ORDER BY ajoute_le DESC LIMIT 500", (instance_courante(), *admis)).fetchall()
    articles = []
    for i, data, ajoute in rows:
        d = json.loads(data)
        meta = d.get("meta") or {}
        articles.append({"id": i, "date": str(meta.get("date") or "")[:10],
                         "journal": meta.get("mediaTitle"),
                         "titre": ((d.get("text") or {}).get("title") or "")[:120] or None,
                         "lu_le": ajoute[:16], "ressource": f"impresso://article/{i}"})
    return {"instance": instance_courante(), "nombre": len(articles), "articles": articles}


@mcp.resource("impresso://cache", name="cache", title="Articles déjà lus", mime_type="application/json",
              description="Articles déjà lus et disponibles sans quota (500 plus récents), "
                          "avec pour chacun l'adresse à ouvrir : impresso://article/<identifiant>.")
async def ressource_cache() -> str:
    return _json(await _ressource(_liste_cache))


def _article_en_cache(item_id: str) -> str:
    d = _cache_lire(item_id)
    if d is None:
        autres = _cache_ailleurs(item_id)
        raise ResourceError(
            f"{item_id} n'est pas dans le cache de l'instance {instance_courante()}"
            + (f" (copie réservée à l'instance {', '.join(autres)})" if autres else "")
            + ". Le lire avec l'outil impresso_article ou impresso_passages (compte dans le quota).")
    meta = d.get("meta") or {}
    texte = (d.get("text") or {}).get("content") or ""
    entete = [f"# {(d.get('text') or {}).get('title') or item_id}",
              f"- Journal : {meta.get('mediaTitle')} ({meta.get('mediaId')})",
              f"- Date : {str(meta.get('date') or '')[:10]}",
              f"- Identifiant : {item_id}",
              f"- Lien : {APP}/issue/{d.get('issueId') or item_id.rsplit('-i', 1)[0]}/view?articleId={item_id.rsplit('-', 1)[-1]}",
              f"- Droits : {(d.get('access') or {}).get('copyrightLabel') or (d.get('access') or {}).get('copyright')}",
              "", "---", ""]
    return "\n".join(entete) + texte


@mcp.resource(
    "impresso://article/{identifiant}", name="article",
    title="Article déjà lu (texte, sans quota)", mime_type="text/markdown",
    description=(
        "Texte complet d'un article DÉJÀ EN CACHE, avec journal, date, lien Impresso et droits. "
        "Aucun appel à l'API, aucun quota.\n"
        "Paramètre « identifiant » : identifiant Impresso de l'article, de la forme "
        "<journal>-<AAAA-MM-JJ>-<édition>-i<numéro>, par exemple EXP-1941-11-24-a-i0005 "
        "ou GDL-1940-06-18-a-i0012. Taper le début (journal ou date) : la liste des articles "
        "disponibles est proposée. Liste complète : ressource impresso://cache.\n"
        "Exemple : impresso://article/EXP-1941-11-24-a-i0005\n"
        "Article absent du cache : le lire avec l'outil impresso_article ou impresso_passages "
        "(compte dans le quota) ; il sera ensuite disponible ici."))
async def ressource_article(identifiant: str) -> str:
    return await _ressource(_article_en_cache, identifiant)


def _liste_exports() -> dict:
    if not EXPORTS.exists():
        return {"dossier": str(EXPORTS), "fichiers": []}
    fichiers = sorted((f for f in EXPORTS.iterdir() if f.is_file() and f.suffix in (".json", ".csv")),
                      key=lambda f: f.stat().st_mtime, reverse=True)
    return {"dossier": str(EXPORTS), "fichiers": [
        {"nom": f.name, "taille_ko": round(f.stat().st_size / 1024, 1),
         "modifie_le": dt.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
         "ressource": f"impresso://exports/{f.name}"} for f in fichiers]}


@mcp.resource("impresso://exports", name="exports", title="Fichiers d'export", mime_type="application/json",
              description="Fichiers d'export JSON / CSV produits par les outils (option exporter=True), "
                          "avec pour chacun l'adresse à ouvrir : impresso://exports/<fichier>.")
async def ressource_exports() -> str:
    return _json(await _ressource(_liste_exports))


def _lire_export(fichier: str) -> str:
    if not re.fullmatch(r"[\w.\-À-ÿ]+\.(json|csv)", fichier) or fichier.startswith("."):
        raise ResourceError("Nom de fichier invalide (seulement un fichier .json ou .csv du dossier exports).")
    chemin = (EXPORTS / fichier).resolve()
    if chemin.parent != EXPORTS.resolve() or not chemin.is_file():
        raise ResourceError(f"Export introuvable : {fichier}. Liste : impresso://exports.")
    if chemin.stat().st_size > 5_000_000:
        raise ResourceError("Export trop volumineux pour être lu ici (> 5 Mo) : l'ouvrir directement.")
    return chemin.read_text(encoding="utf-8-sig")


@mcp.resource(
    "impresso://exports/{fichier}", name="export",
    title="Fichier d'export (JSON ou CSV)", mime_type="text/plain",
    description=(
        "Contenu d'un fichier d'export du dossier exports/ : résultats de impresso_passages ou "
        "impresso_entites_articles appelés avec exporter=True.\n"
        "Paramètre « fichier » : nom du fichier, extension comprise, sans chemin, par exemple "
        "Hakeim_Hacheim_20261029-160737_production.csv (JSON : données complètes ; CSV : tableau "
        "séparé par des points-virgules). Taper le début du nom : les fichiers disponibles sont "
        "proposés. Liste complète : ressource impresso://exports. 5 Mo au plus."))
async def ressource_export(fichier: str) -> str:
    return await _ressource(_lire_export, fichier)


# --------------------------------------------------------------------------
# Autocomplétion (v0.14) : valeurs proposées pendant la saisie d'un paramètre
# (MCP Inspector, Claude Desktop…), selon les mêmes règles d'accès.
# --------------------------------------------------------------------------

LANGUES = ["fr", "de", "lb", "it", "en"]
PAYS = ["CH", "LU", "FR"]


def _identifiants_cache() -> list[str]:
    return [a["id"] for a in _liste_cache().get("articles", [])]


def _filtrer(valeurs, saisi: str) -> list[str]:
    saisi = (saisi or "").strip().lower()
    debut = [v for v in valeurs if v.lower().startswith(saisi)]
    dedans = [v for v in valeurs if saisi and saisi in v.lower() and v not in debut]
    return (debut + dedans)[:100]


@mcp.completion
async def completer(ref, argument, context):
    import mcp_types
    nom, saisi = argument.name, argument.value or ""
    if isinstance(ref, mcp_types.ResourceTemplateReference):
        info = _decrire_client()
        if not info["local"] and POLITIQUE_DISTANTS != "compte_serveur":
            return []
        if ref.uri == "impresso://article/{identifiant}" and nom == "identifiant":
            return _filtrer(await _ressource(_identifiants_cache), saisi)
        if ref.uri == "impresso://exports/{fichier}" and nom == "fichier":
            return _filtrer([f["nom"] for f in (await _ressource(_liste_exports))["fichiers"]], saisi)
        return []
    if isinstance(ref, mcp_types.PromptReference):
        if nom == "langue":
            return _filtrer(LANGUES, saisi)
        if nom == "pays":
            return _filtrer(PAYS, saisi)
    return []


# --------------------------------------------------------------------------
# Prompts MCP (v0.13) : demandes guidées, choisies par l'utilisateur
# --------------------------------------------------------------------------
# Un prompt ne fait aucun appel à l'API : il compose la demande que le modèle
# (Claude, ou tout autre modèle branché sur un client MCP) exécutera ensuite
# avec les outils du serveur, en appliquant la méthode qui ménage le quota.

def _ligne(etiquette: str, valeur) -> str:
    return f"- {etiquette} : {valeur}\n" if valeur not in (None, "", []) else ""


@mcp.prompt(name="recherche_presse", title="Recherche dans la presse",
            description="Recherche guidée d'un sujet dans la presse Impresso : mesure sans quota, "
                        "lecture des passages utiles, personnes et lieux cités, sources citées.")
def prompt_recherche_presse(sujet: str, variantes: str = "", date_debut: str = "",
                            date_fin: str = "", langue: str = "", pays: str = "") -> str:
    return (
        "Fais une recherche dans la presse historique avec les outils du serveur Impresso.\n\n"
        "Paramètres :\n"
        + _ligne("Sujet", sujet) + _ligne("Graphies / variantes", variantes)
        + _ligne("Du", date_debut) + _ligne("Au", date_fin)
        + _ligne("Langue", langue) + _ligne("Pays", pays) +
        "\nMéthode (en ménageant le quota de lecture) :\n"
        "1. Lis d'abord la ressource impresso://guide si tu ne la connais pas.\n"
        "2. Complète les variantes (OCR, accents, translittérations) puis mesure SANS quota avec "
        "impresso_facet : répartition par journal, puis par année ou par mois.\n"
        "3. Présente ces chiffres et propose un périmètre de lecture raisonnable "
        "(journaux et dates les plus pertinents, 20 à 50 articles).\n"
        "4. Lis les extraits utiles avec impresso_passages (pas de texte entier), en commençant "
        "par les articles déjà en cache si possible (impresso://cache).\n"
        "5. Relève les personnes, lieux et organisations avec impresso_entites_articles.\n"
        "6. Rédige une synthèse : chronologie, points de vue des journaux et des pays, "
        "citations courtes entre guillemets, chacune avec journal, date et lien Impresso.\n"
        "7. Termine par les limites : OCR, journaux absents du corpus, sources à vérifier "
        "ailleurs (Gallica, archives), nombre de documents lus (impresso://quota).\n"
    )


@mcp.prompt(name="personne_dans_la_presse", title="Une personne dans la presse",
            description="Recherche d'une personnalité ou d'un individu : identification dans les "
                        "entités nommées d'Impresso (liées à Wikidata / Wikipédia / DBpedia), "
                        "répartition des mentions, contextes, personnes et lieux associés ; "
                        "repli sur le texte pour les personnes absentes de ces bases.")
def prompt_personne_dans_la_presse(nom: str, prenom: str = "", periode: str = "",
                                   fonction: str = "", lieux: str = "", wikidata_id: str = "",
                                   variantes: str = "", informations: str = "") -> str:
    return (
        "Recherche cette personne dans la presse historique avec les outils du serveur Impresso.\n\n"
        "Ce que l'on sait :\n"
        + _ligne("Nom", nom) + _ligne("Prénom(s)", prenom)
        + _ligne("Période (années de vie ou d'activité)", periode)
        + _ligne("Fonction, profession, qualité", fonction)
        + _ligne("Lieux associés", lieux) + _ligne("Identifiant Wikidata", wikidata_id)
        + _ligne("Graphies connues", variantes) + _ligne("Autres informations", informations) +
        "\nMéthode :\n"
        "1. IDENTIFIER l'entité. "
        + ("Pars de l'identifiant Wikidata : impresso_entites(wikidata_id=...). "
           if wikidata_id else
           "Cherche les candidats avec impresso_entites(term=<nom>, type='person', wikidata=True). ")
        + "Pour chaque candidat : libellé, identifiant Wikidata, nombre de mentions et d'articles, "
        "description Wikidata (dates, fonction). Retiens celui qui correspond à la période, à la "
        "fonction et aux lieux connus ; signale les HOMONYMES écartés et pourquoi. "
        "Donne les liens de référence : https://www.wikidata.org/wiki/<QID>, l'article Wikipédia "
        "correspondant et la ressource DBpedia (https://dbpedia.org/resource/<titre_Wikipédia> ; "
        "fr.dbpedia.org pour un titre français) — à vérifier si un accès web est disponible.\n"
        "2. SITUER dans le corpus, sans quota : impresso_entites(..., repartition='year') puis "
        "repartition='newspaper' pour l'entité retenue, et impresso_facet(term=<nom>, variantes=...) "
        "pour comparer avec la recherche plein texte (l'écart signale des mentions que la "
        "reconnaissance d'entités a manquées, ou des homonymes). "
        "VÉRIFIE LA COHÉRENCE DES DATES : compare la répartition par année aux dates de vie "
        "(naissance–décès, données par Wikidata ou par la période fournie). Toute mention "
        "ANTÉRIEURE À LA NAISSANCE, ou très postérieure au décès hors nécrologies, commémorations "
        "et rétrospectives, est un RATTACHEMENT DOUTEUX de la reconnaissance d'entités (homonyme, "
        "parent du même nom, rue, institution ou entreprise portant ce nom) ; de même pour un "
        "journal dont la période de parution ne recouvre pas la vie de la personne (voir "
        "impresso://journaux). Liste ces années et ces journaux, exclus-les du décompte et ne "
        "les lis pas comme des mentions de la personne.\n"
        "3. LIRE les mentions : impresso_search(entity_id=<id de l'entité>) pour les articles où "
        "Impresso l'a reconnue, et impresso_passages(term=<nom>, variantes=...) pour les extraits, "
        "en ciblant les années et les journaux les plus riches (20 à 50 articles).\n"
        "4. ENTOURAGE : impresso_entites_articles sur ces articles, filtré sur l'identifiant "
        "Wikidata (wikidata_id=...) pour relever les FORMES LUES (titres, grades, fonctions : "
        "« le général X », « M. X, conseiller fédéral »), puis sans filtre pour les personnes, "
        "lieux et organisations cités avec elle.\n"
        "5. PERSONNE ABSENTE des bases (individu peu connu, OCR fautif, nom non rattaché) : "
        "recherche plein texte avec toutes les graphies, éventuellement restreinte par lieu et "
        "par période ; impresso_entites_articles(formes_non_rattachees=True) et impresso_ner sur "
        "les passages trouvés pour repérer les mentions non liées. Ne conclus à l'identité que si "
        "le contexte (lieu, date, fonction, entourage) concorde.\n"
        "6. RÉDIGE : fiche d'identité (nom, QID, dates, fonction, liens Wikidata / Wikipédia / "
        "DBpedia), chronologie des mentions (date, journal, contexte, citation courte, lien "
        "Impresso), entourage, degré de certitude de l'identification (ÉTABLI / PROBABLE / "
        "DOUTEUX) et limites (couverture du corpus, OCR, rattachements automatiques à vérifier).\n"
    )


@mcp.prompt(name="revue_de_presse", title="Revue de presse d'un événement",
            description="Comment la presse suisse, luxembourgeoise et française a rendu compte "
                        "d'un événement : chronologie, angles, agences, citations.")
def prompt_revue_de_presse(evenement: str, date: str, variantes: str = "",
                           jours_avant: int = 3, jours_apres: int = 15, pays: str = "") -> str:
    return (
        "Établis une revue de presse avec les outils du serveur Impresso.\n\n"
        "Paramètres :\n"
        + _ligne("Événement", evenement) + _ligne("Date", date)
        + _ligne("Graphies / mots-clés", variantes)
        + _ligne("Fenêtre", f"{jours_avant} jour(s) avant à {jours_apres} jour(s) après")
        + _ligne("Pays", pays) +
        "\nMéthode :\n"
        "1. Calcule la période (date - jours avant, date + jours après) et mesure SANS quota avec "
        "impresso_facet : par journal, puis par jour (facette month ou recherches datées).\n"
        "2. Sélectionne, pour chaque pays et chaque journal important, les premiers articles et "
        "ceux de la date de l'événement ; lis-les avec impresso_passages.\n"
        "3. Pour chaque journal : date de la première mention, agence citée (Havas, OFI, DNB, "
        "Reuters, Stefani, United Press…), ton et angle, informations propres.\n"
        "4. Compare les pays : presse neutre (Suisse), presse sous occupation ou sous censure "
        "(France de Vichy, Luxembourg occupé), décalages de dates, informations contradictoires.\n"
        "5. Cherche avec impresso_similaires les articles proches par le sens qui n'emploient "
        "pas les mêmes mots.\n"
        "6. Présente un tableau (journal, pays, date, agence, angle, lien) puis une synthèse "
        "avec citations courtes et références.\n"
    )


@mcp.prompt(name="iconographie", title="Iconographie d'un sujet",
            description="Recherche guidée des images de presse sur un sujet, un lieu ou une "
                        "personne : légendes, types d'images, répartitions, images semblables par "
                        "le sens, reprises d'une même photo, crédits d'agence et liens Gallica. "
                        "Sans quota.")
def prompt_iconographie(sujet: str, variantes: str = "", date_debut: str = "",
                        date_fin: str = "", journaux: str = "", types_image: str = "",
                        description: str = "") -> str:
    return (
        "Établis l'iconographie de ce sujet dans la presse historique avec les outils d'images "
        "du serveur Impresso (aucune lecture de texte : pas de quota).\n\n"
        "Paramètres :\n"
        + _ligne("Sujet, lieu ou personne", sujet)
        + _ligne("Graphies / variantes / lieux voisins", variantes)
        + _ligne("Du", date_debut) + _ligne("Au", date_fin)
        + _ligne("Journaux", journaux)
        + _ligne("Types d'images", types_image)
        + _ligne("Description visuelle de l'image cherchée", description) +
        "\nMéthode :\n"
        "1. LÉGENDES : complète les variantes (OCR, accents, pluriels, noms de lieux voisins ; "
        "un nom composé comme « Sully-sur-Loire » est cherché tel quel) puis "
        "impresso_images(term=..., variantes=..., dates, repartition='journal') : effectifs par "
        "journal, puis repartition='annee' et repartition='type'. ATTENTION : seuls les titres "
        "BnF (Le Matin, Le Petit Parisien, L'Œuvre, Excelsior, L'Ouest-Éclair…) ont des légendes ; "
        "les titres suisses et luxembourgeois n'en ont pas et n'apparaissent jamais dans une "
        "recherche par légende. Écarte les faux résultats (homonymes, noms de personnes, rues).\n"
        "2. LISTE les images retenues (order_by='date'), avec type_image si utile (portrait, "
        "scene, carte, caricature…) : date, journal, page, légende, type, et le LIEN PERMANENT "
        "Gallica de chacune (à citer) ou, pour un titre suisse, le lien vers l'article.\n"
        "3. PAR LE SENS : impresso_images_similaires(texte=<description visuelle, de préférence "
        "en anglais>, mode='sujet') avec la période et les journaux, pour trouver des images "
        "SANS légende utile, y compris dans les titres suisses. Resserre les filtres pour rester "
        "sous 2 000 images (classement exact) ; si la réponse est « incomplet », relance le même "
        "appel 30 à 60 s plus tard. Le modèle reconnaît une scène (défilé, carte, tablée), pas "
        "l'identité des personnes : vérifie chaque image retenue par sa légende ou en l'ouvrant.\n"
        "4. REPRISES : pour les 2 ou 3 images principales, "
        "impresso_images_similaires(image_id=..., mode='apparence') sur quelques semaines autour "
        "de la date : même photo publiée ailleurs (meme_photo_probable), avec dates et délais de "
        "reprise entre journaux et pays. Si l'utilisateur a sa propre image (tirage, photo, "
        "scan), même démarche avec fichier=<nom du fichier dans le dossier images du serveur> : "
        "meme_photo_candidate (cosinus ≥ 0,88) reste à confirmer à l'œil, une autre photo de "
        "même composition pouvant l'atteindre.\n"
        "5. CRÉDITS : relève dans les légendes les crédits photographiques (agences : Fulgur, "
        "Nora, Safara, LAPI, T.A.S., D.N.P., A.B.C., Keystone… ; l'OCR les déforme souvent) et "
        "compare-les d'une reprise à l'autre.\n"
        "6. RÉDIGE : tableau chronologique (date, journal, page, type, légende résumée, crédit, "
        "lien Gallica ou article), puis une synthèse : ce que montrent les images, qui les "
        "diffuse, comment elles circulent. Termine par les limites : couverture des titres "
        "(dates de début et de fin dans Impresso), absence de légende et d'aperçu pour les titres "
        "suisses et luxembourgeois, classification automatique approximative, images de "
        "propagande à présenter comme telles.\n"
    )


# --------------------------------------------------------------------------
# Transport HTTP : route de supervision et clé d'accès facultative
# --------------------------------------------------------------------------

@mcp.custom_route("/sante", methods=["GET"])
async def sante(request):
    """Supervision (sans clé) : le serveur répond, version, instance, cache.
    N'appelle pas l'API Impresso et ne révèle rien du jeton."""
    from starlette.responses import JSONResponse

    return JSONResponse({
        "ok": True,
        "version": VERSION,
        "pid": os.getpid(),
        "demarre_le": DEMARRE_LE,
        "instance": instance_courante(),
        **_cache_stats(verifier=False),
        "telechargements_en_cours": _nb_en_cours(),
        "recherches_semantiques_en_cours": _nb_semantiques_en_cours(),
    })


class CleAcces:
    """Middleware ASGI : exige « Authorization: Bearer <clé> » sur l'adresse MCP.
    Les autres routes (/sante) restent libres."""

    def __init__(self, app, cle: str, chemin: str):
        self.app, self.cle, self.chemin = app, cle.encode(), chemin.rstrip("/")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].rstrip("/").startswith(self.chemin):
            entetes = dict(scope.get("headers") or [])
            auth = entetes.get(b"authorization", b"")
            fourni = auth[7:].strip() if auth[:7].lower() == b"bearer " else b""
            if not hmac.compare_digest(fourni, self.cle):
                corps = json.dumps({"erreur": "acces", "message": "Clé d'accès absente ou invalide."}).encode()
                await send({"type": "http.response.start", "status": 401, "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b'Bearer realm="impresso-mcp"'),
                ]})
                await send({"type": "http.response.body", "body": corps})
                return
        await self.app(scope, receive, send)


def _arguments() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Serveur MCP Impresso (stdio ou HTTP)")
    p.add_argument("--http", action="store_true",
                   help="transport HTTP au lieu de stdio (équivaut à MCP_TRANSPORT=http)")
    p.add_argument("--host", default=os.getenv("MCP_HOST", "127.0.0.1"),
                   help="adresse d'écoute (défaut 127.0.0.1 ; 0.0.0.0 pour un serveur en ligne)")
    p.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8000")))
    p.add_argument("--path", default=os.getenv("MCP_PATH", "/mcp"), help="chemin MCP (défaut /mcp)")
    a = p.parse_args()
    a.transport = "http" if a.http or os.getenv("MCP_TRANSPORT", "").lower() == "http" else "stdio"
    return a


if __name__ == "__main__":
    args = _arguments()
    TRANSPORT = args.transport
    if TRANSPORT == "stdio":
        mcp.run()  # Claude Desktop : comportement inchangé
    else:
        from starlette.middleware import Middleware

        cle = os.getenv("MCP_CLE", "").strip()
        middleware = [Middleware(CleAcces, cle=cle, chemin=args.path)] if cle else []
        if not cle and args.host not in ("127.0.0.1", "localhost", "::1"):
            print("ATTENTION : écoute sur le réseau sans clé d'accès (définir MCP_CLE).",
                  file=sys.stderr)
        print(f"Serveur MCP Impresso en HTTP : http://{args.host}:{args.port}{args.path}"
              f" | supervision : /sante | clé : {'oui' if cle else 'non'}", file=sys.stderr)
        mcp.run(transport="http", host=args.host, port=args.port, path=args.path,
                middleware=middleware)
