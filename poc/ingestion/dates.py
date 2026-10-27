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

from cortex.comptage import correction_active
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
# « moment » et non « temps » : « temps » est un rôle RÉSERVÉ de takalaya (`RESERVED` dans lib.rs, id 13, comme « polarité » ou
# « aspect »), qui n'accepte qu'un mot de son vocabulaire : chaque événement ou lien qui le portait était refusé (« absent du
# vocabulaire ») — 59 657 événements et 81 285 liens sur les contextes de 2Wiki, mesuré le 25 octobre 2026 (`erreurs_evenement`)
ROLE_NAISSANCE, ROLE_MORT, ROLE_PUBLICATION, ROLE_TEMPS = "naissance", "mort", "publication", "moment"
# « a film director », « a film producer » : la tête du groupe est une personne, pas une œuvre, même si « film » est dedans
PERSONNES_DU_CINEMA = {"director", "producer", "actor", "actress", "writer", "screenwriter", "composer", "singer", "critic", "editor",
                       "cinematographer", "animator", "performer", "musician", "artist", "author", "novelist", "poet", "playwright", "filmmaker",
                       "historian", "journalist", "scholar", "maker", "distributor", "studio", "company", "festival", "award", "actor"}


def _entier(texte: str) -> int | None:
    """Un entier écrit en chiffres ASCII, sinon rien : `str.isdigit()` accepte « ፩ » (un chiffre éthiopien) que `int()` refuse."""
    return int(texte) if texte.isascii() and texte.isdigit() else None


def est_annee(texte: str) -> bool:
    n = _entier(texte)
    return n is not None and 1000 <= n <= 2100


def est_jour(texte: str) -> bool:
    n = _entier(texte)
    return n is not None and 1 <= n <= 31


def est_annee_ancienne(texte: str, minimum: int) -> bool:
    """Une année sous 1000, de `minimum` à 999 : « 979 » dans « 3 August 979 » (minimum 32 : un nombre de 1 à 31 juste après un mois est
    un jour) ; « 20 » dans « June 3, 20 BC » (minimum 1 : après « mois jour », le nombre suivant est l'année)."""
    n = _entier(texte)
    return n is not None and minimum <= n <= 999


MARQUES_D_ANNEE = {"c", "c.", "ca", "ca.", "circa", "bc", "ad", "bce", "ce", "or", "b", "b.", "d", "d.", "fl", "fl."}


def annees_anciennes_apres_le_sujet(mots: list[Mot], pris: set[int]) -> list[int]:
    """Les nombres de 1 à 999 de la parenthèse biographique, juste après le sujet de la phrase : ce sont ses années de naissance et de mort.

    À quoi ça sert : « Titus Flavius Josephus (37 – 100) », « Æthelswith (c. 838–888) », « Pope Gregory II( 669 – 11 February 731) » :
    seules les années de 1000 à 2100 étaient des dates (`est_annee`) ; ces dates absentes de la base étaient 175 faits « non écrit » du
    banc, dont celles-ci (26 octobre 2026).
    Exemple : [titus flavius josephus(nsubj→4), 37(NUM), 100(NUM), …, was(ROOT)] → [1, 2] ; « He has 3 children » → [] (pas de sujet nom
    propre suivi aussitôt du nombre).
    Ce qu'elle fait : le sujet est le premier `nsubj` / `nsubjpass` nom propre de la racine, avant elle ; on saute les noms propres qui
    en dépendent (« ii » de « Gregory II ») ; puis, sur au plus six mots, on prend les nombres de 1 à 999 en passant les dates déjà lues
    (`pris`) et les marques « c. », « BC », « or » ; au premier autre mot, on s'arrête. Un ou deux nombres : les années ; sinon rien.
    """
    racine = next((i for i, m in enumerate(mots) if m.gouverneur == -1), None)
    if racine is None:
        return []
    sujet = next((k for k in range(racine) if mots[k].gouverneur == racine and mots[k].relation in ("nsubj", "nsubjpass")
                  and mots[k].categorie == "PROPN"), None)
    if sujet is None:
        return []
    k = sujet + 1
    while k < racine and mots[k].categorie == "PROPN" and mots[k].gouverneur == sujet:
        k += 1
    if correction_active("annees_designation"):
        # « Oda of Metz (ca. 910 – 10 April 963) », « Asin of Baekje (died 405) » : la désignation « of X » du sujet est sautée aussi
        while k + 1 < racine and mots[k].base == "of" and mots[k].gouverneur == sujet and mots[k + 1].categorie == "PROPN":
            k += 2
    annees: list[int] = []
    fin = min(racine, k + 6)
    while k < fin:
        m = mots[k]
        # un mois voisin dit que le nombre est un jour (« 3 August 979 ») — sauf si ce mois appartient déjà à une date lue sans ce nombre
        # (« Ma Xisheng (899 – August 15, 932) » : « August 15, 932 » est la mort, 899 la naissance)
        voisin_mois = any(0 <= j < len(mots) and mots[j].base.lower() in MOIS and not (correction_active("annees_designation") and j in pris)
                          for j in (k - 1, k + 1))
        if k not in pris and m.categorie == "NUM" and est_annee_ancienne(m.base, 1) and not voisin_mois:
            annees.append(k)
        elif not (k in pris or m.base.lower() in MARQUES_D_ANNEE
                  or (correction_active("annees_designation") and m.base.lower() in ("after", "before"))):   # « (770 – after 823) »
            break
        k += 1
    return annees if 1 <= len(annees) <= 2 else []


VERBES_DE_LA_MORT_DATEE = frozenset({"die", "kill", "murder", "execute", "assassinate", "slay"})
MARQUES_AVANT_L_ANNEE = frozenset({"in", "c.", "c", "ca.", "ca", "circa", "before", "after", "around", "about"})


def annees_anciennes_de_la_mort(mots: list[Mot], pris: set[int]) -> list[int]:
    """Les nombres de 1 à 999 qui suivent un verbe de mort ou la marque « d. » : « Wang Tingcou (… ; died 834) », « Æthelweard (… ; d. c.
    998) », « He was killed in 802 at the Battle of Kempsford », « (died before 953) ».

    À quoi ça sert : la date de mort sous l'an 1000 n'était lue que dans la parenthèse « (37 – 100) » (`annees_anciennes_apres_le_sujet`) ;
    « died 834 » laissait le nombre seul, et la mort n'était pas dans la base (la sous-cause « la date n'est pas dans la base » du banc).
    Exemple : [wang tingcou, died(VERB), 834(NUM), …] → [2] ; « He died at 80 » → [] (« at » n'introduit pas une année) ; « He killed 3
    soldiers » → [] (le nombre compte un nom).
    Ce qu'elle fait : après un verbe de `VERBES_DE_LA_MORT_DATEE` (ou « d. »), on saute au plus deux marques (`MARQUES_AVANT_L_ANNEE`) ;
    le nombre suivant, de 1 à 999, non pris, qui ne compte pas un nom (pas suivi d'un nom commun), est une année ; un nombre précédé de
    « r. » (le règne : « (r. 405–420) ») n'en est jamais une.
    """
    sortie: list[int] = []
    for v, m in enumerate(mots):
        if not ((m.categorie == "VERB" and m.base in VERBES_DE_LA_MORT_DATEE) or m.base in ("d.", "d")):
            continue
        k, sauts = v + 1, 0
        while k < len(mots) and sauts < 2 and mots[k].base.lower() in MARQUES_AVANT_L_ANNEE:
            k, sauts = k + 1, sauts + 1
        if k >= len(mots) or k in pris or mots[k].categorie != "NUM" or not est_annee_ancienne(mots[k].base, 1):
            continue
        if k + 1 < len(mots) and mots[k + 1].categorie == "NOUN" or any(mots[j].base == "r." for j in range(max(0, v - 2), v)):
            continue
        sortie.append(k)
    return sortie


def base_date(annee: int, mois: int = 0, jour: int = 0) -> str:
    """La forme d'une date dans la phrase : « d:1899-12-06 », « d:1980-06-00 », « d:1994-00-00 »."""
    return f"{PREFIXE_DATE}{annee:04d}-{mois:02d}-{jour:02d}"


def valeur_de_date(base: str) -> str:
    """Le nombre AAAAMMJJ d'une date, pour takalaya : « d:1899-12-06 » → « 18991206 »."""
    return base[len(PREFIXE_DATE):].replace("-", "")


FORME_DATE = re.compile(r"d:\d{4}-\d{2}-\d{2}")   # la forme de `base_date`, et rien d'autre


def est_date(base: str) -> bool:
    """« d:1899-12-06 » est une date ; « d:ream » (le groupe D:Ream, en minuscules) n'en est pas une : le préfixe seul envoyait « ream »
    à takalaya comme nombre et arrêtait l'ingestion de 2wiki-tout (27 octobre 2026)."""
    return FORME_DATE.fullmatch(base) is not None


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
    if not annee and correction_active("annees"):
        # les années sous 1000 (« 3 August 979 », « August 15, 932 ») : avec un mois, le nombre de 32 à 999, ou le second nombre après le
        # jour — comme `detecter_dates` les lit dans la phrase ; un nombre seul (« 669 ») reste un nombre ici (`supervision_distante`
        # compte sur « 851 » → rien), même si la phrase « Pope Gregory II( 669 – … » en fait une date
        nombres = [m for m in mots if _entier(m) is not None]
        if mois and len(nombres) == 1 and est_annee_ancienne(nombres[0], 32):
            annee, jour = int(nombres[0]), 0
        elif mois and len(nombres) == 2 and est_jour(nombres[0]) and est_annee_ancienne(nombres[1], 1):
            annee, jour = int(nombres[1]), int(nombres[0])
    if not annee or (len(mots) > 3 and not mois):
        return None
    return base_date(annee, mois, jour)


_MOIS_LONGS = "january|february|march|april|may|june|july|august|september|october|november|december"
_COLLE_TIRET = re.compile(r"^[-–—]+(\d{1,4})$|^(\d{1,4})[-–—]+$")
_COLLE_INTERVALLE = re.compile(r"^(\d{1,4})[-–—](\d{1,4})$")
_COLLE_ANNEE_MOIS = re.compile(rf"^(\d{{3,4}})({_MOIS_LONGS})$")
_COLLE_MOIS_NOMBRE = re.compile(rf"^({_MOIS_LONGS})(\d{{1,4}})$")
_COLLE_ANNEE_JOUR = re.compile(r"^(1\d{3}|20\d{2})(\d{1,2})$")


def reparer_nombres_colles(mots: list[Mot]) -> list[Mot]:
    """Les nombres que l'analyse a collés à un tiret, à un mois ou à un autre nombre redeviennent des mots séparés.

    À quoi ça sert : le texte de 2Wiki perd souvent l'espace autour du tiret (« Florestano Vancini (Ferrara, 24 August 1926- Rome, 18
    September 2008) », « George Sidney (October 4, 1916May 5, 2002) », « Empress Matilda (c. 7 February 1102 – 10 September 1167) » lu
    « 110210 »), et spaCy fait un seul mot de « 1926- », « 1916may », « 110210 », « 1914–2001 » : aucune date n'était reconnue. Compté sur
    les 54 957 contextes de 2Wiki (26 octobre 2026) : 2 832 intervalles « 1914–2001 », 1 720 nombres au tiret collé, 354 « année+jour »
    devant un mois, 51 « année+mois ».
    Exemple : [george sidney, october, 4, 1916may(appos→1), 5, 2002] → [george sidney, october, 4, 1916, may(appos→1), 5, 2002] ;
    « 1914–2001 » → [1914, 2001] ; « 1652–59 » → [1652, 1659] (le siècle de la première année complète la seconde).
    Ce qu'elle fait : chaque mot qui correspond à un motif est remplacé par ses morceaux ; le premier garde la relation et le gouverneur,
    les suivants dépendent du premier (`appos`) ; les gouverneurs de toute la liste sont renumérotés.
    """
    remplacements: dict[int, list[tuple[str, str]]] = {}   # position → [(base, catégorie), …]
    for k, m in enumerate(mots):
        f = m.forme.lower() if m.forme else m.base.lower()
        if m.categorie not in ("NUM", "PROPN", "NOUN", "X", "SYM", "ADJ"):
            continue
        r = _COLLE_TIRET.match(f)
        if r:
            remplacements[k] = [(r.group(1) or r.group(2), "NUM")]
            continue
        r = _COLLE_INTERVALLE.match(f)
        if r:
            a, b = r.group(1), r.group(2)
            if len(a) == 4 and len(b) <= 2 and int(b) > int(a) % 100:
                b = a[:4 - len(b)] + b                      # « 1652–59 » : 1659
            remplacements[k] = [(a, "NUM"), (str(int(b)), "NUM")]
            continue
        r = _COLLE_ANNEE_MOIS.match(f)
        if r:
            remplacements[k] = [(r.group(1), "NUM"), (r.group(2), "PROPN")]
            continue
        r = _COLLE_MOIS_NOMBRE.match(f)
        if r:
            remplacements[k] = [(r.group(1), "PROPN"), (r.group(2), "NUM")]
            continue
        r = _COLLE_ANNEE_JOUR.match(f)
        if r and k + 1 < len(mots) and mots[k + 1].base.lower() in MOIS and est_jour(r.group(2)):
            remplacements[k] = [(r.group(1), "NUM"), (str(int(r.group(2))), "NUM")]
    if not remplacements:
        return mots
    nouvelle_position: dict[int, int] = {}
    n = 0
    for k in range(len(mots)):
        nouvelle_position[k] = n
        n += len(remplacements.get(k, [None]))
    sortie: list[Mot] = []
    for k, m in enumerate(mots):
        g = nouvelle_position.get(m.gouverneur, -1) if m.gouverneur >= 0 else -1
        morceaux = remplacements.get(k)
        if morceaux is None:
            sortie.append(Mot(forme=m.forme, base=m.base, categorie=m.categorie, relation=m.relation, gouverneur=g, traits=m.traits,
                              prefixe=m.prefixe))
            continue
        for rang, (base, categorie) in enumerate(morceaux):
            sortie.append(Mot(forme=base, base=base, categorie=categorie, relation=m.relation if rang == 0 else "appos",
                              gouverneur=g if rang == 0 else nouvelle_position[k], traits="", prefixe=m.prefixe if rang == 0 else ""))
    return sortie


def detecter_dates(mots: list[Mot]) -> list[Mot]:
    """Les dates de la phrase deviennent un seul mot chacune, catégorie NOUN (une notion pour l'extracteur), base « d:… ».

    Exemple : [may(PROPN, appos→dawley), 13(NUM), 1877(NUM), march(PROPN), 30, 1949] → [d:1877-05-13 (appos→dawley), d:1949-03-30].
    Ce qu'elle fait : pour chaque mot « mois » : ses nombres voisins (dépendants `nummod`, ou adjacents à gauche / droite) donnent le
    jour et l'année ; sans année, pas de date. Puis chaque nombre de quatre chiffres resté seul (1000–2100) est une année. Les mots
    absorbés disparaissent, les gouverneurs sont renumérotés (le mot-date garde la relation et le gouverneur du mois, ou de l'année).
    """
    if correction_active("colles"):
        mots = reparer_nombres_colles(mots)
    n = len(mots)
    pris: set[int] = set()
    dates: dict[int, str] = {}  # position de la tête → base
    for i, m in enumerate(mots):
        if m.base not in MOIS or m.categorie not in ("PROPN", "NOUN"):
            continue
        def num(k: int) -> str | None:
            return mots[k].base if 0 <= k < n and mots[k].categorie == "NUM" and k not in pris else None
        jour = annee = 0
        pris_ici = []
        # L'année est toujours À DROITE du mois, le jour juste à gauche (« 7 April 1903 ») ou juste à droite (« April 7, 1903 »). Les deux
        # formes se lisent par les deux voisins de droite : si le premier est une année, le jour est à gauche ; si le premier est un jour et
        # le second une année, les deux sont à droite. Sans cette règle, « (1936 – December 30, 2015) » donnait « d:1936-12-30 » (l'année
        # de naissance, voisine de gauche, prise pour celle de la mort) et « 7 April 1903 – 11 August 1980 » donnait « d:1903-04-11 ».
        d1, d2, g1 = num(i + 1), num(i + 2), num(i - 1)
        anciennes = correction_active("annees")
        if d1 is not None and est_annee(d1):
            annee, pris_ici = int(d1), [i + 1]
            if g1 is not None and est_jour(g1):
                jour, pris_ici = int(g1), pris_ici + [i - 1]
        elif d1 is not None and est_jour(d1) and d2 is not None and (est_annee(d2) or anciennes and est_annee_ancienne(d2, 1)):
            # « August 15, 932 », « June 3, 20 BC » : après « mois jour », le nombre est l'année même sous 1000
            jour, annee, pris_ici = int(d1), int(d2), [i + 1, i + 2]
        elif anciennes and d1 is not None and est_annee_ancienne(d1, 32):
            # « 3 August 979 », « June 218 » : un nombre de 32 à 999 juste après le mois ne peut pas être un jour
            annee, pris_ici = int(d1), [i + 1]
            if g1 is not None and est_jour(g1):
                jour, pris_ici = int(g1), pris_ici + [i - 1]
        else:
            # « May 1877 » accroché autrement : l'année parmi les nombres que l'analyse rattache au mois, à sa droite
            enfants = [k for k, x in enumerate(mots) if x.gouverneur == i and x.categorie == "NUM" and k > i and k not in pris]
            for k in enfants:
                if est_annee(mots[k].base) and not annee:
                    annee, pris_ici = int(mots[k].base), pris_ici + [k]
                elif est_jour(mots[k].base) and not jour:
                    jour, pris_ici = int(mots[k].base), pris_ici + [k]
            if annee and not jour and g1 is not None and est_jour(g1):
                jour, pris_ici = int(g1), pris_ici + [i - 1]
        if not annee:
            continue
        dates[i] = base_date(annee, MOIS[m.base], jour)
        pris.update(pris_ici)
        pris.add(i)
    for i, m in enumerate(mots):
        if i not in pris and m.categorie == "NUM" and est_annee(m.base):
            dates[i] = base_date(int(m.base))
            pris.add(i)
    if correction_active("annees"):
        for i in annees_anciennes_apres_le_sujet(mots, pris):
            dates[i] = base_date(int(mots[i].base))
            pris.add(i)
    if correction_active("annees_mort"):
        for i in annees_anciennes_de_la_mort(mots, pris):
            dates[i] = base_date(int(mots[i].base))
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
VERBES_QUI_NOMMENT = {"know", "name", "christen", "call", "baptize"}                # « better known as X » : X est un nom, pas un lieu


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
    # le sujet de la racine — ou celui de « born » quand l'analyse en fait une proposition sujet (« Willi Forst (born Wilhelm Anton Frohs; …) was »)
    tetes = {racine} | {i for i, m in enumerate(mots) if m.gouverneur == racine and m.base == "bear" and m.categorie == "VERB" and i < racine}
    sujet = next((i for i, m in enumerate(mots) if m.gouverneur in tetes and m.relation in ("nsubj", "nsubjpass")), None)
    if sujet is None or sujet >= racine or mots[sujet].categorie != "PROPN" or racine - sujet > 17:
        return None
    fenetre = list(range(sujet + 1, racine))
    if any(mots[k].categorie == "VERB" and mots[k].base not in VERBES_PARENTHESE for k in fenetre):
        return None
    dates = [k for k in fenetre if est_date(mots[k].base)]
    dates = [k for k in dates if not (k - 2 in dates and mots[k - 1].base == "or")]   # « January 25, 1881 or 1884 » : une variante, pas une date
    if not dates:
        return None
    naissance: int | None = None
    mort: int | None = None
    if len(dates) >= 2:
        naissance, mort = dates[0], dates[1]
    else:
        avant = {mots[k].base for k in fenetre if k < dates[0] and mots[k].categorie == "VERB"}
        # « Ermengarde of Tours (d. 20 March 851) », « Anastasia of Serbia (d. 22 June 1200) » : l'abréviation vaut le verbe (983 dates dont
        # le porteur était « d. » sur 2wiki-contextes, 26 octobre 2026)
        marques = {mots[k].base.lower() for k in fenetre if k < dates[0]} if correction_active("marques") else set()
        if "bear" in avant or marques & {"b.", "b", "born"}:
            naissance = dates[0]
        elif "die" in avant or marques & {"d.", "d", "died"}:
            mort = dates[0]
        else:
            return None
    nom_de_naissance = None
    premiere = dates[0]
    if "bear" in {mots[k].base for k in fenetre if k < premiere}:
        nom_de_naissance = next((k for k in fenetre if k < premiere and mots[k].categorie == "PROPN"
                                 and any(mots[j].base == "bear" for j in fenetre if j < k)), None)
        if nom_de_naissance is not None and not _est_un_nom_de_personne(mots[nom_de_naissance].base):
            nom_de_naissance = None   # « (born Sinoia, Rhodesia, 11 December 1940) », « (Dresden, …) » : ce qui suit « born » est le lieu, pas un nom
    lieux_naissance = [k for k in fenetre if naissance is not None and k > naissance and (mort is None or k < mort)
                       and mots[k].categorie == "PROPN"]
    lieux_mort = [k for k in fenetre if mort is not None and k > mort and mots[k].categorie == "PROPN"]
    # « (28 August 1921 – 21 November 2007), better known as Fernando Fernán Gómez » : après un verbe qui nomme (« known as », « called »),
    # les noms propres sont d'autres noms du sujet, pas des lieux (411 « lieu_mort » réflexifs et « madame pasca →lieu_mort→ alix marie
    # pasquier » sur 2wiki-contextes, 26 octobre 2026) : la fenêtre des lieux s'arrête au premier verbe qui nomme
    nommant = next((k for k in fenetre if k > dates[0] and mots[k].categorie == "VERB" and mots[k].base in VERBES_QUI_NOMMENT), None)
    if nommant is not None and correction_active("nommant"):
        lieux_naissance = [k for k in lieux_naissance if k < nommant]
        lieux_mort = [k for k in lieux_mort if k < nommant]
    # « Alfonso Rumazo González (Latacunga, 1903 – Caracas, 2002) », « (…; Vienna, 20 March 1901 – Salzburg, 22 October 1987) » : un lieu
    # juste devant la date de naissance est le lieu de naissance, et alors le lieu entre les deux dates est celui de la mort (avant, il
    # devenait un second lieu de naissance : « rumazo gonzález →lieu_naissance→ caracas », 12 des 21 vrais faux de place of birth de
    # l'audit 2 venaient de là ou de la règle des lieux, 26 octobre 2026)
    k = (naissance if naissance is not None else -1) - 1
    # la forme symétrique seulement, « (Lieu, date – Lieu, date) » : un nom propre devant chacune des deux dates, sans mot commun avec le sujet
    # ni nom de mois (sans cette condition : +15 faux au banc, « dorothy stafford →lieu_naissance→ lady stafford », « … →lieu_naissance→ october »)
    symetrique = mort is not None and mots[mort - 1].categorie == "PROPN" and mort - 1 > naissance if naissance is not None else False
    if symetrique and not (set(mots[k].base.split(" ")) & set(mots[sujet].base.split(" "))) and mots[k].base not in MOIS \
            and correction_active("lieu_avant_date") and k > sujet and mots[k].categorie == "PROPN" and k != nom_de_naissance \
            and not any(mots[j].categorie == "VERB" and mots[j].base in VERBES_QUI_NOMMENT for j in range(sujet + 1, k)) \
            and not any(mots[j].base == "bear" for j in range(sujet + 1, k)):
        lieux_mort = sorted(set(lieux_mort) | {j for j in lieux_naissance})
        lieux_naissance = [k]
        if mort is None:
            lieux_mort = []
    return sujet, naissance, mort, lieux_naissance, lieux_mort, nom_de_naissance


def _est_un_nom_de_personne(base: str) -> bool:
    """Un nom de naissance plausible : deux mots au moins (« Kornél Lajos Weisz »), pas un lieu connu (« sinoia rhodesia »), pas un mois
    (« noordwolde october » : la parenthèse « (Noordwolde, October 1845 – …) » où le mois a perdu son nombre). « dresden » seul n'en est pas un."""
    from ingestion.entites import MOIS_ANGLAIS
    morceaux = base.split(" ")
    return len(morceaux) >= 2 and not _est_un_lieu(base) and not any(m in MOIS_ANGLAIS for m in morceaux)


def _est_un_lieu(base: str) -> bool:
    """« sinoia rhodesia », « weston super mare somerset » : la chaîne finit par un pays ou une région connue de `regles/lieux.py` (import
    tardif : lieux.py importe ce module)."""
    from ingestion.regles.lieux import LIEUX_CONNUS, decouper_chaine
    maillons = decouper_chaine(base)
    return bool(maillons) and (maillons[-1] in LIEUX_CONNUS or len(maillons) > 1)


MOTS_DE_TITRE_OU_DE_LANGUE = frozenset({"prince", "princess", "king", "queen", "emperor", "empress", "duke", "duchess", "crown", "sanskrit",
                                        "latin", "greek", "chinese", "arabic", "persian", "hebrew", "nickname"})
MOTS_QUI_ANNONCENT_UN_NOM = frozenset({"formally", "name", "courtesy name", "nickname", "called", "known", "styled", "titled"})


def _pas_un_lieu_de_parenthese(mots: list[Mot], k: int) -> bool:
    """Un nom de la parenthèse qui n'est pas un lieu : un titre ou un nom de langue dans sa base (« crown prince yin »), ou un nom annoncé
    par « formally », « courtesy name », « nickname » (le mot d'avant, ou un dépendant)."""
    if any(w in MOTS_DE_TITRE_OU_DE_LANGUE for w in mots[k].base.split(" ")):
        return True
    voisins = [k - 1] + [i for i, m in enumerate(mots) if m.gouverneur == k]
    return any(0 <= i < len(mots) and mots[i].base in MOTS_QUI_ANNONCENT_UN_NOM for i in voisins)


def liens_de_la_parenthese(mots: list[Mot]) -> list[tuple[str, str, str]]:
    """Les liens (porteur, rôle, cible) que la parenthèse du sujet apporte en plus des dates : lieux de naissance et de mort, nom de
    naissance.

    Exemple : sur « Michael Doeberl( 15 January 1861, Waldsassen – 24 March 1928, Partenkirchen) was … » :
    [("michael doeberl", "lieu_naissance", "waldsassen"), ("michael doeberl", "lieu_mort", "partenkirchen")] ; sur « Cornel Wilde( born
    Kornél Lajos Weisz; October 13, 1912 – …) » : [("cornel wilde", "alias", "kornél lajos weisz")].
    """
    paren = parenthese_du_sujet(mots)
    if paren is None:
        # « Mapy Cortés (born María del Pilar Cordero) was … » : pas de date, mais un nom de naissance après « born »
        racine = next((i for i, m in enumerate(mots) if m.gouverneur == -1), None)
        if racine is None:
            return []
        # le sujet de la racine — ou celui de « born » quand l'analyse en fait une proposition sujet (« Mapy Cortés (born …) was » : « born » csubj)
        tetes = {racine} | {i for i, m in enumerate(mots) if m.gouverneur == racine and m.base == "bear" and m.categorie == "VERB"}
        sujet = next((i for i, m in enumerate(mots) if m.gouverneur in tetes and m.relation in ("nsubj", "nsubjpass")), None)
        if sujet is None or sujet >= racine or mots[sujet].categorie != "PROPN" or racine - sujet > 8:
            return []
        fenetre = list(range(sujet + 1, racine))
        if any(est_date(mots[k].base) for k in fenetre) or any(mots[k].categorie == "VERB" and mots[k].base != "bear" for k in fenetre):
            return []
        b = next((k for k in fenetre if mots[k].base == "bear" and mots[k].categorie == "VERB"), None)
        nom = next((k for k in fenetre if b is not None and k > b and mots[k].categorie == "PROPN"), None)
        if nom is None or mots[nom].base == mots[sujet].base or not _est_un_nom_de_personne(mots[nom].base):
            return []
        return [(mots[sujet].base, ROLE_ALIAS, mots[nom].base)]
    sujet, _, _, lieux_naissance, lieux_mort, nom = paren
    porteur = mots[sujet].base
    if correction_active("annees_designation"):
        # « Li Jiancheng (589 – July 2, 626, formally Crown Prince Yin …, nickname Pishamen (Sanskrit: …)) » : depuis que 589 est une date,
        # la parenthèse a deux dates, et le nom propre qui suit la mort était pris pour son lieu
        lieux_naissance = [k for k in lieux_naissance if not _pas_un_lieu_de_parenthese(mots, k)]
        lieux_mort = [k for k in lieux_mort if not _pas_un_lieu_de_parenthese(mots, k)]
    sortie = [(porteur, ROLE_LIEU_NAISSANCE, mots[k].base) for k in lieux_naissance]
    sortie += [(porteur, ROLE_LIEU_MORT, mots[k].base) for k in lieux_mort]
    if nom is not None and mots[nom].base != porteur:
        sortie.append((porteur, ROLE_ALIAS, mots[nom].base))
    return sortie


def _designe_une_oeuvre(mots: list[Mot], g: int) -> bool:
    """Le nom `g` désigne-t-il une œuvre ? Vrai si un mot d'`OEUVRES` est dans sa base (« bollywood drama film », « silent film star »)
    ou dans la base d'un de ses modifieurs (« soviet drama film adaptation » : « adaptation » porte l'épithète fusionnée « soviet drama film »).

    Exemple : « Gutta-percha Boy is a 1957 Soviet drama film adaptation of the novel » → vrai pour « adaptation » ; « He is a 1957
    graduate » → faux ; « an English film director » → faux (la tête est une personne : `PERSONNES_DU_CINEMA`). Sans ce passage par tous les mots, seul le dernier mot du groupe comptait (la tête anglaise), et « The Kid Brother is
    a 1927 American classic comedy silent film starring Harold Lloyd » n'avait pas d'année : l'analyse avait pris « starring » pour un nom.
    """
    if mots[g].categorie != "NOUN" or mots[g].base.split(" ")[-1] in PERSONNES_DU_CINEMA:
        return False   # « english film director » : une personne
    if any(w in OEUVRES for w in mots[g].base.split(" ")):
        return True
    return any(m.gouverneur == g and m.relation in ("amod", "compound", "nmod") and any(w in OEUVRES for w in m.base.split(" "))
               for m in mots)


def _oeuvre_en_attribut(mots: list[Mot], copule: int) -> bool:
    """La copule `copule` a-t-elle pour attribut une œuvre (« is a … film ») ? Pour « Mörderwerk( 1999) is Melotron's first album »."""
    return any(m.gouverneur == copule and m.relation == "attr" and _designe_une_oeuvre(mots, k) for k, m in enumerate(mots))


def _sujet(mots: list[Mot], verbe: int) -> int | None:
    """Le sujet d'un verbe : son nsubj / nsubjpass, sinon le nom qu'il qualifie (relative `acl` / `relcl`)."""
    for k, m in enumerate(mots):
        if m.gouverneur == verbe and m.relation in ("nsubj", "nsubjpass") and m.est_notion():
            return k
    if mots[verbe].relation in ("acl", "relcl", "appos") and mots[verbe].gouverneur >= 0 and mots[mots[verbe].gouverneur].est_notion():
        return mots[verbe].gouverneur
    return None


def _nom_d_etablissement(base: str) -> bool:
    """« edinburgh college of art », « university of bergen » : un nom d'établissement fusionné (`entites.fusionner_noms_au_de`), qui ne naît ni
    ne meurt."""
    from ingestion.entites import TETES_A_COMPLEMENT
    morceaux = base.split(" ")
    return any(w in TETES_A_COMPLEMENT and i + 1 < len(morceaux) and morceaux[i + 1] == "of" for i, w in enumerate(morceaux))


def _oeuvre_datee(mots: list[Mot], i: int) -> int | None:
    """Le sujet (nom propre) d'une copule dont l'attribut est une œuvre, quand la date `i` est son année écrite
    par « from » ou « of » : la date pend à la copule elle-même (« is a Portuguese film comedy from 1943 »), ou à une œuvre complément
    (« of ») de l'attribut (« is the title of an Austrian film of 1935 »). Rend la position du sujet, ou `None`. Témoin :
    `CORTEX_SANS_CORRECTION=publication_oeuvre`."""
    if not correction_active("publication_oeuvre"):
        return None
    prep = mots[i].gouverneur
    if mots[i].relation != "pobj" or not (0 <= prep < len(mots)) or mots[prep].base not in ("from", "of"):
        return None
    tete = mots[prep].gouverneur
    if not (0 <= tete < len(mots)):
        return None
    copule = None
    if mots[tete].base == "be" and mots[tete].categorie in ("AUX", "VERB") and _oeuvre_en_attribut(mots, tete):
        copule = tete
    elif _designe_une_oeuvre(mots, tete) and mots[tete].relation == "pobj":
        p2 = mots[tete].gouverneur
        attr = mots[p2].gouverneur if 0 <= p2 < len(mots) and mots[p2].base == "of" else -1
        if 0 <= attr < len(mots) and mots[attr].relation == "attr" and 0 <= mots[attr].gouverneur < len(mots):
            copule = mots[attr].gouverneur
    if copule is None:
        return None
    sujet = next((k for k, m in enumerate(mots) if m.gouverneur == copule and m.relation in ("nsubj", "nsubjpass")), None)
    return sujet if sujet is not None and mots[sujet].categorie == "PROPN" else None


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
    Une seule naissance et une seule mort par personne dans un même document : « (March 25, 1926 – April 9, 1996) » puis « died … on April
    8, 1996 » donnait deux dates de mort à compte 1, et le répondeur lisait l'une ou l'autre ; la parenthèse biographique (règles 0 et 1)
    l'emporte sur le verbe (règle 2), et à règle égale la première date trouvée.
    """
    sortie: list[tuple[str, str, str]] = []
    positions = [i for i, m in enumerate(mots) if est_date(m.base)]
    # « (January 25, 1881 or 1884 — January 12, 1960) » : la date après « or » est une variante de la précédente, pas une seconde date
    variantes = {b for a, b in zip(positions, positions[1:]) if b - a == 2 and mots[b - 1].base == "or"}
    positions = [i for i in positions if i not in variantes]
    attribuees: set[int] = set(variantes)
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
        if porteur is not None and correction_active("noms_au_de") and _nom_d_etablissement(mots[porteur].base):
            continue   # « trained as an architect at Edinburgh College of Art (1963–67) » : les années d'études, pas une vie
        if porteur is not None and mots[porteur].categorie == "PROPN" and porteur_b in (porteur, a) \
                and mots[a].relation in ("appos", "npadvmod", "nummod", "dep", "parataxis", "conj"):
            sortie += [(mots[a].base, ROLE_NAISSANCE, mots[porteur].base), (mots[b].base, ROLE_MORT, mots[porteur].base)]
            attribuees.update((a, b))
    for i in positions:
        if i in attribuees:
            continue
        # 1c. « O Costa do Castelo is a Portuguese film comedy from 1943 » (la date pend à la copule, qui n'est pas une notion), « … is the
        # title of an Austrian film of 1935 » (la date pend à l'œuvre complément de l'attribut) : l'année de l'œuvre sujet de la copule
        # (`publication_oeuvre`, PLAN §8.15)
        porteur_oeuvre = _oeuvre_datee(mots, i)
        if porteur_oeuvre is not None:
            sortie.append((mots[i].base, ROLE_PUBLICATION, mots[porteur_oeuvre].base))
            continue
        g = _remonter(mots, i)
        if g is None:
            continue
        # 1b. « Mörderwerk( 1999) is Melotron's first album », « Canadian Mounties vs Atomic Invaders( 1953) is a Republic Movie serial » :
        # une seule date accrochée au sujet nom propre d'une copule dont l'attribut est une œuvre, c'est l'année de l'œuvre
        if mots[g].categorie == "PROPN" and mots[i].relation in ("appos", "nummod", "npadvmod", "dep", "parataxis") \
                and mots[g].relation in ("nsubj", "nsubjpass") and mots[g].gouverneur >= 0 and _oeuvre_en_attribut(mots, mots[g].gouverneur):
            sortie.append((mots[i].base, ROLE_PUBLICATION, mots[g].base))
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
            if correction_active("publication_oeuvre") and any(m.gouverneur == g and m.relation == "dobj" for m in mots):
                sujet = None   # « Charles issued a new Church Order » : le sujet publie, l'objet est publié (PLAN §8.15)
            if correction_active("publication_oeuvre"):
                # « … a Swedish black comedy film which was released … on 26 November 1999 » : la relative a pour antécédent le nom
                # commun attribut (« film ») — l'œuvre est le sujet de la copule. Essayé et retiré : le verbe coordonné sans sujet prenant
                # celui du verbe dont il dépend (« It was partly filmed …, however released … ») ; sur 40 opérations nouvelles lues, 4 fausses
                # (« Jay-Z … founding … and subsequently released his debut album in 1996 » donnait l'année à Jay-Z)
                # « a Pakistani Urdu film directed by Mubasher Lucman which was released … » : la relative pend au réalisateur, complément
                # d'agent d'une participiale de l'œuvre attribut — l'œuvre, pas le réalisateur, est sortie
                if sujet is not None and mots[sujet].relation == "pobj" and mots[g].relation == "relcl":
                    agent = mots[sujet].gouverneur
                    participe = mots[agent].gouverneur if 0 <= agent < len(mots) and mots[agent].relation == "agent" else -1
                    if 0 <= participe < len(mots) and mots[participe].relation == "acl" and 0 <= mots[participe].gouverneur < len(mots):
                        sujet = mots[participe].gouverneur
                if sujet is not None and mots[sujet].categorie == "NOUN" and mots[sujet].relation == "attr" and _designe_une_oeuvre(mots, sujet):
                    sujet = _sujet(mots, mots[sujet].gouverneur) if mots[sujet].gouverneur >= 0 else sujet
            if sujet is not None:
                sortie.append((mots[i].base, ROLE_PUBLICATION, mots[sujet].base))
                continue
        # « a 1932 pre-Code adventure film » : le gouverneur peut être un groupe fusionné (« pre code adventure film ») ; un mot d'œuvre
        # dans le groupe ou dans ses modifieurs dit que c'est une œuvre (`_designe_une_oeuvre`) ; « a 1926 American silent film western » :
        # l'année modifie « film », composant de l'attribut « western » — on remonte à l'attribut
        if mots[g].relation in ("compound", "amod", "nmod") and mots[g].gouverneur >= 0 and mots[mots[g].gouverneur].relation in ("attr", "appos") \
                and _designe_une_oeuvre(mots, g):
            g = mots[g].gouverneur
        if mots[g].relation in ("attr", "appos") and (_designe_une_oeuvre(mots, g) or mots[g].categorie == "ADJ" and any(
                m.gouverneur == g and m.relation in ("compound", "amod", "nmod") and any(w in OEUVRES for w in m.base.split(" ")) for m in mots)):
            sujet = _sujet(mots, mots[g].gouverneur) if mots[g].gouverneur >= 0 else None
            if sujet is not None:
                sortie.append((mots[i].base, ROLE_PUBLICATION, mots[sujet].base))
                continue
        # 4. tout autre date : le temps de ce qu'elle date
        sortie.append((mots[i].base, ROLE_TEMPS, mots[g].base))
    return _une_seule_par_personne(sortie, len(attribuees))


def _une_seule_par_personne(sortie: list[tuple[str, str, str]], n_parenthese: int) -> list[tuple[str, str, str]]:
    """Garde une seule date de naissance et une seule de mort par porteur : les `n_parenthese` premiers triplets viennent de la parenthèse
    biographique et passent devant ; ensuite la première trouvée. Les autres rôles (publication, moment) ne sont pas touchés."""
    vues: set[tuple[str, str]] = set()
    garde: list[tuple[str, str, str]] = []
    for date, role, porteur in sortie:
        if role in (ROLE_NAISSANCE, ROLE_MORT):
            if (role, porteur) in vues:
                continue
            vues.add((role, porteur))
        garde.append((date, role, porteur))
    return garde
