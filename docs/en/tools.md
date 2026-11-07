# The tools

**English** · [Français](../fr/outils.md) · [Contents](../../README.md#documentation)

You do not call the tools yourself: you phrase a request and the assistant picks the tool and its parameters. This page helps you phrase requests and understand what the assistant does. Parameter names are in French; the meaning is given in brackets where useful.

| Tool | What it does | Quota |
|---|---|---|
| `impresso_status` | version, token, account, plan, estimated quota, client, cache | no |
| `impresso_search` | article search (metadata) with filters | see below |
| `impresso_facet` | counts by newspaper, year, month, language, country, people, places | **no** |
| `impresso_passages` | search and read in one call: only the relevant passages | yes, except cached articles |
| `impresso_entites_articles` | people, places, organisations cited in a set of articles | yes, except cached articles |
| `impresso_ner` | entity recognition on free text or an article passage | free text: no; article: yes |
| `impresso_similaires` | articles close in meaning (embeddings) | free text: no; article: yes |
| `impresso_article` | full text of one article | yes, except cached |
| `impresso_journaux` | available newspapers and their identifiers | no |
| `impresso_entites` | people and places across the corpus, Wikidata links, distribution | no |
| `impresso_instance` | instance in use, account rights, hot switching | no |
| `impresso_depeches` | spread of news dispatches: the same text reprinted by several newspapers | no |

## Common parameters

- `term`: word or phrase. Several words are combined with **AND** (`tous_les_mots=True` ["all words"], default).
- `variantes` (spellings): other spellings, combined with **OR** with `term`. Essential with OCR: `term="Hakeim", variantes=["Hacheim", "Hakim"]`.
- `date_debut`, `date_fin` (start / end date): `YYYY-MM-DD`; either may be omitted.
- `journal_id` (newspaper): Impresso identifier(s) (`GDL`, `JDG`, `lematin`…), see `impresso_journaux`. Several values = OR.
- `langue` (language): `fr`, `de`, `lb`, `it`, `en`; `pays` (country): `CH`, `LU`, `FR`…
- `order_by`: `date`, `-date`, `relevance`.
- `exporter=True` (export): also writes the full result as JSON and CSV in `exports/`.
- `cache_seul=True` (cache only): only uses articles already read (immediate answer, no quota).

## The tools in detail

### `impresso_facet` — measure before reading

Distribution of a search's results, **without downloading the articles**. With `facet="newspaper"`, each title gives its country and languages. `facet`: `newspaper` (default), `year`, `month`, `language`, `country`, `person`, `location`, `agence` (news agency)… Same filters as the search, plus `entity_id` (only count articles citing an entity). Always the first step.

- `facet="agence"`: news agencies recognised in the articles (Havas, Reuters, ATS, DNB, Stefani, AFP…). Minimum figures: a signature misread by the OCR is not counted.
- `par_journal=True` (with `agence`): for the top 10 agencies, the newspapers citing them — who reprints which agency.

### `impresso_search` — find articles

Article metadata (title, newspaper, date, link). Extra filters: `titre` (word in the title), `une=True` (front page), `mention` (recognised person or place), `entity_id` (entity id from `impresso_entites`). `limite` (limit): 1 to 50 (default 10), `offset` for the next page. The tool itself warns that returned articles may count against the quota: prefer `impresso_facet` to measure and `impresso_passages` to read.

### `impresso_passages` — read what matters

A search (or a list of `ids`), then for each article **only the passages where the term appears**:
- `contexte`: characters kept around the mention (default 350, 200 in compact output); `max_passages` per article (default 3, 2 in compact output);
- `limite`: 1 to **500** articles (default 50), search paginated automatically; beyond a hundred or so, the call often has to be run again ("incomplet") while downloads go on in the background; `offset`: starting rank, to read on (the response gives `suite.offset`);
- `compact`: reduced output (date, newspaper, title, link, passage text; no image links, repeated titles or positions), automatic beyond 30 articles — about four times shorter;
- `exporter=True`: **complete** JSON/CSV export, written once all articles are loaded;
- `surligner` (highlight): terms to locate if they differ from the search; accents, case and hyphens are tolerated;
- `mise_en_page` (layout, on by default): for unsegmented BnF pages, recovers the real headline, subheading and section from the font size, and links to the block image (IIIF) and to the page on Gallica;
- `entites=True`: adds the entities present in each passage;
- `regrouper_depeches` (on by default): when the same dispatch (text reuse detected by Impresso) appears in several articles, only the first occurrence by date keeps its text; the other passages become a reference (`meme_depeche_que`, `groupe_id`). The summary is in `depeches_reprises`; one group in detail with `impresso_depeches(groupe_id=…)`. The JSON/CSV export keeps all texts.

Each passage gives its position in the article text (`debut`, `fin`).

BnF issues (`lematin`, `jdpl`…) are often whole pages of tens of thousands of characters: this tool avoids reading all of it.

### `impresso_entites_articles` — who is cited?

Entities recognised by Impresso in a set of articles (`ids` or a search): label, Wikidata identifier, occurrences, number of articles, first and last date, **forms read in the text** (e.g. "maréchal Pétain"). Filters: `types` (`personnes`, `lieux`, `organisations`, `agences` — people, places, organisations, news agencies), `filtre` (text), `wikidata_id`, `min_occurrences`, `max_par_type`. `par_article=True` gives the detail article by article; `formes_non_rattachees` lists mentions that no entity links to (OCR errors, unlinked names). Automatic linking can be wrong: trust the forms read in the text first.

### `impresso_ner` — find entities in a text

Impresso's named-entity model, on free `texte` (text) or on an article (`id`, with `surligner` to target a passage). `mode`: `ner_nel` (recognition and Wikidata linking, default), `ner` (recognition only, fast), `nel` (linking only). `types`: `pers`, `loc`, `org`, `comp.function` (ranks, functions), `time`… Useful when OCR has hidden a name, or for a text from elsewhere (Gallica, an archive record).

### `impresso_similaires` — search by meaning

Articles close in meaning to a `texte`, an article passage (`id` + `surligner`, recommended for BnF pages) or a whole article (`id`), even without the exact words or spelling. Date, newspaper, language and country filters; `limite` 1 to 50.

- **Meaning only**: `candidats` (default 50, max 100) neighbours requested in one call, sorted by relevance. The score is relative to the best match of the query.
- **Hybrid mode**: with `term` / `variantes`, all articles containing the words (up to 1,000) are ranked by the server by **true cosine similarity** with the query (comparable across queries). Articles without an embedding (poor OCR, under 200 characters) are listed separately in `sans_embedding`: often short dispatches, worth reading directly.
- **Test set**: `tests/bir_hakeim.py` replays the reference search (Bir Hakeim prisoners, June–July 1942) and gives the rank of the eight known articles.
- **Passage-level ranking** (`par_passage`, on by default in hybrid mode): a long article (at least 500 words: whole page, news digest, column) has a single vector for all its topics. For **all** long articles (up to 200, `articles_longs_max`), the passages around the words are embedded and the best cosine is kept (`cosinus_article`, `cosinus_passage`, `meilleur_passage`). Reading them counts against the quota, unless cached.
- **Duration**: a semantic search can take 1 to 3 minutes on Impresso's side. After 40 s the tool answers `incomplet`; the search goes on, and the same call made again 20 to 30 s later returns the result from the cache.

### `impresso_article` — one full article

Metadata and full OCR text (`id`, e.g. `GDL-1940-06-18-a-i0012`). `max_caracteres` truncates the text (default 8000, 0 = no limit).

### `impresso_journaux` and `impresso_entites`

- `impresso_journaux` (newspapers): available titles (identifier, languages, period); `term` filters on the name. `couverture` (coverage) flags the gap between the announced publication period and the digitised dates (e.g. *Gazette du Valais*: published until 1922, digitised until 1896).
- `impresso_entites` (entities): people and places across the corpus, by name (`term`), `wikidata_id` or `entity_id`; `wikidata=True` adds Wikidata dates and description; `repartition` (`year`, `decade`, `month`, `newspaper`, `language`) and `exemples` (examples) for the first entity found.
  - People: birth and death dates added; mentions before birth left out (`depuis_naissance`).
  - `verifier_formes=True` (with `exemples`, reads the articles): forms read in each article ("René Guisan", "général Guisan") and a verdict — `confirme` (confirmed), `autre_prenom` (other first name: likely namesake), `nom_avec_titre` (surname with title), `initiale_compatible` (matching initial), `nom_seul` (surname only), `non_trouve` (not found) — with the person's age at the date (before birth = certain namesake, child, posthumous mention). Only forms containing the surname are read; first names are looked for before the surname; a different initial counts as another first name.
  - `comptage` (count): number of articles according to the entity index and number actually reachable by search (Guisan: 13,560 vs 10,979); distributions and examples cover the reachable articles.

### `impresso_depeches` — follow a dispatch from one newspaper to another

Builds on the text reuse detected by Impresso. For each group (the same text reprinted): number of reprints, text overlap, first and last date, delay in days, sources named in the sample (agencies: Reuter, Havas, DNB, ATS…; official communiqués: German, Italian, British, Free French…), readable sample and the list of reprints by date (newspaper, article, link). A summary shows which newspapers reprint the most and which publish first.

- `term` / `variantes`: a word of the reprinted text; `groupe_id`: detail one group.
- `taille_min` / `taille_max` (default 2 to 100 reprints: beyond that, mostly repeated advertisements), `delai_max` (days), `recouvrement_min` (%).
- The text of the reprints is not provided (copyrighted titles): follow up with `impresso_passages(ids=[…])`. No quota.

### `impresso_status` and `impresso_instance`

- `impresso_status`: ask for it first when in doubt ("Check the status of the Impresso server").
- `impresso_instance`: instance in use, live API test, account rights, cache distribution. `choisir` (choose) switches without restarting (`production`, `auto`, `configuration` to go back to the client's setting).

## Example requests

- *"Which Impresso newspapers have 'gazette' in their title?"*
- *"How many articles mention the Spanish flu per year, from 1915 to 1922?"*
- *"Which newspapers mention the Titanic in April 1912?"*
- *"Search for 'exposition nationale' in French, on the front page, in 1914, by date."*
- *"What do Swiss newspapers say about Bir Hakeim in June 1942? Spellings: Hakeim, Hacheim, Hakim. Passages only, and export the result."*
- *"Who are the people most cited in articles about the League of Nations in 1920?"*
- *"Find the entity Henri Guisan, its distribution by year, and the first five articles that cite it."*
- *"Find articles close to this sentence: 'les prisonniers français libres risquent d'être traités comme francs-tireurs'."*
