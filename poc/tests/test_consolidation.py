"""Vérifie la consolidation (ingestion/consolidation.py) sur des bases minuscules écrites à la main."""
from __future__ import annotations

import takalaya

from ingestion.consolidation import Consolidation, consolider_si_demande, date_sous, fragment_du_sujet, mots_du_nom, regles_actives
from ingestion.vers_takalaya import FAMILLES


def base_vide():
    return takalaya.Takalaya("en", **FAMILLES)


def ecrire_parent(base, enfant: str, role: str, parent: str, fois: int = 1, document: str | None = None) -> int:
    """Écrit `fois` fois l'événement `parent{enfant: …, <role>: …}`, avec le titre du document pour provenance ; rend son id."""
    ev = None
    for _ in range(fois):
        ev = base.event(base.intern("parent"), [(base.role("enfant"), base.intern(enfant)), (base.role(role), base.intern(parent))])
        if document:
            base.add_provenance(ev, base.intern_in("doc", document))
    return ev


def comptes_des_parents(base, enfant: str, role: str) -> dict[str, int]:
    e = base.id(enfant)
    out = {}
    for ev in base.occurrences_all(e):
        if base.head(ev) == base.id("parent") and base.part(ev, base.vocabulary_id("enfant")) == e:
            p = base.part(ev, base.vocabulary_id(role))
            if p is not None:
                out[base.name(p)] = base.compound_count(ev)
    return out


def test_outils():
    assert mots_du_nom("Renée Saint- Cyr") == {"renée", "saint", "cyr"}
    assert date_sous("19040000", "19040408") and date_sous("19040400", "19040408")
    assert not date_sous("19040000", "19050408") and not date_sous("19040408", "19040408")
    sujet = mots_du_nom("robert count of eu")
    assert fragment_du_sujet("robert count", sujet) and fragment_du_sujet("robert", sujet)
    assert not fragment_du_sujet("william i count of eu", sujet)
    assert not fragment_du_sujet("george nevill", mots_du_nom("george nevill 12th baron bergavenny"))
    assert fragment_du_sujet("hibbert newton binney", mots_du_nom("hibbert newton binney"))


def test_graphies_de_memes_mots_une_seule_lue_et_alias():
    """« renée saint- cyr » et « renée saint cyr » : la même mère ; une reste, l'autre passe à 0 et devient un alias."""
    base = base_vide()
    ecrire_parent(base, "georges lautner", "mere", "renée saint- cyr")
    ecrire_parent(base, "georges lautner", "mere", "renée saint cyr")
    Consolidation(base, regles={"graphies", "choix"}, relations=("mere",)).appliquer()
    comptes = comptes_des_parents(base, "georges lautner", "mere")
    assert sorted(comptes.values()) == [0, 1]
    garde = next(n for n, c in comptes.items() if c == 1)
    perdu = next(n for n, c in comptes.items() if c == 0)
    assert (base.id(perdu), 1) in base.links(base.id(garde), base.vocabulary_id("alias"))


def test_choix_par_le_compte_et_egalite_gardee():
    base = base_vide()
    ecrire_parent(base, "bonne of bourbon", "pere", "peter i duke of bourbon", fois=2)
    ecrire_parent(base, "bonne of bourbon", "pere", "amadeus viii duke of savoy")
    ecrire_parent(base, "catherine", "pere", "arnold of guelders")
    ecrire_parent(base, "catherine", "pere", "james ii of scotland")
    Consolidation(base, regles={"graphies", "choix"}, relations=("pere",)).appliquer()
    assert comptes_des_parents(base, "bonne of bourbon", "pere") == {"peter i duke of bourbon": 2, "amadeus viii duke of savoy": 0}
    assert comptes_des_parents(base, "catherine", "pere") == {"arnold of guelders": 1, "james ii of scotland": 1}   # pas de choix au hasard


def test_un_fragment_du_sujet_perd():
    """« robert count » et « robert » (le sujet mal lu) font une grappe de compte 2 ; le vrai père, au compte 1, gagne quand même."""
    base = base_vide()
    for parent in ("robert count", "robert", "william i count of eu"):
        ecrire_parent(base, "robert count of eu", "pere", parent)
    Consolidation(base, regles={"graphies", "choix"}, relations=("pere",)).appliquer()
    assert comptes_des_parents(base, "robert count of eu", "pere") == {"robert count": 0, "robert": 0, "william i count of eu": 1}


def test_l_article_du_sujet_gagne_et_les_homonymes_ne_sont_pas_tranches():
    base = base_vide()
    ecrire_parent(base, "yuen woo ping", "pere", "jackie chan", fois=2, document="Yuen Siu-tien")
    ecrire_parent(base, "yuen woo ping", "pere", "yuen siu tien", document="Yuen Woo-ping")
    ecrire_parent(base, "philip of ibelin", "pere", "guy of ibelin", fois=2, document="Philip of Ibelin (died 1318)")
    ecrire_parent(base, "philip of ibelin", "pere", "balian of ibelin", document="Philip of Ibelin (1180–1227)")
    Consolidation(base, regles={"graphies", "choix"}, relations=("pere",)).appliquer()
    assert comptes_des_parents(base, "yuen woo ping", "pere") == {"jackie chan": 0, "yuen siu tien": 1}
    assert comptes_des_parents(base, "philip of ibelin", "pere") == {"guy of ibelin": 2, "balian of ibelin": 1}


def test_dates_la_plus_precise_reste():
    base = base_vide()
    naissance, date = base.role("naissance"), base.intern("date")
    sujet = base.intern("scott r. dunlap")
    precise = base.quantity(date, base.number("18920620"), None)
    annee = base.quantity(date, base.number("18920000"), None)
    base.accumulate(sujet, naissance, precise, 1)
    base.accumulate(sujet, naissance, annee, 2)
    Consolidation(base, regles={"dates"}, relations=("naissance",)).appliquer()
    assert dict(base.links(sujet, naissance)) == {precise: 1, annee: 0}


def test_le_temoin_ne_touche_rien(monkeypatch):
    monkeypatch.setenv("CORTEX_SANS_CONSOLIDATION", "1")
    assert regles_actives() == set()
    base = base_vide()
    ecrire_parent(base, "bonne of bourbon", "pere", "peter i duke of bourbon", fois=2)
    ecrire_parent(base, "bonne of bourbon", "pere", "amadeus viii duke of savoy")
    assert consolider_si_demande(base) == {"regles": []}
    assert comptes_des_parents(base, "bonne of bourbon", "pere")["amadeus viii duke of savoy"] == 1
    monkeypatch.setenv("CORTEX_SANS_CONSOLIDATION", "")
    monkeypatch.setenv("CORTEX_CONSOLIDATION", "choix")
    assert regles_actives() == {"choix"}
