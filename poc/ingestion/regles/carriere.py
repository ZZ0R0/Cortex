"""La carrière dans l'ingestion : l'employeur, l'établissement d'études et la distinction d'une personne, quand la phrase les dit par un
nom de métier ou de diplôme et pas par un verbe (PLAN-INTELLECT §8.11).

À quoi ça sert : sur la base canonique du 26 octobre 2026 (banc `banc_extracteur.py`), « employer » est la relation la moins écrite (130
« non écrit » sur 148), « educated at » en a 65 sur 249, « award received » 38 sur 125. La lecture de 30 phrases d'employeur, 22 d'études
et 8 de distinctions (`poc/mesures/audit_non_ecrit.jugements.tsv`) montre que 73 à 93 % de ces faits sont dits, presque toujours sans
verbe de travail : « Krishan Kumar … is currently Chair of the Department of Sociology at the University of Virginia », « He was a
long-time faculty member at the University of Wisconsin–Madison », « After receiving a B.A. from the City College of New York in 1952, he
worked … », « He is the recipient of Ekushey Padak in 2017 ». L'extracteur général écrit `chair →lieu→ university of virginia` : un lien
sur le nom commun « chair », partagé par tout le corpus, qui ne dit rien de Kumar.

Ce que la règle écrit (des événements, sous les têtes que les lecteurs et le banc lisent déjà pour ces relations — celles qu'écrit
l'extracteur pour la phrase à verbe « he worked at X », « he studied at X », « he received X ») :
- `work{agent: P, lieu: O}` : l'employeur O de la personne P ;
- `study{agent: P, lieu: O}` : l'établissement O où P a étudié ;
- `receive{agent: P, patient: D}` : la distinction D reçue par P.

Les formes reconnues :
1. **un métier suivi de « at / for / of » et d'une organisation** : « professor at X », « correspondent for the newspaper X », « fellow of
   Magdalen College », « trustee … of the Trump Organization » — le métier est l'attribut d'une copule (« X is professor at »), l'objet de
   « as » d'un verbe (« worked as an executive secretary at the Paris office of IG Farben ») ou une apposition du sujet ; on descend d'un
   cran par une sous-unité (« at the Paris OFFICE of IG Farben », « in the music DEPARTMENT at Mills College ») ;
2. **« taught / lectured at X »** ;
3. **un diplôme reçu d'un établissement** : « receiving a B.A. from X », « earning a degree … from X », « a graduate of X », « an alumnus
   of X », « his alma mater, X » ;
4. **« the recipient / winner of D »**, **« was awarded (the) D »**, **« was inducted into D »**.

Le sujet P : celui de la copule, du verbe ou de l'apposition, par remontée (`lieux._sujet`) ; il doit être un nom propre (un pronom
ramené au titre l'est) ; si la phrase le nomme en partie (« Kumar »), le titre de l'article est préféré (`_porteur`). L'organisation O doit
être un nom propre qui n'est ni une date, ni un pays ou une région connus (« president of France » n'est pas un employeur) ; après « of »,
elle doit en plus porter un mot d'organisation (`MOTS_D_ORGANISATION` : « fellow of Magdalen College » oui, « director of Photography »
non). Témoin : `CORTEX_SANS_CORRECTION=carriere`.
"""

from __future__ import annotations

import os
import sys

from cortex.comptage import correction_active
from cortex.extraction import Mot
from ingestion.dates import est_date
from ingestion.regles.parente import _titre_est_une_oeuvre
from ingestion.regles.lieux import LIEUX_CONNUS, _Contexte, _dependants, _objets, _sujet, _sujet_de_copule, nationalites_du_texte
from ingestion.vers_takalaya import inscrire_regle

Evenement = tuple[str, list[tuple[str, str]], bool]

# Les noms de métier dont le complément « at / for / of » est l'employeur (le dernier mot du groupe : « evan pugh professor » → professor).
METIERS = frozenset({
    "professor", "lecturer", "chair", "chairman", "chairwoman", "chairperson", "dean", "fellow", "researcher", "scientist", "teacher",
    "instructor", "educator", "tutor", "editor", "correspondent", "reporter", "columnist", "journalist", "critic", "executive", "secretary",
    "trustee", "employee", "engineer", "designer", "animator", "curator", "librarian", "coach", "manager", "consultant", "adviser",
    "advisor", "analyst", "staff", "worker", "principal", "rector", "chancellor", "provost", "physician", "surgeon", "programmer",
    "cartoonist", "illustrator", "photographer", "anchor", "presenter", "broadcaster", "economist", "physicist", "chemist", "biologist",
    "mathematician", "historian", "astronomer", "archivist", "clerk", "accountant", "banker", "officer", "director", "president",
    "vice-president", "head", "member", "maker", "filmmaker", "partner", "associate", "assistant", "apprentice", "intern", "scholar",
    "writer", "producer",
})
# « member », « partner », « associate », « assistant » : trop larges seuls (« member of the band ») — seulement « faculty member », « staff
# member », « research associate »…
METIERS_A_QUALIFIER = frozenset({"member", "partner", "associate", "assistant", "head", "director", "president", "writer", "producer"})
QUALIFICATIFS_DE_METIER = frozenset({"faculty", "staff", "research", "senior", "managing", "executive", "artistic", "musical", "creative",
                                     "technical", "general", "vice", "deputy", "associate", "assistant", "founding", "programme", "program"})
# Les sous-unités par lesquelles on descend vers l'organisation : « at the Paris office of IG Farben », « in the music department at Mills
# College ».
SOUS_UNITES = frozenset({"office", "department", "division", "faculty", "branch", "campus", "bureau", "laboratory", "lab", "school",
                         "program", "programme", "unit", "section", "centre", "center", "institute", "college"})
ETABLISSEMENTS = frozenset({"college", "university", "school", "hall", "institute", "polytechnic", "seminary"})
SOUS_UNITES_ADMINISTRATIVES = frozenset({"office", "branch", "bureau", "unit", "section", "campus", "headquarters", "subsidiary"})
# Les mots qui font d'un nom propre une organisation (exigés après « of »).
MOTS_D_ORGANISATION = frozenset({
    "university", "college", "school", "institute", "institution", "academy", "conservatory", "conservatoire", "observatory", "laboratory",
    "museum", "library", "hospital", "company", "corporation", "corp.", "inc.", "organization", "organisation", "foundation", "society",
    "council", "bank", "studio", "studios", "records", "pictures", "films", "network", "newspaper", "times", "post", "journal", "magazine",
    "review", "press", "agency", "service", "ministry", "commission", "court", "club", "team", "orchestra", "theatre", "theater", "opera",
    "ballet", "group", "holdings", "industries", "airlines", "broadcasting", "television", "radio", "association", "union", "board",
    "cinema", "cinéma", "polytechnic", "seminary", "gymnasium", "lyceum", "league", "federation", "army", "navy", "corps",
    "congress",
})
# « law clerk for Circuit Judge Henry Friendly » : après « for », une personne (un titre dans le nom) n'est pas un employeur
TITRES_DE_PERSONNE = frozenset({"judge", "justice", "senator", "president", "governor", "king", "queen", "prince", "princess", "duke",
                                "sir", "lord", "lady", "general", "minister", "mayor", "emperor", "pope", "bishop", "dr", "dr.", "mr",
                                "mr.", "mrs", "mrs.", "count", "earl", "baron", "representative", "congressman", "chancellor"})
PREPOSITIONS_D_EMPLOI = frozenset({"at", "for", "of", "with"})
VERBES_D_ENSEIGNEMENT = frozenset({"teach", "lecture"})
DIPLOMES = frozenset({"degree", "b.a.", "ba", "b.a", "bachelor", "master", "m.a.", "ma", "phd", "ph.d.", "ph.d", "doctorate", "diploma",
                      "mba", "bsc", "msc", "b.s.", "m.s.", "llb", "ll.b.", "md", "m.d.", "certificate", "bfa", "mfa", "b.f.a.", "m.f.a.",
                      "licentiate", "habilitation"})
VERBES_DE_DIPLOME = frozenset({"receive", "earn", "obtain", "take", "complete", "get", "gain", "have", "hold"})
VERBES_D_ETUDES = frozenset({"graduate", "study", "attend", "enrol", "enroll", "matriculate"})
DIPLOMES_PERSONNES = frozenset({"graduate", "alumnus", "alumna", "alumni", "alumnae", "undergraduate"})
LAUREATS = frozenset({"recipient", "winner", "laureate"})
VERBES_DE_DISTINCTION = frozenset({"award", "honor", "honour", "decorate", "induct"})
# Des mots que la fusion laisse seuls après avoir coupé un nom (« the League for Women's Rights » → « rights »)
MOTS_GENERIQUES = frozenset({"rights", "news", "arts", "sciences", "science", "studies", "affairs", "relations", "services", "letters",
                             "fame", "hall", "hall fame", "hall of fame", "music", "film", "films", "history", "art", "design", "media",
                             "high school", "grammar school", "secondary school", "primary school", "public school", "boarding school",
                             "law school", "medical school", "film school", "art school", "elementary school", "middle school",
                             "graduate school", "business school", "university college"})
# « the winner of the King of the Ring tournament » : un titre de tournoi coupé par la fusion, pas une distinction
TITRES_GENERIQUES = frozenset({"king", "queen", "prince", "princess", "title", "champion", "crown", "miss", "mister", "mr."})
MOTS_DE_DISTINCTION = frozenset({"award", "prize", "medal", "order", "cross", "title", "honour", "honor", "fame", "decoration", "star"})
# PLAN §8.15 (témoin `carriere_plus`) : la distinction conférée par un verbe de nomination au passif — « Ferguson was appointed a Member of the
# Order of Canada », « Bernal was declared a National Artist of the Philippines », « he was named a "State Artist" » ; le nom doit porter un
# mot de distinction (« was appointed Governor of Texas » n'en est pas une)
VERBES_DE_NOMINATION = frozenset({"appoint", "name", "declare", "make", "create", "elect", "proclaim", "confer"})
MOTS_DE_DISTINCTION_NOMMEE = MOTS_DE_DISTINCTION | {"artist", "hero", "laureate"}
LAUREATS_PLUS = frozenset({"inductee", "honoree"})               # « an inductee of the Canadian Music Hall of Fame »
ETUDIANTS = frozenset({"student", "commoner"})                     # « a student at the Juilliard School », « a commoner of St. John's College »
VERBES_D_ENTREE = frozenset({"enter", "matriculate"})              # « he entered Jesus College, Oxford », « matriculated at Christ Church »


def _dernier(base: str) -> str:
    return base.split(" ")[-1]


def _est_metier(m: Mot) -> bool:
    """« evan pugh professor » oui ; « faculty member » oui ; « member » seul non (« member of the band »)."""
    if m.categorie not in ("NOUN", "PROPN"):
        return False
    mots_base = m.base.split(" ")
    if mots_base[-1] not in METIERS:
        return False
    return mots_base[-1] not in METIERS_A_QUALIFIER or any(w in QUALIFICATIFS_DE_METIER for w in mots_base[:-1])


def _est_organisation(m: Mot, apres_of: bool, nom_complete: bool = False) -> bool:
    """Un nom propre qui peut être un employeur ou un établissement : pas une date, pas un pays ou une région connus, pas un adjectif de
    nationalité ; après « of », un mot d'organisation dans le nom (« magdalen college oxford » oui, « photography » non). Un mot générique
    seul (« news », « university ») n'en est pas une, sauf si la fusion a laissé son début devant lui (`nom_complete` : « Irish News »)."""
    if m.categorie != "PROPN" or est_date(m.base) or m.base in LIEUX_CONNUS or nationalites_du_texte(m.base) == [m.base]:
        return False
    if any(w in TITRES_DE_PERSONNE for w in m.base.split(" ")):
        return False                                      # « for Circuit Judge Henry Friendly » : une personne
    if (m.base in MOTS_D_ORGANISATION or m.base in SOUS_UNITES or m.base in MOTS_GENERIQUES) and not nom_complete \
            or _dernier(m.base) == "campus":
        return False                                      # « the University » seul : le nom de l'établissement a été perdu
    if apres_of:
        return any(w in MOTS_D_ORGANISATION for w in m.base.split(" "))
    return True


def nom_de_l_organisation(mots: list[Mot], o: int) -> str:
    """Le nom écrit de l'organisation : sa base, précédée des noms propres et des adjectifs de nationalité que la fusion a laissés devant
    elle (amod, compound, nmod contigus).

    Exemple : « for the "Irish News" » → « irish news » (la fusion avait laissé « Irish », adjectif de nationalité, hors du nom « news ») ;
    « After attending the American Academy of Dramatic Arts » → « american academy dramatic arts ».
    """
    # les formes de l'analyse sont en minuscules : un nom propre, ou un adjectif de nationalité (« irish », « american »), dit le début du nom
    devant = sorted(c for c in _dependants(mots, o, frozenset({"amod", "compound", "nmod"}))
                    if c < o and (mots[c].categorie == "PROPN" or nationalites_du_texte(mots[c].base) == [mots[c].base]))
    pris: list[int] = []
    attendu = o - 1
    for c in reversed(devant):
        if c != attendu:
            break
        pris.insert(0, c)
        attendu = c - 1
    return " ".join([mots[c].base for c in pris] + [mots[o].base])


def _nom_coupe(mots: list[Mot], o: int) -> bool:
    """Le nom écrit est-il un morceau ? « at the Institut d'études politiques de Paris » : l'analyse fait de « paris » la tête et pend
    « institut d'études », « politiques », « de » devant elle ; un dépendant de gauche (nmod, compound) qui n'entre pas dans le nom
    reconstruit (`nom_de_l_organisation`) dit que l'organisation n'est pas « paris » — on n'écrit rien plutôt qu'un employeur faux ; de
    même un nom suivi de « or » (« the Rain or Shine Elasto Painters »)."""
    pris = set(nom_de_l_organisation(mots, o).split(" "))
    if any(mots[c].base in ("sponsor", "fund", "back", "finance") for c in _dependants(mots, o) + [o + 1] if c < len(mots)):
        return True                                       # « for Ford Foundation sponsored "The Southern Language Book Trust" » : le parrain
    if o + 1 < len(mots) and mots[o + 1].base == "or":
        return True                                       # « for the Rain or Shine Elasto Painters » : « rain » n'est qu'un morceau du nom
    return any(c < o and mots[c].relation in ("nmod", "compound") and mots[c].base not in pris for c in _dependants(mots, o))


def _organisations(mots: list[Mot], tete: int, prepositions: frozenset[str], profondeur: int = 0) -> list[int]:
    """Les organisations introduites par une des prépositions sous `tete` : le complément nom propre, ses appositions noms propres
    (« for the British newspaper "The Sunday Times" » : le nom commun puis l'apposition) ; une sous-unité fait descendre d'un cran
    (« at the Paris office of IG Farben »)."""
    sortie: list[int] = []
    for p in _dependants(mots, tete, frozenset({"prep"})):
        if mots[p].base not in prepositions and not (mots[p].base == "in" and profondeur == 0):
            continue
        for o in _objets(mots, p):
            if mots[p].base == "in":                      # « professor … in the music department at Mills College » : vers une sous-unité
                if _dernier(mots[o].base) in SOUS_UNITES and not _est_organisation(mots[o], True):
                    sortie += _organisations(mots, o, frozenset({"at", "of"}), profondeur + 1)
                continue
            apres_of = mots[p].base == "of"
            # sous une sous-unité administrative (« at the Paris office of IG Farben »), « of » nomme l'organisation ; sous une sous-unité
            # d'enseignement (« Chair of the Department of Sociology »), il nomme une discipline : le mot d'organisation reste exigé
            of_libre = profondeur > 0 and _dernier(mots[tete].base) in SOUS_UNITES_ADMINISTRATIVES
            if _est_organisation(mots[o], apres_of and not of_libre, nom_de_l_organisation(mots, o) != mots[o].base):
                if not _nom_coupe(mots, o):
                    sortie.append(o)
                continue
            apposees = [a for a in _dependants(mots, o, frozenset({"appos"})) if _est_organisation(mots[a], False)]
            if apposees and mots[o].categorie == "NOUN" and any(w in MOTS_D_ORGANISATION for w in mots[o].base.split(" ")):
                sortie += apposees                       # « the British newspaper "The Sunday Times" »
            elif profondeur == 0 and _dernier(mots[o].base) in SOUS_UNITES:
                sortie += _organisations(mots, o, frozenset({"at", "of"}), profondeur + 1)
    return sortie


def _sujet_du_nom(mots: list[Mot], k: int) -> int | None:
    """La personne dont un nom (métier, diplômé, lauréat) dit quelque chose : on remonte les coordinations et les composés, puis l'attribut
    d'une copule donne le sujet de la copule (`_sujet_de_copule`), l'objet de « as » donne le sujet du verbe (« worked as a designer at »),
    une apposition donne le nom propre auquel elle est apposée."""
    g, vus = k, set()
    while mots[g].relation in ("conj", "compound") and 0 <= mots[g].gouverneur < len(mots) and g not in vus:
        vus.add(g)
        g = mots[g].gouverneur
    h = mots[g].gouverneur
    if not (0 <= h < len(mots)) or h == g:
        return None
    if mots[g].relation in ("attr", "acomp"):
        return _sujet_de_copule(mots, h)
    if mots[g].relation == "pobj" and mots[h].base == "as" and 0 <= mots[h].gouverneur < len(mots):
        return _sujet(mots, mots[h].gouverneur)
    if mots[g].relation == "appos" and mots[h].categorie == "PROPN":
        return h
    if mots[g].relation == "appos":
        return _sujet_du_nom(mots, h)
    return None


def _sujet_du_verbe(mots: list[Mot], v: int) -> int | None:
    """Le sujet d'un verbe, y compris d'un participe complément de préposition : « After receiving a B.A. …, he worked » — `receive` est
    `pcomp` de « after », qui dépend de `work`, dont le sujet est « he »."""
    s = _sujet(mots, v)
    if s is None and mots[v].relation == "pcomp":
        p = mots[v].gouverneur
        if 0 <= p < len(mots) and 0 <= mots[p].gouverneur < len(mots):
            s = _sujet(mots, mots[p].gouverneur)
    return s


def _porteur(ctx: _Contexte, mots: list[Mot], s: int | None, oeuvre: bool = False) -> str | None:
    """La notion qui reçoit le fait : le titre de l'article s'il est l'un des porteurs du mot sujet (`_Contexte.porteurs`), sinon la base du
    sujet ; rien si le sujet n'est pas un nom propre (« the company worked … »)."""
    if s is None or mots[s].categorie != "PROPN" or _dernier(mots[s].base) in MOTS_D_ORGANISATION:
        return None                                       # « Xerox Corporation … from the University of Rochester » : pas une personne
    if correction_active("carriere_plus") and _dernier(mots[s].base) in METIERS:
        return None                                       # « Assistant Director », étiqueté nom propre : un métier, pas la personne
    porteurs = ctx.porteurs(s)
    if not porteurs:
        return None
    p = ctx.titre if ctx.titre and ctx.titre in porteurs else porteurs[0]
    return None if p == ctx.titre and oeuvre else p        # un film : « he worked as a reporter » parle d'un personnage


def _au_passif(mots: list[Mot], v: int) -> bool:
    return any(m.gouverneur == v and m.relation in ("auxpass", "nsubjpass") for m in mots)


def _distinctions(mots: list[Mot], o: int) -> list[tuple[int, str]]:
    """Les distinctions désignées par un mot, avec leur nom : lui-même s'il est un nom propre ; sinon, pour un nom commun de distinction
    (« the President's Pride of Performance civil award », « the Heywood prize »), le nom propre qui le précise (nmod, compound) — suivi du
    mot de distinction quand il le précède directement (« heywood prize », pas « heywood » seul).
    Exemple : « recipient of Ekushey Padak » → [(position, "ekushey padak")] ; « awarded the Heywood prize » → [(position, "heywood prize")].
    Rien pour un titre seul (« King »), un mot laissé seul par la fusion (« hall fame », « prize »), une organisation (« … Association »)."""
    m = mots[o]
    if m.categorie == "PROPN" and not est_date(m.base):
        if m.base in TITRES_GENERIQUES or m.base in MOTS_GENERIQUES or m.base in MOTS_DE_DISTINCTION or _dernier(m.base) in MOTS_D_ORGANISATION:
            return []
        return [(o, m.base)]
    if m.categorie == "NOUN" and _dernier(m.base) in MOTS_DE_DISTINCTION:
        for c in _dependants(mots, o, frozenset({"nmod", "compound"})):
            if mots[c].categorie == "PROPN" and mots[c].base not in MOTS_GENERIQUES:
                return [(c, f"{mots[c].base} {m.base}" if c == o - 1 and " " not in m.base else mots[c].base)]
    return []


def regle(mots: list[Mot], titre: str | None) -> tuple[list[Evenement], list[tuple[str, str, str]]]:
    """Les événements `work`, `study` et `receive` d'un document (voir la docstring du module).

    Exemple : « He was a long-time faculty member at the University of Wisconsin–Madison » (titre « Guy Orcutt ») →
    [("work", [("agent", "guy orcutt"), ("lieu", "university wisconsin")], False)] ; « He is the recipient of Ekushey Padak in 2017 » (titre
    « Tanvir Mokammel ») → [("receive", [("agent", "tanvir mokammel"), ("patient", "ekushey padak")], False)].
    """
    if not correction_active("carriere"):
        return [], []
    ctx = _Contexte(mots, titre)
    evenements: list[Evenement] = []
    vus: set[tuple] = set()
    oeuvre = _titre_est_une_oeuvre(mots, titre)

    def emettre(verbe: str, s: int | None, role: str, o: int, nom: str | None = None) -> None:
        p = _porteur(ctx, mots, s, oeuvre)
        if nom is None:
            nom = nom_de_l_organisation(mots, o) if verbe in ("work", "study") else mots[o].base
        if p is None or p == nom or len(nom) < 3:
            return
        cle = (verbe, p, nom)
        if cle not in vus:
            vus.add(cle)
            evenements.append((verbe, [("agent", p), (role, nom)], False))

    for k, m in enumerate(mots):
        dernier = _dernier(m.base)
        # 1. le métier : « professor at X », « correspondent for the newspaper X », « fellow of Magdalen College »
        if _est_metier(m):
            # « where he was professor and film maker in residence at San Diego State University » : le « at » pend au nom coordonné
            # et « an American social psychologist, author, and General Atlantic Professor of Marketing at the Stanford Graduate School » :
            # au nom auquel le métier est coordonné
            coordonnes = [c for c in _dependants(mots, k, frozenset({"conj"})) if mots[c].categorie in ("NOUN", "PROPN")]
            if m.relation == "conj" and 0 <= m.gouverneur < len(mots) and mots[m.gouverneur].categorie in ("NOUN", "PROPN"):
                coordonnes.append(m.gouverneur)
            # « Fellow of Magdalen College » : un poste ; « a Fellow of the Royal Society of Medicine » (même coordonné à « Chief Surgeon ») : une
            # distinction — après « fellow », seul un établissement d'enseignement est un employeur
            organisations = [o for t in [k] + coordonnes for o in _organisations(mots, t, PREPOSITIONS_D_EMPLOI)
                             if _dernier(mots[t].base) != "fellow" or any(w in ETABLISSEMENTS for w in mots[o].base.split(" "))]
            if organisations:
                s = _sujet_du_nom(mots, k)
                for o in organisations:
                    emettre("work", s, "lieu", o)
        # 2. « taught at X »
        elif m.categorie == "VERB" and m.base in VERBES_D_ENSEIGNEMENT:
            for o in _organisations(mots, k, frozenset({"at"})):
                emettre("work", _sujet_du_verbe(mots, k), "lieu", o)
        # 3. le diplôme : « receiving a B.A. from X », « earning a degree … from X »
        if m.categorie == "VERB" and m.base in VERBES_DE_DIPLOME:
            diplomes = [d for d in _dependants(mots, k, frozenset({"dobj"})) if _dernier(mots[d].base) in DIPLOMES
                        and "honorary" not in mots[d].base.split(" ")]   # « an honorary doctorate from … » : pas des études
            if diplomes:
                etablissements = _organisations(mots, k, frozenset({"from", "at"}))
                for d in diplomes:
                    etablissements += _organisations(mots, d, frozenset({"from", "at"}))
                for o in etablissements:
                    emettre("study", _sujet_du_verbe(mots, k), "lieu", o)
        # « After graduating from the University of North Carolina, he established… » : le verbe d'études n'a pas de sujet à lui
        # (l'extracteur écrit `graduate{origine: X}` sans personne) ; avec un sujet, l'extracteur l'écrit déjà
        # le verbe d'abord, le sujet ensuite : chercher un sujet parcourt tout le document, et le faire pour chaque mot coûtait n² (2,0 s sur
        # 3,1 s pour trois articles de Wikipédia de 1 700 à 2 400 mots, audit d'optimisation n° 2) ; mêmes opérations
        if m.categorie == "VERB" and m.base in VERBES_D_ETUDES \
                and not any(x.gouverneur == k and x.relation in ("nsubj", "nsubjpass") for x in mots):
            etablissements = _organisations(mots, k, frozenset({"from", "at"}))
            if m.base == "attend":
                etablissements += [d for d in _dependants(mots, k, frozenset({"dobj"})) if _est_organisation(mots[d], True)]
            for o in etablissements:
                emettre("study", _sujet_du_verbe(mots, k), "lieu", o)
        # « a graduate of X », « an alumnus of X »
        if m.categorie == "NOUN" and dernier in DIPLOMES_PERSONNES:
            s = _sujet_du_nom(mots, k)
            for o in _organisations(mots, k, frozenset({"of", "from"})):
                emettre("study", s, "lieu", o)
        # « his alma mater, the State University of New York at Purchase »
        if m.categorie in ("NOUN", "PROPN") and m.base.endswith("alma mater"):
            for a in _dependants(mots, k, frozenset({"appos"})):
                if _est_organisation(mots[a], False):
                    g = m.gouverneur
                    s = _sujet_du_nom(mots, k) if m.relation in ("attr", "appos") else None
                    if s is None and 0 <= g < len(mots) and mots[g].categorie == "ADP" and 0 <= mots[g].gouverneur < len(mots):
                        h = mots[g].gouverneur
                        s = _sujet_du_nom(mots, h) if mots[h].categorie in ("NOUN", "PROPN") else _sujet_du_verbe(mots, h)
                    emettre("study", s, "lieu", a)
        # 4. la distinction : « the recipient of D »
        if m.categorie == "NOUN" and dernier in LAUREATS:
            s = _sujet_du_nom(mots, k)
            for p in _dependants(mots, k, frozenset({"prep"})):
                if mots[p].base == "of":
                    for o in _objets(mots, p):
                        for d, nom in _distinctions(mots, o):
                            emettre("receive", s, "patient", d, nom)
        # « was awarded the D », « was inducted into the D »
        if m.categorie == "VERB" and m.base in VERBES_DE_DISTINCTION and _au_passif(mots, k):
            s = _sujet_du_verbe(mots, k)
            cibles = _dependants(mots, k, frozenset({"dobj"}))
            if m.base == "induct":
                cibles += [o for p in _dependants(mots, k, frozenset({"prep"})) if mots[p].base == "into" for o in _objets(mots, p)]
            for o in cibles:
                if _dernier(mots[o].base) in DIPLOMES:
                    continue
                for d, nom in _distinctions(mots, o):
                    emettre("receive", s, "patient", d, nom)
        if correction_active("carriere_plus"):
            _carriere_plus(mots, k, emettre)
    return evenements, []


def _carriere_plus(mots: list[Mot], k: int, emettre) -> None:
    """Les formes ajoutées le 26 octobre 2026 au soir (PLAN §8.15) sur les faits « non écrit » que le paragraphe dit, pour le mot `k` :
    0. l'employeur derrière la discipline d'un métier : « Professor of economics at Florida Atlantic University » ;
    1. la distinction conférée par un verbe de nomination au passif (`VERBES_DE_NOMINATION`) : son attribut (oprd, attr, dobj, xcomp)
       nom propre portant un mot de `MOTS_DE_DISTINCTION_NOMMEE` (« was appointed a Member of the Order of Canada ») ;
    2. « an inductee / honoree of D » ; « a member of the X Hall of Fame » ;
    3. les études : « matriculated at X », « entered X College » (l'objet porte un mot d'établissement), « his education at X » (le
       possesseur est la personne), « a student at / of X », « a commoner of X College ».
    Exemple : « Ishmael Bernal was declared a National Artist of the Philippines » → receive{agent: ishmael bernal, patient: national artist
    of the philippines} ; « Thomas followed his father to court after his education at St John's College, Cambridge » → study{agent: thomas
    wyatt, lieu: st john's college cambridge}."""
    m = mots[k]
    dernier = _dernier(m.base)
    # « a Professor of economics at Florida Atlantic University », « Lecturer in Chemistry at the Royal School of Mines » : le « at » pend à
    # la discipline, pas au métier
    if _est_metier(m):
        for p in _dependants(mots, k, frozenset({"prep"})):
            if mots[p].base not in ("of", "in"):
                continue
            for o in _objets(mots, p):
                if mots[o].categorie in ("NOUN", "PROPN") and not _est_organisation(mots[o], True):
                    for org in _organisations(mots, o, frozenset({"at"}), profondeur=1):
                        if _est_organisation(mots[org], True):     # un mot d'organisation dans le nom (« studi » coupé de « … degli Studi Sociali » non)
                            emettre("work", _sujet_du_nom(mots, k), "lieu", org)
    if m.categorie == "VERB" and m.base in VERBES_DE_NOMINATION and _au_passif(mots, k):
        for o in _dependants(mots, k, frozenset({"oprd", "attr", "dobj", "xcomp"})):
            if mots[o].categorie == "PROPN" and set(mots[o].base.split(" ")) & MOTS_DE_DISTINCTION_NOMMEE:
                for d, nom in _distinctions(mots, o):
                    emettre("receive", _sujet_du_verbe(mots, k), "patient", d, nom)
    if m.categorie == "NOUN" and (dernier in LAUREATS_PLUS or dernier == "member"):
        for p in _dependants(mots, k, frozenset({"prep"})):
            if mots[p].base != "of":
                continue
            objets = _objets(mots, p)
            objets += [c for o in objets for c in _dependants(mots, o, frozenset({"conj"}))]   # « … Hall of Fame and Canada's Walk of Fame »
            for o in objets:
                if dernier == "member" and "hall of fame" not in mots[o].base:
                    continue
                for d, nom in _distinctions(mots, o):
                    emettre("receive", _sujet_du_nom(mots, k), "patient", d, nom)
    if m.categorie == "VERB" and m.base in VERBES_D_ENTREE:
        etablissements = _organisations(mots, k, frozenset({"at", "to"}))
        etablissements += [d for d in _dependants(mots, k, frozenset({"dobj"}))
                           if _est_organisation(mots[d], True) and set(mots[d].base.split(" ")) & ETABLISSEMENTS]
        for o in etablissements:
            emettre("study", _sujet_du_verbe(mots, k), "lieu", o)
    if m.categorie == "NOUN" and m.base == "education":
        possesseurs = [c for c in _dependants(mots, k, frozenset({"poss"})) if mots[c].categorie == "PROPN"]
        for o in _organisations(mots, k, frozenset({"at"})) if possesseurs else []:
            emettre("study", possesseurs[0], "lieu", o)
    if m.categorie == "NOUN" and dernier in ETUDIANTS and not m.forme.lower().endswith("s"):   # « when they were students at » : pas lui
        for o in _organisations(mots, k, frozenset({"at", "of"})):
            emettre("study", _sujet_du_nom(mots, k), "lieu", o)


inscrire_regle(regle)

# Même palliatif que `parente.py` : lancé par son chemin, `vers_takalaya.py` vit sous le nom `__main__` avec sa propre liste de règles.
_script = sys.modules.get("__main__")
if not os.environ.get("CORTEX_SANS_CARRIERE") and _script is not None and hasattr(_script, "inscrire_regle") \
        and getattr(_script, "__file__", "").endswith("vers_takalaya.py"):
    _script.inscrire_regle(regle)
