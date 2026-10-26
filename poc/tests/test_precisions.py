"""Vérifie les liens precise / generalise (ingestion/precisions.py) sur des bases minuscules écrites à la main."""
from __future__ import annotations

import takalaya

from ingestion.precisions import (CIBLES_MAX, RANG, Precisions, mots_de_graphie, mots_et_of, nom_assez_long, preciser_si_demande,
                                  regles_actives, suite_permise)
from ingestion.vers_takalaya import FAMILLES


def base_vide():
    return takalaya.Takalaya("en", **FAMILLES)


def personne(base, nom: str) -> int:
    """Une notion qui porte un fait de personne : elle est l'enfant d'un événement `parent` (son père est un mot seul, jamais relié)."""
    ident = base.intern(nom)
    base.event(base.intern("parent"), [(base.role("enfant"), ident), (base.role("pere"), base.intern("zed"))])
    return ident


def relies(base, court: str, long: str) -> bool:
    """Les deux liens sont-ils écrits : `court →precise→ long` et `long →generalise→ court` ?"""
    precise, generalise = base.vocabulary_id("precise"), base.vocabulary_id("generalise")
    if precise is None or generalise is None:
        return False
    c, l = base.id(court), base.id(long)
    return (l, 1) in base.links(c, precise) and (c, 1) in base.links(l, generalise)


def test_outils():
    assert mots_de_graphie("Catherine de' Medici") == ("catherine", "de", "medici")
    assert mots_de_graphie("catherine de medici") == ("catherine", "de", "medici")
    assert mots_de_graphie("leopoldo torres ríos") == mots_de_graphie("leopoldo torres rios")
    assert mots_de_graphie("eleanor of castile") == ("eleanor", "castile")
    assert mots_et_of("john grey of groby") == (("john", "grey", "groby"), frozenset({2}))
    assert nom_assez_long(("napoleon", "alexandre", "berthier"))
    assert not nom_assez_long(("bjork",)) and not nom_assez_long(("clovis", "ii")) and not nom_assez_long(("duke", "konrad"))
    assert suite_permise(("2nd", "prince", "wagram"))
    assert suite_permise(("earl", "carrick"), frozenset({1}))
    assert suite_permise(("groby",), frozenset({0}))
    assert suite_permise(("queen", "portugal"), lieux={("portugal",)})
    assert not suite_permise(("queen", "silvia"))
    assert not suite_permise(("olmos",)) and not suite_permise(("jr",)) and not suite_permise(("i",)) and not suite_permise(("2nd",))
    assert not suite_permise(("part", "2")) and not suite_permise(("house",), frozenset({0}))


def test_rang_meme_motif_que_le_marcheur():
    """Les règles de rang sont celles du marcheur (`marcheur.RANG_DE_NOM`) : un rang ne se confond jamais avec un autre."""
    from intellect.marcheur import RANG_DE_NOM
    assert RANG.pattern == RANG_DE_NOM.pattern


def test_debut_napoleon_berthier():
    """Le nom court du père (une mention) et le nom long de son article : relié dans les deux sens."""
    base = base_vide()
    personne(base, "napoléon alexandre berthier")
    personne(base, "napoléon alexandre berthier 2nd prince of wagram")
    rapport = Precisions(base).appliquer()
    assert rapport["par_regle"] == {"debut": 1}
    assert relies(base, "napoléon alexandre berthier", "napoléon alexandre berthier 2nd prince of wagram")


def test_fin_apres_un_titre_et_graphie():
    base = base_vide()
    for nom in ("kim jong un", "supreme leader kim jong un", "catherine de medici", "catherine de' medici", "william wellman",
                "william a. wellman"):
        personne(base, nom)
    Precisions(base).appliquer()
    assert relies(base, "kim jong un", "supreme leader kim jong un")
    assert relies(base, "catherine de medici", "catherine de' medici")
    assert relies(base, "william wellman", "william a. wellman")


def test_un_mot_seul_jamais_relie():
    """« björk » n'a qu'un mot : « icelandic musician björk » ne se relie pas à lui ; « clovis ii » (un porteur et un rang) non plus."""
    base = base_vide()
    for nom in ("björk", "icelandic musician björk", "clovis ii", "clovis ii king neustria"):
        personne(base, nom)
    assert Precisions(base).appliquer()["paires"] == 0


def test_rangs_differents_jamais_relies():
    """1st / 2nd, jr / sr, un numéral de règne juste après le nom : jamais ; deux longs de rangs différents pour un même court : aucun."""
    base = base_vide()
    for nom in ("arthur gore 1st earl of arran", "arthur gore 2nd earl of arran", "john smith", "john smith jr", "john smith sr",
                "louis philippe", "louis philippe i", "henry nevill", "henry nevill 6th baron bergavenny", "henry nevill 9th baron bergavenny"):
        personne(base, nom)
    passe = Precisions(base)
    assert passe.appliquer()["paires"] == 0
    assert passe.compteurs["noms_courts_a_rangs_differents"] == 1


def test_nom_trop_commun():
    """Un court contenu dans plus de `CIBLES_MAX` noms longs n'est relié à aucun."""
    base = base_vide()
    personne(base, "john grey")
    lieux = ["groby", "codnor", "rotherfield", "wilton", "ruthin", "powis"][: CIBLES_MAX + 1]
    for lieu in lieux:
        personne(base, f"john grey of {lieu}")
    passe = Precisions(base)
    assert passe.appliquer()["paires"] == 0
    assert passe.compteurs["noms_courts_trop_communs"] == 1
    base2 = base_vide()
    personne(base2, "john grey")
    personne(base2, "john grey of groby")
    assert Precisions(base2).appliquer()["paires"] == 1


def test_pas_de_court_long_autre_court():
    """Deux courts non emboîtés d'un même long : un seul reste (« kim jong » et « jong un » dans « kim jong un »)."""
    base = base_vide()
    passe = Precisions(base)
    noms = {1: ("kim", "jong"), 2: ("jong", "un"), 3: ("kim", "jong", "un"), 4: ("kim", "jong", "un", "x")}
    gardees = passe.emboites({(1, 3): "debut", (2, 3): "fin"}, noms)
    assert len(gardees) == 1
    assert passe.emboites({(1, 4): "debut", (3, 4): "debut"}, noms) == {(1, 4): "debut", (3, 4): "debut"}


def test_homonymes_de_la_cle_non_touches():
    """« the uninvited guest » (forme courte partagée, liens alias vers des clés à parenthèse) ne devient jamais un nom court ; les
    clés à parenthèse non plus."""
    base = base_vide()
    court = personne(base, "the uninvited guest")
    for annee in (1923, 1924):
        cle = personne(base, f"the uninvited guest ({annee} film)")
        base.accumulate(court, base.role("alias"), cle, 1)
    personne(base, "the uninvited guest duke")
    passe = Precisions(base)
    assert passe.appliquer()["paires"] == 0
    assert passe.compteurs["exclus_homonymes"] == 1


def test_pas_une_personne_et_lieu():
    """Deux noms sans fait de personne (« fright night », « fright night part 2 ») ne se relient pas ; un lieu non plus."""
    base = base_vide()
    for nom in ("fright night", "fright night duke"):
        base.accumulate(base.intern(nom), base.role("assoc"), base.intern("film"), 1)
    assert Precisions(base).appliquer()["paires"] == 0


def test_drapeaux(monkeypatch):
    monkeypatch.delenv("CORTEX_SANS_PRECISIONS", raising=False)
    monkeypatch.delenv("CORTEX_PRECISIONS", raising=False)
    assert regles_actives() == {"graphie", "titres", "debut", "fin", "milieu", "intercale"}
    monkeypatch.setenv("CORTEX_PRECISIONS", "graphie")
    assert regles_actives() == {"graphie"}
    monkeypatch.setenv("CORTEX_SANS_PRECISIONS", "1")
    assert regles_actives() == set()
    base = base_vide()
    personne(base, "napoléon alexandre berthier")
    personne(base, "napoléon alexandre berthier 2nd prince of wagram")
    assert preciser_si_demande(base)["paires"] == 0
    assert base.vocabulary_id("precise") is None


def test_verificateur_chaine_continue_par_le_saut():
    """La chaîne « grand-père paternel » : le premier « father » atteint le nom court, le second est sur le nom long ; coupée sans le lien,
    continue avec un saut `precise`."""
    from ingestion.precisions import VerificateurDeChaine, classe_de_coupure
    base = base_vide()
    parent, enfant, pere = base.intern("parent"), base.role("enfant"), base.role("pere")
    base.event(parent, [(enfant, base.intern("louis berthier junior")), (pere, base.intern("napoléon alexandre berthier"))])
    base.event(parent, [(enfant, base.intern("napoléon alexandre berthier 2nd prince of wagram")),
                        (pere, base.intern("louis alexandre berthier"))])
    question = {"question": "Who is the paternal grandfather of Louis Berthier Junior?", "type": "inference", "context": [],
                "answer": "Louis-Alexandre Berthier",
                "evidences": [["Louis Berthier Junior", "father", "Napoléon Alexandre Berthier"],
                              ["Napoléon Alexandre Berthier, 2nd Prince of Wagram", "father", "Louis-Alexandre Berthier"]]}
    avant = VerificateurDeChaine(base).suivre(question)
    assert not avant["continue"] and avant["coupure"]["bond"] == 1
    assert classe_de_coupure(avant["coupure"]["atteints"], avant["coupure"]["porteurs"]) == "plus court"
    Precisions(base).appliquer()
    apres = VerificateurDeChaine(base).suivre(question)
    assert apres["continue"] and apres["sauts"] == ["direct", "precise"]
    assert not VerificateurDeChaine(base, sauts=("alias",)).suivre(question)["continue"]
