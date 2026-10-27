"""La base minuscule des tests du modèle d'interaction (`test_requetes.py`, `test_interaction_trajectoires.py`, `test_interaction_modele.py`) :
cinq articles ingérés comme le corpus, et l'exécuteur des requêtes avec les graphies lues dans ces articles."""
from __future__ import annotations

from functools import lru_cache

DOCS = [("Polish-Russian War", "Polish-Russian War is a 2009 Polish film directed by Xawery Żuławski."),
        ("Xawery Żuławski", "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. "
                            "He is the son of actress Małgorzata Braunek and director Andrzej Żuławski."),
        ("Blind Shaft", "Blind Shaft is a 2003 Chinese film directed by Li Yang."),
        ("The Mask of Fu Manchu", "The Mask of Fu Manchu is a 1932 American film directed by Charles Brabin."),
        ("Li Yang", "Li Yang (born 1959 in Xi'an) is a Chinese film director.")]


@lru_cache(maxsize=1)
def base_et_executeur():
    """(base, exécuteur) : la base ingérée une fois par session de tests."""
    import takalaya
    from cortex.analyse import analyser
    from ingestion.vers_takalaya import FAMILLES, Ingestion
    from intellect.requetes import Executeur, Graphies, cle_de_mots

    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for (titre, _), mots in zip(DOCS, analyser([texte for _, texte in DOCS])):
        ing.document(mots, titre)
    g = Graphies.depuis_titres([titre for titre, _ in DOCS])
    noms = {cle_de_mots(t.name(i)) for i in range(1, t.allocated()) if not t.is_compound(i) and t.name(i)}
    g.indexer_texte([texte for _, texte in DOCS], noms)
    return t, Executeur(t, g, titres=[titre for titre, _ in DOCS])
