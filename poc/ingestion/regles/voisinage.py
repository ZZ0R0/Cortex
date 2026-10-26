"""Le voisinage d'un nom dans l'arbre de la phrase : ce que les mots autour disent du fait qu'un lecteur appris propose (PLAN §8.10).

À quoi ça sert : les deux lecteurs appris (`regles/lecteur_appris.py` par phrase, `regles/lecteur_paragraphe.py` au niveau du paragraphe)
écrivent des faits que la phrase contredit. Sur la base canonique du 26 octobre 2026 (commit a1526b4), 2 495 faits de preuve du dev de 2Wiki
ont une valeur fausse sur le même sujet que la juste (banc strict : « écrit faux », ou valeur fausse au compte le plus haut) ; la provenance
de chaque opération (`ingestion_tracee.py`, diagnostic) en donne la majorité aux deux lecteurs. Les motifs que ce module reconnaît :

- **le parent d'un autre** : « Her parents were Bouchard V de Montmorency and Laurette, daughter of Baldwin IV, Count of Hainaut » — Baldwin
  IV est le père de Laurette (la mère), pas d'Alix ; le lecteur au paragraphe l'écrivait père d'Alix. Dans l'arbre : `baldwin iv` est l'objet
  de « of », qui dépend de « daughter », en apposition à `laurette`, un nom propre qui n'est pas le sujet (`parent_d_un_autre`) ;
- **une autre parenté** : « with older brother Barry and fraternal twin brother Maurice », « his third son, Aurangzeb » — le nom est accolé
  à un mot de parenté qui n'est pas père ou mère (`autre_parente`) ;
- **une autre fonction pour un réalisateur** : « directed by Lau Kar-wing and starring Yuen Biao and Eric Tsang » — le premier verbe ou nom de
  fonction à gauche du nom est « starring », pas « directed » (`autre_fonction_que_realiser`) ;
- **un lieu sans naissance ni mort** : « Among his best-known works … "An American in Paris" » — le lecteur au paragraphe lisait Paris lieu
  de mort de George Gershwin dans 13 questions ; aucune phrase où « Paris » est écrit ne parle de mort (`phrase_parle_de`).

Ce qu'il ne fait pas : décider seul. Chaque fonction rend un indice sur une position ; les règles des lecteurs refusent le fait quand toutes
les mentions de l'objet dans le paragraphe vont contre lui (`toutes_les_mentions`). Les positions sont celles des mots de l'ingestion
(après fusions et pronoms ramenés : la base d'un pronom du sujet est le nom du sujet).
"""

from __future__ import annotations

import re

from cortex.extraction import Mot

MOTS_VIDES_DU_NOM = frozenset({"the", "of", "and", "de", "von", "van", "da", "di", "la", "le", "du", "des", "del", "der", "den", "al"})
# « son of », « daughter of » : la filiation ; « Laurette, daughter of X » — X est le parent de Laurette
MOTS_DE_FILIATION = frozenset({"daughter", "son", "heiress", "child", "sons", "daughters", "children", "heir", "granddaughter", "grandson"})
# accolés à un nom, ils en font autre chose qu'un père ou une mère (« older brother Barry », « his uncle Prince Malunge »)
# (pas « wife », « husband » : « the son of John Paulet and his first wife, Elizabeth Willoughby » — la femme du père est la mère)
MOTS_D_AUTRE_PARENTE = frozenset({"brother", "sister", "half-brother", "half-sister", "uncle", "aunt", "nephew", "niece", "cousin", "grandson",
                                  "granddaughter", "grandfather", "grandmother", "successor", "predecessor", "stepson", "stepdaughter", "son",
                                  "daughter", "child", "sons", "daughters", "children", "tutor", "teacher", "pupil", "student", "friend",
                                  "brother-in-law", "son-in-law", "father-in-law", "mother-in-law", "sister-in-law", "daughter-in-law",
                                  "grandchild", "ancestor", "descendant"})
MOTS_DE_CONJOINT = frozenset({"wife", "husband", "spouse", "consort", "widow", "widower", "bride"})
# « <mot> of X » : X est un parent du sujet par un autre lien que père ou mère (« grandson of King Robert II », « sister of Hoël II », « wife
# of X ») ; pas « successor of », « heir of » : « the eldest son and successor of Moritz » — spaCy accroche « of » au dernier nom
PARENTES_PAR_OF = frozenset({"brother", "sister", "half-brother", "half-sister", "uncle", "aunt", "nephew", "niece", "cousin", "grandson",
                             "granddaughter", "grandchild", "grandfather", "grandmother", "stepson", "stepdaughter", "brother-in-law",
                             "son-in-law", "father-in-law", "mother-in-law", "sister-in-law", "daughter-in-law", "great-grandson",
                             "great-granddaughter", "great-grandfather", "wife", "husband", "widow", "widower", "consort"})
MOTS_DE_MARIAGE = MOTS_DE_CONJOINT | {"marry", "married", "marriage", "wed", "remarry"}
# le premier verbe ou nom de fonction à gauche d'un réalisateur proposé : « directed by X » oui ; « starring X », « produced by X »,
# « screenplay by X », « based on the novel by X » non
VERBES_DE_REALISATION = frozenset({"direct", "co-direct", "codirect", "helm", "make", "film", "shoot"})
MOTS_DE_REALISATION = frozenset({"director", "directed", "direction", "directorial", "filmmaker", "co-director"})
AUTRES_FONCTIONS = frozenset({"star", "co-star", "costar", "produce", "write", "base", "adapt", "compose", "feature", "play", "edit",
                              "distribute", "remake", "narrate", "photograph", "choreograph", "score", "screenplay", "script", "novel",
                              "story", "book", "music", "producer", "writer", "screenwriter", "author", "novelist", "cinematography",
                              "cinematographer", "editor", "composer", "actor", "actress", "starring", "cast", "voice", "lyric", "lyricist",
                              "playwright", "creator", "create", "present", "release", "co-write", "co-produce", "executive"})
# les métiers qui décrivent une personne (« actor Edwin August »), à la différence des rôles dans un film (« film star Martin Sheen »)
METIERS = frozenset({"actor", "actress", "producer", "writer", "screenwriter", "composer", "playwright", "novelist", "author", "editor",
                     "cinematographer", "lyricist", "creator", "comedian", "singer", "musician"})
MOTS_DE_MORT = frozenset({"die", "death", "dead", "kill", "murder", "execute", "assassinate", "perish", "drown", "suicide", "decease",
                          "behead", "hang", "slay", "succumb", "dying"})
MOTS_DE_NAISSANCE = frozenset({"bear", "born", "birth", "native", "birthplace"})
FENETRE_A_GAUCHE = 15   # mots lus à gauche d'un réalisateur proposé, au plus (« directed by A, B and C » : C est à 4 mots de « by »)


def normaliser(texte: str) -> str:
    """« Baldwin IV, Count of Hainaut » → « baldwin iv count of hainaut » (minuscules, ponctuation en espaces)."""
    return " ".join(re.sub(r"[^\w\s-]", " ", (texte or "").lower()).split())


def mots_pleins(texte: str) -> set[str]:
    """Les mots d'un nom sans les mots vides, les tirets comme des espaces : « alix de montmorency » → {alix, montmorency} ; « Liutgard von
    Holstein-Itzehoe » → {liutgard, holstein, itzehoe}."""
    return {m for m in normaliser(texte).replace("-", " ").split() if m not in MOTS_VIDES_DU_NOM}


def positions_du_nom(mots: list[Mot], nom: str) -> list[int]:
    """Les positions où le paragraphe écrit ce nom : un nom propre ou un nom commun dont la base partage ses mots pleins avec le nom (l'un
    contenu dans l'autre).

    Exemple : « baldwin iv count of hainaut » contre les mots de l'article « Alix de Montmorency » → [15] (`baldwin iv`, la fusion a laissé
    « count hainaut » à part) ; « Paris » → toutes les positions dont la base est « paris » ou « paris france ».
    """
    cible = mots_pleins(nom)
    if not cible:
        return []
    sortie = []
    for k, m in enumerate(mots):
        if m.categorie not in ("PROPN", "NOUN", "ADJ") or m.base.startswith("d:"):
            continue
        base = mots_pleins(m.base)
        if base and (base <= cible or cible <= base):
            sortie.append(k)
    return sortie


def phrase_de(mots: list[Mot], k: int) -> tuple[int, int]:
    """La phrase (début, fin) qui contient la position k, par `lecteur.phrases_recollees` (en cache sur la liste de mots)."""
    from ingestion.lecteur import phrases_recollees
    cle = id(mots)
    if _CACHE_PHRASES.get("cle") != cle or _CACHE_PHRASES.get("n") != len(mots):
        _CACHE_PHRASES.update(cle=cle, n=len(mots), plages=phrases_recollees(mots))
    for debut, fin in _CACHE_PHRASES["plages"]:
        if debut <= k < fin:
            return debut, fin
    return 0, len(mots)


_CACHE_PHRASES: dict = {}


def est_le_sujet(base: str, sujet: str) -> bool:
    """Le mot désigne-t-il le sujet du fait ? Oui si ses mots pleins sont ceux du sujet ou en sont une partie (« montmorency » pour
    « alix de montmorency », le pronom ramené dont la base est le sujet lui-même)."""
    b, s = mots_pleins(base), mots_pleins(sujet)
    return bool(b) and b <= s


def parent_d_un_autre(mots: list[Mot], o: int, sujet: str) -> bool:
    """Vrai si l'objet en position o est le parent d'une AUTRE personne que le sujet : « Laurette, daughter of Baldwin IV » (Baldwin IV,
    sujet Alix de Montmorency), « by his wife Cordula, daughter of Albert III », « Maud de Clare, eldest daughter of Thomas de Clare and
    Juliana FitzGerald » (les deux, sujet Robert de Clifford).

    Ce qu'elle fait : remonte les coordonnés (`conj`) jusqu'au premier ; s'il est l'objet (`pobj`) d'un « of » qui dépend d'un mot d'autre
    parenté (« grandson of King Robert II », « a nephew of grand vizier Fath-Ali Khan », « Agnes of Cornouaille, sister of Hoël II ») → vrai,
    quel que soit celui qu'il décrit ; s'il dépend d'un mot de filiation (`MOTS_DE_FILIATION`), regarde à quoi ce mot se rattache : en
    apposition (ou coordonné) à un nom propre qui n'est pas le sujet (`est_le_sujet`) et qui est nommé comme parent ou conjoint
    (`parent_ou_conjoint_nomme`) → vrai. « He was the son of X » (le mot de filiation est l'attribut de la copule) ou « Charles Grant, only son
    of X » (apposition au sujet) → faux.
    """
    k, vus = o, set()
    while 0 <= k < len(mots) and mots[k].relation == "conj" and k not in vus:
        vus.add(k)
        k = mots[k].gouverneur
    if not (0 <= k < len(mots)) or mots[k].relation != "pobj":
        return False
    p = mots[k].gouverneur
    if not (0 <= p < len(mots)) or mots[p].base != "of":
        return False
    f = mots[p].gouverneur
    if not (0 <= f < len(mots)):
        return False
    dernier = mots[f].base.split(" ")[-1]
    if dernier in PARENTES_PAR_OF:
        return True
    if dernier not in MOTS_DE_FILIATION:
        return False
    if mots[f].relation not in ("appos", "conj", "acl", "relcl"):
        return False
    h = mots[f].gouverneur
    # l'apposition précède le mot de filiation (« Laurette, daughter of ») ; « The daughter of Ozzy and Sharon Osbourne, she is known… » :
    # spaCy accroche « daughter » à Sharon, qui vient après — c'est l'autre parent, pas une personne décrite
    if not (0 <= h < f) or mots[h].categorie != "PROPN" or est_le_sujet(mots[h].base, sujet):
        return False
    return parent_ou_conjoint_nomme(mots, h)


def parent_ou_conjoint_nomme(mots: list[Mot], h: int) -> bool:
    """Le nom propre en position h est-il nommé comme parent ou conjoint de quelqu'un dans la phrase ? C'est la condition pour que « h,
    daughter of X » dise le grand-parent ou le beau-parent, et pas un autre nom du sujet (« He was born Tancrède Florestan Roger Louis
    Grimaldi, the second son of Prince Honoré IV » : le nom de naissance ; « Georg Ernst …, Lord of Wisch, son of Jobst » : un titre).

    Vrai quand h est : l'objet d'un « of » de filiation ou un de ses coordonnés (« son of Hugh I and Alice, daughter of Guy I ») ; l'attribut
    ou un coordonné après « parents » (« Her parents were Bouchard V and Laurette, daughter of Baldwin IV ») ; accolé à un mot de conjoint
    (« by his wife Cordula, daughter of Albert III ») ; l'objet de « marry » (« married Elizabeth, daughter of Edward Keet »)."""
    k, vus = h, set()
    while 0 <= k < len(mots) and mots[k].relation == "conj" and k not in vus:
        vus.add(k)
        k = mots[k].gouverneur
    if not (0 <= k < len(mots)):
        return False
    g = mots[k].gouverneur
    if mots[k].relation == "pobj" and 0 <= g < len(mots) and mots[g].base == "of":
        f = mots[g].gouverneur
        if 0 <= f < len(mots) and mots[f].base.split(" ")[-1] in MOTS_DE_FILIATION | {"parent", "parents"}:
            return True
    if mots[k].relation in ("attr", "appos") and 0 <= g < len(mots):
        sujets = [j for j, m in enumerate(mots) if m.gouverneur == g and m.relation in ("nsubj", "nsubjpass")]
        if any(mots[j].base.split(" ")[-1] in ("parent", "parents", "mother", "father") for j in sujets) \
                or mots[g].base in ("parent", "parents"):
            return True   # « Her parents were Bouchard V and Laurette, daughter of … », « His mother was Charlotte Louisa, daughter of … »
    if mots[k].relation == "dobj" and 0 <= g < len(mots) and mots[g].base in ("marry", "wed"):
        return True
    if mots[k].relation == "pobj" and 0 <= g < len(mots) and mots[g].base == "by":
        return True       # « the son of Sir Thomas Stanhope … by Margaret Port, the daughter of Sir John Port » : « by » nomme la mère
    voisins = [j for j, m in enumerate(mots) if m.gouverneur in (h, k) and m.relation in ("compound", "appos", "amod")]
    if mots[h].relation == "appos" and 0 <= mots[h].gouverneur < len(mots):
        voisins.append(mots[h].gouverneur)
    if 0 <= h - 1 and mots[h - 1].relation in ("compound", "appos"):
        voisins.append(h - 1)
    if any(mots[j].base.split(" ")[-1] in MOTS_DE_CONJOINT for j in voisins):
        return True
    # le texte à plat, dans la phrase, avant h (l'arbre se trompe sur les longues chaînes de titres) : un mot de mariage (« His first
    # marriage was to Elisabeth, the daughter of John … and Liutgard ») ; ou « son of » suivi seulement de noms, de titres et de « and »
    # jusqu'à h (« the second son of Robert de Clifford, 1st Baron de Clifford and Maud de Clare, eldest daughter of … »)
    debut, _ = phrase_de(mots, h)
    if any(mots[j].base in MOTS_DE_MARIAGE or mots[j].base.split(" ")[-1] in MOTS_DE_MARIAGE for j in range(debut, h)):
        return True
    j = h - 1
    while j > debut and (mots[j].categorie in ("PROPN", "CCONJ", "DET", "ADJ", "NUM") or mots[j].base == "of"
                         or mots[j].categorie == "NOUN" and mots[j].base.split(" ")[-1] not in MOTS_DE_FILIATION):
        if mots[j].base == "of" and mots[j - 1].base.split(" ")[-1] in MOTS_DE_FILIATION:
            return True
        j -= 1
    return False


def autre_parente(mots: list[Mot], o: int) -> str | None:
    """Le mot de parenté accolé à l'objet, quand ce n'est ni père ni mère : « older brother Barry » → « brother » ; « his third son,
    Aurangzeb » → « son » ; « daughter of X » → rien (la filiation passe par « of », c'est `parent_d_un_autre` qui en juge).

    Ce qu'elle fait : regarde les dépendants de l'objet en `compound` / `appos` / `amod`, son gouverneur s'il en est l'apposition, et le
    mot juste avant lui (en sautant déterminants, possessifs, adjectifs, nombres) ; rend le dernier mot de la base s'il est dans
    `MOTS_D_AUTRE_PARENTE`.
    """
    def parente(k: int) -> str | None:
        dernier = mots[k].base.split(" ")[-1] if mots[k].base else ""
        if any(m.gouverneur == k and m.base == "of" for m in mots):
            return None   # « the third son of Crown Prince Wilhelm and Duchess Cecilie » : spaCy met Cecilie en apposition à « son of »
        return dernier if dernier in MOTS_D_AUTRE_PARENTE else None
    for k, m in enumerate(mots):
        if m.gouverneur == o and m.relation in ("compound", "appos", "amod") and k < o and parente(k):
            return parente(k)
    if mots[o].relation == "appos" and 0 <= mots[o].gouverneur < len(mots) and parente(mots[o].gouverneur) \
            and mots[o].gouverneur < o:
        return parente(mots[o].gouverneur)
    if mots[o].relation == "attr" and 0 <= mots[o].gouverneur < len(mots):     # « His uncle was Bartolomeo Ruspoli »
        sujets = [k for k, m in enumerate(mots) if m.gouverneur == mots[o].gouverneur and m.relation == "nsubj"]
        for k in sujets:
            if parente(k):
                return parente(k)
    k = o - 1
    while k >= 0 and mots[k].categorie in ("DET", "ADJ", "NUM", "PRON") or (k >= 0 and mots[k].relation == "poss"):
        k -= 1
    if k >= 0 and mots[k].categorie == "NOUN" and parente(k) and not (k + 1 < len(mots) and mots[k + 1].base == "of"):
        return parente(k)
    return None


def autre_fonction_que_realiser(mots: list[Mot], o: int) -> str | None:
    """Pour un réalisateur proposé en position o : le premier verbe ou nom de fonction à sa gauche, dans sa phrase, quand ce n'est pas la
    réalisation. « directed by Lau Kar-wing and starring Yuen Biao » → pour Yuen Biao « star » ; « directed by David Butler and written by
    Sam Duncan » → pour Sam Duncan « write » ; pour David Butler rien. Le texte à plat plutôt que l'arbre : spaCy rattache souvent « starring
    X » au réalisateur par une coordination (« lau kar wing » conj « yuen biao »)."""
    debut, _ = phrase_de(mots, o)

    def fonction(k: int) -> str | None:
        """« realiser », le nom de l'autre fonction, ou rien."""
        m = mots[k]
        dernier = m.base.split(" ")[-1] if m.base else ""
        if m.categorie in ("VERB", "AUX") and m.base in VERBES_DE_REALISATION or m.base in MOTS_DE_REALISATION \
                or dernier in MOTS_DE_REALISATION and m.categorie in ("NOUN", "ADJ") \
                or dernier == "film" and k + 1 < len(mots) and mots[k + 1].base == "by":     # « a 2000 French film by Kamel Saleh »
            return "realiser"
        if m.categorie in ("VERB", "NOUN", "ADJ") and (m.base in AUTRES_FONCTIONS or dernier in AUTRES_FONCTIONS):
            return dernier if m.categorie != "VERB" else m.base
        return None

    # le réalisateur sujet de son verbe : « Ralph Graves wrote, directed and stars in this film » — le verbe ou un de ses coordonnés est
    # « direct » : c'est lui, quoi qu'il y ait à gauche (« produced and distributed by Warner Bros. »)
    if mots[o].relation in ("nsubj", "nsubjpass") and 0 <= mots[o].gouverneur < len(mots):
        v = mots[o].gouverneur
        verbes = {v} | {j for j, m in enumerate(mots) if m.gouverneur == v and m.relation == "conj"}
        if any(mots[j].base in VERBES_DE_REALISATION for j in verbes):
            return None
    # une relative qui dit la réalisation : « playwright Crane Wilbur, who also directed », « Brian Blessed (who also co-directed the film) »
    relatives = [j for j, m in enumerate(mots) if m.gouverneur == o and m.relation in ("relcl", "acl")]
    if any(fonction(j) == "realiser" or any(m.gouverneur == j and fonction(i) == "realiser" for i, m in enumerate(mots)) for j in relatives):
        return None
    for k in range(o - 1, max(debut, o - FENETRE_A_GAUCHE) - 1, -1):
        f = fonction(k)
        if f is None:
            continue
        if f == "realiser":
            return None
        # un métier accolé au nom le décrit, il ne dit pas son rôle dans ce film : « starring early film actor Edwin August », « comedian
        # and actor Patrick Huard » — on lit plus à gauche
        if mots[k].categorie == "NOUN" and f in METIERS and all(mots[i].categorie in ("ADJ", "NOUN", "DET", "PROPN") for i in range(k + 1, o)) and o - k <= 3:
            continue
        # la fonction ne porte sur l'objet que s'il la suit dans une liste de noms : « starring Yuen Biao and Eric Tsang » oui ; « produced
        # by Shanghai Animation Film Studio under the master animator Te Wei » non (« under » et un nom commun s'intercalent)
        if any(not (mots[i].categorie in ("PROPN", "DET", "ADJ", "NUM", "CCONJ") or mots[i].base in ("by", "&", "alongside", "opposite", "with")
                    or fonction(i) is not None or mots[i].categorie == "NOUN" and i > k + 1 and o - i <= 2) for i in range(k + 1, o)):
            return None
        # la grappe de fonctions coordonnées : « written, directed and starring X », « directed by and starring X », « produced, directed,
        # and written by X » — la réalisation y est, c'est lui
        j = k - 1
        while j >= max(debut, k - 8) and (fonction(j) is not None or mots[j].base in ("and", "or", "by", "co", "also", "&")):
            if fonction(j) == "realiser":
                return None
            j -= 1
        return f
    return None


def phrase_parle_de(mots: list[Mot], o: int, mots_cles: frozenset[str]) -> bool:
    """La phrase de la position o contient-elle un de ces mots (base ou dernier mot de la base) ? Pour la mort (`MOTS_DE_MORT`), la
    parenthèse biographique compte aussi (`lieu_de_la_parenthese`).

    Exemple : « Gershwin moved to Hollywood and composed numerous film scores » ne parle pas de mort ; « He died at his cottage Brownsbank,
    near Biggar » oui ; « José Juan Bigas Luna (Barcelona, 19 March 1946 – la Riera de Gaià, Catalonia, 5 April 2013) » oui pour la Riera de
    Gaià, non pour Barcelona (avant la date de naissance).
    """
    debut, fin = phrase_de(mots, o)
    for k in range(debut, fin):
        b = mots[k].base
        if b in mots_cles or b.split(" ")[-1] in mots_cles or (mots[k].forme or "").lower() in mots_cles:
            return True
    return mots_cles is MOTS_DE_MORT and lieu_de_la_parenthese(mots, o)


def _date_ou_annee(m: Mot) -> bool:
    """Une date lue (« d:1285-06-03 ») ou un nombre d'année que l'analyse n'a pas lu comme date (« 1226/30 »)."""
    return m.base.startswith("d:") or (m.categorie == "NUM" and re.match(r"\d{3,4}", m.forme or "") is not None)


def lieu_de_la_parenthese(mots: list[Mot], o: int) -> bool:
    """Le lieu en position o est-il celui de la mort dans la parenthèse biographique « (Lieu1, date1 – Lieu2, date2) » / « (date1 in Lieu1 –
    date2 in Lieu2) » des trois premières phrases (spaCy coupe souvent la parenthèse) ?

    Ce qu'elle fait : les dates (et années non lues, `_date_ou_annee`) des trois premières phrases, dans l'ordre ; le lieu est celui de la mort
    s'il touche (à trois mots au plus, avec seulement « in », « at », « near » ou des noms propres entre les deux) la date de mort. « Willem van Brederode (1226/30 in Santpoort – 3 June 1285 in Velsen) » : Velsen oui, Santpoort non ; « Daniel Tinayre (14
    September 1910 – 24 October 1994) was a French-born Argentine film director » : « argentine » non (« was » s'intercale).
    Plus précisément : la deuxième date du paragraphe (celle de la mort ; « "An American in Paris" (1928) » chez George Gershwin est la
    cinquième), dans une phrase qui ne dit pas « born ».
    """
    plages = _CACHE_PHRASES.get("plages") or []
    if not plages:
        phrase_de(mots, o)
        plages = _CACHE_PHRASES.get("plages") or []
    fin_zone = plages[min(2, len(plages) - 1)][1] if plages else len(mots)
    if o >= fin_zone:
        return False
    dates = [k for k in range(0, fin_zone) if _date_ou_annee(mots[k])]
    if len(dates) < 2:
        return False
    debut, fin = phrase_de(mots, o)
    if any(mots[k].base in MOTS_DE_NAISSANCE or (mots[k].forme or "").lower() in MOTS_DE_NAISSANCE for k in range(debut, fin)):
        return False      # « Ames was born in Blackheath, London in 1880 » : la phrase dit la naissance
    d = dates[1]          # la date de mort de la parenthèse est la deuxième date du paragraphe
    entre = range(min(d, o) + 1, max(d, o))
    return 0 < abs(d - o) <= 3 and all(mots[i].base in ("in", "at", "near") or mots[i].categorie == "PROPN" for i in entre)


def mentions_du_nom(mots: list[Mot], nom: str) -> list[list[int]]:
    """Les mentions du nom : les positions de `positions_du_nom` regroupées quand elles se suivent, à un mot vide près (« Baldwin IV, Count
    of Hainaut » est écrit en mots voisins, `baldwin iv`, `count`, `of`, `hainaut` : une seule mention)."""
    groupes: list[list[int]] = []
    for k in positions_du_nom(mots, nom):
        if groupes and k - groupes[-1][-1] <= 2 and all(mots[i].base in MOTS_VIDES_DU_NOM for i in range(groupes[-1][-1] + 1, k)):
            groupes[-1].append(k)      # « Baldwin IV, Count of Hainaut » : `baldwin iv`, `count`, `of`, `hainaut`
        else:
            groupes.append([k])
    return groupes


def toutes_les_mentions(mots: list[Mot], nom: str, contre) -> bool:
    """Vrai si le paragraphe écrit ce nom et que CHAQUE mention va contre le fait (`contre(position) -> bool`, vrai pour une mention dès
    qu'un de ses mots l'est) ; faux sans mention retrouvée (le doute laisse le fait écrit).
    Exemple : « Paris » dans l'article de George Gershwin, écrit une fois (« An American in Paris », phrase sans mort), `contre` = la phrase
    ne parle pas de mort → vrai."""
    mentions = mentions_du_nom(mots, nom)
    return bool(mentions) and all(any(contre(k) for k in groupe) for groupe in mentions)


MOTS_FEMININS_DU_VOISINAGE = frozenset({"mother", "wife", "widow", "actress", "bride", "consort", "lady", "madame", "mrs", "miss"})
MOTS_MASCULINS_DU_VOISINAGE = frozenset({"father", "husband", "widower", "mr", "sir"})   # pas « actor » : « actors Amrita Singh and Saif Ali Khan »


def _sexe_du_mot_avant(mots: list[Mot], k: int) -> str | None:
    """« f » / « m » d'après le mot qui précède la position k (déterminants, possessifs, adjectifs et nombres sautés) ou ses dépendants
    accolés : « her second husband Alessandro Vitelli » → m ; « Countess Izabela Czartoryska » → f ; « the Composer Bjørn Kruse » → rien."""
    from ingestion.regles.lecteur_appris import TITRES_FEMININS, TITRES_MASCULINS
    feminins, masculins = TITRES_FEMININS | MOTS_FEMININS_DU_VOISINAGE, TITRES_MASCULINS | MOTS_MASCULINS_DU_VOISINAGE
    candidats = [j for j, m in enumerate(mots) if m.gouverneur == k and m.relation in ("compound", "amod", "appos") and j < k]
    j = k - 1
    while j >= 0 and (mots[j].categorie in ("DET", "ADJ", "NUM") or mots[j].relation == "poss"):
        j -= 1
    if j >= 0:
        candidats.append(j)
    for j in candidats:
        dernier = mots[j].base.split(" ")[-1] if mots[j].base else ""
        premier = mots[j].base.split(" ")[0] if mots[j].base else ""
        if dernier in feminins or premier in feminins:
            return "f"
        if dernier in masculins or premier in masculins:
            return "m"
    return None


def sexe_par_le_voisinage(mots: list[Mot], o: int) -> str | None:
    """Le sexe d'un parent proposé en position o, d'après les mots autour, quand le prénom ne le dit pas (`lecteur_appris.sexe_du_nom`).

    À quoi ça sert : « He was the son of Angela de' Rossi and her second husband Alessandro Vitelli » — les deux lecteurs écrivaient père
    « angela de rossi » (Paolo II Vitelli) ; « the youngest daughter of Countess Izabela Czartoryska née Fleming and her husband Prince Adam
    Kazimierz Czartoryski » (Zofia Czartoryska), « the third child of Eunice Kennedy Shriver, … and Sargent Shriver » (le prénom seul ne
    tranche pas toujours). Exemple : position de `angela de rossi` → « f » (son coordonné suit « her … husband »).
    Ce qu'elle fait : le mot avant l'objet ou un mot accolé (`_sexe_du_mot_avant` : titre, « husband », « wife », « mother ») ; sinon, s'il
    est coordonné à un autre nom (« A and B »), le mot avant ce coordonné décide à l'inverse (« A and her husband B » : A est une femme) ;
    sinon, quand les deux sont les parents nommés par « son of A and B », le sexe connu de l'autre (son prénom, `sexe_du_nom`) décide à
    l'inverse (« the daughter of Inés Yupanqui and Francisco Pizarro » : Francisco est un homme, Inés est la mère).
    """
    sexe = _sexe_du_mot_avant(mots, o)
    if sexe:
        return sexe
    partenaires = [j for j, m in enumerate(mots) if m.gouverneur == o and m.relation == "conj"]
    if mots[o].relation == "conj" and 0 <= mots[o].gouverneur < len(mots):
        partenaires.append(mots[o].gouverneur)
    from ingestion.regles.lecteur_appris import sexe_du_nom
    for j in partenaires:
        dernier = mots[j].base.split(" ")[-1] if mots[j].base else ""
        if dernier in ("husband", "wife"):          # « Angela de' Rossi and her second husband Alessandro Vitelli » : le coordonné est le mot
            return "f" if dernier == "husband" else "m"
        autre = _sexe_du_mot_avant(mots, j)
        if autre and any(mots[i].base.split(" ")[-1] in ("husband", "wife") for i in range(min(o, j), max(o, j))):
            return "m" if autre == "f" else "f"
    # les deux parents nommés ensemble (« the daughter of Inés Yupanqui and Francisco Pizarro ») : le sexe connu de l'un donne l'autre
    if parent_nomme_par_filiation(mots, o):
        for j in partenaires:
            autre = sexe_du_nom(mots[j].base) or _sexe_du_mot_avant(mots, j)
            if autre:
                return "m" if autre == "f" else "f"
    return None


def parent_nomme_par_filiation(mots: list[Mot], o: int) -> bool:
    """L'objet en position o (ou le premier de ses coordonnés) est-il l'objet d'un « of » qui dépend d'un mot de filiation (« son of »,
    « daughter of », « children of ») ?"""
    k, vus = o, set()
    while 0 <= k < len(mots) and mots[k].relation == "conj" and k not in vus:
        vus.add(k)
        k = mots[k].gouverneur
    if not (0 <= k < len(mots)) or mots[k].relation != "pobj":
        return False
    p = mots[k].gouverneur
    if not (0 <= p < len(mots)) or mots[p].base != "of":
        return False
    f = mots[p].gouverneur
    return 0 <= f < len(mots) and mots[f].base.split(" ")[-1] in MOTS_DE_FILIATION

