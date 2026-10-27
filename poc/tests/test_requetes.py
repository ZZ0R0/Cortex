"""Vérifie l'exécuteur des requêtes en texte (intellect/requetes.py) sur une base minuscule : resolve, follow avec les comptes et les
graphies, compare, same, duration, les erreurs rendues en texte, et le regroupement des graphies d'une même valeur."""
from __future__ import annotations

from base_interaction import base_et_executeur

from intellect.requetes import Executeur, Graphies, Session


def _demander(ex, s, requete):
    r = ex.executer(requete, s)
    assert not r.erreur, (requete, r.texte)
    return r


def test_resolve_et_follow():
    """« Polish-Russian War (Film) » → le film ; director → Xawery Żuławski ; mother → Małgorzata Braunek, avec la graphie du texte."""
    _, ex = base_et_executeur()
    s = Session()
    film = _demander(ex, s, 'resolve("Polish-Russian War (Film)")').valeurs[0]
    assert film.texte == "Polish-Russian War"
    r = _demander(ex, s, f'follow({film.repere}, "director")')
    assert r.valeurs[0].texte == "Xawery Żuławski" and r.valeurs[0].compte >= 1
    assert r.texte.startswith(f"{r.valeurs[0].repere} Xawery Żuławski (")
    mere = _demander(ex, s, f'follow({r.valeurs[0].repere}, "mother")')
    assert mere.valeurs[0].texte == "Małgorzata Braunek"
    naissance = _demander(ex, s, f'follow({r.valeurs[0].repere}, "date of birth")')
    assert naissance.valeurs[0].texte == "22 December 1971" and naissance.valeurs[0].iso == "1971-12-22"


def test_compare_same_duration():
    """2003 > 1932 ; Chine et États-Unis : no ; une valeur avec elle-même : yes ; la durée entre 1959 et 1971 : 12 ans."""
    _, ex = base_et_executeur()
    s = Session()
    b = _demander(ex, s, 'resolve("Blind Shaft")').valeurs[0]
    m = _demander(ex, s, 'resolve("The Mask Of Fu Manchu")').valeurs[0]
    p1 = _demander(ex, s, f'follow({b.repere}, "publication date")').valeurs[0]
    p2 = _demander(ex, s, f'follow({m.repere}, "publication date")').valeurs[0]
    c = _demander(ex, s, f"compare({p1.repere}, {p2.repere})")
    assert c.decision == ">" and c.texte == f"{p1.repere} 2003 > {p2.repere} 1932"
    pays1 = _demander(ex, s, f'follow({b.repere}, "country of origin")').valeurs[0]
    pays2 = _demander(ex, s, f'follow({m.repere}, "country of origin")').valeurs[0]
    assert _demander(ex, s, f"same({pays1.repere}, {pays2.repere})").texte == "no"
    assert _demander(ex, s, f"same({pays1.repere}, {pays1.repere})").texte == "yes"
    li = _demander(ex, s, f'follow({b.repere}, "director")').valeurs[0]
    d1 = _demander(ex, s, f'follow({li.repere}, "date of birth")').valeurs[0]
    x = _demander(ex, s, 'resolve("Xawery Żuławski")').valeurs[0]
    d2 = _demander(ex, s, f'follow({x.repere}, "date of birth")').valeurs[0]
    duree = _demander(ex, s, f"duration({d1.repere}, {d2.repere})")
    assert duree.texte == "$1 12 years" and "$1" in s.reperes
    assert _demander(ex, s, "compare($1, $1)").decision == "="


def test_les_deux_formes():
    """La forme séparée par des blancs (celle que le modèle écrit) et la forme d'appel donnent le même résultat."""
    _, ex = base_et_executeur()
    s = Session()
    a = ex.executer("resolve Polish-Russian War (Film)", s)
    b = ex.executer('resolve("Polish-Russian War (Film)")', s)
    assert a.texte == b.texte and not a.erreur
    film = a.valeurs[0].repere
    assert ex.executer(f"follow {film} director", s).texte == ex.executer(f'follow({film}, "director")', s).texte
    assert ex.executer(f"follow {film}", s).texte == "error: malformed query"
    assert ex.executer("compare #1", s).texte == "error: malformed query"


def test_erreurs_en_texte():
    """Un id jamais lu, une relation inconnue, une requête mal écrite, un appel inconnu : un texte d'erreur, jamais une exception."""
    _, ex = base_et_executeur()
    s = Session()
    assert ex.executer('follow(#1, "director")', s).texte == "error: unknown #1"
    film = ex.executer('resolve("Blind Shaft")', s).valeurs[0]
    assert ex.executer(f'follow({film.repere}, "favourite colour")', s).texte == 'error: unknown relation "favourite colour"'
    assert ex.executer("follow(#", s).texte == "error: malformed query"
    assert ex.executer('fly("Blind Shaft")', s).texte == 'error: unknown call "fly"'
    assert ex.executer('resolve("Nobody Here At All")', s).texte == "none"
    assert ex.executer('resolve("Rock \\"N\\" Roll")', s).texte == "none"      # les guillemets échappés se lisent


def test_dates_et_graphies():
    """L'ordre de deux dates de précisions différentes, les années décimales, la graphie d'un titre et du texte."""
    assert Executeur.ordre_des_dates("1932", "1932-05-01") == "="
    assert Executeur.ordre_des_dates("1516-06-12", "1517") == "<"
    assert Executeur.ordre_des_dates("-0044", "0014") == "<"
    assert abs(Executeur.annees("1932") - 1932.5) < 1e-9
    g = Graphies.depuis_titres(["Ernest I, Prince of Anhalt-Dessau", "Fame (1936 film)"])
    assert g.graphie("ernest i prince of anhalt dessau") == "Ernest I, Prince of Anhalt-Dessau"
    assert g.graphie("fame (1936 film)") == "Fame (1936 film)"
    g.indexer_texte(["He was born in Missoula, Montana in 1946."], {"missoula montana"})
    assert g.graphie("missoula montana") == "Missoula, Montana"
    assert g.graphie("film director") == "film director"


def test_regrouper_les_graphies():
    """Deux graphies d'un même lieu (« xi'an » et « xi'an shaanxi ») ne font pas une égalité : une valeur, comptes additionnés."""
    t, ex = base_et_executeur()
    import takalaya  # noqa: F401
    a, b = t.intern("xi'an"), t.intern("xi'an shaanxi")
    c = t.intern("beitar jerusalem")
    assert ex.regrouper([(a, 1), (b, 1)]) == [(b, 2)]
    assert len(ex.regrouper([(a, 2), (c, 2)])) == 2
