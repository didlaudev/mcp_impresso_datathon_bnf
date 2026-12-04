# Prompts and resources

**English** · [Français](../fr/prompts-et-ressources.md) · [Contents](../../README.md#documentation)

## Prompts: guided requests

A prompt is a ready-made request with fields to fill in. It applies the quota-friendly method: measure first with facets, then read only the relevant passages, and cite sources (the `iconographie` prompt reads no text and uses no quota). The prompt itself makes no API call; the assistant then carries out the request. Prompt texts are in French; the assistant answers in the language of the conversation.

| Prompt | Fields (* required) | Purpose |
|---|---|---|
| `recherche_presse` — *Recherche dans la presse* (press search) | sujet* (topic), variantes (spellings), date_debut, date_fin, langue, pays | a topic: measurement, reading passages, people and places cited, sourced summary |
| `personne_dans_la_presse` — *Une personne dans la presse* (a person in the press) | nom* (surname), prenom (first name), periode (period), fonction (role), lieux (places), wikidata_id, variantes (spellings), informations (other information) | a public figure or an individual: identification among entities (Wikidata, Wikipedia, DBpedia), namesakes, mention distribution **with a date-consistency check**, contexts, associates; falls back on the text for people absent from those databases |
| `revue_de_presse` — *Revue de presse d'un événement* (press review of an event) | evenement* (event), date*, variantes, jours_avant (days before, default 3), jours_apres (days after, default 15), pays | coverage of an event by newspaper and by country, news agencies, quotations |
| `iconographie` — *Iconographie d'un sujet* (iconography of a subject) | sujet* (topic), variantes (spellings), date_debut, date_fin, journaux (newspapers), types_image (image types), description (visual description) | the images of a topic, a place or a person, **without quota**: captions and breakdowns, list with Gallica links, similar images by meaning, reprints of the same photo, agency credits, summary and limits |

For `langue` and `pays`, values are suggested as you type (`fr`, `de`, `lb`, `it`, `en`; `CH`, `LU`, `FR`).

**Date-consistency check** (`personne_dans_la_presse`): the prompt asks the assistant to compare the yearly distribution of mentions with the person's dates. A mention **before the birth**, or long after the death outside obituaries and commemorations, is treated as a **doubtful link** (namesake, relative with the same name, street or institution named after the person), left out of the count and listed separately. The same applies to a newspaper whose publication period does not overlap the person's life.

Where to find them:
- **Claude Desktop**: **+** menu in the message box → `impresso` → choose the prompt, fill in the fields.
- **MCP Inspector**: *Prompts* tab → choose → fill in → *Get Prompt* (shows the generated request).

### Test example: `personne_dans_la_presse`

| Field | Value |
|---|---|
| nom | Guisan |
| prenom | Henri |
| periode | 1874-1960 |
| fonction | général, commandant en chef de l'armée suisse 1939-1945 |
| lieux | Mézières (VD), Pully, Berne, Grütli |
| wikidata_id | Q123497 |
| variantes | Guisan, Gén. Guisan, général Guisan |
| informations | Rapport du Grütli, 25 juillet 1940 |

What to check in the result:
- the generated request repeats the 8 pieces of information under "Ce que l'on sait" (what we know) and contains, at step 2, "VÉRIFIE LA COHÉRENCE DES DATES" (check date consistency);
- when the assistant runs it, it keeps entity Q123497 (Henri Guisan, 1874-1960), sets aside the namesakes in the corpus (Louis, Yves, Isabelle, Hélène Guisan) and flags mentions before 1874 as doubtful links.

Variant without a Wikidata identifier: `nom` = Pilet-Golaz, `prenom` = Marcel, `periode` = 1889-1958, `fonction` = conseiller fédéral. The entity must then be found by name.

### Other examples

- `recherche_presse`: sujet = Bir Hakeim; variantes = Hacheim, Hakim, Hakeïm; date_debut = 1942-05-01; date_fin = 1942-07-31; langue = fr.
- `revue_de_presse`: evenement = Armistice franco-allemand; date = 1940-06-22; jours_avant = 2; jours_apres = 10; pays = CH.

### Test example: `iconographie`

| Field | Value |
|---|---|
| sujet | Conseil des ministres à Vichy |
| variantes | conseil des ministres, Vichy, maréchal Pétain |
| date_debut | 1941-05-01 |
| date_fin | 1941-06-15 |
| journaux | oeuvre, lepetitparisien, GDL, IMP, EXP |
| types_image | scene |
| description | cabinet meeting around a long table, ministers seated |

What to check in the result:
- the generated request lists the six steps (captions, list, by meaning, reprints, credits, write-up) and plans no text reading;
- carried out by the assistant, it finds the photo in *L'Œuvre* of 18 May 1941 (`oeuvre-1941-05-18-a-i0005`), then, in appearance mode, its reprints in the Swiss press (*L'Impartial*, *Gazette de Lausanne*, *L'Express*), with Gallica links or links to the articles.

A personal image (for example a print of a press photo) is compared the same way: place it in the server's `images` folder, then ask *"Find reprints of my_print.jpg in appearance mode, in May and June 1941"*. Matches flagged `meme_photo_candidate` must be checked by eye.

## Resources: content to consult

| Resource | Contents | Quota |
|---|---|---|
| `impresso://guide` | user guide for the assistant: corpus, quota, method, images, pitfalls | no |
| `impresso://journaux` | all newspapers (identifier, languages, period), kept for 24 h | no |
| `impresso://quota` | plan, token, documents read in the 30-day window | no |
| `impresso://cache` | articles already read (500 most recent), each with its address | no |
| `impresso://article/{identifiant}` | text of an article **already in the cache** | no |
| `impresso://exports` | JSON / CSV export files | no |
| `impresso://exports/{fichier}` | contents of an export (`.json` or `.csv` from `exports/`, 5 MB max) | no |

Where to find them:
- **Claude Desktop**: **+** menu → `impresso` → attach a resource to the conversation.
- **MCP Inspector**: *Resources* tab → *List Resources* (fixed content) or *List Templates* (parameterised resources).

### Parameterised resources

A parameterised resource is an address with a part in braces to fill in.

| Resource | Parameter | Expected value | Example |
|---|---|---|---|
| `impresso://article/{identifiant}` | `identifiant` (identifier) | identifier of an article **already read**: `<newspaper>-<YYYY-MM-DD>-<edition>-i<number>` | `impresso://article/EXP-1941-11-24-a-i0005` |
| `impresso://exports/{fichier}` | `fichier` (file) | name of a file in `exports/`, without a path | `impresso://exports/Hakeim_Hacheim_20261029-160737_production.csv` |

**Completion**: as you type the start of a value, the server suggests possible values, for example `EXP` (articles from *L'Express* already read), `1942-06` (articles from June 1942), `Hak` (exports whose name starts that way). Only articles the account can access are suggested.

An article not yet in the cache is read with the `impresso_article` or `impresso_passages` tool (counts against the quota); it then becomes available through the resource.

Resources follow the same access rules as the tools: local client or authorised remote client, rights checked, cached articles reserved for the account that read them.
