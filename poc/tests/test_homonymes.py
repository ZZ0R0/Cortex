"""Les alias entre deux entités distinctes (PLAN §8.8, « Les homonymes absorbés par les alias », 26 octobre 2026) : la passe
`ingestion.homonymes` les remet à 0 et écrit `precise` / `generalise` à la place ; les lecteurs du banc ne les traversent plus."""
from __future__ import annotations

import takalaya

from ingestion.homonymes import Homonymes, contenu, meme_entite_possible, porteurs, regles_actives
from ingestion.vers_takalaya import FAMILLES
from mesures.banc_extracteur import titres_apparentes
from mesures.couverture import Chemins, lemmes_autre_chose


def _base(liens: list[tuple[str, str, str]]):
    """Une base où chaque triplet (source, rôle, cible) est un lien de compte 1, plus un fait de mère sur le nœud court."""
    t = takalaya.Takalaya("en", **FAMILLES)
    for s, r, c in liens:
        t.accumulate(t.intern(s), t.role(r), t.intern(c), 1)
    return t


def test_porteurs_et_meme_entite():
    assert porteurs("henry iv of france") == {"henry", "france"}
    assert porteurs("emperor henry iv") == {"henry"}
    assert meme_entite_possible("emperor henry iv", "henry iv of france")            # un titre de plus : peut-être le même
    assert not meme_entite_possible("henry iv of france", "henry iv of castile")       # deux rois
    assert not meme_entite_possible("james tuchet 5th earl of castlehaven", "james tuchet 6th earl of castlehaven")  # rangs différents
    assert contenu("henry iv", "henry iv of france") and not contenu("henry iv of france", "henry iv")


def test_noeud_partage_retire_et_precise():
    # `henry iv` : alias de trois noms longs dont deux ne peuvent pas être la même personne → partagé
    t = _base([("henry iv of france", "alias", "henry iv"), ("henry iv of castile", "alias", "henry iv"),
               ("emperor henry iv", "alias", "henry iv"),
               # `edward iii` : ses deux noms longs peuvent être le même roi → pas partagé, l'alias reste
               ("king edward iii", "alias", "edward iii"), ("edward iii of england", "alias", "edward iii")])
    rapport = Homonymes(t, regles={"partage", "articles"}).appliquer()
    alias, precise, generalise = t.vocabulary_id("alias"), t.vocabulary_id("precise"), t.vocabulary_id("generalise")
    court, france = t.id("henry iv"), t.id("henry iv of france")
    assert t.weight(france, alias, court) == 0                                       # retiré (compte 0, rien n'est supprimé)
    assert t.weight(court, precise, france) == 1 and t.weight(france, generalise, court) == 1
    assert t.weight(t.id("king edward iii"), alias, t.id("edward iii")) == 1         # gardé
    assert rapport["alias_retires"] == 3 and rapport["par_regle"] == {"partage": 3}
    # les chemins gratuits du banc ne passent plus de `henry iv of france` à `henry iv`
    assert Chemins(t, 50).gratuits(france) == {france}


def test_autre_graphie_d_un_nom_long_n_est_pas_un_partage():
    # `henry iv of france` a deux voisins, `henri iv` et `henry iv` : aucun ne le contient → il n'est pas « partagé »
    t = _base([("henry iv of france", "alias", "henri iv"), ("henry iv of france", "alias", "henry iv")])
    Homonymes(t, regles={"partage"}).appliquer()
    assert t.weight(t.id("henry iv of france"), t.vocabulary_id("alias"), t.id("henri iv")) == 1


def test_deux_articles():
    # « Henry Ford » et « Henry Ford II » sont deux articles : leur alias relie deux personnes ; « charles saunders →alias→ charles joel
    # saunders » (un seul article) reste
    t = _base([("henry ford ii", "alias", "henry ford"), ("charles saunders", "alias", "charles joel saunders")])
    Homonymes(t, titres=["Henry Ford", "Henry Ford II", "Charles Saunders"], regles={"articles"}).appliquer()
    alias = t.vocabulary_id("alias")
    assert t.weight(t.id("henry ford ii"), alias, t.id("henry ford")) == 0
    assert t.weight(t.id("henry ford"), t.vocabulary_id("precise"), t.id("henry ford ii")) == 1
    assert t.weight(t.id("charles saunders"), alias, t.id("charles joel saunders")) == 1


def test_regles_par_defaut(monkeypatch):
    assert regles_actives() == {"partage", "articles"}
    monkeypatch.setenv("CORTEX_SANS_HOMONYMES", "1")
    assert regles_actives() == set()


def test_lemmes_autre_chose():
    assert lemmes_autre_chose("a dream or two ago", "dream")
    assert lemmes_autre_chose("james i", "james")
    assert lemmes_autre_chose("the iron man", "iron man")
    assert not lemmes_autre_chose("philip ii count of nevers", "philip ii count never")
    assert not lemmes_autre_chose("u.s", "u.s.")


def test_titres_apparentes_pas_quand_le_nom_a_son_paragraphe():
    q = {"context": [["The Condemned", []], ["The Condemned 2", []]]}
    assert titres_apparentes("The Condemned", q) == []
    q = {"context": [["Thomas Ashton (divine)", []], ["Thomas Ashton, 3rd Baron Ashton of Hyde", []]]}
    assert titres_apparentes("Thomas John Ashton, 3rd Baron Ashton of Hyde", q) == ["Thomas Ashton, 3rd Baron Ashton of Hyde"]
    q = {"context": [["Henry III, Holy Roman Emperor", []], ["Beatrice I, Abbess of Quedlinburg", []]]}
    assert titres_apparentes("Henry III", q) == ["Henry III, Holy Roman Emperor"]       # la partie avant la virgule


def test_gratuits_ignorent_un_alias_a_zero():
    t = _base([("a b", "alias", "a c")])
    t.replace(t.id("a b"), t.vocabulary_id("alias"), t.id("a c"), 0)
    assert Chemins(t, 50).gratuits(t.id("a b")) == {t.id("a b")}
