"""Les autres noms de l'article, lus dans les mots bruts de sa première phrase : des liens `alias` depuis la clé de l'article
(PLAN-INTELLECT §8.11).

À quoi ça sert : 2Wiki nomme une entité par son nom Wikidata, et le paragraphe porte le titre Wikipédia. « Infante D. Pedro, Duke of
Coimbra » est l'article « Peter, Duke of Coimbra » ; « Frances Howard » est « Frances Carr, Countess of Somerset (…), born Frances Howard » ;
« Mistress of the Devil » est « Léonor (also known as Mistress of the Devil) » ; « El Cantar de mi ciudad » est « The Singer of My City ».
Le fait est écrit sous la clé de l'article, et le nom de la question n'y mène pas : sur le banc du 26 octobre 2026 (base « non écrit »), 84
faits « non écrit » sont écrits justes sous le titre de l'article et ratés par ce seul nom. L'alias existant (`entites.ramener_sujet_au_titre`)
prend la base du sujet après la fusion des noms propres, qui coupe au « of » (« infante d. pedro duke ») ; `entites.alias_de_la_premiere_phrase`
prend le nom après « released as » / « known as », coupé de même (« mistress »).

Ce que ce module rend : des noms en minuscules, sans ponctuation (la forme `entites.forme_du_titre` du nom écrit, celle que la mesure et les
lecteurs cherchent d'abord), lus dans les mots AVANT toute fusion (l'analyse a retiré la ponctuation : les virgules ne séparent plus rien,
c'est l'arbre qui délimite un nom), dans la première phrase, avant sa copule (`be`) :
1. **le nom du sujet qui ouvre la phrase** : sa tête et ses dépendants de nom (compound, nmod…), puis « of » et le nom de son complément
   (`_nom_de`) ; et, avec chaque titre apposé ou coordonné, une désignation (« Infante D. Pedro, Duke of Coimbra » → « infante d. pedro »
   et « infante d. pedro duke of coimbra » ; « Gilbert de Clare, 4th Earl of Hertford, 5th Earl of Gloucester » → « gilbert de clare 4th
   earl of hertford ») ;
2. **le nom qui suit une marque d'autre nom** : « born X », « née X », « known as X », « called X », « released as X » (pas « styled X » :
   un titre de courtoisie passe du père au fils, `MARQUES_SANS_ALIAS`), et
   chacun de ses coordonnés à part (« also known as Prince John, Prince Ivan or Prince Johan » → trois noms) ; un nom propre juste après un
   nom de langue (« Croatian: "Jelena Zrinska" ») ;
3. **pour une œuvre** (l'attribut de la copule est un mot d'œuvre : film, album…) : les mots qui ouvrent la phrase jusqu'à la première
   marque (« El Cantar de mi ciudad », dont « mi » n'est pas un nom propre), ceux qui suivent un nom de langue (« Kalteva Torni (English:
   "The Leaning Tower") ») et ceux qui suivent « or » jusqu'à la copule (sept mots au plus).
Chaque nom n'est gardé que s'il a deux mots au moins, n'est pas la forme du titre, et passe `entites.alias_plausible` (« thomas robinson »
n'est pas un alias de « Thomas Robinson, 1st Baron Grantham », c'en est un homonyme possible). Témoin : `CORTEX_SANS_CORRECTION=autres_noms`.
"""

from __future__ import annotations

import re

from cortex.extraction import Mot
from ingestion.dates import OEUVRES
from ingestion.entites import LANGUES, MOIS_ANGLAIS, TITRES_DE_PERSONNE, alias_plausible, forme_du_titre, nettoyer_alias

COPULE_MAX = 40
ORDINAL = re.compile(r"^\d+(st|nd|rd|th)$")
MOTS_OUTILS_DU_NOM = frozenset({"of", "de", "the", "von", "van", "der", "den", "del", "della", "di", "da", "du", "des", "la", "le", "bint",
                                "bin", "ibn", "al", "el", "y", "e", "zu", "af", "'s"})
MARQUES_D_AUTRE_NOM = frozenset({"born", "née", "nee", "called", "known", "released", "titled", "retitled", "renamed", "aka"})
# « styled Earl Gower between 1858 and 1861 » : un titre de courtoisie passe du père au fils (le 3e et le 4e duc de Sutherland ont tous deux
# été « Earl Gower ») ; en faire l'alias de l'un rendait juste, au banc, un père faux de l'autre — « styled » arrête un nom sans en donner un
MARQUES_SANS_ALIAS = frozenset({"styled"})
MOTS_DE_TETE_ECARTES = frozenset({"a.k.a", "a.k.a.", "aka", "version", "also", "full", "original", "english", "title"})
# un nom fait d'un titre de pairie et d'un territoire est un titre, pas une personne : il passe d'un titulaire au suivant
TITRES_DE_PAIRIE = frozenset({"earl", "viscount", "marquis", "marquess", "baron", "baroness", "lord", "lady", "duke", "duchess", "count",
                              "countess", "margrave", "landgrave", "elector", "burgrave"})
MARQUES_D_ARRET = MARQUES_D_AUTRE_NOM | MARQUES_SANS_ALIAS | frozenset({"also", "or", "sometimes", "better", "formerly", "originally",
                                                                        "commonly", "simply",
                                                   "literally", "lit", "translit", "then", "internationally", "alternatively", "initially",
                                                   "later", "previously", "officially", "popularly", "full"})
TITRES_DE_DESIGNATION = frozenset(TITRES_DE_PERSONNE) - {"the", "of", "and", "de", "von", "van", "jr.", "sr.", "dr.", "mr.", "mrs."} \
    | {"marquis", "marquess", "viscount", "baronet", "margrave", "landgrave", "elector", "lord", "bishop", "archbishop"}


def _forme(m: Mot) -> str:
    return m.forme.lower()


def _nom_de(mots: list[Mot], h: int, profondeur: int = 0) -> list[int]:
    """Les positions du nom dont `h` est la tête, dans l'arbre brut : ses dépendants de gauche contigus qui font partie du nom (compound, nmod,
    flat, un ordinal ou un mot outil comme « de »), `h`, puis « of » et le nom de son complément (« Willem of Mecklenburg-Schwerin »).
    Les coordonnés (« Prince John, Prince Ivan or Prince Johan ») ne sont PAS pris : chacun est un nom à part."""
    gauche: list[int] = []
    attendu = h - 1
    while attendu >= 0:
        m = mots[attendu]
        if m.gouverneur in [h] + gauche and m.relation in ("compound", "nmod", "flat", "amod", "det", "poss", "case") \
                and (m.categorie == "PROPN" or ORDINAL.match(_forme(m)) or _forme(m) in MOTS_OUTILS_DU_NOM):
            gauche.insert(0, attendu)
            attendu -= 1
        else:
            break
    while profondeur == 0 and gauche and _forme(mots[gauche[0]]) in MOTS_OUTILS_DU_NOM:
        gauche.pop(0)                                     # « the Duke » : pas d'article en tête du nom (« Mistress of the Devil » le garde)
    positions = gauche + [h]
    if profondeur < 2:
        for p in range(h + 1, len(mots)):
            if mots[p].gouverneur == h and mots[p].relation == "prep" and _forme(mots[p]) == "of":
                for o in range(p + 1, len(mots)):
                    if mots[o].gouverneur == p and mots[o].relation == "pobj" and mots[o].categorie == "PROPN":
                        positions += [p] + [x for x in _nom_de(mots, o, profondeur + 1) if x > p]
                        break
                break
    return sorted(set(positions))


def _contigu(positions: list[int]) -> bool:
    return bool(positions) and positions == list(range(positions[0], positions[-1] + 1))


def _est_titre(mots: list[Mot], k: int) -> bool:
    return mots[k].categorie in ("PROPN", "NOUN") and _forme(mots[k]) in TITRES_DE_DESIGNATION


def _texte(mots: list[Mot], positions: list[int]) -> str:
    """« anton chekhov 's the duel » → « anton chekhov's the duel », « i 'll follow you down » → « i'll follow you down » : la forme
    `forme_du_titre` du nom écrit ; vide si un mot porte une parenthèse ou une barre (« mariam(born »)."""
    texte = re.sub(r" ('s|'ll|n't|'re|'ve|'d|'m)\b", r"\1", " ".join(_forme(mots[k]) for k in positions))
    if "(" in texte or ")" in texte or "/" in texte:
        return ""                                         # « mariam(born » : un mot mal coupé par l'analyse, pas un nom
    return forme_du_titre(texte)


def autres_noms_de_l_article(mots: list[Mot], titre: str | None) -> list[str]:
    """Les autres noms de l'article dans sa première phrase (voir la docstring du module), sans doublon, dans l'ordre du texte.

    Exemple : mots bruts de « Infante D. Pedro, Duke of Coimbra , (9 December 1392 – 20 May 1449) was a Portuguese "infante" … », titre
    « Peter, Duke of Coimbra » → ["infante d. pedro", "infante d. pedro duke of coimbra"] ; « Frances Carr, Countess of Somerset (31 May
    1590 – 23 August 1632), born Frances Howard, was an English noblewoman » → ["frances howard"] (le nom qui ouvre la phrase est le titre) ;
    « Prince Ioann Konstantinovich of Russia (…), sometimes also known as Prince John, Prince Ivan or Prince Johan, was … » → [« prince
    ioann konstantinovich of russia », « prince john », « prince ivan », « prince johan »].
    Ce qu'elle fait : la première copule (« be ») dans les `COPULE_MAX` premiers mots ; le sujet nom propre qui ouvre la phrase (le premier
    `nsubj` avant la copule) donne son nom (`_nom_de`) et, avec chaque titre apposé ou coordonné (« Duke of Coimbra », « 4th Earl of
    Hertford »), une désignation ; les compléments des marques d'autre nom (« known as », « born », « née »), un nom propre
    apposé au sujet juste après un nom de langue (« Croatian: Jelena Zrinska »), et leurs coordonnés, donnent chacun un nom ; pour une œuvre,
    les mots qui ouvrent la phrase jusqu'à la première marque, et ceux qui suivent « or » jusqu'à la copule.
    """
    if not titre:
        return []
    forme = forme_du_titre(titre)
    copule = next((i for i, m in enumerate(mots[:COPULE_MAX]) if m.base == "be" and m.categorie in ("AUX", "VERB")), None)
    if copule is None or copule == 0:
        return []
    attribut = next((i for i in range(copule + 1, min(len(mots), copule + 12))
                     if mots[i].gouverneur == copule and mots[i].relation == "attr"), None)
    oeuvre = attribut is not None and mots[attribut].base.split(" ")[-1] in OEUVRES
    candidats: list[list[int]] = []
    if oeuvre:
        tete = _chaine_d_oeuvre(mots, 0, copule)
        texte_tete = _texte(mots, tete) if tete else ""
        if texte_tete.startswith(forme + " "):
            # « Spanilá jízda( Beautiful Ride or The Nuremberg Campaign) is » : sans la parenthèse, le titre et l'autre nom se suivent ; l'autre
            # nom est la suite
            n_titre = len(forme.split(" "))
            if len(tete) > n_titre:
                candidats.append(tete[n_titre:])
        elif tete:
            candidats.append(tete)
        ou = next((k for k in range(len(tete), copule) if _forme(mots[k]) == "or"), None)
        if ou is not None and copule - ou <= 7:
            candidats.append(list(range(ou + 1, copule)))
        # « Kalteva Torni (English: "The Leaning Tower") is », « Passport to Rio (Spanish:Pasaporte a Río) is » : le titre dans une autre langue
        for k in range(len(tete), copule):
            if _forme(mots[k]) in LANGUES:
                debut = k + 1
                while debut < copule and _forme(mots[debut]) in LANGUES | {"language", "title"}:
                    debut += 1
                autre = _chaine_d_oeuvre(mots, debut, copule)
                if autre:
                    candidats.append(autre)
    sujet = next((k for k in range(copule) if mots[k].relation in ("nsubj", "nsubjpass") and mots[k].categorie == "PROPN"), None)
    if sujet is not None:
        nom = _nom_de(mots, sujet)
        if nom and nom[0] <= 1 and _contigu(nom) and not oeuvre:
            candidats.append(nom)
            for a in range(sujet + 1, copule):
                if mots[a].gouverneur == sujet and mots[a].relation == "appos" and _est_titre(mots, a):
                    coordonnes = [c for c in range(a + 1, copule) if mots[c].gouverneur == a and mots[c].relation == "conj" and _est_titre(mots, c)]
                    for t in [a] + coordonnes:
                        designation = [x for x in _nom_de(mots, t) if x > nom[-1]]
                        if _contigu(designation):
                            candidats.append(nom + designation)
        # un nom propre juste après un nom de langue, apposé au sujet ou à la langue : « (Croatian: "Jelena Zrinska", Hungarian: "Zrínyi
        # Ilona") », « (German: "Joseph Karl"; …) »
        for a in range(sujet + 1, copule):
            g = mots[a].gouverneur
            if mots[a].relation == "appos" and mots[a].categorie == "PROPN" and not _est_titre(mots, a) \
                    and (g == sujet or (0 <= g < len(mots) and _forme(mots[g]) in LANGUES)):
                n = _nom_de(mots, a)
                if n and n[0] > 0 and _forme(mots[n[0] - 1]) in LANGUES and _contigu(n):
                    candidats.append(n)
    # les marques d'autre nom : « known as X », « born X », « née X », et leurs coordonnés
    for k in range(copule):
        f = _forme(mots[k])
        if f not in MARQUES_D_AUTRE_NOM:
            continue
        complements = [o for o in range(k + 1, copule) if mots[o].gouverneur == k
                       and mots[o].relation in ("dobj", "oprd", "attr", "appos", "npadvmod") and mots[o].categorie == "PROPN"]
        for p in range(k + 1, copule):
            if mots[p].gouverneur == k and _forme(mots[p]) == "as":
                complements += [o for o in range(p + 1, copule)
                                if mots[o].gouverneur == p and mots[o].relation == "pobj" and mots[o].categorie == "PROPN"]
        file = list(complements)
        while file:
            o = file.pop(0)
            n = _nom_de(mots, o)
            if _contigu(n):
                candidats.append(n)
            file += [c for c in range(o + 1, copule) if mots[c].gouverneur == o and mots[c].relation == "conj" and mots[c].categorie == "PROPN"]
    sortie: list[str] = []
    for positions in candidats:
        nom = nettoyer_alias(_texte(mots, positions))
        morceaux = nom.split(" ") if nom else []
        if morceaux and morceaux[0] in MOTS_DE_TETE_ECARTES:
            continue                                      # « a.k.a. The Legend of Bigfoot », « version as Hands Up » : une marque
        if morceaux and morceaux[0] in TITRES_DE_PAIRIE and (len(morceaux) <= 2 or morceaux[1] in MOTS_OUTILS_DU_NOM):
            # « Marquis de Saint-Sorlin », « Lord Settrington », « Earl Gower » : un titre que d'autres ont porté ; « Count Philip IV of
            # Waldeck » (le titre devant un prénom) reste un nom de personne
            continue
        if nom and nom != forme and " " in nom and nom not in sortie and alias_plausible(nom, forme):
            sortie.append(nom)
    return sortie


def _chaine_d_oeuvre(mots: list[Mot], debut: int, fin: int) -> list[int]:
    """Le titre d'une œuvre qui ouvre la phrase : tous les mots jusqu'à une marque (« also », « or », « known »…), un nom de langue, un nombre
    ou une date (« El Cantar de mi ciudad( English language: … ) » → « el cantar de mi ciudad »)."""
    pris: list[int] = []
    for k in range(debut, fin):
        f = _forme(mots[k])
        suivant = mots[k + 1] if k + 1 < fin else None
        # un nombre arrête le titre s'il commence une date (« (1955 film) », « 9 December 1392 ») ; « Despoinis eton 39 or … » le garde
        date = mots[k].categorie == "NUM" and (not pris or suivant is None or suivant.categorie == "NUM" or _forme(suivant) in MOIS_ANGLAIS
                                                 or _forme(suivant) in ("film", "–", "-"))
        if f in MARQUES_D_ARRET or f in LANGUES or date or (f in MOIS_ANGLAIS and suivant is not None and suivant.categorie == "NUM"):
            break
        pris.append(k)
    return pris
