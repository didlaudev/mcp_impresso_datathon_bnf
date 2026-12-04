# Compte, jeton et quota

[English](../en/account-and-token.md) · **Français** · [Sommaire](../../README.fr.md#documentation)

## Le compte Impresso

L'API publique Impresso exige un compte (inscription sur https://impresso-project.ch). Chaque compte a un **plan** qui fixe ses droits de lecture : *Basic*, *Student / Educational*, *Academic / Researcher*. Le serveur lit le plan dans le jeton (sans appel à l'API) et l'affiche dans `impresso_status` (`plan`, `plan_libelle`).

## Jetons renouvelés automatiquement

Un jeton Impresso dure **8 heures**. Plutôt que de coller un jeton à chaque session, on enregistre **une fois** le compte (e-mail et mot de passe). Le serveur demande ensuite lui-même un jeton neuf (`POST /authentication`) **5 minutes avant** l'expiration du précédent.

```bash
setup_token.py --compte     # enregistrer le compte (mot de passe testé avant d'être gardé)
setup_token.py --etat       # état du compte et du jeton
setup_token.py --oublier    # supprimer le compte enregistré
setup_token.py              # ancienne méthode : coller un jeton à la main (à refaire toutes les 8 h)
```

(À lancer avec le Python de `.venv` : `.venv\Scripts\python` sous Windows, `.venv/bin/python` ailleurs.)

- Le mot de passe est **testé auprès de l'API avant d'être enregistré** ; un compte refusé n'est pas gardé.
- Si l'API refuse un jeton en cours de route (HTTP 401), le serveur en demande un neuf **une seule fois**, puis réessaie.
- Après un refus des identifiants, il attend **5 minutes** avant de réessayer, pour ne pas faire verrouiller le compte.
- Le jeton obtenu est rangé dans `~/.impresso_py.yml`, comme un jeton collé à la main.
- Aucun redémarrage n'est nécessaire après `--compte` : le serveur lit le compte à la demande suivante.

### Coffre des identifiants

Le compte n'est **jamais écrit en clair dans un script ni dans la configuration du client**. Il est rangé dans le coffre du système, choisi automatiquement :

| Système | Coffre | Protection |
|---|---|---|
| Windows | Gestionnaire d'identification Windows (cible `impresso-mcp:production`) | chiffré par Windows |
| macOS | Trousseau (bibliothèque `keyring`) | chiffré |
| Linux avec bureau | GNOME Keyring / KWallet (bibliothèque `keyring`) | chiffré |
| Linux sans bureau, WSL, serveur, conteneur | fichier `comptes.json` dans `~/.config/impresso-mcp/` | lisible par le seul utilisateur (droits 600), **non chiffré** |

`impresso_status` indique le coffre utilisé (`coffre_comptes`).

### Variables d'environnement

| Variable | Effet |
|---|---|
| `IMPRESSO_EMAIL`, `IMPRESSO_PASSWORD` | compte fourni par variables, **prioritaire sur le coffre** (à réserver aux serveurs et conteneurs) |
| `IMPRESSO_TOKEN` | jeton imposé, **jamais renouvelé** |
| `IMPRESSO_COFFRE` | `windows`, `trousseau` ou `fichier` : impose le coffre |
| `IMPRESSO_CONFIG_DIR` | dossier de configuration (fichier `comptes.json`) |
| `IMPRESSO_API_URL` | autre instance de l'API (URL complète) ; jeton, compte et cache lui sont propres |
| `IMPRESSO_INSTANCE` | `production` (défaut) ou `auto` |
| `IMPRESSO_QUOTA`, `IMPRESSO_QUOTA_JOURS` | quota et durée de la fenêtre utilisés pour l'estimation (défauts 200000 et 30) |

## Le quota

Ce que compte Impresso, d'après le code de son serveur (`impresso-middle-layer`) :

- **200 000 documents distincts par compte et par fenêtre de 30 jours.** La fenêtre s'ouvre à la première lecture ; à son terme, la suivante s'ouvre à la lecture d'après.
- Seule la **lecture du texte intégral** d'un article compte, y compris pour obtenir son embedding. Recherches, facettes, entités du corpus, NER sur un texte libre, embeddings de texte libre, liste des journaux et **toutes les recherches d'images** (`impresso_images`, `impresso_images_similaires`, y compris l'envoi d'une image personnelle) ne comptent pas.
- **Relire** un document déjà lu dans la fenêtre ne compte pas.
- Au-delà du quota, il n'y a pas d'erreur : les **nouveaux** articles reviennent **sans texte**.
- **L'API ne donne pas le compteur.**

Ce que fait le serveur :

- Il tient un **journal local des lectures** (table `lectures` du cache) et affiche une **estimation** dans `impresso_status`, `impresso_instance` et la ressource `impresso://quota` : documents lus, limite, pourcentage, fenêtre, jours restants.
- C'est une **estimation minimale** : les lectures faites avec le même compte sur le site Impresso ou dans un notebook ne passent pas par le serveur.
- Un article sans texte est expliqué : **droits du plan** insuffisants, ou **quota probablement atteint** si l'estimation dépasse 95 %.

**Méthode qui ménage le quota** : mesurer d'abord avec `impresso_facet` (gratuit), puis lire les seuls passages utiles avec `impresso_passages`, en petites séries.

## Articles caviardés

Quand le compte n'a pas le droit de lire un article, l'API le renvoie **sans texte**. Le serveur le signale (« texte non fourni… », avec le lien vers le fac-similé) et **ne le met pas en cache** : il sera relu normalement si les droits du compte évoluent.

## Le cache

- Les textes lus sont gardés dans `cache_impresso.sqlite` : un article déjà lu est servi **sans appel à l'API ni quota**.
- Chaque article est étiqueté par **instance** et par **compte** (champ `sub` du jeton). Il n'est servi qu'au compte qui l'a lu, sur l'instance d'où il vient, et seulement si ce compte a encore des droits valides (vérifiés toutes les 10 minutes).
- Rien n'est supprimé automatiquement. La ressource `impresso://cache` liste les articles disponibles.
- Les résultats de calculs (NER, embeddings, résolution Wikidata) sont aussi mis en cache.
