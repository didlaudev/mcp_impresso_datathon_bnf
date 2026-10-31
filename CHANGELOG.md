# Historique des versions / Changelog

Français ci-dessous — [English below](#english).

## 1.0.0 — 2026-10-31

Première version publique. Elle regroupe les versions de développement 0.2 à 0.16.

**API et compte**
- API publique Impresso (`https://impresso-project.ch/public-api/v1`), bibliothèque officielle `impresso` épinglée sur le commit `dd335e8`.
- Valeurs d'énumération inconnues tolérées (59 énumérations) et lecture directe de `/media-sources` quand la bibliothèque échoue.
- Compte Impresso enregistré une fois dans le coffre du système (Gestionnaire d'identification Windows, Trousseau macOS, GNOME Keyring / KWallet, ou fichier protégé). Le serveur demande lui-même un jeton neuf 5 minutes avant l'expiration (8 h).
- Plan d'abonnement lu dans le jeton ; estimation du quota (200 000 documents distincts par fenêtre de 30 jours) à partir d'un journal local des lectures ; articles caviardés signalés et non mis en cache.

**Outils** : `impresso_status`, `impresso_search`, `impresso_facet`, `impresso_passages`, `impresso_entites_articles`, `impresso_ner`, `impresso_similaires`, `impresso_article`, `impresso_journaux`, `impresso_entites`, `impresso_instance`.
- Graphies combinées en OU (`variantes`), extraction des seuls passages utiles, mise en page des numéros BnF (titre, intertitre, rubrique, liens IIIF et Gallica), export JSON / CSV.
- Entités nommées liées à Wikidata, résolution des identifiants Impresso (`2-50-…`) en QID.

**Prompts** : `recherche_presse`, `personne_dans_la_presse` (avec contrôle de cohérence des dates), `revue_de_presse`.
**Ressources** : `impresso://guide`, `journaux`, `quota`, `cache`, `exports`, et les modèles `impresso://article/{identifiant}`, `impresso://exports/{fichier}` avec autocomplétion.

**Cache** : SQLite local ; chaque article est étiqueté par instance et par compte, et n'est servi qu'au compte qui l'a lu.

**Transports**
- stdio (Claude Desktop) et HTTP (MCP « streamable HTTP ») avec route `/sante` et clé d'accès facultative.
- Un client HTTP de la même machine est traité comme stdio (même compte, même jeton) ; les clients distants sont refusés par défaut.
- `lancer_http.py` affiche la version active et remplace un serveur périmé (`--remplacer`).

**MCP Inspector** : `inspecteur.py` ouvre l'inspecteur avec deux connexions (stdio et HTTP). Version modifiée 2.13.0-impresso.1 incluse : le formulaire des prompts défile comme celui des outils.

**Systèmes** : Windows, macOS, Linux, WSL.

---

<a id="english"></a>

## 1.0.0 — 2026-10-31

First public release. It brings together development versions 0.2 to 0.16.

**API and account**
- Public Impresso API (`https://impresso-project.ch/public-api/v1`), official `impresso` library pinned to commit `dd335e8`.
- Unknown enumeration values are tolerated (59 enumerations), and `/media-sources` is read directly when the library fails.
- The Impresso account is stored once in the system vault (Windows Credential Manager, macOS Keychain, GNOME Keyring / KWallet, or a protected file). The server requests a fresh token 5 minutes before expiry (8 h).
- Subscription plan read from the token; quota estimate (200,000 distinct documents per 30-day window) from a local reading log; redacted articles are reported and not cached.

**Tools**: `impresso_status`, `impresso_search`, `impresso_facet`, `impresso_passages`, `impresso_entites_articles`, `impresso_ner`, `impresso_similaires`, `impresso_article`, `impresso_journaux`, `impresso_entites`, `impresso_instance`.
- Spelling variants combined with OR (`variantes`), extraction of the relevant passages only, layout recovery for BnF issues (headline, subheading, section, IIIF and Gallica links), JSON / CSV export.
- Named entities linked to Wikidata; Impresso entity ids (`2-50-…`) resolved to QIDs.

**Prompts**: `recherche_presse`, `personne_dans_la_presse` (with a date-consistency check), `revue_de_presse`.
**Resources**: `impresso://guide`, `journaux`, `quota`, `cache`, `exports`, and the templates `impresso://article/{identifiant}`, `impresso://exports/{fichier}` with completion.

**Cache**: local SQLite; each article is tagged by instance and by account, and is only served to the account that read it.

**Transports**
- stdio (Claude Desktop) and HTTP (MCP streamable HTTP) with a `/sante` health route and an optional access key.
- An HTTP client on the same machine is treated like stdio (same account, same token); remote clients are refused by default.
- `lancer_http.py` shows the running version and replaces a stale server (`--remplacer`).

**MCP Inspector**: `inspecteur.py` opens the Inspector with two connections (stdio and HTTP). A modified 2.13.0-impresso.1 build is included: the prompt form scrolls like the tool form.

**Systems**: Windows, macOS, Linux, WSL.
