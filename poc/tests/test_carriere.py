"""Vérifie la carrière (ingestion/regles/carriere.py) : l'employeur, l'établissement d'études et la distinction écrits depuis un nom de
métier, de diplôme ou de lauréat, sur des phrases réelles des contextes de 2Wiki ; et ce qui ne doit rien donner."""
from __future__ import annotations

from cortex.analyse import analyser
from ingestion.dates import detecter_dates
from ingestion.entites import fusionner_noms_propres, fusionner_titre, propager_sujet_relatives, ramener_pronoms
from ingestion.regles.carriere import nom_de_l_organisation, regle
from ingestion.vers_takalaya import REGLES_RELATIONS


def _preparer(mots, titre):
    """Le prétraitement de l'ingestion, sans les groupes nominaux ni l'identité : dates, noms propres, titre, pronoms, relatives."""
    return propager_sujet_relatives(ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre))


def _evenements(paragraphe: str, titre: str) -> set[tuple]:
    """Les événements de la règle sur un paragraphe (une chaîne, une ou plusieurs phrases ; la première nomme l'article, sans quoi
    `lieux._Contexte` considère que le texte ne parle pas de lui)."""
    mots = _preparer(next(analyser([paragraphe])), titre)
    return {(v, tuple(p)) for v, p, _ in regle(mots, titre)[0]}


def test_regle_inscrite():
    assert regle in REGLES_RELATIONS


def test_metier_et_organisation():
    # l'attribut d'une relative (« who is Evan Pugh Professor at … ») : le sujet est celui de la copule principale
    ev = _evenements("Moses Hung-Wai Chan is a Chinese-American physicist who is Evan Pugh Professor at Pennsylvania State University.",
                     "Moses H. W. Chan")
    assert ("work", (("agent", "moses h. w. chan"), ("lieu", "pennsylvania state university"))) in ev, ev
    # sous une sous-unité d'enseignement, « of » nomme une discipline, pas l'employeur
    ev = _evenements("Krishan Kumar (born 1942 in Trinidad and Tobago) is a British sociologist who is currently Chair of the Department of "
                     "Sociology at the University of Virginia.", "Krishan Kumar (sociologist)")
    assert not any(p[1][1] == "sociology" for _, p in ev), ev
    # l'objet de « as » d'un verbe, sous une sous-unité (« at the Paris office of IG Farben »)
    ev = _evenements("Prince Bernhard of Lippe-Biesterfeld was a Dutch prince. He studied law and worked as an executive secretary at the "
                     "Paris office of IG Farben.",
                     "Prince Bernhard of Lippe-Biesterfeld")
    assert any(v == "work" and "farben" in p[1][1] for v, p in ev), ev


def test_diplome_et_laureat():
    ev = _evenements("Manfred Kirchheimer is a documentary film maker. After receiving a B.A. from the City College of New York in 1952, "
                     "he worked primarily as a film editor.",
                     "Manfred Kirchheimer")
    assert any(v == "study" and p[0] == ("agent", "manfred kirchheimer") and "city college" in p[1][1] for v, p in ev), ev
    ev = _evenements("Tanvir Mokammel is a Bangladeshi filmmaker. He is the recipient of Ekushey Padak in 2017.", "Tanvir Mokammel")
    assert ("receive", (("agent", "tanvir mokammel"), ("patient", "ekushey padak"))) in ev, ev


def test_rien_sans_employeur_ni_etudes():
    # une personne après « for » n'est pas un employeur ; un doctorat honorifique ne dit pas où il a étudié
    assert not any(v == "work" for v, _ in _evenements("John Roberts is an American lawyer. He worked as a law clerk for Circuit Judge Henry Friendly.",
                                                     "John Roberts"))
    assert not any(v == "study" for v, _ in _evenements("Fred Frith is an English musician. In 2010 he received an honorary doctorate from the "
                                                         "University of Huddersfield.",
                                                         "Fred Frith"))
    # « president of France » : un pays n'est pas un employeur
    assert not any(v == "work" for v, _ in _evenements("Jacques Chirac was a French politician. He was president of France from 1995 to 2007.",
                                                     "Jacques Chirac"))


def test_nom_de_l_organisation():
    """« for the Irish News » : la fusion laisse « irish » hors du nom ; le nom écrit le reprend."""
    mots = _preparer(next(analyser(["Ian Knox is a political cartoonist for the Irish News."])), "Ian Knox")
    k = next(i for i, m in enumerate(mots) if m.base == "news")
    assert nom_de_l_organisation(mots, k) == "irish news"
