"""
Jeu de test de référence — recherche sémantique hybride, Bir Hakeim (juin–juillet 1942).
Reference test set — hybrid semantic search, Bir Hakeim (June–July 1942).

    Windows        : .venv\\Scripts\\python tests\\bir_hakeim.py
    Linux / macOS  : .venv/bin/python tests/bir_hakeim.py
    Options        : --sans-passage   (sans classement par passage / no passage ranking)
                     --json           (résultat brut / raw result)

Ce test INTERROGE L'API IMPRESSO avec votre compte (comme Claude Desktop).
Coût : recherche par mots-clés (312 résultats, sans texte) et, avec le
classement par passage, la lecture d'au plus 50 articles longs (quota), sauf
ceux déjà en cache. Durée : de quelques secondes à quelques minutes.

This test CALLS THE IMPRESSO API with your account. Cost: a keyword search
(312 results, no text) and, with passage ranking, reading up to 50 long
articles (quota), except those already cached.

La question : « les prisonniers français libres risquent d'être traités comme
francs-tireurs ». Huit articles de juin 1942 traitent exactement ce sujet
(établis par recherche par mots-clés et recherche hybride, 01/11 et 07/11/2026).
Le test indique pour chacun son rang, ou s'il n'a pas d'embedding chez Impresso.
Il échoue (code 1) si les résultats de référence du 07/11/2026 (v1.0.14) se
dégradent. Sans classement par passage (--sans-passage), les articles longs
dilués (sommaires, chroniques) ne sont pas évalués.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message=".*deprecated.*")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

QUESTION = "les prisonniers français libres risquent d'être traités comme francs-tireurs"
REQUETE = dict(term="Hakeim", variantes="Hacheim,Hakim,Harkeim",
               date_debut="1942-06-01", date_fin="1942-07-31")

# id : (description, attendu le 07/11/2026)
#   attendu = rang maximal acceptable (int), ou "sans_embedding"
#   expected = worst acceptable rank (int), or "sans_embedding"
REFERENCE = {
    "IMP-1942-06-15-a-i0093": ("L'Impartial 15/06 — La Journée des Alliés (dépêche Extel, France libre)", 3),
    "DTT-1942-06-16-a-i0040": ("Die Tat 16/06 — Die Behandlung der gefangenen De-Gaulle-Truppen", 3),
    "NZZ-1942-06-13-a-i0050": ("NZZ 13/06 — page entière", 10),
    "JDG-1942-06-17-a-i0099": ("Journal de Genève 17/06 — Les Gaullistes seront traités comme "
                               "prisonniers de guerre", "sans_embedding"),
    "LSE-1942-06-15-a-i0024": ("Le Peuple 15/06 — Le sort des prisonniers gaullistes", "sans_embedding"),
    "GDL-1942-06-15-a-i0081": ("Gazette de Lausanne 15/06 — Les gaullistes assimilés à des "
                               "francs-tireurs ?", "sans_embedding"),
    "DTT-1942-06-15-a-i0039": ("Die Tat 15/06 — sommaire (… Behandlung der gefangenen De "
                               "Gaulle-Truppen …)", 10),
    "LCE-1942-06-15-a-i0032": ("Confédéré 15/06 — En marge des faits internationaux", 10),
}
# Articles longs dilués : attente fixée seulement avec le classement par passage.
# Long diluted articles: expectation only with passage ranking.
DILUES = {"IMP-1942-06-15-a-i0093", "DTT-1942-06-15-a-i0039", "LCE-1942-06-15-a-i0032"}


def lancer(par_passage: bool) -> dict:
    import server  # noqa: E402  (après sys.path)

    essais = 0
    while True:
        r = server.impresso_similaires(texte=QUESTION, limite=50, par_passage=par_passage, **REQUETE)
        if not r.get("incomplet"):
            break
        essais += 1
        if essais > 12:
            raise SystemExit("La recherche n'a pas abouti après 12 essais (Impresso trop lent).")
        print(f"  … recherche en cours chez Impresso ({r.get('duree_s')} s), nouvel essai dans 25 s")
        time.sleep(25)
    if r.get("erreur"):
        raise SystemExit(f"Erreur : {r.get('erreur')} — {r.get('message')}")
    # tous les rangs : pages de 50 servies depuis le cache
    articles, offset = list(r["articles"]), 50
    while offset < (r.get("articles_classes") or 0):
        suite = server.impresso_similaires(texte=QUESTION, limite=50, offset=offset,
                                           par_passage=par_passage, **REQUETE)
        articles += suite.get("articles", [])
        offset += 50
    r["tous"] = articles
    return r


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--sans-passage", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    r = lancer(par_passage=not args.sans_passage)
    rangs = {a["id"]: a for a in r["tous"]}
    sans = set((r.get("sans_embedding") or {}).get("ids") or [])

    print(f"\nQuestion : {QUESTION}")
    print(f"Mots     : {', '.join(r.get('mots') or [])} — {REQUETE['date_debut']} à {REQUETE['date_fin']}")
    print(f"Articles : {r.get('articles_contenant_les_mots')} contiennent les mots, "
          f"{r.get('articles_classes')} classés, "
          f"{(r.get('sans_embedding') or {}).get('nombre', 0)} sans embedding")
    pp = r.get("par_passage")
    if pp:
        print(f"Passages : {pp.get('reevalues')} articles longs réévalués sur {pp.get('articles_longs')}, "
              f"{pp.get('articles_lus')} lus (quota)")
    print()

    echecs = 0
    for aid, (desc, attendu) in REFERENCE.items():
        a = rangs.get(aid)
        if a:
            etat = f"rang {a['rang']:>3}  cosinus {a['score']:.3f}"
            if a.get("cosinus_passage") is not None:
                etat += f"  (article {a['cosinus_article']:.3f}, passage {a['cosinus_passage']:.3f})"
        elif aid in sans:
            etat = "sans embedding"
        else:
            etat = "ABSENT (ne contient pas les mots ?)"
        ok = True
        if args.sans_passage and aid in DILUES:
            attendu = None  # sans passage, on mesure seulement
        if isinstance(attendu, int):
            ok = bool(a) and a["rang"] <= attendu
        elif attendu == "sans_embedding":
            ok = aid in sans or bool(a)  # s'il obtient un jour un embedding, c'est un progrès
        echecs += 0 if ok else 1
        marque = "OK " if ok else "ÉCHEC"
        if attendu is None:
            marque = "   "
        print(f"  {marque} {etat:<60} {desc}")

    print(f"\nDurée : {round(time.time() - t0, 1)} s")
    if args.json:
        print(json.dumps({k: v for k, v in r.items() if k != "tous"}, ensure_ascii=False, indent=2))
    print("Tout est conforme à la référence. / All good." if not echecs
          else f"{echecs} écart(s) par rapport à la référence du 07/11/2026 (v1.0.14).")
    return 0 if not echecs else 1


if __name__ == "__main__":
    sys.exit(main())
