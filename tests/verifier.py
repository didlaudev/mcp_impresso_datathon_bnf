"""
Vérification du serveur MCP Impresso, SANS consommer de quota.
Check of the Impresso MCP server, WITHOUT using any reading quota.

    Windows        : .venv\\Scripts\\python tests\\verifier.py
    Linux / macOS  : .venv/bin/python tests/verifier.py

Lance server.py en stdio (comme Claude Desktop) et vérifie : la liste des
outils, des prompts et des ressources, un prompt rempli, le guide, et l'état
du compte (impresso_status : jeton, quota estimé). Aucun texte d'article n'est
lu. Code de sortie 0 si tout est correct.

Starts server.py over stdio (as Claude Desktop does) and checks the tools,
prompts and resources, a filled-in prompt, the guide and the account status.
No article text is read. Exit code 0 when everything is fine.
"""

from __future__ import annotations

import asyncio
import json
import sys
import warnings
from pathlib import Path

# Avertissements de dépréciation de fastmcp sans intérêt ici.
warnings.filterwarnings("ignore", message=".*deprecated.*")

RACINE = Path(__file__).resolve().parent.parent
SERVEUR = RACINE / "server.py"

OUTILS = {
    "impresso_status", "impresso_search", "impresso_facet", "impresso_passages",
    "impresso_entites_articles", "impresso_ner", "impresso_similaires",
    "impresso_article", "impresso_journaux", "impresso_entites", "impresso_instance",
    "impresso_depeches", "impresso_gallica", "impresso_images",
    "impresso_images_similaires",
}
PROMPTS = {"recherche_presse", "personne_dans_la_presse", "revue_de_presse", "iconographie"}
RESSOURCES = {"impresso://guide", "impresso://journaux", "impresso://quota",
              "impresso://cache", "impresso://exports"}
MODELES = {"impresso://article/{identifiant}", "impresso://exports/{fichier}"}

echecs = 0


def ok(condition: bool, message: str, detail: str = "") -> None:
    global echecs
    print(("  OK     " if condition else "  ÉCHEC  ") + message + (f"  ({detail})" if detail else ""))
    if not condition:
        echecs += 1


async def main() -> int:
    try:
        from fastmcp import Client
    except ImportError:
        print("fastmcp introuvable : lancer ce script avec le Python de .venv "
              "(fastmcp not found: run this script with the .venv Python).")
        return 2

    print(f"Serveur / server : {SERVEUR}\n")
    async with Client(str(SERVEUR)) as c:
        outils = {t.name for t in await c.list_tools()}
        ok(OUTILS <= outils, f"{len(OUTILS)} outils / tools", ", ".join(sorted(OUTILS - outils)) or "")

        prompts = {p.name: p for p in await c.list_prompts()}
        ok(PROMPTS <= set(prompts), f"{len(PROMPTS)} prompts", ", ".join(sorted(PROMPTS - set(prompts))) or "")

        ressources = {str(r.uri) for r in await c.list_resources()}
        ok(RESSOURCES <= ressources, f"{len(RESSOURCES)} ressources / resources")
        modeles = {getattr(t, "uri_template", None) or t.uriTemplate for t in await c.list_resource_templates()}
        ok(MODELES <= modeles, f"{len(MODELES)} modèles de ressources / resource templates")

        if "personne_dans_la_presse" in prompts:
            res = await c.get_prompt("personne_dans_la_presse", {
                "nom": "Guisan", "prenom": "Henri", "periode": "1874-1960",
                "wikidata_id": "Q123497"})
            texte = res.messages[0].content.text
            ok("Q123497" in texte and "RATTACHEMENT DOUTEUX" in texte,
               "prompt personne_dans_la_presse rempli / filled in")

        guide = await c.read_resource("impresso://guide")
        ok(bool(guide) and "quota" in guide[0].text.lower(), "ressource impresso://guide")

        etat = await c.call_tool("impresso_status", {})
        d = etat.data if isinstance(etat.data, dict) else json.loads(etat.content[0].text)
        print(f"\n  version          : {d.get('version', '?').split('|')[0].strip()}")
        print(f"  instance         : {d.get('instance')}  ({d.get('api_url')})")
        print(f"  coffre / vault   : {d.get('coffre_comptes')}")
        print(f"  jeton / token    : {d.get('jeton')}"
              + (f", expire le / expires {d['expire_le']}" if d.get("expire_le") else ""))
        print(f"  renouvellement   : {d.get('renouvellement')}")
        q = d.get("quota_estime") or {}
        if q:
            print(f"  quota estimé     : {q.get('documents_lus')} / {q.get('limite')}")
        if d.get("jeton") != "valid":
            print("\n  Pas encore de jeton valide / no valid token yet :\n"
                  "    python setup_token.py --compte")

    print("\n" + ("Tout est correct. / All good." if echecs == 0 else f"{echecs} échec(s) / failure(s)."))
    return 0 if echecs == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
