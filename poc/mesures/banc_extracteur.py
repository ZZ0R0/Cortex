#!/usr/bin/env python3
"""Le banc de l'extracteur, fait par fait, phrase par phrase (PLAN-INTELLECT §8.1.1 et §8.1.2).

    .venv/bin/python poc/mesures/banc_extracteur.py --base poc/data/takalaya/2wiki-contextes.rkyv

À quoi ça sert : la couverture (`couverture.py`) dit si deux entités sont RELIÉES dans la base, par n'importe quel chemin de deux sauts.
Elle ne dit pas si le fait est écrit avec le bon rôle, ni pourquoi il manque. Ce banc prend chaque fait de preuve de 2Wiki — un triplet
`(sujet, relation, objet)`, par exemple `(Blind Shaft, director, Li Yang)` — retrouve la phrase du paragraphe qui le porte, et rend un
verdict parmi quatre :

- **écrit juste** : la base a un lien ou un événement qui relie les deux entités avec le rôle attendu pour cette relation (la table
  `RELATIONS_TAKALAYA` : `director` → l'événement `direct{patient: film, agent: X}` ; `date of birth` → le lien `naissance` ; `father` →
  `parent{enfant: S, pere: X}`…). Une date écrite avec moins de précision que la preuve (« 1932 » pour « 15 January 1932 ») compte juste
  et est comptée à part (« imprécis ») ;
- **écrit faux** : la base a un fait de ce rôle pour le sujet, mais vers un autre objet, et pas le bon (`S →mort→ 1949-03-31` quand la
  preuve dit 1949-03-30) ;
- **non écrit** : une phrase du contexte porte le fait, et la base n'a rien de ce rôle pour le sujet. La sous-cause dit pourquoi : le sujet
  ou l'objet n'est pas une notion, la date n'est pas dans la base, les deux notions sont reliées par un autre rôle (`star` au lieu de
  `direct`), ou rien ne les relie ;
- **absent des paragraphes** : aucune phrase ne porte les deux noms (ni dans l'article du sujet, ni ailleurs). C'est le plafond du jeu
  lui-même : l'extracteur ne peut pas lire ce qui n'est pas écrit.

L'alignement avec la phrase : d'abord le paragraphe dont le titre est le sujet (le sujet y est souvent implicite — « He was born… »), une
phrase qui contient l'objet ; sinon toute phrase qui contient les deux noms ; sinon le paragraphe de l'objet avec une phrase qui contient le
sujet. Tolérance : minuscules, sans la parenthèse finale, la partie avant la virgule (« Ernest I » pour « Ernest I, Prince of Anhalt-
Dessau »), le dernier mot d'un nom de personne ; une date est reconnue par son année et le nom de son mois (« March 20, 1995 », « 20 March
1995 », « 1995-03-20 »).

La deuxième mesure (§8.1.2) : les questions du test du marcheur (`intellect.marcheur.au_test`) pour lesquelles la recherche guidée n'a
trouvé aucun chemin (`demos` à `null` dans le fichier `--demos`), classées par le verdict de leurs faits : « plafond du jeu » si un fait est
absent des paragraphes, « extracteur » sinon (non écrit, écrit faux), et « tous écrits juste » quand la base a tout (graphie différente de
celle que le marcheur a atteinte, ou base différente de celle des démonstrations).

Avec `--valeurs-vraies wikidata_enwiki.sqlite` (PLAN §8.13) : chaque fait est relié à Wikidata (`evidences_id`, à défaut le titre) et le
banc ajoute, sans changer les verdicts, si les valeurs « fausses » ne sont que d'autres valeurs vraies du sujet (William Trager a étudié à
Rutgers et à Harvard) — `faux_valeurs_vraies` et `strict_valeurs_vraies` dans `--faits`, la section VALEURS VRAIES dans le `.txt`.

Avec `--jugements-dits` (par défaut `poc/mesures/faits_dits.jugements.tsv`, PLAN §8.15) : le score d'ingestion exact, écrit juste rapporté
aux faits que les paragraphes disent — chaque « non écrit » porte un jugement lu (oui / partiel / non, `faits_dits.py`) ; un « non écrit »
jamais jugé est compté à part (« non jugé »), jamais deviné. La section INGESTION EXACTE du `.txt`, le bloc `ingestion_exacte` du `.json`.

Avec `--echantillon-dits` (par défaut `poc/mesures/echantillon_dits.jugements.tsv`, PLAN §8.17) : le score symétrique — le « dit » jugé
aussi sur un échantillon lu de 300 « écrit juste » et 100 « écrit faux » (`echantillon_dits.py`), avec son intervalle à 95 %.

L'ordre des chiffres (décision de l'utilisateur, 27 octobre 2026) : le `.txt` commence par le chiffre BRUT (écrit juste / tous les faits de
preuve, les deux nombres), puis le strict (juste et lu), puis seulement les scores rapportés aux faits dits, chacun avec son dénominateur
(`tete_des_chiffres`) ; le `.json` commence par le bloc `brut`.

Ce qu'il écrit : `poc/data/mesures/banc_extracteur.json` (tout) et `.txt` (le lisible) : une table par relation (les quatre verdicts en
nombre et en %), le total, et pour chaque relation cinq exemples de « non écrit » et cinq de « écrit faux » avec la phrase et ce que la
base contient.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from ingestion.dates import MOIS, analyser_date_texte, base_date  # noqa: E402
from ingestion.entites import forme_du_titre  # noqa: E402
from mesures.couverture import Chemins, Resolveur  # noqa: E402

VERDICTS = ("écrit juste", "écrit faux", "non écrit", "absent des paragraphes")
CHIFFRES = re.compile(r"\d")
VALEUR_DATE = re.compile(r"date\{valeur: (\d+)\}")
PARENTHESE_FINALE = re.compile(r"\s*\([^)]*\)\s*$")
MOTS_COURANTS = frozenset({"the", "of", "and", "film", "band", "king", "prince", "duke", "count", "lord", "lady", "sir", "jr", "sr", "von", "de",
                           "la", "le", "da", "di", "del", "van", "der", "den", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi",
                           "xii"})   # « i », « v », « x » ajoutés le 26 octobre 2026 : « Iyasu I » avait pour mots {iyasu, i}, « emperor iyasu » n'était plus reconnu

# ── la table relation 2Wiki → ce que l'ingestion écrit dans takalaya ──
# `liens` : les rôles de profil `sujet →rôle→ objet` ; `evenements` : (tête, rôles où le sujet est une partie, rôles où l'objet est une partie).
# `stricts` (facultatif) : les rôles de l'objet qui décident « écrit faux » quand l'objet trouvé n'est pas le bon ; par défaut tous. Pour
# « mother », un `parent{enfant: S, parent: X}` (sexe inconnu) vers quelqu'un d'autre n'est pas une mère fausse : seul `mere` le serait.
# Construite en lisant la base (26 octobre 2026, 4 000 questions du dev) : pour chaque relation, les rôles qui relient effectivement les deux
# entités d'un fait de preuve, les plus fréquents retenus quand ils portent bien la relation (`star{patient: film, agent: X}` relie souvent
# le film à son réalisateur-acteur, mais ce n'est pas le fait « director » : on ne le compte pas).
# `tetes_strictes` (facultatif) : les têtes d'événement qui peuvent dire « écrit faux » ; les autres ne comptent que pour « écrit juste ».
# Ajouté le 26 octobre 2026 après l'audit : `serve{patient: prison sentence}` comptait comme un employeur faux, `write{agent: le
# scénariste}` comme un compositeur faux, `receive{patient: certification}` comme une distinction fausse (9 des 100 « écrit faux » lus).
RELATIONS_TAKALAYA: dict[str, dict] = {
    "director": dict(liens=[], evenements=[("direct", {"patient"}, {"agent"})]),
    "date of birth": dict(liens=["naissance"], evenements=[("bear", {"agent", "patient"}, {"moment"})], date=True),
    "date of death": dict(liens=["mort"], evenements=[("die", {"agent", "patient"}, {"moment"})], date=True),
    "publication date": dict(liens=["publication", "moment"], evenements=[("release", {"patient", "agent"}, {"moment"})], date=True, stricts={"publication"}),
    "inception": dict(liens=["publication", "moment"], evenements=[(t, {"patient", "agent"}, {"moment"}) for t in ("found", "establish", "form", "create", "open", "launch")], date=True, stricts=set()),
    "father": dict(liens=[], evenements=[("parent", {"enfant"}, {"pere", "parent"})], stricts={"pere"}),
    "mother": dict(liens=[], evenements=[("parent", {"enfant"}, {"mere", "parent"})], stricts={"mere"}),
    "child": dict(liens=[], evenements=[("parent", {"pere", "mere", "parent"}, {"enfant"})]),
    "spouse": dict(liens=[], evenements=[("conjoint", {"epoux"}, {"epoux"}), ("marry", {"agent", "patient"}, {"agent", "patient"})]),
    "sibling": dict(liens=[], evenements=[("frere_soeur", {"membre"}, {"membre"})]),
    "place of birth": dict(liens=["lieu_naissance"], evenements=[("bear", {"agent", "patient"}, {"lieu"})]),
    "place of death": dict(liens=["lieu_mort"], evenements=[("die", {"agent", "patient"}, {"lieu"})]),
    "place of burial": dict(liens=[], evenements=[("bury", {"patient", "agent"}, {"lieu"}), ("inter", {"patient", "agent"}, {"lieu"})]),
    "country of citizenship": dict(liens=["nationalite"], evenements=[]),
    "country of origin": dict(liens=["pays", "nationalite"], evenements=[], stricts={"pays"}),
    "country": dict(liens=["pays"], evenements=[]),
    "performer": dict(liens=[], evenements=[(t, {"patient"}, {"agent"}) for t in ("perform", "sing", "record")]),
    "composer": dict(liens=[], evenements=[(t, {"patient"}, {"agent"}) for t in ("compose", "write")], tetes_strictes={"compose"}),
    "producer": dict(liens=[], evenements=[("produce", {"patient"}, {"agent"})]),
    "educated at": dict(liens=[], evenements=[(t, {"agent", "patient"}, {"lieu", "patient", "origine", "destination"}) for t in ("study", "graduate", "attend", "enrol", "educate", "earn")]),
    "employer": dict(liens=[], evenements=[(t, {"agent", "patient"}, {"lieu", "destination", "patient", "beneficiaire"}) for t in ("work", "serve", "join", "employ")],
                     tetes_strictes={"employ"}),
    "award received": dict(liens=[], evenements=[(t, {"agent", "patient"}, {"patient"}) for t in ("win", "receive", "award", "garner", "earn")],
                           tetes_strictes={"award"}),
    "cause of death": dict(liens=[], evenements=[("die", {"agent", "patient"}, {"cause", "de", "origine"})]),
    "founded by": dict(liens=[], evenements=[(t, {"patient"}, {"agent"}) for t in ("found", "establish", "form", "start", "create")],
                       tetes_strictes={"found", "establish"}),
    "publisher": dict(liens=[], evenements=[("publish", {"patient"}, {"agent"})]),
    "editor": dict(liens=[], evenements=[("edit", {"patient"}, {"agent"})]),
    "creator": dict(liens=[], evenements=[("create", {"patient"}, {"agent"})]),
    "occupation": dict(liens=["identite"], evenements=[]),
}
NOMS_MOIS = {n: m for n, m in MOIS.items()}
ABREGES_MOIS = {n[:3]: m for n, m in MOIS.items()}


# ── l'alignement avec la phrase ──

def variantes_nom(texte: str) -> list[str]:
    """Les écritures sous lesquelles un nom peut apparaître dans une phrase, en minuscules, la plus longue d'abord.

    Exemple : « Ernest I, Prince of Anhalt-Dessau » → ["ernest i, prince of anhalt-dessau", "ernest i, prince of anhalt dessau",
    "ernest i"] ; « Charles Saunders (director) » → ["charles saunders", "saunders"] ; « The Mask of Fu Manchu » → ["the mask of fu
    manchu", "mask of fu manchu"].
    Ce qu'elle fait : retire la parenthèse finale ; ajoute la forme sans tirets, la partie avant la première virgule, la forme sans « the »
    initial, et le dernier mot quand c'est un nom de personne de deux ou trois mots (un mot de plus de trois lettres qui n'est pas un mot
    courant ni un chiffre romain).
    """
    base = PARENTHESE_FINALE.sub("", texte).strip().lower()
    out: list[str] = []
    for v in (base, base.replace("-", " "), base.split(",")[0].strip(), re.sub(r"^the ", "", base)):
        if v and v not in out:
            out.append(v)
    mots = re.findall(r"\w+", base.split(",")[0])
    if 2 <= len(mots) <= 3 and len(mots[-1]) > 3 and mots[-1] not in MOTS_COURANTS and not CHIFFRES.search(mots[-1]):
        out.append(mots[-1])
    return out


def mots_de_contenu(nom: str) -> set[str]:
    """Les mots d'un nom qui le distinguent : minuscules, sans la parenthèse finale, sans les mots courants ni les chiffres romains.
    Exemple : « John Stuart, Lord Mount Stuart » → {john, stuart, mount} ; « García Álvarez de Toledo, 4th Marquis of Villafranca » → {garcía,
    álvarez, toledo, 4th, marquis, villafranca}."""
    return {m for m in re.findall(r"\w+", PARENTHESE_FINALE.sub("", nom).lower().replace("-", " ")) if m not in MOTS_COURANTS}


def meme_nom_a_peu_pres(a: str, b: str) -> bool:
    """Deux écritures du même nom ? Vrai quand les mots de contenu du plus court sont tous dans ceux du plus long, et que le plus court en a
    au moins deux (ou un seul, de cinq lettres au moins, quand le long n'en a pas plus de deux : « Wunna » ≈ « maung wunna »).
    Exemple : « John Stuart » ≈ « john stuart lord mount stuart » ; « Theoderic the Great » ≈ « theoderic the great king of the ostrogoths » ;
    « H. Lawrence » ≠ « katherine mansfield » ; « Stuart » ≠ « john stuart lord mount stuart » (un seul mot, trop ambigu)."""
    if numeros_differents(a, b):
        return False
    ma, mb = mots_de_contenu(a), mots_de_contenu(b)
    court, long_ = (ma, mb) if len(ma) <= len(mb) else (mb, ma)
    if not court or not court <= long_:
        return False
    return len(court) >= 2 or (len(long_) <= 2 and len(next(iter(court))) >= 5)


NUMERO_REGNAL = re.compile(r"(?<!\w)(i{1,3}|iv|v|vi{1,3}|ix|x|xi{1,3}|\d+(?:st|nd|rd|th))(?!\w)")


def numeros_differents(a: str, b: str) -> bool:
    """Deux noms qui portent chacun un numéro (régnal ou ordinal) et pas le même : « Frederick II » / « frederick iii of sicily », « George
    Compton, 6th Earl » / « george compton 4th earl » — deux personnes. Corrigé le 26 octobre 2026 après l'audit (`audit_banc.py`) : 3 des 100
    « écrit faux » lus étaient un autre numéro du même prénom."""
    na, nb = set(NUMERO_REGNAL.findall(a.lower())), set(NUMERO_REGNAL.findall(b.lower()))
    return bool(na) and bool(nb) and not (na & nb)


def objet_apparente(objet: str, nom_base: str) -> bool:
    """La valeur écrite dans la base est-elle l'objet sous une écriture plus courte ou plus longue ? En plus de `meme_nom_a_peu_pres` : tous
    les mots de l'objet dans le nom de la base avec au plus deux de plus (« Lwów » / « lwów lviv », « Abel » / « king abel denmark », « Perm » /
    « perm rsfsr ») ; ou tous les mots du nom de la base dans l'objet, dont un de cinq lettres au moins (« Prince Arthur, Duke of Connaught » /
    « arthur », « Albert I of Germany » / « king albert »), sans numéro différent.
    Corrigé le 26 octobre 2026 après l'audit : 17 des 100 « écrit faux » lus avaient la bonne valeur sous une autre graphie."""
    if meme_nom_a_peu_pres(objet, nom_base):
        return True
    if not nom_base or numeros_differents(objet, nom_base):
        return False
    mo, mb = mots_de_contenu(objet), mots_de_contenu(nom_base)
    if mo and mo <= mb and len(mb - mo) <= 2 and any(len(m) >= 4 for m in mo):
        return True
    return bool(mb) and mb <= mo and any(len(m) >= 5 for m in mb)


def sujet_specifique(sujet: str, nom_base: str) -> bool:
    """Le porteur d'un fait est-il le sujet, et pas un nom plus vague que la résolution a atteint (« william » pour « William II, Duke of
    Jülich », « the original kings of comedy » pour « The Original Latin Kings of Comedy ») ? Vrai si tous les mots de contenu du sujet sont dans
    le nom de la base (qui peut être plus long : « john stuart lord mount stuart ») et qu'aucun numéro ne diffère. Sert à « écrit faux » : un
    fait d'une autre entité ne dit pas que la base se trompe sur le sujet (26 des 100 « écrit faux » lus, 26 octobre 2026)."""
    ms, mb = mots_de_contenu(sujet), mots_de_contenu(nom_base)
    return bool(ms) and ms <= mb and not numeros_differents(sujet, nom_base)


def titres_apparentes(nom: str, question: dict) -> list[str]:
    """Les titres des paragraphes du contexte qui sont une autre écriture du nom (plus longue, en général : le jeu nomme « John Stuart »,
    l'article s'appelle « John Stuart, Lord Mount Stuart »), quand le nom n'a pas son propre paragraphe ; parmi plusieurs, les plus proches.

    À quoi ça sert : retrouver l'article d'un nom que le jeu écrit autrement que le titre. Corrigé le 26 octobre 2026 : quand le nom a son
    propre paragraphe, le titre apparenté était un AUTRE article — 700 des 1 088 faits « juste ambigu / non lu » dont la valeur fausse venait
    d'un autre sujet : « Juan Carlos (footballer, born 1965) » pour « Juan Carlos Gumucio », « Afonso, Prince of Portugal (1526) » pour
    « Afonso III of Portugal », « The Condemned 2 » pour « The Condemned ».
    Exemple : (« John Stuart », contexte [« John Stuart, Lord Mount Stuart », …]) → [« John Stuart, Lord Mount Stuart »] ; (« The
    Condemned », contexte [« The Condemned », « The Condemned 2 »]) → [] (son propre paragraphe est là) ; (« Thomas John Ashton, 3rd Baron
    Ashton of Hyde », contexte [« Thomas Ashton (divine) », « Thomas Ashton, 3rd Baron Ashton of Hyde »]) → le second seul ; (« Claude "Butch"
    Harmon », [« Claude Harmon », « Butch Harmon »]) → les deux (à égalité : le banc ne sait pas lequel).
    Un nom à numéro (« Henry III ») n'a qu'un mot de contenu : `meme_nom_a_peu_pres` ne le rapproche d'aucun titre ; le titre dont la partie
    avant la virgule est le nom (« Henry III, Holy Roman Emperor ») en est une autre écriture. Avant le 26 octobre 2026, ces sujets étaient
    atteints par les alias du nœud court partagé (`henry iii` ← `henry iii holy roman emperor`, et onze autres Henri III) ; la passe
    `ingestion.homonymes` les retire, le contexte les remplace.
    Ce qu'elle fait : rien si un titre a la forme du nom ; sinon les titres apparentés (`meme_nom_a_peu_pres`, ou la partie avant la virgule
    égale au nom) de meilleur score, le score étant le nombre de mots de contenu partagés moins le nombre de mots du titre absents du nom.
    """
    forme = forme_du_titre(nom)
    titres = [t for t, _ in question.get("context", [])]
    if any(forme_du_titre(t) == forme for t in titres):
        return []
    apparentes = list(dict.fromkeys(t for t in titres if meme_nom_a_peu_pres(nom, t)
                                    or ("," in t and forme_du_titre(t.split(",")[0]) == forme)))
    if len(apparentes) < 2:
        return apparentes
    mn = mots_de_contenu(nom)
    score = {t: len(mn & mots_de_contenu(t)) - len(mots_de_contenu(t) - mn) for t in apparentes}
    haut = max(score.values())
    return [t for t in apparentes if score[t] == haut]


ANNEE_SEULE = re.compile(r"\s*(\d{1,3})\s*")


def date_de_preuve(texte: str, annee_seule: bool = False) -> str | None:
    """La base de date d'une preuve (« d:1921-08-28 »), ou None. Avec `annee_seule` (la relation est une date : date of birth, inception…), un
    nombre seul de 1 à 999 est une année : « 37 » → « d:0037-00-00 », « 888 » → « d:0888-00-00 ».

    Pourquoi ici et pas dans `dates.analyser_date_texte` : celle-ci rend None pour un nombre seul, à dessein (`supervision_distante` compte
    sur « 851 » → rien) ; le banc, lui, sait par la relation que l'objet est une date. Avant (26 octobre 2026), ces faits comptaient « écrit
    faux » : la base avait la bonne date, le banc ne lisait pas la preuve."""
    d = analyser_date_texte(texte)
    if d is None and annee_seule:
        m = ANNEE_SEULE.fullmatch(texte)
        if m and int(m.group(1)) > 0:
            d = base_date(int(m.group(1)))
    return d


def variantes_date(texte: str, annee_seule: bool = False) -> tuple[str, int] | None:
    """L'année et le mois (0 si inconnu) d'une date écrite : « March 20, 1995 » → ("1995", 3) ; « 2003 » → ("2003", 0) ; un nom → None ;
    « 37 » → None, ou ("0037", 0) avec `annee_seule` (`date_de_preuve`)."""
    d = date_de_preuve(texte, annee_seule)
    if d is None:
        return None
    annee, mois, _ = d[2:].split("-")
    return annee, int(mois)


def phrase_contient(phrase: str, objet: str, strict: bool = False, annee_seule: bool = False) -> bool:
    """La phrase (en minuscules) porte-t-elle l'objet ? Une date : son année, et le nom de son mois s'il est connu (en entier, abrégé, ou en
    chiffres « 1995-03 ») ; un nom : l'une de ses variantes, bornée par des non-lettres — sans le nom de famille seul quand `strict` (hors de
    l'article du sujet, « Flores » seul alignerait « Lola Flores » et « Antonio González Flores » sur n'importe quelle phrase)."""
    date = variantes_date(objet, annee_seule) if CHIFFRES.search(objet) else None
    if date is not None:
        annee, mois = date
        annee = annee.lstrip("0") or "0"   # « 1 August 10 » : la base de date écrit « 0010 », la phrase « 10 BC »
        if not re.search(rf"(?<!\d){annee}(?!\d)", phrase):
            return False
        if mois == 0:
            return True
        noms = [n for n, m in NOMS_MOIS.items() if m == mois] + [a for a, m in ABREGES_MOIS.items() if m == mois]
        return any(re.search(rf"\b{n}\b", phrase) for n in noms) or f"{annee}-{mois:02d}" in phrase
    variantes = variantes_nom(objet)
    if strict:
        variantes = [v for v in variantes if " " in v or v == variantes[0]]
    return any(re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", phrase) for v in variantes)


# Les mots qui disent la relation dans une phrase (racines, en minuscules) : à objet égal, la phrase qui en contient un est préférée. Ajouté
# le 26 octobre 2026 après l'audit : 9 des 300 « non écrit » lus montraient la première phrase qui cite l'objet (« On 26 November 1761 he
# married Frances, the widow of George Compton… ») alors qu'une phrase suivante du même paragraphe dit le fait (« Compton was the second son
# of George Compton, 4th Earl »).
DECLENCHEURS = {
    "father": ("son of", "daughter of", "child of", "father", "children of", "sons of", "daughters of", "heir of", " bin ", "ibn "),
    "mother": ("son of", "daughter of", "child of", "mother", "children of", "sons of", "daughters of", "by his wife", "and his wife", "queen"),
    "child": ("son", "daughter", "child", "father of", "mother of"),
    "spouse": ("married", "wife", "husband", "spouse", "consort", "widow", "union"),
    "sibling": ("brother", "sister", "sibling"),
    "place of birth": ("born", "birth", "native", "b."),
    "place of death": ("died", "death", "killed", "d.", "–", "- "),
    "place of burial": ("buried", "burial", "interred", "grave", "resting place", "tomb", "mausoleum"),
    "date of birth": ("born", "(", "b."), "date of death": ("died", "(", "d."),
    "educated at": ("graduat", "studied", "educated", "attended", "alumn", "student", "degree", "school"),
    "employer": ("work", "professor", "employ", "joined", "served", "faculty", "president", "member"),
    "director": ("direct", "film by", "documentary by"), "composer": ("compos", "music", "score"),
    "performer": ("perform", "recorded", "sung", "single", "album", "hit for"),
    "cause of death": ("died", "death", "of a"), "founded by": ("found", "establish", "created"),
    "inception": ("found", "establish", "opened", "formed", "created", "debuted", "since"),
    "publication date": ("released", "film", "published", "premiere", "album", "single"),
    "award received": ("award", "won", "prize", "recipient", "received", "medal"),
}


def phrase_porteuse(question: dict, sujet: str, objet: str, relation: str = "") -> tuple[str, str, str]:
    """La phrase du contexte qui porte le fait : (titre du paragraphe, phrase, mode), ou ("", "", "") si aucune.

    Exemple : pour (Blind Shaft, director, Li Yang) et le paragraphe « Blind Shaft » dont une phrase est « Blind Shaft is a 2003 film
    directed by Li Yang », rend ("Blind Shaft", cette phrase, "article du sujet, sujet nommé").
    Ce qu'elle fait : (1) dans le paragraphe dont le titre est le sujet, la première phrase qui contient l'objet et un mot de la relation
    (`DECLENCHEURS`), à défaut la première qui contient l'objet — le mode dit si le sujet
    y est nommé ou implicite (« He was born… ») ; (2) sinon, dans tout paragraphe, la première phrase qui contient les deux ; (3) sinon,
    dans le paragraphe dont le titre est l'objet, une phrase qui contient le sujet (« Y is the father of S » dans l'article de Y).
    """
    forme_sujet, forme_objet = forme_du_titre(sujet), forme_du_titre(objet)
    contexte = question.get("context", [])
    declencheurs = DECLENCHEURS.get(relation, ())
    annee_seule = bool(RELATIONS_TAKALAYA.get(relation, {}).get("date"))
    for titre, phrases in contexte:
        if forme_du_titre(titre) != forme_sujet:
            continue
        candidates = [p for p in phrases if phrase_contient(p.lower(), objet, annee_seule=annee_seule)]
        if candidates:
            phrase = next((p for p in candidates if any(d in p.lower() for d in declencheurs)), candidates[0])
            bas = phrase.lower()
            mode = "article du sujet, sujet nommé" if phrase_contient(bas, sujet) else "article du sujet, sujet implicite"
            return titre, phrase, mode
    for titre, phrases in contexte:
        for phrase in phrases:
            bas = phrase.lower()
            if phrase_contient(bas, sujet, strict=True) and phrase_contient(bas, objet, strict=True, annee_seule=annee_seule):
                return titre, phrase, "même phrase, autre article"
    for titre, phrases in contexte:
        if forme_du_titre(titre) != forme_objet:
            continue
        for phrase in phrases:
            if phrase_contient(phrase.lower(), sujet, strict=True):
                return titre, phrase, "article de l'objet"
    return "", "", ""


# ── le verdict ──

STRICTS = ("juste et lu", "juste ambigu", "juste non lu")


STRICTS_VALEURS_VRAIES = ("juste et lu parmi les valeurs vraies", "juste ambigu", "juste non lu")
SOUS_VERDICTS_FAUX = ("autre valeur vraie seulement", "vraiment faux", "sans valeurs Wikidata")


def lecture_stricte(faits: list[tuple], precision_de, autre_vraie=None) -> dict:
    """Le verdict strict d'un fait « écrit juste » : la valeur qu'un lecteur prendrait est-elle la bonne ?

    À quoi ça sert : « écrit juste » dit vrai dès qu'UNE des valeurs du rôle est la bonne. Or sur la base canonique du 26 octobre, 10 295 des
    22 240 sujets qui ont un père en ont au moins deux (PLAN §7.4, « La consolidation ») : un lecteur qui suit la valeur la plus comptée prend
    souvent la mauvaise, et le banc ne le voyait pas.
    Exemple : `parent{enfant: S, pere: A}` compte 3, `parent{enfant: S, pere: B}` compte 1, la preuve dit A → « juste et lu », 2 valeurs, 1
    fausse ; la preuve dit B → « juste non lu » ; A et B à 2 chacun, la preuve dit A → « juste ambigu ».
    Ce qu'elle fait : les valeurs candidates sont les faits d'un rôle strict (ceux qui disent « faux » quand ils ne sont pas la bonne valeur)
    et les faits justes ; le compte d'une valeur est la somme de ses liens et événements ; la valeur lue est celle de compte maximal. Si
    toutes les valeurs au maximum sont justes (deux graphies de la bonne : « john stuart » et « john stuart lord mount stuart ») → « juste et
    lu » ; si aucune → « juste non lu » ; un mélange → « juste ambigu ». Rend aussi le nombre de valeurs distinctes et de valeurs fausses.

    La variante « parmi les valeurs vraies » (26 octobre 2026, PLAN §8.13), avec `autre_vraie` (cible → qid Wikidata ou None) : une valeur
    lue qui n'est pas l'objet demandé mais une AUTRE valeur vraie du sujet pour la même relation (William Trager a étudié à Rutgers et à
    Harvard ; la preuve dit Harvard, la base lit Rutgers) compte bonne. Elle s'ajoute au verdict strict, elle ne le remplace pas :
    `strict_valeurs_vraies` vaut « juste et lu parmi les valeurs vraies » si toutes les valeurs au maximum sont justes ou d'autres valeurs
    vraies, « juste non lu » si aucune, « juste ambigu » sinon ; `autres_vraies` compte les valeurs non justes qui sont d'autres valeurs vraies.
    Exemple : la preuve dit A (compte 1), la base a aussi B (compte 3), B est une autre valeur vraie → strict « juste non lu »,
    strict_valeurs_vraies « juste et lu parmi les valeurs vraies ».
    """
    comptes: dict[int, int] = {}
    justes: dict[int, bool] = {}
    for cible, _, _, strict, compte in faits:
        if cible not in justes:
            justes[cible] = bool(precision_de(cible))
        if strict or justes[cible]:
            comptes[cible] = comptes.get(cible, 0) + max(1, compte)
    if not comptes:
        return {"strict": "", "valeurs": 0, "fausses": 0}
    haut = max(comptes.values())
    lus = [c for c, n in comptes.items() if n == haut]
    bons = sum(justes[c] for c in lus)
    strict = "juste et lu" if bons == len(lus) else "juste non lu" if bons == 0 else "juste ambigu"
    sortie = {"strict": strict, "valeurs": len(comptes), "fausses": sum(not justes[c] for c in comptes)}
    if autre_vraie is not None:
        vraies = {c for c in comptes if not justes[c] and autre_vraie(c) is not None}
        bons_v = sum(justes[c] or c in vraies for c in lus)
        sortie["strict_valeurs_vraies"] = (STRICTS_VALEURS_VRAIES[0] if bons_v == len(lus) else "juste non lu" if bons_v == 0
                                           else "juste ambigu")
        sortie["autres_vraies"] = len(vraies)
    return sortie


class Banc:
    """Le verdict d'un fait de preuve contre la base.

    Exemple : `Banc(base).verdict(question, "Blind Shaft", "director", "Li Yang")` → {"verdict": "écrit juste", "base": ["direct{agent: li
    yang, patient: blind shaft}"], "phrase": "...", ...}.
    Ce qu'il fait : résout les deux entités (`Resolveur`, les mêmes règles que la couverture, avec les canoniques des alias), étend chacune
    à tout ce qui est la même chose écrite autrement (`Chemins.gratuits` : alias dans les deux sens, englobant `dans`), collecte les faits du
    rôle attendu pour le sujet (`faits_du_role`), compare aux ids de l'objet, puis cherche la phrase si la base n'a pas le fait.
    """

    OCCURRENCES_MAX = 3000   # un nom très commun résolu comme notion (« who ») a des milliers d'occurrences : on ne lit que les premières

    def __init__(self, base, resolveur: Resolveur | None = None) -> None:
        self.base = base
        self.resolveur = resolveur or Resolveur(base)
        self.chemins = Chemins(base, 50)
        self.roles = {rid: base.name(rid) for rid in base.roles()}
        self.role_id = {n: rid for rid, n in self.roles.items()}
        self.tetes: dict[str, int | None] = {}
        self.cache_gratuits: dict[int, set[int]] = {}

    def tete(self, nom: str) -> int | None:
        if nom not in self.tetes:
            self.tetes[nom] = self.base.id(nom)
        return self.tetes[nom]

    def etendre(self, ids: list[int], nom: str | None = None) -> set[int]:
        """Les notions et tout ce qui est la même chose écrite autrement (alias dans les deux sens, englobant `dans`), sans les composés.

        Avec `nom`, seules les graphies apparentées au nom sont gardées (`meme_nom_a_peu_pres`) : la base écrit « 16 to life →alias→ life »
        et « bulldog drummond's revenge →alias→ bulldog drummond » ; sans ce filtre, les faits de « life » et du film « Bulldog Drummond »
        seraient comptés pour le sujet.
        """
        out: set[int] = set()
        for i in ids:
            if self.base.is_compound(i):
                out.add(i)
                continue
            g = self.cache_gratuits.get(i)
            if g is None:
                g = self.chemins.gratuits(i)
                self.cache_gratuits[i] = g
            out |= {x for x in g if nom is None or x in ids or meme_nom_a_peu_pres(nom, self.base.name(x) or "")}
        return out

    def faits_du_role(self, sujets: set[int], relation: str) -> list[tuple[int, str, int, bool, int]]:
        """Les faits du rôle attendu que la base a pour le sujet : [(id de l'objet trouvé, texte lisible, id du sujet porteur, rôle strict ?,
        compte)] — le compte est celui du lien de profil ou de l'événement (`compound_count`) : c'est lui qu'un lecteur suit (`lecture_stricte`).

        Exemple : pour « charles saunders » et « date of death » → [(id de `date{valeur: 19970400}`, "charles saunders →mort→ date{valeur:
        19970400}", id de charles saunders, True, 1)]. Pour une relation sans table, rien (le critère générique prend le relais dans `verdict`).
        """
        table = RELATIONS_TAKALAYA.get(relation)
        if table is None:
            return []
        stricts = table.get("stricts")
        tetes_strictes = {self.tete(t) for t in table.get("tetes_strictes", ())} if "tetes_strictes" in table else None
        out: list[tuple[int, str, int, bool, int]] = []
        for s in sujets:
            if self.base.is_compound(s):
                continue
            nom_s = self.base.name(s) or str(s)
            for role in table["liens"]:
                rid = self.role_id.get(role)
                if rid is None:
                    continue
                for cible, n in self.base.links(s, rid):
                    if n > 0:
                        out.append((cible, f"{nom_s} →{role}→ {self.base.render(cible)}", s, stricts is None or role in stricts, n))
            if not table["evenements"]:
                continue
            tetes = {self.tete(t): (rs, ro) for t, rs, ro in table["evenements"] if self.tete(t) is not None}
            for ev in self.base.occurrences_all(s)[: self.OCCURRENCES_MAX]:
                regles = tetes.get(self.base.head(ev))
                compte = self.base.compound_count(ev) or 0
                if regles is None or compte <= 0:
                    continue
                roles_sujet, roles_objet = regles
                parties = [(self.roles.get(r, ""), p) for r, p in self.base.parts(ev)]
                if not any(p == s and r in roles_sujet for r, p in parties):
                    continue
                tete_stricte = tetes_strictes is None or self.base.head(ev) in tetes_strictes
                for r, p in parties:
                    if p != s and r in roles_objet:
                        out.append((p, self.base.render(ev), s, tete_stricte and (stricts is None or r in stricts), compte))
        return out

    def relies_autrement(self, sujets: set[int], objets: set[int]) -> str:
        """Le premier lien ou événement qui relie quand même le sujet à l'objet, par un autre rôle que celui attendu : « star{agent: x,
        patient: film} » pour un fait « director » — ou "" si rien ne les relie directement."""
        for s in sujets:
            if self.base.is_compound(s):
                continue
            for role, cible, n in self.base.links_typed(s):
                if n > 0 and cible in objets:
                    return f"{self.base.name(s)} →{self.roles.get(role, role)}→ {self.base.render(cible)}"
            for ev in self.base.occurrences_all(s)[: self.OCCURRENCES_MAX]:
                if (self.base.compound_count(ev) or 0) > 0 and any(p in objets for _, p in self.base.parts(ev)):
                    return self.base.render(ev)
        for o in objets:
            if self.base.is_compound(o):
                continue
            for role, cible, n in self.base.links_typed(o):
                if n > 0 and cible in sujets:
                    return f"{self.base.name(o)} →{self.roles.get(role, role)}→ {self.base.render(cible)}"
        return ""

    @staticmethod
    def meme_date(valeur_base: str, valeur_preuve: str) -> str | None:
        """« 19320000 » contre « 19320115 » : la même année, l'une des deux sans jour ni mois → "imprécis" ; égales → "exact" ; sinon None."""
        if valeur_base == valeur_preuve:
            return "exact"
        if valeur_base[:4] == valeur_preuve[:4] and (valeur_base.endswith("0000") or valeur_preuve.endswith("0000")
                                                   or valeur_base[4:6] == valeur_preuve[4:6] and (valeur_base.endswith("00") or valeur_preuve.endswith("00"))):
            return "imprécis"
        return None

    def autre_valeur_vraie(self, cible: int, valeurs_vraies: list[dict] | None) -> int | None:
        """Le qid de l'AUTRE valeur vraie (Wikidata) que la valeur `cible` de la base écrit, ou None (PLAN §8.13).

        Exemple : cible = `rutgers university`, valeurs vraies de William Trager pour « educated at » hors Harvard = [{qid: 499451, tolerants:
        ["Rutgers University"], …}] → 499451 ; cible = `member` pour Bohdan Smoleń, occupation → None (aucun métier de Wikidata ne s'appelle
        « member »).
        Ce qu'elle fait : le nom de la notion `cible` elle-même (pas ses alias ni son englobant `dans` : « newark » n'est pas « new jersey »),
        comparé aux noms de chaque valeur vraie par `valeurs_vraies.nomme_la_valeur` — tolérant pour le libellé, le titre et les formes
        trouvées dans le texte, exact pour les alias et les gentilés ; un composé (une date) n'est jamais classé ainsi.
        """
        if not valeurs_vraies or self.base.is_compound(cible):
            return None
        from mesures.valeurs_vraies import nomme_la_valeur
        nom = self.base.name(cible) or ""
        for v in valeurs_vraies:
            if any(nomme_la_valeur(n, nom, True) for n in v.get("tolerants", ())) or any(nomme_la_valeur(n, nom, False) for n in v.get("exacts", ())):
                return v["qid"]
        return None

    def verdict(self, question: dict, sujet: str, relation: str, objet: str, noms_objet: list[str] | tuple = (),
                exacts_objet: list[str] | tuple = (), valeurs_vraies: list[dict] | None = None) -> dict:
        """Le verdict d'un fait de preuve (voir l'en-tête du module et la classe).

        `noms_objet` (26 octobre 2026, PLAN §8.13, défaut A) : d'autres noms de l'objet, tolérés comme son nom principal — la forme que
        l'alignement a trouvée dans le texte (« footballer » pour « association football player »), le titre de son article. `exacts_objet` :
        ses alias Wikidata, qui ne comptent que si la valeur de la base les écrit exactement ET qu'une phrase du contexte les écrit (un alias
        comme « player » ne doit pas rendre juste n'importe quelle valeur « player »).
        `valeurs_vraies` (défaut B) : les AUTRES valeurs vraies du sujet pour la relation selon Wikidata (`ValeursVraies.valeurs`) ; avec elles
        le verdict reçoit, en plus et sans rien changer aux verdicts existants, `faux_valeurs_vraies` pour un « écrit faux » (« autre valeur
        vraie seulement » : toutes les valeurs fausses de la base sont d'autres valeurs vraies ; « vraiment faux » sinon) et
        `strict_valeurs_vraies` pour un « écrit juste » (`lecture_stricte`).
        """
        # « The Uninvited Guest » quand le paragraphe est « The Uninvited Guest (1924 film) » : la clé de l'article d'abord (couverture.cles_du_contexte)
        # ; un sujet qui est l'objet d'une preuve précédente (« Gerald Drummond » père de « Gerald Drummond (Athlete) ») n'est pas l'article que
        # la question cite ; un objet est aussi cherché sous sa forme courte (une mention dans un autre article y reste : « written by Prince »)
        titres_contexte = [t for t, _ in question.get("context", [])]
        noms_objet = [n for n in dict.fromkeys(noms_objet) if n and n != objet]
        exacts_objet = list(exacts_objet)
        if exacts_objet:
            phrases_contexte = [p.lower() for _, phrases in question.get("context", []) for p in phrases]
            exacts_objet = [a for a in dict.fromkeys(exacts_objet) if a and a != objet and a not in noms_objet
                            and any(phrase_contient(p, a, strict=True) for p in phrases_contexte)]
        preuves = [list(e) for e in question.get("evidences", [])]
        rang = preuves.index([sujet, relation, objet]) if [sujet, relation, objet] in preuves else len(preuves)
        intermediaire = any(e[2] == sujet for e in preuves[:rang])
        ids_s, _ = self.resolveur.resoudre_dans_le_contexte(sujet, titres_contexte, question.get("question"), intermediaire)
        ids_s_court = [i for i in self.resolveur.resoudre(sujet)[0] if i not in ids_s]
        ids_o, _ = self.resolveur.resoudre_dans_le_contexte(objet, titres_contexte, question.get("question"))
        ids_o = ids_o + [i for i in self.resolveur.resoudre(objet)[0] if i not in ids_o]
        for n in noms_objet:
            ids_o += [i for i in self.resolveur.resoudre(n)[0] if i not in ids_o]
        for a in exacts_objet:
            i = self.base.id(forme_du_titre(a))
            if i is not None and i not in ids_o:
                ids_o.append(i)
        est_date = bool(RELATIONS_TAKALAYA.get(relation, {}).get("date")) or (variantes_date(objet) is not None and CHIFFRES.search(objet) is not None)
        # les titres du contexte qui écrivent le même nom autrement (« John Stuart » / « John Stuart, Lord Mount Stuart ») : atteints aussi, à
        # graphie différente
        ids_s_titres = [i for t in titres_apparentes(sujet, question) for i in self.resolveur.resoudre(t)[0]]
        titres_o = [] if est_date else titres_apparentes(objet, question)
        ids_o_titres = [i for t in titres_o for i in self.resolveur.resoudre(t)[0]]
        sujets = self.etendre(ids_s + ids_s_titres, sujet)
        objets = self.etendre(ids_o + ids_o_titres, None if est_date else objet)
        faits = self.faits_du_role(sujets, relation)
        generique = relation not in RELATIONS_TAKALAYA
        resultat: dict = {"sujet": sujet, "relation": relation, "objet": objet, "verdict": "", "sous_cause": "", "precision": "",
                          "graphie": False, "base": [], "titre": "", "phrase": "", "lecture": ""}
        # 1. écrit juste ?
        valeur_preuve = None
        if est_date:
            d = date_de_preuve(objet, annee_seule=True)
            valeur_preuve = d[2:].replace("-", "") if d else None
        def precision_de(cible: int) -> str:
            if cible in objets or (self.etendre([cible]) & objets):
                return "exact"
            if not est_date and not self.base.is_compound(cible) and any(objet_apparente(o, self.base.name(cible) or "")
                                                                          for o in [objet] + titres_o + noms_objet):
                # « john stuart lord mount stuart » écrit pour « John Stuart » : le fait est là, sous un autre nom ; ou sous une autre écriture
                # du titre de l'article de l'objet (« holy roman emperor henry iii » pour « Henry III », article « Henry III, Holy Roman Emperor »)
                return "graphie"
            if valeur_preuve is not None:
                m = VALEUR_DATE.search(self.base.render(cible))
                if m:
                    return self.meme_date(m.group(1).zfill(8), valeur_preuve) or ""   # « 370000 » : l'an 37 sans ses zéros
            return ""
        autre_vraie = None if valeurs_vraies is None else (lambda c: self.autre_valeur_vraie(c, valeurs_vraies))
        for cible, texte, s, _, _ in faits:
            precision = precision_de(cible)
            if precision:
                resultat.update(verdict="écrit juste", precision=precision, base=[texte],
                                graphie=precision == "graphie" or (cible not in ids_o and precision == "exact") or s not in ids_s)
                resultat.update(lecture_stricte(faits, precision_de, autre_vraie))
                return resultat
        if ids_s_court:
            # la clé de l'article n'a pas le fait : la forme courte partagée (« the naked man ») porte les mentions des autres articles
            # (« He directed The Naked Man ») — juste à graphie différente, lu parmi les valeurs de la clé ET du nœud partagé
            sujets_court = sujets | self.etendre(ids_s_court, sujet)
            faits_court = self.faits_du_role(sujets_court, relation)
            for cible, texte, s, _, _ in faits_court:
                precision = precision_de(cible)
                if precision:
                    resultat.update(verdict="écrit juste", precision=precision, base=[texte], graphie=True)
                    resultat.update(lecture_stricte(faits_court, precision_de, autre_vraie))
                    return resultat
        if generique and sujets and objets:
            lien = self.relies_autrement(sujets, objets)
            if lien:
                resultat.update(verdict="écrit juste", precision="générique", base=[lien])
                return resultat
        # 2. la phrase
        titre, phrase, lecture = phrase_porteuse(question, sujet, objet, relation)
        for n in noms_objet + exacts_objet:
            # l'objet écrit sous un autre nom (« footballer ») : la phrase qui porte ce nom
            if phrase:
                break
            titre, phrase, lecture = phrase_porteuse(question, sujet, n, relation)
        resultat.update(titre=titre, phrase=phrase, lecture=lecture)
        textes = sorted({f[1] for f in faits})[:3]
        faux_faits = [(c, t) for c, t, s, strict, _ in faits if strict and (s in ids_s_titres or sujet_specifique(sujet, self.base.name(s) or ""))]
        faux = [t for _, t in faux_faits]
        if faux and valeurs_vraies is not None:
            # défaut B : les valeurs « fausses » sont-elles d'autres valeurs vraies du sujet ? (« study{…, lieu: rutgers university} » pour
            # un fait Harvard) ; une seule valeur qui n'en est pas une suffit à dire « vraiment faux »
            cibles_fausses = list(dict.fromkeys(c for c, _ in faux_faits))
            vraies = [c for c in cibles_fausses if self.autre_valeur_vraie(c, valeurs_vraies) is not None]
            resultat["faux_valeurs_vraies"] = "autre valeur vraie seulement" if len(vraies) == len(cibles_fausses) else "vraiment faux"
            resultat["faux_autres_vraies"] = [self.base.name(c) for c in vraies][:3]
            resultat["faux_valeurs"] = len(cibles_fausses)   # « vraiment faux » avec faux_autres_vraies non vide : une vraie ET une fausse
        if not phrase:
            resultat.update(verdict="absent des paragraphes", base=textes, sous_cause="autre objet écrit" if faux else "")
            return resultat
        # 3. écrit faux : un fait d'un rôle strict vers un autre objet (`parent{enfant: S, parent: X}` ne suffit pas pour dire la mère fausse)
        if faux:
            resultat.update(verdict="écrit faux", base=sorted(set(faux))[:3])
            return resultat
        # 4. non écrit, et pourquoi
        if not ids_s:
            cause = "le sujet n'est pas une notion"
        elif not ids_o:
            cause = "la date n'est pas dans la base" if est_date else "l'objet n'est pas une notion"
        else:
            lien = self.relies_autrement(sujets, objets)
            if lien:
                cause = "reliés par un autre rôle"
                textes = [lien]
            else:
                cause = "aucun lien direct entre les deux notions"
        resultat.update(verdict="non écrit", sous_cause=cause, base=textes)
        return resultat


# ── les deux mesures ──

def qid_entier(texte: str | None) -> int | None:
    """« Q3569599 » → 3569599 ; autre chose → None."""
    m = re.fullmatch(r"Q(\d+)", texte or "")
    return int(m.group(1)) if m else None


def relier_a_wikidata(question: dict, rang_fait: int, sujet: str, valeurs) -> tuple[int | None, int | None, str]:
    """Les qid Wikidata du sujet et de l'objet d'un fait de preuve de 2Wiki : (sujet, objet, comment le sujet a été relié).

    À quoi ça sert : classer les valeurs « fausses » de la base en « autre valeur vraie » (PLAN §8.13) demande de connaître le sujet dans
    Wikidata. 2Wiki donne ses propres qid (`evidences_id`, parallèle à `evidences`) ; à défaut, le titre du paragraphe du sujet dans le
    contexte, cherché dans la table des titres de `wikidata_enwiki.sqlite` (`ValeursVraies.qid_du_titre`).
    Exemple : la question 0 du dev, fait 0 (Polish-Russian War, director, Xawery Żuławski), `evidences_id` [["Q3569599", "director",
    "Q3570840"], …] → (3569599, 3570840, "evidences_id").
    Ce qu'elle fait : le qid de `evidences_id` s'il est un élément connu de la base Wikidata (`existe`) → « evidences_id » ; sinon le titre du
    contexte de même forme que le sujet (`forme_du_titre`), puis les titres apparentés (`titres_apparentes`) → « titre » ; sinon (None, …, « »).
    """
    ids = question.get("evidences_id") or []
    triplet = ids[rang_fait] if rang_fait < len(ids) else None
    q_sujet = qid_entier(triplet[0]) if triplet else None
    q_objet = qid_entier(triplet[2]) if triplet else None
    if q_sujet is not None and valeurs.existe(q_sujet):
        return q_sujet, q_objet, "evidences_id"
    forme = forme_du_titre(sujet)
    titres = [t for t, _ in question.get("context", []) if forme_du_titre(t) == forme] + titres_apparentes(sujet, question)
    for t in titres:
        q = valeurs.qid_du_titre(t)
        if q is not None:
            return q, q_objet, "titre"
    return None, q_objet, ""


def autres_valeurs_du_fait(valeurs, q_sujet: int | None, q_objet: int | None, relation: str, objet: str) -> tuple[list[dict] | None, str]:
    """Les AUTRES valeurs vraies d'un fait de 2Wiki selon Wikidata, et si le lien est confirmé : (valeurs ou None, état).

    À quoi ça sert : le lien d'un sujet de 2Wiki à Wikidata se trompe parfois — sur les 15 174 faits dont `evidences_id` et le titre donnent
    chacun un qid, 660 (4,3 %) ne s'accordent pas (« Wunna » : le titre désigne aujourd'hui un autre article ; « Robert Florey » et « Bertrand
    Blier » : les qid de 2Wiki sont échangés). Les valeurs vraies d'une autre entité rendraient le banc indulgent. On n'utilise donc les
    valeurs que si l'objet DEMANDÉ est lui-même parmi les valeurs Wikidata du sujet pour cette relation : par son qid, ou par son nom.
    Exemple : (Haile Gerima, country of citizenship, « United States », qid 30) → valeurs [Ethiopia, United States] → l'objet est Q30 →
    ([Ethiopia], « confirmé ») ; (Roel Reiné, place of birth, « Dutch ») → Wikidata [Eindhoven], « Dutch » n'en est aucun → (None, « objet
    absent de Wikidata »).
    Ce qu'elle fait : relation sans propriété élément (une date) ou sujet inconnu → (None, « sans valeurs ») ; sinon les valeurs dont le qid est
    `q_objet` ou dont un nom est l'objet (`forme_du_titre` égale, ou `meme_nom_a_peu_pres`) sont l'objet demandé et sont retirées ; s'il n'y en a
    aucune → (None, « objet absent de Wikidata »).
    """
    if q_sujet is None or relation not in RELATIONS_TAKALAYA:
        return None, "sans valeurs"
    toutes = valeurs.valeurs(q_sujet, relation)
    if toutes is None:
        return None, "sans valeurs"
    forme = forme_du_titre(objet)

    def est_l_objet(v: dict) -> bool:
        return v["qid"] == q_objet or any(forme_du_titre(n) == forme or meme_nom_a_peu_pres(objet, n) for n in v["tolerants"] + v["exacts"])
    demandees = [v for v in toutes if est_l_objet(v)]
    if not demandees:
        return None, "objet absent de Wikidata"
    return [v for v in toutes if v not in demandees], "confirmé"


def noms_a_resoudre(questions: list[dict]) -> list[str]:
    """Les noms que `Banc.verdict` résoudra pour ces questions : sujet, objet, et les titres du contexte qui les écrivent autrement
    (`titres_apparentes`). À quoi ça sert : les passer d'un coup dans spaCy (`Resolveur.prechauffer`) au lieu d'un à la fois.
    Exemple : une question à la preuve (« John Stuart », father, « John Stuart, 2nd Earl of Bute ») et au paragraphe « John Stuart, Lord Mount
    Stuart » → [« John Stuart », « John Stuart, 2nd Earl of Bute », « John Stuart, Lord Mount Stuart », …]. Un nom oublié ici est résolu
    quand même, un à la fois : la liste ne change aucun verdict, seulement le temps."""
    noms: list[str] = []
    for q in questions:
        for sujet, _, objet in q.get("evidences", []):
            noms += [sujet, objet] + titres_apparentes(sujet, q) + titres_apparentes(objet, q)
    return list(dict.fromkeys(noms))


# Les ouvriers du banc (second audit d'optimisation §1.7, 28 octobre 2026). Le banc donnait 20 s de verdicts sur un seul cœur pour le
# dev (31 120 faits), 660 s pour le train. Les verdicts d'un fait ne dépendent que de la base et du fait (les caches de `Banc`,
# `Resolveur` et `Chemins` ne gardent que des résultats de fonctions pures) : les tranches de questions sont calculées par des
# processus « fork » qui héritent du banc déjà préparé (base ouverte par `Archive.open`, partagée sans copie ; lemmes de spaCy
# préchauffés), puis les verdicts sont relus DANS L'ORDRE des questions (`imap`, pas `imap_unordered`) et agrégés par le principal
# exactement comme le faisait la boucle unique : les exemples (les N premiers) et les comptes sont les mêmes.
_TRAVAIL_BANC: dict = {}

PROCESSUS_DEFAUT = 16
QUESTIONS_PAR_TRANCHE = 200


def _verdicts(banc: Banc, questions: list[dict], debut: int, fin: int, valeurs=None) -> list[tuple[int, int, str, dict]]:
    """Les verdicts des faits de preuve des questions `debut` à `fin` (exclue), dans l'ordre : (rang de la question, rang du fait,
    relation, verdict).

    À quoi ça sert : le calcul, séparé de l'agrégation (`mesurer`), pour être fait par tranches sur plusieurs cœurs.
    Exemple : `_verdicts(banc, questions, 0, 1)` sur la question « Who is the director of Blind Shaft? » → [(0, 0, "director",
    {"verdict": "écrit juste", …})].
    Ce qu'elle fait : `Banc.verdict` pour chaque fait ; avec `valeurs` (PLAN §8.13), relie d'abord le fait à Wikidata et passe au banc les
    autres valeurs vraies.
    """
    sortie = []
    for rang_q in range(debut, fin):
        q = questions[rang_q]
        for rang_f, (sujet, relation, objet) in enumerate(q.get("evidences", [])):
            if valeurs is None:
                v = banc.verdict(q, sujet, relation, objet)
            else:
                q_sujet, q_objet, lien = relier_a_wikidata(q, rang_f, sujet, valeurs)
                autres, etat = autres_valeurs_du_fait(valeurs, q_sujet, q_objet, relation, objet)
                v = banc.verdict(q, sujet, relation, objet, valeurs_vraies=autres)
                v.update(qid_sujet=q_sujet, qid_objet=q_objet, lien_wikidata=lien or "aucun", etat_valeurs_vraies=etat,
                         valeurs_vraies_connues=autres is not None, autres_valeurs_vraies=len(autres or []))
            sortie.append((rang_q, rang_f, relation, v))
    return sortie


def _ouvrier_banc_debut(fichier_valeurs: str | None) -> None:
    """L'`initializer` des ouvriers : une connexion sqlite neuve aux valeurs vraies (une connexion ne se partage pas à travers un
    `fork`)."""
    if fichier_valeurs is not None:
        import sqlite3
        _TRAVAIL_BANC["valeurs"].db = sqlite3.connect(f"file:{fichier_valeurs}?mode=ro&immutable=1", uri=True)


def _verdicts_de_tranche(tranche: tuple[int, int]) -> list[tuple[int, int, str, dict]]:
    return _verdicts(_TRAVAIL_BANC["banc"], _TRAVAIL_BANC["questions"], tranche[0], tranche[1], _TRAVAIL_BANC["valeurs"])


def verdicts_en_parallele(banc: Banc, questions: list[dict], processus: int, valeurs=None):
    """Les verdicts de toutes les questions, calculés par `processus` ouvriers, rendus dans l'ordre (rang de question puis de fait).

    À quoi ça sert : le banc du train (167 454 questions) sur plusieurs cœurs, avec des verdicts identiques fait par fait.
    Exemple : `list(verdicts_en_parallele(banc, questions, 16))` = `_verdicts(banc, questions, 0, len(questions))`.
    Ce qu'elle fait : avec 1 processus (ou sans `fork` sur le système), la boucle unique ; sinon des tranches de 200 questions passées à un
    `Pool` « fork » (`execution.pool_fork` : les ouvriers héritent du banc, de la base ouverte et des caches), relues par `imap` dans
    l'ordre des tranches.
    """
    import multiprocessing as mp
    from cortex import execution
    if processus <= 1 or len(questions) <= QUESTIONS_PAR_TRANCHE or "fork" not in mp.get_all_start_methods():
        yield from _verdicts(banc, questions, 0, len(questions), valeurs)
        return
    tranches = [(i, min(i + QUESTIONS_PAR_TRANCHE, len(questions))) for i in range(0, len(questions), QUESTIONS_PAR_TRANCHE)]
    fichier_valeurs = valeurs.db.execute("PRAGMA database_list").fetchone()[2] if valeurs is not None else None
    _TRAVAIL_BANC.update(banc=banc, questions=questions, valeurs=valeurs)
    try:
        with execution.pool_fork(min(processus, len(tranches)), _ouvrier_banc_debut, (fichier_valeurs,)) as pool:
            for morceau in pool.imap(_verdicts_de_tranche, tranches):
                yield from morceau
    finally:
        _TRAVAIL_BANC.clear()


def mesurer(base, questions: list[dict], banc: Banc | None = None, exemples_max: int = 5, faits: list | None = None, valeurs=None,
            processus: int = 1) -> dict:
    """La table des verdicts par relation sur tous les faits de preuve des questions, avec les exemples.

    Avec `faits` (une liste), chaque verdict y est ajouté, avec le rang de sa question et de son fait de preuve (`q`, `f`) : c'est ce que
    `audit_banc.py` tire au sort et ce que `tracer_fait.py` rejoue.
    Avec `valeurs` (un `valeurs_vraies.ValeursVraies`, PLAN §8.13) : chaque fait est relié à Wikidata (`relier_a_wikidata`), ses autres
    valeurs vraies passées au banc ; le rapport gagne `valeurs_vraies` (la couverture du lien, les « écrit faux » qui ne sont que d'autres
    valeurs vraies, le verdict strict « parmi les valeurs vraies ») — les verdicts existants ne changent pas.
    Avec `processus` > 1 : les verdicts sont calculés par tranches sur plusieurs cœurs (`verdicts_en_parallele`), agrégés ici dans le même
    ordre : le rapport et `faits` sont identiques."""
    banc = banc or Banc(base)
    banc.resolveur.prechauffer(noms_a_resoudre(questions))   # spaCy par lots, une fois (audit d'optimisation n° 1)
    vv: Counter = Counter()                # la classification par les valeurs vraies, à part
    vv_par_relation: dict[str, Counter] = defaultdict(Counter)
    par_relation: dict[str, Counter] = defaultdict(Counter)
    total: Counter = Counter()
    total_strict: Counter = Counter()      # le verdict strict, à part : `total` fait la somme des quatre verdicts
    sous_causes: Counter = Counter()
    lectures: Counter = Counter()
    sous_causes_par_relation: dict[str, Counter] = defaultdict(Counter)
    exemples: dict[str, dict[str, list]] = defaultdict(lambda: {"non écrit": [], "écrit faux": []})
    exemples_causes: dict[str, dict] = {}
    for rang_q, rang_f, relation, v in verdicts_en_parallele(banc, questions, processus, valeurs):
        if valeurs is not None:
            compter_valeurs_vraies(v, (vv, vv_par_relation[relation]))
        if faits is not None:
            faits.append({"q": rang_q, "f": rang_f, **v})
        par_relation[relation]["total"] += 1
        par_relation[relation][v["verdict"]] += 1
        total[v["verdict"]] += 1
        if v["precision"] == "imprécis":
            par_relation[relation]["imprécis"] += 1
        if v["graphie"]:
            par_relation[relation]["graphie différente"] += 1
        if v.get("strict"):
            par_relation[relation][v["strict"]] += 1
            total_strict[v["strict"]] += 1
            if v["valeurs"] >= 2:
                par_relation[relation]["plusieurs valeurs"] += 1
                total_strict["plusieurs valeurs"] += 1
            if v["fausses"]:
                par_relation[relation]["fausses en plus"] += 1
                total_strict["fausses en plus"] += 1
        if v["verdict"] == "non écrit":
            cle = f"{v['sous_cause']} · {v['lecture']}"
            sous_causes[cle] += 1
            lectures[v["lecture"]] += 1
            sous_causes_par_relation[relation][v["sous_cause"]] += 1
            if cle not in exemples_causes:
                exemples_causes[cle] = {k: v[k] for k in ("sujet", "relation", "objet", "titre", "phrase", "base")}
        if v["verdict"] in ("non écrit", "écrit faux") and len(exemples[relation][v["verdict"]]) < exemples_max:
            exemples[relation][v["verdict"]].append({k: v[k] for k in ("sujet", "objet", "titre", "phrase", "base", "sous_cause", "lecture")})
    n = sum(total.values())
    return {
        "questions": len(questions), "faits": n,
        "verdicts": {k: total.get(k, 0) for k in VERDICTS},
        "taux": {k: round(total.get(k, 0) / n, 4) if n else 0.0 for k in VERDICTS},
        # le verdict strict (`lecture_stricte`) : parmi les « écrit juste », la valeur la plus comptée est-elle la bonne ?
        "stricts": {k: total_strict.get(k, 0) for k in STRICTS + ("plusieurs valeurs", "fausses en plus")},
        "taux_strict": round(total_strict.get("juste et lu", 0) / n, 4) if n else 0.0,
        "par_relation": {r: {"table": r in RELATIONS_TAKALAYA, **{k: c.get(k, 0) for k in ("total",) + VERDICTS + ("imprécis", "graphie différente")
                                                                  + STRICTS + ("plusieurs valeurs", "fausses en plus")},
                             "sous_causes": dict(sous_causes_par_relation[r].most_common())}
                         for r, c in sorted(par_relation.items(), key=lambda kv: -kv[1]["total"])},
        "sous_causes_non_ecrit": dict(sous_causes.most_common()),
        "lectures_non_ecrit": dict(lectures.most_common()),
        "exemples_causes": exemples_causes,
        "exemples": {r: e for r, e in exemples.items()},
        **({"valeurs_vraies": {"total": dict(vv), "par_relation": {r: dict(c) for r, c in sorted(vv_par_relation.items(),
                                                                                               key=lambda kv: -kv[1]["faits"])}}}
           if valeurs is not None else {}),
    }


def compter_valeurs_vraies(v: dict, compteurs) -> None:
    """Ajoute un verdict aux comptes de la classification par les valeurs vraies (PLAN §8.13), dans chaque compteur de `compteurs`.

    Exemple : un « écrit faux » dont la seule valeur est une autre valeur vraie → « faits » +1, « lien : evidences_id » +1, « écrit faux » +1,
    « écrit faux · autre valeur vraie seulement » +1 ; un « juste ambigu » dont la valeur concurrente est vraie → « juste ambigu → juste et lu
    parmi les valeurs vraies » +1 et « juste et lu parmi les valeurs vraies » +1."""
    for c in compteurs:
        c["faits"] += 1
        c["lien : " + v.get("lien_wikidata", "aucun")] += 1
        c["valeurs : " + v.get("etat_valeurs_vraies", "sans valeurs")] += 1
        if v.get("valeurs_vraies_connues"):
            c["valeurs vraies connues"] += 1
            if v.get("autres_valeurs_vraies"):
                c["au moins une autre valeur vraie"] += 1
        if v["verdict"] == "écrit faux":
            c["écrit faux"] += 1
            c["écrit faux · " + v.get("faux_valeurs_vraies", "sans valeurs Wikidata")] += 1
        if v.get("strict"):
            c[v["strict"]] += 1
            sv = v.get("strict_valeurs_vraies", v["strict"] if v["strict"] != "juste et lu" else STRICTS_VALEURS_VRAIES[0])
            if sv == STRICTS_VALEURS_VRAIES[0]:
                c[sv] += 1
            if sv != v["strict"] and v["strict"] != "juste et lu":
                c[f"{v['strict']} → {sv}"] += 1


def classer_questions_sans_chemin(base, questions: list[dict], chemin_demos: Path, banc: Banc | None = None, exemples_max: int = 3) -> dict:
    """§8.1.2 : les questions du test dont la recherche guidée n'a trouvé aucun chemin, classées par le verdict de leurs faits.

    Exemple : « When did John V, Prince Of Anhalt-Zerbst's father die? », démo nulle ; ses faits : (John V, father, Ernest I) écrit juste,
    (Ernest I, date of death, 12 June 1516) écrit juste → classe « tous écrits juste ». Si l'un était absent des paragraphes → « plafond du
    jeu ».
    Ce qu'elle fait : lit le fichier des démonstrations (une ligne par question : `question`, `demos` avec `null` quand aucun chemin), garde
    les questions du test (`au_test`) dont une démo est nulle, retrouve leurs faits dans le jeu par le texte de la question, et donne à
    chaque question la première classe qui s'applique, dans cet ordre : un fait absent des paragraphes (plafond du jeu) ; un fait non écrit ;
    un fait écrit faux ; tous écrits juste avec une graphie différente (atteint par alias ou canonique) ; tous écrits juste.
    """
    from intellect.marcheur import au_test
    banc = banc or Banc(base)
    par_question = {q["question"]: q for q in questions}
    classes: Counter = Counter()
    par_type: dict[str, Counter] = defaultdict(Counter)
    exemples: dict[str, list] = defaultdict(list)
    total_test = sans_chemin = toutes_nulles = 0
    with open(chemin_demos, encoding="utf-8") as f:
        for ligne in f:
            d = json.loads(ligne)
            if not au_test(d["question"]):
                continue
            total_test += 1
            demos = d.get("demos") or []
            if not any(x is None for x in demos):
                continue
            sans_chemin += 1
            toutes_nulles += all(x is None for x in demos)
            q = par_question.get(d["question"])
            faits = [banc.verdict(q, s, r, o) for s, r, o in q.get("evidences", [])] if q else []
            verdicts = [v["verdict"] for v in faits]
            if not faits:
                classe = "sans preuves dans le jeu"
            elif "absent des paragraphes" in verdicts:
                classe = "plafond du jeu : un fait absent des paragraphes"
            elif "non écrit" in verdicts:
                classe = "extracteur : un fait non écrit"
            elif "écrit faux" in verdicts:
                classe = "extracteur : un fait écrit faux"
            elif any(v["graphie"] for v in faits):
                classe = "tous écrits juste, graphie différente (alias ou canonique)"
            else:
                classe = "tous écrits juste, même graphie"
            classes[classe] += 1
            par_type[d.get("type", "?")][classe] += 1
            if len(exemples[classe]) < exemples_max:
                exemples[classe].append({"question": d["question"], "type": d.get("type"),
                                         "faits": [f"{v['sujet']} —{v['relation']}→ {v['objet']} : {v['verdict']}" + (f" ({v['sous_cause']})" if v["sous_cause"] else "") for v in faits]})
    plafond = classes["plafond du jeu : un fait absent des paragraphes"]
    extracteur = classes["extracteur : un fait non écrit"] + classes["extracteur : un fait écrit faux"]
    return {
        "fichier_demos": str(chemin_demos), "questions_test": total_test, "sans_chemin": sans_chemin, "toutes_demos_nulles": toutes_nulles,
        "classes": dict(classes.most_common()),
        "part_plafond_du_jeu": round(plafond / sans_chemin, 4) if sans_chemin else 0.0,
        "part_extracteur": round(extracteur / sans_chemin, 4) if sans_chemin else 0.0,
        "par_type": {t: dict(c.most_common()) for t, c in par_type.items()},
        "exemples": dict(exemples),
    }


def tete_des_chiffres(rapport: dict) -> list[str]:
    """Les premières lignes du rapport (décision de l'utilisateur, 27 octobre 2026) : le chiffre BRUT d'abord — écrit juste / tous les faits
    de preuve, avec les deux nombres —, puis le strict, puis seulement les scores rapportés aux faits que les paragraphes disent, chacun
    avec son numérateur et son dénominateur.

    Exemple (base canonique du 27 octobre) : « BRUT : écrit juste 28,559 / 31,120 faits de preuve = 91.8% », « STRICT : juste et lu 26,966 /
    31,120 = 86.7% », « RAPPORTÉ AUX FAITS DITS, asymétrique (§8.15) : 28,559 / 29,502 = 96.8% … », « … symétrique (§8.17) : 27,131 / 27,882
    = 97.3% [96.0% ; 97.7%] »."""
    n, juste = rapport["faits"], rapport["verdicts"]["écrit juste"]
    l = [f"BRUT (le premier chiffre) : écrit juste {juste:,} / {n:,} faits de preuve = {juste / max(n, 1):.1%}"]
    if rapport.get("stricts"):
        lu = rapport["stricts"]["juste et lu"]
        l.append(f"STRICT : juste et lu {lu:,} / {n:,} faits de preuve = {lu / max(n, 1):.1%}")
    e = rapport.get("ingestion_exacte")
    if e:
        l.append(f"RAPPORTÉ AUX FAITS DITS, asymétrique (§8.15 : « dit » jugé sur les seuls « non écrit ») : {e['ecrit_juste']:,} / {e['dits']:,} = "
                 f"{e['score_dits']:.1%} · avec partiels {e['ecrit_juste']:,} / {e['dits_avec_partiels']:,} = {e['score_avec_partiels']:.1%}"
                 + (f" · non jugés {e['non_juge']:,}" if e.get("non_juge") else ""))
    sym = rapport.get("ingestion_symetrique")
    if sym:
        for nom, titre in (("dits", "dits clairement"), ("avec_partiels", "avec partiels")):
            x = sym.get(nom)
            if x:
                l.append(f"RAPPORTÉ AUX FAITS DITS, symétrique (§8.17 : « dit » jugé aussi sur {sym['echantillon']['écrit juste']['lus']} écrit juste et "
                         f"{sym['echantillon']['écrit faux']['lus']} écrit faux lus), {titre} : {x['justes_et_dits_estimes']:,} / {x['dits_estimes']:,} = "
                         f"{x['score']:.1%} [IC 95 % {x['score_ic95'][0]:.1%} ; {x['score_ic95'][1]:.1%}]")
    return l


def lisible(rapport: dict) -> str:
    l = [f"base {rapport.get('base', '?')} · questions {rapport['questions']:,} · faits de preuve {rapport['faits']:,}"]
    l += tete_des_chiffres(rapport)
    l += ["VERDICTS : " + " · ".join(f"{k} {rapport['verdicts'][k]:,} ({rapport['taux'][k]:.1%})" for k in VERDICTS), "",
         f"{'relation':<24} {'total':>6}  {'juste':>13}  {'faux':>12}  {'non écrit':>13}  {'absent':>13}  imprécis  graphie  table"]
    for r, c in rapport["par_relation"].items():
        t = c["total"]
        cols = "  ".join(f"{c[k]:>6,} {c[k] / t:>5.0%}" for k in VERDICTS)
        l.append(f"{r:<24} {t:>6,}  {cols}  {c['imprécis']:>8,}  {c['graphie différente']:>7,}  {'oui' if c['table'] else 'générique'}")
    if rapport.get("stricts"):
        st = rapport["stricts"]
        juste = rapport["verdicts"]["écrit juste"] or 1
        l += ["", f"VERDICT STRICT (la valeur la plus comptée est la bonne) : juste et lu {st['juste et lu']:,} ({rapport['taux_strict']:.1%} des faits, "
              f"{st['juste et lu'] / juste:.1%} des « écrit juste ») · ambigu {st['juste ambigu']:,} · non lu {st['juste non lu']:,} · "
              f"plusieurs valeurs {st['plusieurs valeurs']:,} · une fausse en plus d'une juste {st['fausses en plus']:,}",
              f"{'relation':<24} {'juste':>7} {'et lu':>7} {'%fait':>6} {'ambigu':>7} {'non lu':>7} {'plus.val':>9} {'+fausse':>8}"]
        for r, c in rapport["par_relation"].items():
            if c["écrit juste"]:
                l.append(f"{r:<24} {c['écrit juste']:>7,} {c['juste et lu']:>7,} {c['juste et lu'] / c['total']:>6.1%} {c['juste ambigu']:>7,} "
                         f"{c['juste non lu']:>7,} {c['plusieurs valeurs']:>9,} {c['fausses en plus']:>8,}")
    if rapport.get("valeurs_vraies"):
        l += [""] + lisible_valeurs_vraies(rapport["valeurs_vraies"], rapport["faits"])
    if rapport.get("ingestion_exacte"):
        from mesures.faits_dits import lisible_score
        l += [""] + lisible_score(rapport["ingestion_exacte"])
    if rapport.get("ingestion_symetrique"):
        from mesures.echantillon_dits import lisible as lisible_symetrique
        l += [""] + lisible_symetrique(rapport["ingestion_symetrique"])
    l += ["", "sous-causes des « non écrit » (cause dans la base · où la phrase a été trouvée) :"]
    for c, n in rapport["sous_causes_non_ecrit"].items():
        l.append(f"  {n:>6,}  {c}")
        ex = rapport["exemples_causes"].get(c)
        if ex:
            l.append(f"          ex. {ex['sujet']} —{ex['relation']}→ {ex['objet']}  [{ex['titre']}] {ex['phrase'][:160]}")
    for r, ex in rapport["exemples"].items():
        for verdict in ("non écrit", "écrit faux"):
            if not ex.get(verdict):
                continue
            l += ["", f"── {r} : {verdict} ──"]
            for e in ex[verdict]:
                l.append(f"  {e['sujet']} → {e['objet']}" + (f"   ({e['sous_cause']} · {e['lecture']})" if e["sous_cause"] or e["lecture"] else ""))
                l.append(f"      [{e['titre']}] {e['phrase'][:220]}")
                if e["base"]:
                    l.append(f"      base : {' ; '.join(e['base'])[:220]}")
    q = rapport.get("questions_sans_chemin")
    if q:
        l += ["", f"QUESTIONS DU TEST SANS CHEMIN ({q['fichier_demos']}) : {q['sans_chemin']:,} sur {q['questions_test']:,} "
                  f"({q['toutes_demos_nulles']:,} dont toutes les démos sont nulles) — plafond du jeu {q['part_plafond_du_jeu']:.1%}, extracteur {q['part_extracteur']:.1%}"]
        for c, n in q["classes"].items():
            l.append(f"  {n:>5,} ({n / q['sans_chemin']:.1%})  {c}")
            for e in q["exemples"].get(c, [])[:2]:
                l.append(f"           {e['question']}  ⟶  " + " | ".join(e["faits"]))
        l.append("  par type : " + " ; ".join(f"{t} " + ", ".join(f"{c} {n}" for c, n in cs.items()) for t, cs in q["par_type"].items()))
    return "\n".join(l)


def lisible_valeurs_vraies(vv: dict, faits: int) -> list[str]:
    """Le texte de la classification par les valeurs vraies de Wikidata (PLAN §8.13) : la couverture du lien, les « écrit faux » et les
    verdicts stricts reclassés, au total et par relation (celles qui ont au moins un « écrit faux » ou un strict non lu / ambigu)."""
    t = vv["total"]
    v0 = STRICTS_VALEURS_VRAIES[0]
    l = [f"VALEURS VRAIES (Wikidata, PLAN §8.13 ; à côté des verdicts, sans les changer) : {t.get('faits', 0):,} faits · relié par evidences_id "
         f"{t.get('lien : evidences_id', 0):,} · par titre {t.get('lien : titre', 0):,} · sans lien {t.get('lien : aucun', 0):,} · valeurs connues "
         f"(l'objet demandé est parmi les valeurs Wikidata du sujet) {t.get('valeurs vraies connues', 0):,} (dont "
         f"{t.get('au moins une autre valeur vraie', 0):,} avec une autre valeur vraie) · objet absent de Wikidata "
         f"{t.get('valeurs : objet absent de Wikidata', 0):,}",
         f"  écrit faux {t.get('écrit faux', 0):,} : autre valeur vraie seulement {t.get('écrit faux · autre valeur vraie seulement', 0):,} · "
         f"vraiment faux {t.get('écrit faux · vraiment faux', 0):,} · sans valeurs Wikidata {t.get('écrit faux · sans valeurs Wikidata', 0):,}",
         f"  strict : juste et lu {t.get('juste et lu', 0):,} ({t.get('juste et lu', 0) / max(1, faits):.1%}) → juste et lu parmi les valeurs vraies "
         f"{t.get(v0, 0):,} ({t.get(v0, 0) / max(1, faits):.1%}) ; ambigu {t.get('juste ambigu', 0):,} dont → {v0} {t.get(f'juste ambigu → {v0}', 0):,} ; "
         f"non lu {t.get('juste non lu', 0):,} dont → {v0} {t.get(f'juste non lu → {v0}', 0):,}, → ambigu {t.get('juste non lu → juste ambigu', 0):,}",
         f"  {'relation':<24} {'faits':>6} {'faux':>6} {'f.vraie':>7} {'f.vrai-f':>8} {'ambigu':>7} {'a→lu':>6} {'non lu':>7} {'nl→lu':>6} {'nl→amb':>6}"]
    for r, c in vv["par_relation"].items():
        if c.get("écrit faux") or c.get("juste ambigu") or c.get("juste non lu"):
            l.append(f"  {r:<24} {c.get('faits', 0):>6,} {c.get('écrit faux', 0):>6,} {c.get('écrit faux · autre valeur vraie seulement', 0):>7,} "
                     f"{c.get('écrit faux · vraiment faux', 0):>8,} {c.get('juste ambigu', 0):>7,} {c.get(f'juste ambigu → {v0}', 0):>6,} "
                     f"{c.get('juste non lu', 0):>7,} {c.get(f'juste non lu → {v0}', 0):>6,} {c.get('juste non lu → juste ambigu', 0):>6,}")
    return l


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, default=RACINE_POC / "data" / "takalaya" / "2wiki-contextes.rkyv")
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json")
    p.add_argument("--demos", type=Path, default=RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json.marcheur.demos.2wiki-marcheur2.relations.guidees.jsonl",
                   help="le fichier des démonstrations du marcheur (§8.1.2) ; « - » pour ne pas classer les questions sans chemin")
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--sortie", type=Path, default=RACINE_POC / "data" / "mesures" / "banc_extracteur", help="sans extension : .json et .txt")
    p.add_argument("--faits", type=Path, default=None, help="écrit aussi chaque verdict, un par ligne (JSONL), pour audit_banc.py")
    p.add_argument("--valeurs-vraies", type=Path, default=None,
                   help="wikidata_enwiki.sqlite : classe aussi les valeurs fausses qui sont d'autres valeurs vraies (PLAN §8.13) ; absent = non")
    p.add_argument("--jugements-dits", type=Path, default=RACINE_POC / "mesures" / "faits_dits.jugements.tsv",
                   help="les jugements des « non écrit » (faits_dits.py, PLAN §8.15) : le score d'ingestion exact ; « - » pour ne pas le calculer")
    p.add_argument("--echantillon-dits", type=Path, default=RACINE_POC / "mesures" / "echantillon_dits.jugements.tsv",
                   help="les jugements de l'échantillon lu des « écrit juste » et « écrit faux » (echantillon_dits.py, PLAN §8.17) : le score "
                        "symétrique ; « - » pour ne pas le calculer")
    p.add_argument("--processus", type=int, default=PROCESSUS_DEFAUT,
                   help=f"ouvriers pour les verdicts (défaut {PROCESSUS_DEFAUT}) ; les verdicts sont les mêmes quel que soit le nombre")
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    # `Archive.open` (second audit §1.6) : la base est lue sur le disque par mmap, sans la copier en mémoire (0,9 s et 433 Mo de moins
    # sur 2wiki-contextes, 4,8 s et 1,7 Go sur 2wiki-tout), et les ouvriers « fork » la partagent. Le banc ne fait que lire.
    base = takalaya.Archive.open(str(args.base))
    print(f"base ouverte en {time.time() - t0:.1f} s : {base.notion_count():,} notions")
    with open(args.jeu, encoding="utf-8") as f:
        questions = json.load(f)
    if args.limite:
        questions = questions[: args.limite]
    t0 = time.time()
    banc = Banc(base)
    calculer_exact = str(args.jugements_dits) != "-" and args.jugements_dits.exists()
    faits: list | None = [] if (args.faits or calculer_exact) else None
    valeurs = None
    if args.valeurs_vraies:
        from mesures.valeurs_vraies import ValeursVraies
        valeurs = ValeursVraies(args.valeurs_vraies)
    rapport = mesurer(base, questions, banc, faits=faits, valeurs=valeurs, processus=args.processus)
    if args.faits and faits is not None:
        args.faits.parent.mkdir(parents=True, exist_ok=True)
        with open(args.faits, "w", encoding="utf-8") as f:
            for v in faits:
                f.write(json.dumps(v, ensure_ascii=False) + "\n")
    if calculer_exact:
        # le score d'ingestion exact (PLAN §8.15) : écrit juste / faits que les paragraphes disent, chaque « non écrit » jugé à la lecture
        from mesures.faits_dits import charger_jugements, score_ingestion
        rapport["ingestion_exacte"] = score_ingestion(faits, charger_jugements(args.jugements_dits))
        rapport["ingestion_exacte"]["jugements"] = str(args.jugements_dits)
        if str(args.echantillon_dits) != "-" and args.echantillon_dits.exists():
            # le score symétrique (PLAN §8.17) : les parts « dit » de l'échantillon lu (tiré sur la base canonique du 27 octobre 2026),
            # appliquées aux comptes de CETTE base — exact sur la base du tirage, approché sur une autre
            from mesures.echantillon_dits import charger_jugements as charger_echantillon, score_symetrique
            rapport["ingestion_symetrique"] = score_symetrique(faits, charger_jugements(args.jugements_dits),
                                                               charger_echantillon(args.echantillon_dits))
            rapport["ingestion_symetrique"]["jugements"] = str(args.echantillon_dits)
    # le premier chiffre (27 octobre 2026) : en tête du .json aussi
    rapport = {"brut": {"ecrit_juste": rapport["verdicts"]["écrit juste"], "faits": rapport["faits"], "taux": rapport["taux"]["écrit juste"]},
               **rapport}
    rapport["base"], rapport["jeu"] = str(args.base), str(args.jeu)
    rapport["duree_s"] = round(time.time() - t0)
    print(f"verdicts en {rapport['duree_s']} s")
    if str(args.demos) != "-" and args.demos.exists():
        t0 = time.time()
        rapport["questions_sans_chemin"] = classer_questions_sans_chemin(base, questions, args.demos, banc)
        rapport["questions_sans_chemin"]["duree_s"] = round(time.time() - t0)
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    Path(str(args.sortie) + ".json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    texte = lisible(rapport)
    Path(str(args.sortie) + ".txt").write_text(texte, encoding="utf-8")
    print(texte[:8000])
    print(f"\n→ {args.sortie}.json / .txt")


if __name__ == "__main__":
    main()
