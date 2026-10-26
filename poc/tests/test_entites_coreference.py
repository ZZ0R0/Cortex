"""Vérifie la coréférence au-delà des pronoms (ingestion/entites.py, §8.2.2 du plan) : « the band », « the director », « his father »,
« Hamasaki » ramenés à l'entité qu'ils désignent — sur des paragraphes réels des contextes de 2Wiki, puis dans takalaya."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.dates import detecter_dates
from ingestion.entites import (fusionner_noms_propres, fusionner_titre, nom_de_famille_du_titre, propager_sujet_relatives,
                               ramener_nom_de_famille, ramener_parents, ramener_pronoms, ramener_references, ramener_sujet_au_titre,
                               ramener_type, types_du_titre)
from ingestion.regles.parente import regle as parente
from ingestion.vers_takalaya import FAMILLES, Ingestion


def preparer(mots, titre):
    """Le prétraitement d'`operations_du_document` jusqu'à l'appel de `ramener_references` : dates, noms propres, titre, pronoms, sujet au
    titre, relatives (sans les groupes nominaux)."""
    mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
    mots, _ = ramener_sujet_au_titre(mots, titre)
    return propager_sujet_relatives(mots)


def faits_avant_de(mots, titre):
    """Ce que `operations_du_document` passe à `ramener_references` : les événements de la règle de parenté sur les mots d'avant `fin`."""
    return lambda fin: parente(mots[:fin], titre)[0]


def sujets_de(mots, verbe):
    """Les bases des sujets (nsubj / nsubjpass) du premier mot de base `verbe`."""
    v = next(i for i, m in enumerate(mots) if m.base == verbe and m.categorie == "VERB")
    return sorted(m.base for m in mots if m.gouverneur == v and m.relation in ("nsubj", "nsubjpass"))


# (titre, paragraphe) — des paragraphes réels du dev de 2Wiki
TELUS = ("Telus", "Telus Communications( stylized as TELUS) is a Canadian national telecommunications company that provides a wide range of "
         "telecommunications products and services. The company is based in the Vancouver, British Columbia area.")
JESSAMINE = ("Jessamine (band)", "Jessamine was an American post- rock band, that recorded three albums for Kranky records between 1994 and 1998. "
             "These singles were later collected by the band on a self- released compilation album in 1997.")
HEAVEN = ("The Working Class Goes to Heaven", "The Working Class Goes to Heaven( released in the US as Lulu the Tool) is a 1971 political drama "
          "film directed by Elio Petri. It depicts a factory worker's realisation of his own condition. The film competed at the 1972 Cannes Film "
          "Festival.")
LESZCZYNSKI = ("Witold Leszczyński", "Witold Leszczyński (16 August 1933 – 1 September 2007) was a Polish film director. The director died during "
               "the shoot of his film.")
HAMASAKI = ("Ayumi Hamasaki", "Born and raised in Fukuoka, Fukuoka Prefecture, Hamasaki moved to Tokyo at fourteen in 1993 to pursue a career in "
            "singing and acting. In 1998, Hamasaki released her debut single \"Poker Face\" and debut major-label album \"A Song for XX\". The album "
            "debuted at the top of the Oricon charts and remained there for five weeks.")
FOX_LANE = ("James Fox-Lane", "James Fox-Lane (August 1756 – 7 April 1821), known as James Fox until 1773, was an English landed gentleman. He was "
            "the oldest son of Sackville Fox of East Horsley, Surrey, and his wife Ann Holloway. His father died in 1760 and left him his estate in "
            "Surrey.")
LINCOLN = ("Robert Todd Lincoln", "Robert Todd Lincoln (August 1, 1843 – July 26, 1926) was an American politician, lawyer, and businessman. The "
           "first son of President Abraham Lincoln and Mary Todd Lincoln, Robert Lincoln was born in Springfield, Illinois. After the war, Lincoln "
           "married Mary Eunice Harlan, and they had three children together.")
SAVILE = ("Augustus William Lumley-Savile", "Augustus William Lumley- Savile (1829, London – 13 April 1887, Cannes) was an English landowner. The "
          "estates were inherited by his brother Savile who assumed the surname of Savile only.")
WUNNA = ("Wunna", "Maung Wunna was a Burmese director and writer. He came from a family heavily involved in the entertainment industry—his father "
         "Thadu was a director and his brother Thu Maung was a prominent singer and actor.")

PARAGRAPHES = [TELUS, JESSAMINE, HEAVEN, LESZCZYNSKI, HAMASAKI, FOX_LANE, LINCOLN, SAVILE, WUNNA]
ANALYSES = dict(zip([t for t, _ in PARAGRAPHES], analyser([p for _, p in PARAGRAPHES])))


def prepare(cas):
    titre = cas[0]
    return titre, preparer(ANALYSES[titre], titre)


def test_types_du_titre():
    """Le type du titre vient de la première copule (« is a … company », « was a … band », « was a Polish film director ») ou de la
    parenthèse (« (band) ») ; un article de personne a sa profession pour type."""
    assert "company" in types_du_titre(prepare(TELUS)[1], "Telus")
    assert "band" in types_du_titre(prepare(JESSAMINE)[1], "Jessamine (band)")
    assert "film" in types_du_titre(prepare(HEAVEN)[1], "The Working Class Goes to Heaven")
    assert "director" in types_du_titre(prepare(LESZCZYNSKI)[1], "Witold Leszczyński")
    assert "film" not in types_du_titre(prepare(HAMASAKI)[1], "Ayumi Hamasaki")   # pas de copule sur le titre : aucun type


def test_the_company_the_band_the_film():
    """Cas (a) : « The company is based … » → telus ; « collected by the band » → jessamine ; « The film competed » → le titre, bien que
    `ramener_pronoms` n'y ait pas vu une œuvre (la racine n'est « be » qu'après `ramener_sujet_au_titre`)."""
    titre, mots = prepare(TELUS)
    mots = ramener_type(mots, titre, types_du_titre(mots, titre))
    assert sujets_de(mots, "base") == ["telus"]
    titre, mots = prepare(JESSAMINE)
    mots = ramener_type(mots, titre, types_du_titre(mots, titre))
    assert any(m.base == "jessamine" and m.relation == "pobj" for m in mots)   # « by the band »
    titre, mots = prepare(HEAVEN)
    assert "the working class goes to heaven" not in sujets_de(mots, "compete")   # avant : « film »
    mots = ramener_type(mots, titre, types_du_titre(mots, titre))
    assert sujets_de(mots, "compete") == ["the working class goes to heaven"]


def test_the_director_dans_l_article_d_une_personne():
    """Cas (e) : « The director died during the shoot » dans l'article d'un réalisateur → le réalisateur."""
    titre, mots = prepare(LESZCZYNSKI)
    mots = ramener_type(mots, titre, types_du_titre(mots, titre))
    assert sujets_de(mots, "die") == ["witold leszczyński"]


def test_the_album_reste_dans_l_article_d_une_chanteuse():
    """Contre-exemple : « The album debuted » dans l'article d'Ayumi Hamasaki désigne « A Song for XX », pas la chanteuse : pas touché."""
    titre, mots = prepare(HAMASAKI)
    mots = ramener_references(mots, titre, cas={"type", "sans_copule", "famille"})
    assert sujets_de(mots, "debut") == ["album"]


def test_his_father_connu_d_avant():
    """Cas (c) : « He was the oldest son of Sackville Fox … His father died in 1760 » → le sujet de « die » est Sackville Fox."""
    titre, mots = prepare(FOX_LANE)
    assert sujets_de(mots, "die") == ["father"]
    mots = ramener_parents(mots, titre, faits_avant_de(mots, titre))
    (sujet,) = sujets_de(mots, "die")
    assert sujet.startswith("sackville fox")


def test_his_father_avec_apposition_pas_touche():
    """« his father Thadu was a director » : le nom propre apposé est le parent, la règle de parenté s'en occupe ; rien à ramener."""
    titre, mots = prepare(WUNNA)
    apres = ramener_parents(mots, titre, faits_avant_de(mots, titre))
    assert [m.base for m in apres] == [m.base for m in mots]


def test_nom_de_famille_du_titre():
    assert nom_de_famille_du_titre([], "Ayumi Hamasaki") == "hamasaki"
    assert nom_de_famille_du_titre([], "Joe Jackson (musician)") == "jackson"
    assert nom_de_famille_du_titre([], "Telus") is None                                   # un mot
    assert nom_de_famille_du_titre([], "Richard of Shrewsbury, Duke of York") is None     # « of », virgule
    assert nom_de_famille_du_titre([], "1994–95 Orlando Magic season") is None           # chiffre
    assert nom_de_famille_du_titre([], "Wheeling High School") is None                    # dernier mot commun
    titre, mots = prepare(HEAVEN)
    assert nom_de_famille_du_titre(mots, titre) is None                                   # une œuvre


def test_nom_de_famille_seul():
    """Cas (d) : « Hamasaki moved to Tokyo » → ayumi hamasaki ; « Lincoln married Mary Eunice Harlan » → robert todd lincoln, malgré
    « Abraham Lincoln » et « Mary Todd Lincoln » nommés avant (le titre d'abord)."""
    titre, mots = prepare(HAMASAKI)
    mots = ramener_nom_de_famille(mots, titre)
    assert sujets_de(mots, "move") == ["ayumi hamasaki"]
    assert sujets_de(mots, "release") == ["ayumi hamasaki"]
    titre, mots = prepare(LINCOLN)
    assert sujets_de(mots, "marry") == ["lincoln"]
    vus: list[str] = []
    mots = ramener_nom_de_famille(mots, titre, vus)
    assert sujets_de(mots, "marry") == ["robert todd lincoln"]
    assert vus[0] == "robert todd lincoln"


def test_nom_de_famille_appose_a_un_parent_pas_touche():
    """« inherited by his brother Savile » : le nom seul apposé à un mot de parenté possédé est le frère, pas le titre."""
    titre, mots = prepare(SAVILE)
    apres = ramener_nom_de_famille(mots, titre)
    by = next(i for i, m in enumerate(mots) if m.base == "by")
    (savile,) = [m for m in apres if m.gouverneur == by and m.relation == "pobj"]
    assert savile.base == "savile"
    assert any(m.base == "augustus william lumley savile" and m.forme == "Savile" for m in apres)   # « the surname of Savile » : lui


def test_ecriture_dans_takalaya():
    """De bout en bout (`Ingestion.document`, qui appelle `ramener_references`) : le fait « Hamasaki moved to Tokyo » est un événement de
    la notion « ayumi hamasaki », et « The company is based in the Vancouver … area » un événement de « telus »."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for titre, _ in (HAMASAKI, TELUS):
        ing.document(ANALYSES[titre], titre)
    for notion, verbe in (("ayumi hamasaki", "move"), ("telus", "base")):
        e = t.id(notion)
        assert e is not None
        assert any(verbe in t.render(x) for x in t.occurrences_all(e)), [t.render(x) for x in t.occurrences_all(e)]
