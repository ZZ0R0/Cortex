"""Les dates dans l'ingestion : des quantités takalaya rattachées à ce qu'elles datent (la première correction de l'extracteur, §7.4).

À quoi ça sert : 36 % des faits que demande 2Wiki sont des dates (naissance, mort, publication), et l'extracteur du POC jette tout mot
qui contient un chiffre. Ici, avant l'extraction, une date écrite dans la phrase devient UN mot (« d:1899-12-06 »), que l'ingestion
range comme une quantité takalaya `date{valeur: 18991206}` (le nombre AAAAMMJJ : deux dates se comparent par leur valeur), et des
règles disent à qui elle appartient.

Ce qu'on reconnaît (après le retrait de la ponctuation par l'analyse) : « December 6, 1899 » (mois jour année), « 22 December 1971 »
(jour mois année), « June 1980 » (mois année), « 1994 » seul (une année entre 1000 et 2100). Un mois sans nombre à côté (« Brian May »)
n'est pas une date.

Les règles d'attribution, sur l'exemple « James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer » :
1. **la paire entre parenthèses après un nom propre** : deux dates qui se suivent, la première rattachée au nom (appos / npadvmod /
   nummod) → `dawley →naissance→ d:1877-05-13`, `dawley →mort→ d:1949-03-30` ;
2. **« born <date> », « died <date> »** : la date dépend du verbe `bear` / `die` (directement ou par une préposition) → naissance / mort
   du sujet de ce verbe (son `nsubj`, `nsubjpass`, ou le nom qu'il qualifie quand il est une relative : « Żuławski (born 22 December
   1971) ») ;
3. **l'année d'une œuvre** : « Blind Shaft is a 2003 film » (l'année modifie le nom qui est l'attribut du sujet), « The film was released
   on 12 June 1980 » (la date dépend du verbe `release` / `publish` / `air` / `premiere`) → `publication` du sujet ;
4. **tout autre date** → le rôle `temps` vers le mot qu'elle date (le verbe ou le nom gouverneur), quelle que soit la préposition
   (« in 1995 » n'est pas un lieu).
"""

from __future__ import annotations

import re

from cortex.extraction import Mot

MOIS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9,
        "october": 10, "november": 11, "december": 12, "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
        "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
PREFIXE_DATE = "d:"
VERBES_NAISSANCE = {"bear"}
VERBES_MORT = {"die"}
VERBES_PUBLICATION = {"release", "publish", "air", "premiere", "broadcast", "issue"}
OEUVRES = {"film", "movie", "album", "novel", "book", "song", "series", "game", "play", "single", "comedy", "drama", "documentary",
           "thriller", "musical", "opera", "painting", "poem", "anime", "episode", "show"}
ROLE_NAISSANCE, ROLE_MORT, ROLE_PUBLICATION, ROLE_TEMPS = "naissance", "mort", "publication", "temps"


def _entier(texte: str) -> int | None:
    """Un entier écrit en chiffres ASCII, sinon rien : `str.isdigit()` accepte « ፩ » (un chiffre éthiopien) que `int()` refuse."""
    return int(texte) if texte.isascii() and texte.isdigit() else None


def est_annee(texte: str) -> bool:
    n = _entier(texte)
    return n is not None and 1000 <= n <= 2100


def est_jour(texte: str) -> bool:
    n = _entier(texte)
    return n is not None and 1 <= n <= 31


def base_date(annee: int, mois: int = 0, jour: int = 0) -> str:
    """La forme d'une date dans la phrase : « d:1899-12-06 », « d:1980-06-00 », « d:1994-00-00 »."""
    return f"{PREFIXE_DATE}{annee:04d}-{mois:02d}-{jour:02d}"


def valeur_de_date(base: str) -> str:
    """Le nombre AAAAMMJJ d'une date, pour takalaya : « d:1899-12-06 » → « 18991206 »."""
    return base[len(PREFIXE_DATE):].replace("-", "")


def est_date(base: str) -> bool:
    return base.startswith(PREFIXE_DATE)


def analyser_date_texte(texte: str) -> str | None:
    """Une date écrite en texte libre (les preuves de 2Wiki : « December 6, 1899 », « 28 August 1921 », « 2003 ») → sa base, ou rien.

    Exemple : « 17 September 1900 » → « d:1900-09-17 » ; « June 1980 » → « d:1980-06-00 » ; « 2003 » → « d:2003-00-00 » ;
    « Christopher Nolan » → rien.
    """
    iso = re.fullmatch(r"\s*(\d{4})-(\d{2})-(\d{2})\s*", texte)      # la forme que `compose.py` rend : AAAA-MM-JJ
    if iso:
        return base_date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
    mots = re.findall(r"[A-Za-z]+|\d+", texte.lower())
    mois = jour = annee = 0
    for m in mots:
        if m in MOIS and not mois:
            mois = MOIS[m]
        elif _entier(m) is not None:
            if est_annee(m) and not annee:
                annee = int(m)
            elif est_jour(m) and not jour:
                jour = int(m)
    if not annee or (len(mots) > 3 and not mois):
        return None
    return base_date(annee, mois, jour)


def detecter_dates(mots: list[Mot]) -> list[Mot]:
    """Les dates de la phrase deviennent un seul mot chacune, catégorie NOUN (une notion pour l'extracteur), base « d:… ».

    Exemple : [may(PROPN, appos→dawley), 13(NUM), 1877(NUM), march(PROPN), 30, 1949] → [d:1877-05-13 (appos→dawley), d:1949-03-30].
    Ce qu'elle fait : pour chaque mot « mois » : ses nombres voisins (dépendants `nummod`, ou adjacents à gauche / droite) donnent le
    jour et l'année ; sans année, pas de date. Puis chaque nombre de quatre chiffres resté seul (1000–2100) est une année. Les mots
    absorbés disparaissent, les gouverneurs sont renumérotés (le mot-date garde la relation et le gouverneur du mois, ou de l'année).
    """
    n = len(mots)
    pris: set[int] = set()
    dates: dict[int, str] = {}  # position de la tête → base
    for i, m in enumerate(mots):
        if m.base not in MOIS or m.categorie not in ("PROPN", "NOUN"):
            continue
        candidats = [k for k in range(max(0, i - 1), min(n, i + 3)) if k != i and mots[k].categorie == "NUM" and k not in pris]
        candidats += [k for k, x in enumerate(mots) if x.gouverneur == i and x.categorie == "NUM" and k not in candidats and k not in pris]
        jour = annee = 0
        pris_ici = []
        for k in sorted(candidats, key=lambda k: abs(k - i)):
            if est_annee(mots[k].base) and not annee:
                annee = int(mots[k].base)
                pris_ici.append(k)
            elif est_jour(mots[k].base) and not jour:
                jour = int(mots[k].base)
                pris_ici.append(k)
        if not annee:
            continue
        dates[i] = base_date(annee, MOIS[m.base], jour)
        pris.update(pris_ici)
        pris.add(i)
    for i, m in enumerate(mots):
        if i not in pris and m.categorie == "NUM" and est_annee(m.base):
            dates[i] = base_date(int(m.base))
            pris.add(i)
    if not dates:
        return mots
    reindex: dict[int, int] = {}
    suivant = 0
    for i in range(n):
        if i in pris and i not in dates:
            continue
        reindex[i] = suivant
        suivant += 1
    # un mot absorbé qui gouvernait quelque chose : ce quelque chose dépend maintenant de la date la plus proche à gauche
    tete_de = {i: i for i in dates}
    for k in pris:
        if k not in dates:
            tete_de[k] = min(dates, key=lambda d: abs(d - k))
    final: list[Mot] = []
    for i, m in enumerate(mots):
        if i in pris and i not in dates:
            continue
        g = m.gouverneur
        if g >= 0:
            g = reindex.get(tete_de.get(g, g), -1)
        base = dates.get(i, m.base)
        final.append(Mot(forme=m.forme, base=base, categorie="NOUN" if i in dates else m.categorie,
                         relation=m.relation, gouverneur=g, traits=m.traits, prefixe=m.prefixe))
    return final


ROLE_LIEU_NAISSANCE, ROLE_LIEU_MORT, ROLE_ALIAS = "lieu_naissance", "lieu_mort", "alias"
VERBES_PARENTHESE = {"bear", "know", "name", "christen", "call", "die", "baptize"}   # les seuls verbes tolérés dans la parenthèse


def parenthese_du_sujet(mots: list[Mot]) -> tuple[int, int | None, int | None, list[int], list[int], int | None] | None:
    """La parenthèse biographique qui suit le sujet de la phrase, lue par la position des mots : (sujet, naissance, mort, lieux de
    naissance, lieux de mort, nom de naissance), en positions dans `mots`, ou `None`.

    À quoi ça sert : « Michael Doeberl( 15 January 1861, Waldsassen – 24 March 1928, Partenkirchen) was a German historian » ou
    « Cornel Wilde( born Kornél Lajos Weisz; October 13, 1912 – October 16, 1989) was … » : spaCy accroche ces dates et ces lieux
    n'importe où (appos de la date précédente, du lieu…), et la règle 1 par dépendances les manque ; sur le dev de 2Wiki, c'est la
    première cause des dates de naissance absentes après la règle du titre.
    Exemple : sur la phrase de Doeberl, après `detecter_dates` et la fusion des noms : (0, 1, 3, [2], [4], None) — le sujet
    `michael doeberl`, la naissance `d:1861-01-15`, la mort `d:1928-03-24`, le lieu de naissance `waldsassen`, le lieu de mort
    `partenkirchen`.
    Ce qu'elle fait : la racine est le premier mot de gouverneur -1 ; le sujet est son premier `nsubj` / `nsubjpass`, un nom propre
    (PROPN) placé avant elle ; la fenêtre est ce qui sépare le sujet de la racine, au plus 16 mots, sans autre verbe que ceux de
    `VERBES_PARENTHESE` (sinon c'est une relative, pas une parenthèse) ; la première date de la fenêtre est la naissance, la deuxième la
    mort — s'il n'y a qu'une date, elle est la naissance seulement si « bear » la précède dans la fenêtre, la mort si « die » la
    précède ; les noms propres entre la naissance et la mort sont les lieux de naissance, ceux après la mort les lieux de mort ; un
    nom propre qui suit « bear » avant la première date est le nom de naissance.
    """
    racine = next((i for i, m in enumerate(mots) if m.gouverneur == -1), None)
    if racine is None:
        return None
    sujet = next((i for i, m in enumerate(mots) if m.gouverneur == racine and m.relation in ("nsubj", "nsubjpass")), None)
    if sujet is None or sujet >= racine or mots[sujet].categorie != "PROPN" or racine - sujet > 17:
        return None
    fenetre = list(range(sujet + 1, racine))
    if any(mots[k].categorie == "VERB" and mots[k].base not in VERBES_PARENTHESE for k in fenetre):
        return None
    dates = [k for k in fenetre if est_date(mots[k].base)]
    if not dates:
        return None
    naissance: int | None = None
    mort: int | None = None
    if len(dates) >= 2:
        naissance, mort = dates[0], dates[1]
    else:
        avant = {mots[k].base for k in fenetre if k < dates[0] and mots[k].categorie == "VERB"}
        if "bear" in avant:
            naissance = dates[0]
        elif "die" in avant:
            mort = dates[0]
        else:
            return None
    nom_de_naissance = None
    premiere = dates[0]
    if "bear" in {mots[k].base for k in fenetre if k < premiere}:
        nom_de_naissance = next((k for k in fenetre if k < premiere and mots[k].categorie == "PROPN"
                                 and any(mots[j].base == "bear" for j in fenetre if j < k)), None)
    lieux_naissance = [k for k in fenetre if naissance is not None and k > naissance and (mort is None or k < mort)
                       and mots[k].categorie == "PROPN"]
    lieux_mort = [k for k in fenetre if mort is not None and k > mort and mots[k].categorie == "PROPN"]
    return sujet, naissance, mort, lieux_naissance, lieux_mort, nom_de_naissance


def liens_de_la_parenthese(mots: list[Mot]) -> list[tuple[str, str, str]]:
    """Les liens (porteur, rôle, cible) que la parenthèse du sujet apporte en plus des dates : lieux de naissance et de mort, nom de
    naissance.

    Exemple : sur « Michael Doeberl( 15 January 1861, Waldsassen – 24 March 1928, Partenkirchen) was … » :
    [("michael doeberl", "lieu_naissance", "waldsassen"), ("michael doeberl", "lieu_mort", "partenkirchen")] ; sur « Cornel Wilde( born
    Kornél Lajos Weisz; October 13, 1912 – …) » : [("cornel wilde", "alias", "kornél lajos weisz")].
    """
    paren = parenthese_du_sujet(mots)
    if paren is None:
        return []
    sujet, _, _, lieux_naissance, lieux_mort, nom = paren
    porteur = mots[sujet].base
    sortie = [(porteur, ROLE_LIEU_NAISSANCE, mots[k].base) for k in lieux_naissance]
    sortie += [(porteur, ROLE_LIEU_MORT, mots[k].base) for k in lieux_mort]
    if nom is not None and mots[nom].base != porteur:
        sortie.append((porteur, ROLE_ALIAS, mots[nom].base))
    return sortie


def _sujet(mots: list[Mot], verbe: int) -> int | None:
    """Le sujet d'un verbe : son nsubj / nsubjpass, sinon le nom qu'il qualifie (relative `acl` / `relcl`)."""
    for k, m in enumerate(mots):
        if m.gouverneur == verbe and m.relation in ("nsubj", "nsubjpass") and m.est_notion():
            return k
    if mots[verbe].relation in ("acl", "relcl", "appos") and mots[verbe].gouverneur >= 0 and mots[mots[verbe].gouverneur].est_notion():
        return mots[verbe].gouverneur
    return None


def _remonter(mots: list[Mot], k: int) -> int | None:
    """Le premier gouverneur de `k` qui est une notion (en sautant les prépositions)."""
    g = mots[k].gouverneur
    vus = set()
    while 0 <= g < len(mots) and g not in vus:
        if mots[g].est_notion():
            return g
        vus.add(g)
        g = mots[g].gouverneur
    return None


def regles_dates(mots: list[Mot]) -> list[tuple[str, str, str]]:
    """Les triplets (date, rôle, porteur) de toutes les dates de la phrase, selon les quatre règles du module.

    Exemple : sur « James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer », après `detecter_dates` et la fusion
    du nom : [("d:1877-05-13", "naissance", "james searle dawley"), ("d:1949-03-30", "mort", "james searle dawley")].
    """
    sortie: list[tuple[str, str, str]] = []
    positions = [i for i, m in enumerate(mots) if est_date(m.base)]
    attribuees: set[int] = set()
    # 0. la parenthèse du sujet de la phrase, lue par la position et non par les dépendances
    paren = parenthese_du_sujet(mots)
    if paren is not None:
        sujet, naissance, mort, _, _, _ = paren
        if naissance is not None:
            sortie.append((mots[naissance].base, ROLE_NAISSANCE, mots[sujet].base))
            attribuees.add(naissance)
        if mort is not None:
            sortie.append((mots[mort].base, ROLE_MORT, mots[sujet].base))
            attribuees.add(mort)
    # 1. la paire entre parenthèses après un nom propre
    for a, b in zip(positions, positions[1:]):
        if b - a > 2 or a in attribuees:
            continue
        porteur = _remonter(mots, a)
        porteur_b = _remonter(mots, b)
        if porteur is not None and mots[porteur].categorie == "PROPN" and porteur_b in (porteur, a) \
                and mots[a].relation in ("appos", "npadvmod", "nummod", "dep", "parataxis", "conj"):
            sortie += [(mots[a].base, ROLE_NAISSANCE, mots[porteur].base), (mots[b].base, ROLE_MORT, mots[porteur].base)]
            attribuees.update((a, b))
    for i in positions:
        if i in attribuees:
            continue
        g = _remonter(mots, i)
        if g is None:
            continue
        verbe = mots[g].base if mots[g].categorie == "VERB" else None
        # 2. born / died
        if verbe in VERBES_NAISSANCE | VERBES_MORT:
            sujet = _sujet(mots, g)
            if sujet is not None:
                sortie.append((mots[i].base, ROLE_NAISSANCE if verbe in VERBES_NAISSANCE else ROLE_MORT, mots[sujet].base))
                continue
        # 3. l'année d'une œuvre
        if verbe in VERBES_PUBLICATION:
            sujet = _sujet(mots, g)
            if sujet is not None:
                sortie.append((mots[i].base, ROLE_PUBLICATION, mots[sujet].base))
                continue
        # « a 1932 pre-Code adventure film » : le gouverneur peut être un groupe fusionné (« pre code adventure film ») ; c'est son dernier
        # mot, la tête du groupe nominal anglais, qui dit si c'est une œuvre
        if mots[g].categorie == "NOUN" and mots[g].base.split(" ")[-1] in OEUVRES and mots[g].relation in ("attr", "appos"):
            sujet = _sujet(mots, mots[g].gouverneur) if mots[g].gouverneur >= 0 else None
            if sujet is not None:
                sortie.append((mots[i].base, ROLE_PUBLICATION, mots[sujet].base))
                continue
        # 4. tout autre date : le temps de ce qu'elle date
        sortie.append((mots[i].base, ROLE_TEMPS, mots[g].base))
    return sortie
