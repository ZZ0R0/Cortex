"""Vérifie la troisième campagne de l'extracteur (25 octobre 2026) : le titre mal accroché par l'analyse, les noms propres coordonnés,
« the film » ramené au titre, « film by X », la tête nominale des groupes, le rôle « moment » (« temps » est réservé par takalaya) et
les deux règles de dates de publication ajoutées — sur des phrases réelles des contextes de 2Wiki, puis dans takalaya."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from cortex.extraction import Mot
from ingestion.dates import detecter_dates, regles_dates
from ingestion.entites import (fusionner_groupes_contigus, fusionner_noms_propres, fusionner_titre, forme_du_titre,
                               propager_sujet_relatives, ramener_pronoms, ramener_sujet_au_titre, titre_est_une_oeuvre)
from ingestion.regles.oeuvres import regle as regle_oeuvres
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures.couverture import Chemins, Resolveur


def preparer(mots, titre, connus=None):
    """Le même prétraitement que `Ingestion.document` : dates, noms propres, titre, pronoms, sujet au titre, groupes, relatives."""
    mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
    mots, alias = ramener_sujet_au_titre(mots, titre)
    if connus:
        mots = fusionner_groupes_contigus(mots, connus)
    return propager_sujet_relatives(mots), alias


# (titre, phrase) → le titre doit être le sujet (nsubj) de la première copule, quoi qu'en ait fait l'analyse
TITRES_MAL_ACCROCHES = [
    ("Kahani Hum Sab Ki", "Kahani Hum Sab Ki is a 1973 Bollywood drama film directed by Rajkumar Kohli."),          # npadvmod
    ("Say It with Sables", "Say It with Sables is a 1928 silent drama film directed by Frank Capra."),               # csubj
    ("Fly Away Home (2016 film)", "Fly Away Home is a 2016 Austrian drama film directed by Miriam Unger."),          # advcl
    ("The Bloodsucker Leads the Dance", "The Bloodsucker Leads the Dance is a 1975 Italian film directed by Alfredo Rizzo."),  # le titre est la racine
    ("Why Does Herr R. Run Amok?", "Why Does Herr R. Run Amok? is a 1970 German drama film directed by Rainer Werner Fassbinder and Michael Fengler."),
    ("Night and Dawn", "Night and Dawn( Spanish: La noche y el alba) is a 1958 Spanish drama film directed by José María Forqué."),  # l'alias est le sujet
]


def test_titre_mal_accroche_devient_le_sujet():
    for (titre, phrase), mots in zip(TITRES_MAL_ACCROCHES, analyser([p for _, p in TITRES_MAL_ACCROCHES])):
        prepares, alias = preparer(mots, titre)
        forme = forme_du_titre(titre)
        racine = next(i for i, m in enumerate(prepares) if m.gouverneur == -1)
        assert prepares[racine].base == "be", (titre, [(m.base, m.relation, m.gouverneur) for m in prepares[:6]])
        sujets = [m for m in prepares if m.gouverneur == racine and m.relation == "nsubj"]
        assert [m.base for m in sujets] == [forme], (titre, [(m.base, m.relation, m.gouverneur) for m in prepares[:8]])
        # et le réalisateur a le film pour patient : `direct{agent: Y, patient: titre}`
        direct = next(i for i, m in enumerate(prepares) if m.base == "direct")
        assert any(m.gouverneur == direct and m.relation == "nsubjpass" and m.base == forme for m in prepares), (titre, phrase)
        assert any(d == "d:%s-00-00" % phrase.split(" a ")[1][:4] and r == "publication" and p == forme for d, r, p in regles_dates(prepares)), (titre, regles_dates(prepares))
        if titre == "Night and Dawn":
            assert alias == "la noche y el alba"      # « Spanish » est un qualificatif, hors du nom


def test_participe_accroche_au_distributeur():
    """« Sweet Lies is a 1988 film from Island Pictures, directed by Nathalie Delon » : le participe pend au complément de « from » ; le film
    est son patient (quatrième campagne)."""
    for mots in analyser(["Sweet Lies is a 1988 film from Island Pictures, directed by Nathalie Delon and starring Treat Williams."]):
        prepares, _ = preparer(mots, "Sweet Lies (film)")
        direct = next(i for i, m in enumerate(prepares) if m.base == "direct")
        assert any(m.gouverneur == direct and m.relation == "nsubjpass" and m.base == "sweet lies" for m in prepares)


def test_noms_propres_coordonnes_restent_distincts():
    phrases = ["Visions of Light is a 1992 documentary film directed by Arnold Glassman, Todd McCarthy and Stuart Samuels.",
               "He was born in Del Norte, Colorado, and died in Hollywood, California."]
    attendus = [{"arnold glassman", "todd mccarthy", "stuart samuels"},
                {"del norte colorado", "hollywood california"}]       # une chaîne de lieux (un seul mot d'un côté) reste fusionnée
    for phrase, attendu, mots in zip(phrases, attendus, analyser(phrases)):
        bases = {m.base for m in fusionner_noms_propres(mots) if m.categorie == "PROPN"}
        assert attendu <= bases, (phrase, bases)


def test_qualificatifs_hors_du_nom():
    """« Finnish directors Pirjo Honkasalo » : le nom est « pirjo honkasalo », les qualificatifs restent des mots à part."""
    for mots in analyser(["Mysterion is a 1991 documentary film by Finnish directors Pirjo Honkasalo and Eira Mollberg."]):
        bases = [m.base for m in fusionner_noms_propres(mots)]
        assert "pirjo honkasalo" in bases and "eira mollberg" in bases and not any("director" in b and "honkasalo" in b for b in bases)
        # le groupe connu « finnish director pirjo honkasalo » ne refusionne pas les qualificatifs
        groupes = fusionner_groupes_contigus(fusionner_noms_propres(mots), {"finnish director pirjo honkasalo", "documentary film"})
        assert "pirjo honkasalo" in [m.base for m in groupes] and "documentary film" in [m.base for m in groupes]
        # et la règle des œuvres relie le film à ses deux auteurs
        evenements, liens = regle_oeuvres(preparer(mots, "Mysterion (film)")[0], "Mysterion (film)")
        assert liens == [] and {(v, tuple(p)) for v, p, _ in evenements} == {
            ("direct", (("agent", "pirjo honkasalo"), ("patient", "mysterion"))), ("direct", (("agent", "eira mollberg"), ("patient", "mysterion")))}


def test_the_film_est_le_titre():
    titre = "The Bandit Buster"
    phrases = ["The Bandit Buster is a 1926 American silent film western. Directed by Richard Thorpe, the film stars Buddy Roosevelt. The film was released on December 19, 1926."]
    for mots in analyser(phrases):
        assert titre_est_une_oeuvre(detecter_dates(mots), titre)
        prepares, _ = preparer(mots, titre, {"film star"})           # « film star » connu ailleurs : il ne doit pas avaler le verbe
        bases = [(m.base, m.relation) for m in prepares]
        assert ("the bandit buster", "nsubj") in bases and ("the bandit buster", "nsubjpass") in bases
        assert not any(b == "film star" for b, _ in bases) and ("star", "ROOT") in bases
        dates = set(regles_dates(prepares))
        assert ("d:1926-00-00", "publication", "the bandit buster") in dates and ("d:1926-12-19", "publication", "the bandit buster") in dates
    # un article qui n'est pas une œuvre : « the film » reste « film »
    for mots in analyser(["Charles Saunders was an English film director. The film was a success."]):
        prepares, _ = preparer(mots, "Charles Saunders (director)")
        assert ("film", "nsubj") in [(m.base, m.relation) for m in prepares]


def test_dates_de_publication_ajoutees():
    phrases = ["Mörderwerk( 1999) is Melotron's first album.",
               "Gutta-percha Boy is a 1957 Soviet drama film adaptation of the novel by Russian writer Dmitry Grigorovich.",
               "The Kid Brother is a 1927 American classic comedy silent film starring Harold Lloyd."]
    titres = ["Mörderwerk", "Gutta-percha Boy", "The Kid Brother"]
    attendus = [("d:1999-00-00", "publication", "mörderwerk"), ("d:1957-00-00", "publication", "gutta percha boy"),
                ("d:1927-00-00", "publication", "the kid brother")]
    for titre, attendu, mots in zip(titres, attendus, analyser(phrases)):
        prepares, _ = preparer(mots, titre, {"silent film star", "soviet drama film"})
        assert attendu in set(regles_dates(prepares)), (titre, regles_dates(prepares))


def test_groupe_connu_ne_prend_pas_un_adjectif_pour_tete():
    """« the fourth and youngest child » : « youngest » est coordonné à « fourth » ; la tête du groupe « young child » est « child »."""
    mots = [Mot("Catherine", "catherine", "PROPN", "nsubj", 1), Mot("was", "be", "AUX", "ROOT", -1), Mot("the", "the", "DET", "det", 5),
            Mot("fourth", "fourth", "ADJ", "amod", 5), Mot("youngest", "young", "ADJ", "conj", 3), Mot("child", "child", "NOUN", "attr", 1),
            Mot("of", "of", "ADP", "prep", 5), Mot("Arnold", "arnold", "PROPN", "pobj", 6)]
    fusion = fusionner_groupes_contigus(mots, {"young child"})
    tete = next(m for m in fusion if m.base == "young child")
    assert tete.categorie == "NOUN" and tete.relation == "attr" and tete.gouverneur == 1


def test_role_moment_accepte_par_takalaya():
    """« temps » est un rôle réservé de takalaya : tout événement ou lien qui le porte est refusé ; « moment » passe."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for mots in analyser(["The Bandit Buster was released on December 19, 1926."]):
        ing.document(mots, "The Bandit Buster")
    assert ing.rapport().get("erreurs_evenement", 0) == 0 and ing.rapport()["evenements"] == 1
    e = t.id("the bandit buster")
    ev = t.occurrences_all(e)[0]
    assert t.render(ev) == "release{patient: the bandit buster, moment: date{valeur: 19261219}}"


def test_ingestion_et_chemin_film_realisateur():
    """De bout en bout : les films dont le titre est mal accroché ont un chemin de deux sauts vers leur réalisateur (la mesure de couverture)."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for (titre, _), mots in zip(TITRES_MAL_ACCROCHES, analyser([p for _, p in TITRES_MAL_ACCROCHES])):
        ing.document(mots, titre)
    r, chemins = Resolveur(t), Chemins(t, 50)
    for film, realisateur in [("Kahani Hum Sab Ki", "Rajkumar Kohli"), ("Fly Away Home", "Miriam Unger"), ("Night and Dawn", "José María Forqué"),
                              ("The Bloodsucker Leads the Dance", "Alfredo Rizzo"), ("Why Does Herr R. Run Amok?", "Michael Fengler")]:
        ids_f, _ = r.resoudre(film)
        ids_r, _ = r.resoudre(realisateur)
        assert ids_f and ids_r and 0 < chemins.relies(ids_f, ids_r, 2) <= 2, (film, realisateur)


# ── les motifs d'erreur relevés par la précision du répondeur (fait faux dans la base), 25 octobre 2026 au soir ──

def test_dates_annee_puis_date_complete():
    """« (1936 – December 30, 2015) » : l'année est à droite du mois ; « 7 April 1903 – 11 August 1980 » : le jour à gauche ; « January 25,
    1881 or 1884 » : la date après « or » est une variante."""
    phrases = ["George Andreadis (1936 – December 30, 2015) was a Greek writer.",
               "Willi Forst (born Wilhelm Anton Frohs; 7 April 1903 – 11 August 1980) was an Austrian actor.",
               "Henry Martin (January 25, 1881 or 1884 — January 12, 1960) was an American man."]
    titres = ["George Andreadis", "Willi Forst", "Henry Martin"]
    attendus = [{("d:1936-00-00", "naissance", "george andreadis"), ("d:2015-12-30", "mort", "george andreadis")},
                {("d:1903-04-07", "naissance", "willi forst"), ("d:1980-08-11", "mort", "willi forst")},
                {("d:1881-01-25", "naissance", "henry martin"), ("d:1960-01-12", "mort", "henry martin")}]
    for titre, attendu, mots in zip(titres, attendus, analyser(phrases)):
        prepares, _ = preparer(mots, titre)
        dates = set(regles_dates(prepares))
        assert dates == attendu, (titre, dates)
    # le nom de naissance est un alias, pas un lieu (`dates.liens_de_la_parenthese`), même sans date dans la parenthèse
    from ingestion.dates import liens_de_la_parenthese
    for titre, mots in zip(["Willi Forst", "Mapy Cortés"], analyser(["Willi Forst (born Wilhelm Anton Frohs; 7 April 1903 – 11 August 1980) was an Austrian actor.",
                                                                   "Mapy Cortés (born María del Pilar Cordero) was a Puerto Rican actress."])):
        prepares, _ = preparer(mots, titre)
        liens = liens_de_la_parenthese(prepares)
        assert len(liens) == 1 and liens[0][1] == "alias" and liens[0][2] in ("wilhelm anton frohs", "maría del pilar cordero"), (titre, liens)


def test_personne_apposee_prend_la_place_du_nom_commun():
    """« directed by his older brother N. T. Rama Rao » : l'agent est le nom propre, pas « old brother » (`entites.promouvoir_appositions`)."""
    from ingestion.entites import promouvoir_appositions
    for mots in analyser(["The film was directed by his older brother N. T. Rama Rao and produced by Ravi Chopra."]):
        prepares, _ = preparer(mots, "Nandamuri Balakrishna")
        agent = next(m for m in prepares if m.base == "n. t. rama rao")
        assert agent.relation == "pobj" and agent.prefixe == "\x00agent"
        frere = next(m for m in prepares if m.base.endswith("brother"))
        assert frere.relation == "appos" and prepares[frere.gouverneur].base == "n. t. rama rao"


def test_nom_a_tirets_et_non_lieux():
    """« Weston-super-Mare » reste un nom (l'interfixe « super ») ; « died at his home », « in a road accident » ne donnent pas de lieu."""
    from ingestion.regles.lieux import regle as regle_lieux
    phrases = ["Henry Edwards was an English actor. He was born in Weston-super-Mare, Somerset and died in Chobham, Surrey.",
               "Andy Williams was an American singer. He died at his home in Branson, Missouri after a road accident, at the age of 84."]
    for titre, mots in zip(["Henry Edwards (actor)", "Andy Williams"], analyser(phrases)):
        prepares, _ = preparer(mots, titre)
        liens = set(regle_lieux(prepares, titre)[1])
        lieux_mort = {c for s, r, c in liens if r == "lieu_mort"}
        if titre.startswith("Henry"):
            assert {("henry edwards", "lieu_naissance", "weston super mare somerset"), ("weston super mare somerset", "alias", "weston super mare"),
                    ("weston super mare somerset", "dans", "somerset")} <= liens, liens
        else:
            assert any(l.startswith("branson") for l in lieux_mort) and not lieux_mort & {"home", "road accident", "accident", "age"}, liens


def test_alias_plausibles():
    """Les alias faux relevés sur 200 liens tirés au hasard (26 octobre 2026) : un sujet qui n'est qu'une partie du titre d'un article qui
    parle d'autre chose, un qualificatif pris pour l'alias entre parenthèses, un lieu de naissance pris pour un nom de naissance, une
    désignation réduite à un titre (« sovereign »)."""
    from ingestion.dates import liens_de_la_parenthese
    from ingestion.entites import alias_plausible
    from ingestion.regles.parente import regle as regle_parente
    assert alias_plausible("charles joel saunders", "charles saunders") and alias_plausible("alfred zinnemann", "fred zinnemann")
    assert alias_plausible("edward iv", "king edward iv of england")                       # le titre n'ajoute qu'un titre de personne
    assert not alias_plausible("carlo giuliani", "death of carlo giuliani") and not alias_plausible("brooklyn", "list of artists from brooklyn")
    assert not alias_plausible("night", "tonight's the night") and not alias_plausible("french", "on the streets")
    cas = [("On the Streets (film)", "On the Streets( French: Dans les rues) is a 1933 French crime drama film directed by Victor Trivas."),
           ("Michael Baden-Powell", "Sir Michael Baden-Powell (born Sinoia, Rhodesia, 11 December 1940) is the heir presumptive to the Barony."),
           ("Marie d'Albret, Countess of Rethel", "She inherited the title upon the death of her mother, Charlotte of Nevers, Sovereign Countess of Rethel.")]
    for (titre, phrase), mots in zip(cas, analyser([p for _, p in cas])):
        prepares, alias = preparer(mots, titre)
        if titre.startswith("On"):
            assert alias in (None, "dans les rues"), alias                                 # jamais « french »
            assert any(m.base == "direct" for m in prepares)
        elif titre.startswith("Michael"):
            assert not any(c == "sinoia rhodesia" for _, r, c in liens_de_la_parenthese(prepares) if r == "alias"), liens_de_la_parenthese(prepares)
        else:
            _, liens = regle_parente(prepares, titre)
            assert not any(c == "sovereign" for _, _, c in liens), liens
