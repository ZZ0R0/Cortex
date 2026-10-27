"""Vérifie la relecture de l'interface générative (`intellect/interface_verifier.py`) sans le lecteur V2 : les noms, dates et nombres
qui ne viennent pas des faits sont des inventions ; les omissions ; la correspondance des noms et des familles de relations."""
from __future__ import annotations

from intellect import interface_verifier as V


def setup_module(_):
    V._GENTILES = {"vers_gentiles": {"brazil": {"brazilian"}, "norway": {"norwegian"}},
                   "vers_pays": {"brazilian": {"brazil"}, "norwegian": {"norway"}}}


FAITS = [("Kátia Lund", "date of birth", "1966-03-13"), ("Kátia Lund", "occupation", "film director")]


def test_inventions_de_mots():
    e = V.Entree(FAITS)
    assert V.relire_mots("Kátia Lund (born March 13, 1966) is a film director.", e) == []
    assert V.relire_mots("Kátia Lund (born March 13, 1966 in Rio de Janeiro) is a Brazilian film director.", e) == \
        ["Rio", "Janeiro", "Brazilian"]
    assert V.relire_mots("Kátia Lund (born 12 May 1966) is a film director.", e) == ["12 May 1966"]
    assert V.relire_mots("He was born in 1966.", e) == []


def test_gentile_et_omission():
    e = V.Entree([("Adolph Frederik Munthe", "country of citizenship", "Norway"), ("Adolph Frederik Munthe", "occupation", "officer")])
    assert V.relire_mots("Adolph Frederik Munthe was a Norwegian officer.", e) == []
    assert V.omissions("Adolph Frederik Munthe was Norwegian.", e) == [("Adolph Frederik Munthe", "occupation", "officer")]


def test_correspondances():
    assert V.meme_famille("country", "country of citizenship") and not V.meme_famille("place of birth", "place of death")
    assert V._meme("Lund", "Kátia Lund") and V._meme("13 March 1966", "1966-03-13") and V._meme("Norwegian", "Norway")
    assert not V._meme("12 May 1966", "1966-03-13")
    e = V.Entree(FAITS)
    assert e.valeur_couverte("film director") and not e.valeur_couverte("Rio de Janeiro")


def test_relecture_sans_lecteur():
    r = V.Verificateur(lecteur=None).relire(["Kátia Lund is a film director born in Rio."], [V.Entree(FAITS)])[0]
    assert not r.verifiee and r.inventions_mots == ["Rio"]


def test_defauts_et_nom_abime():
    assert V.defauts_d_ecriture("Thomas was born in Swardeston, Norfolk, Norfolk.") == ["répétition"]
    assert V.defauts_d_ecriture("Agalliu is a.") == ["phrase tronquée"]
    assert V.defauts_d_ecriture("Agalliu is a surname.") == []
    e = V.Entree([("Thérèse Sanchez-Schmid", "member of political party", "Radical Party")])
    assert V.relire_mots("érèse Sanchez-Schmid is a member of the Radical Party.", e) == ["érèse"]
    ancien = V._GENTILES
    V._GENTILES = {"vers_gentiles": {"united states": {"american"}}, "vers_pays": {"american": {"united states"}}}
    assert V.relire_mots("Bob is American.", V.Entree([("Bob", "country of citizenship", "U.S.")])) == []
    V._GENTILES = ancien


def test_propositions_et_inverses():
    assert V.propositions("The director of A is M, who was born in 1905, and the director of B is N, who was born in 1926.") == \
        ["The director of A is M, who was born in 1905.", "The director of B is N, who was born in 1926."]
    assert V.propositions("Ruth is an impact crater on Venus.") == ["Ruth is an impact crater on Venus."]
    assert V.inverses("child", "father") and not V.inverses("child", "spouse")
    assert V.defauts_d_ecriture("I don't know which country René of Anjou is a citizen of.") == []


def test_repetition_et_relation_repetee():
    e = V.Entree([("Operation Secret", "director", "Lewis Seiler"), ("Lewis Seiler", "place of birth", "New York, New York")])
    assert V.defauts_d_ecriture("The director of Operation Secret is Lewis Seiler, who was born in New York, New York.", e) == []
    m = V.Entree([("Frederick of Arborea", "mother", "Eleanor")], question="Who is Frederick Of Arborea's mother?")
    assert V.defauts_d_ecriture("Frederick of Arborea's mother is Eleanor, whose mother is Eleanor.", m) == ["relation répétée : mother", "répétition"]
    assert V.defauts_d_ecriture("Frederick of Arborea's mother is Eleanor.", m) == []


def test_mot_manquant_et_sujet():
    assert "mot manquant" in V.defauts_d_ecriture("USS Protector was a of the United States Navy.")
    e = V.Entree([("John M. Olin", "father", "Franklin W. Olin")])
    assert "sujet non nommé" in V.defauts_d_ecriture("He was the son of Franklin W. Olin.", e)
    # (depuis la v2 : le sujet doit être écrit en entier au moins une fois — « Olin » seul est un nom coupé)
    assert V.defauts_d_ecriture("Olin was the son of Franklin W. Olin.", e) == ["nom coupé : Olin"]
    assert V.defauts_d_ecriture("John M. Olin was the son of Franklin W. Olin.", e) == []
    q = V.Entree([("Frederick of Arborea", "mother", "Eleanor")], question="Who is Frederick Of Arborea's mother?")
    assert V.defauts_d_ecriture("Frederick of Arborea's mother is Eleanor, whose father is Eleanor.", q) == ["relation répétée : father", "répétition"]


# ── les règles de la v2 (27 octobre 2026) ──
def test_juxtaposition_de_deux_lieux():
    curie = [("Marie Curie", "place of birth", "Warsaw"), ("Marie Curie", "country of citizenship", "France"),
             ("Marie Curie", "spouse", "Pierre Curie")]
    assert V.juxtapositions("Marie Curie was born in Warsaw, France.", curie) == [("Warsaw", "France")]
    assert V.juxtapositions("Marie Curie was born in Warsaw in France.", curie) == [("Warsaw", "France")]
    assert V.juxtapositions("Marie Curie was born in Warsaw and is a citizen of France.", curie) == []
    # admis : un fait met le lieu dans le pays ; les deux situent le même sujet ; une seule valeur ; une liste
    assert V.juxtapositions("Marie Curie was born in Warsaw, Poland.", [("Marie Curie", "place of birth", "Warsaw"),
                                                                       ("Warsaw", "country", "Poland")]) == []
    assert V.juxtapositions("Wartberg is in Schwalm-Eder-Kreis, Germany.", [("Wartberg", "located in the administrative territorial entity",
                                                                             "Schwalm-Eder-Kreis"), ("Wartberg", "country", "Germany")]) == []
    assert V.juxtapositions("He died in Los Angeles, California.", [("X", "place of death", "Los Angeles, California")]) == []
    r = V.Verificateur(lecteur=None).relire(["Marie Curie was born in Warsaw, France."], [V.Entree(curie)])[0]
    assert not r.verifiee and r.juxtapositions == [("Warsaw", "France")]


def test_nom_coupe():
    assert V.noms_coupes("Camus was born on 7 November 1913.", [("Albert Camus", "date of birth", "1913-11-07")]) == ["Camus"]
    assert V.noms_coupes("Albert Camus was born in 1913 and Camus died in 1960.", [("Albert Camus", "date of birth", "1913"),
                                                                                  ("Albert Camus", "date of death", "1960")]) == []
    tonga = [("Halaevalu Mataʻaho ʻAhomeʻe", "spouse", "King Tāufaʻāhau Tupou IV"), ("King Tāufaʻāhau Tupou IV", "father", "?")]
    assert V.noms_coupes("Halaevalu Mataʻaho's spouse is King Tāufaʻāhau Tupou IV.", tonga) == ["Halaevalu Mataʻaho"]
    # « Curie » après « Marie Curie » reprend Marie Curie, il ne coupe pas Pierre Curie
    assert V.noms_coupes("Marie Curie was born in Warsaw. Curie married Pierre Curie.",
                         [("Marie Curie", "place of birth", "Warsaw"), ("Marie Curie", "spouse", "Pierre Curie")]) == []
    # un lieu qui départage un titre (« Kozköy, Keşan ») peut tomber ; un titre de noblesse non
    assert V.noms_coupes("Kozköy has a population of 356.", [("Kozköy, Keşan", "population", "356")]) == []
    assert V.noms_coupes("John Stafford died in 1473.", [("John Stafford, 1st Earl of Wiltshire", "date of death", "1473")]) == \
        ["John Stafford"]


def test_sans_verbe_et_annee_sans_nom():
    assert "sans verbe" in V.defauts_d_ecriture("Paris, Japan.", V.Entree([("Paris", "country", "Japan")]))
    assert V.defauts_d_ecriture("Paris is in Japan.", V.Entree([("Paris", "country", "Japan")])) == []
    third = V.Entree([("The Third Man", "director", "Carol Reed"), ("The Third Man", "publication date", "1949")])
    assert "mot manquant" in V.defauts_d_ecriture("The Third Man is a 1949 directed by Carol Reed.", third)
    # (« film » sans fait qui le donne est une sorte ajoutée : `mots_hors_des_faits` ; avec le fait, la phrase passe)
    assert V.defauts_d_ecriture("The Third Man is a 1949 film directed by Carol Reed.", third) == ["mot hors des faits : film"]
    film = V.Entree(third.faits + [("The Third Man", "instance of", "film")])
    assert V.defauts_d_ecriture("The Third Man is a 1949 film directed by Carol Reed.", film) == []
    assert not V.mot_manquant("Plantations of Pale Pink is a 1996 EP by Guided by Voices.")
    assert not V.mot_manquant("Hudson River Blues is a 1997 independent film.")


def test_conclusion_contredite():
    q = "Are director of film Ladies' Man (1931 Film) and director of film The Darling Of The Rich both from the same country?"
    faits = [("Ladies' Man", "director", "Lothar Mendes"), ("Lothar Mendes", "country of citizenship", "Germany"),
             ("The Darling of the Rich", "director", "John G. Adolfi"), ("John G. Adolfi", "country of citizenship", "United States")]
    e = V.Entree(faits, q)
    corps = "The director of Ladies' Man is Lothar Mendes, who is a citizen of Germany, and the director of The Darling of the Rich is " \
            "John G. Adolfi, who is a citizen of United States."
    assert V.conclusion_contredite("Yes: " + corps, e) == ["yes au lieu de no"]
    assert V.conclusion_contredite("No: " + corps, e) == []
    q2 = "Which film was released first, Jigyaasa or Assigned To Danger?"
    e2 = V.Entree([("Jigyaasa", "publication date", "2006-03-10"), ("Assigned to Danger", "publication date", "1948")], q2)
    assert V.conclusion_contredite("Assigned to Danger was released first: Jigyaasa was released on 10 March 2006 and Assigned to Danger "
                                   "was released in 1948.", e2) == []
    assert V.conclusion_contredite("Jigyaasa was released first: Jigyaasa was released on 10 March 2006 and Assigned to Danger was "
                                   "released in 1948.", e2) != []


def test_fausses_alertes_corrigees():
    # (v2) relues sur les gabarits du test : aucune de ces phrases ne doit être rejetée
    cimetiere = [("J. Campbell Cantrill", "place of burial", "Georgetown Cemetery"),
                 ("Georgetown Cemetery", "located in the administrative territorial entity", "Georgetown, Kentucky")]
    assert V.noms_coupes("J. Campbell Cantrill is buried in Georgetown Cemetery, which is located in Georgetown, Kentucky.", cimetiere) == []
    e = V.Entree([("İkinci Şıxlı", "population", "3565")])          # « İ » turc
    assert V.relire_mots("İkinci Şıxlı has a population of 3565.", e) == []
    assert V.defauts_d_ecriture("İkinci Şıxlı has a population of 3565.", e) == []
    e = V.Entree([("Are You a Dreamer?", "record label", "The Militia Group")])
    assert V.defauts_d_ecriture("Are You a Dreamer? was released by The Militia Group.", e) == []
    assert V.mot_manquant("Is a Japanese manga artist.")
    e = V.Entree([("FC Hlučín", "headquarters location", "Hlučín")])
    assert V.defauts_d_ecriture("FC Hlučín is based in Hlučín.", e) == []


def test_fait_dit_deux_fois():
    e = V.Entree([("Francis Dundas", "country of citizenship", "United Kingdom")])
    assert "répétition" in V.defauts_d_ecriture("Francis Dundas is a citizen of United Kingdom, and Francis Dundas is a citizen of United "
                                                "Kingdom.", e)
    e = V.Entree([("A", "director", "Lothar Mendes"), ("Lothar Mendes", "country of citizenship", "Germany"),
                  ("B", "director", "John Adolfi"), ("John Adolfi", "country of citizenship", "United States")])
    assert not V.proposition_repetee("The director of A is Lothar Mendes, who is a citizen of Germany, and the director of B is John "
                                     "Adolfi, who is a citizen of United States.", e)


class FauxLecteur:
    """Le lecteur V2 réduit à une lecture fixe : il lit (Stuart Sender, country, Canada) dans la proposition qui nomme Stuart Sender."""
    class Lecture:
        def __init__(self, faits):
            self.faits = faits

        def faits_nommes(self):
            return [(h, r, t, 1.0) for h, r, t in self.faits]

    def lire(self, demandes):
        return [self.Lecture([("Stuart Sender", "country", "Canada")] if "Stuart Sender, who is in Canada" in m else [])
                for _, m in demandes]


def test_pays_colle_a_une_autre_valeur():
    # (v2) le fait toléré entre deux valeurs (lieux, pays) ne l'est que si le vrai sujet est nommé dans la même proposition
    e = V.Entree([("Prisoner of Paradise", "director", "Stuart Sender"), ("Bridge to Terabithia", "country", "Canada")])
    r = V.Verificateur(lecteur=FauxLecteur()).relire(["The director of Prisoner of Paradise is Stuart Sender, who is in Canada, and "
                                                      "Bridge to Terabithia is in Canada."], [e])[0]
    assert ("Stuart Sender", "country", "Canada") in r.inventions_relues and not r.verifiee


def test_mot_hors_des_faits_et_valeur_repetee():
    # (v2) relues dans les sorties vérifiées du test et de eval-externes
    e = V.Entree([("Azerbaijan", "basic form of government", "semi-presidential republic")])
    assert V.mots_hors_des_faits("The Azerbaijan basic is a semi-presidential repcra.", e) == ["repcra"]   # « basic » : de la relation
    e = V.Entree([("Enrique Fernando", "place of birth", "Manila")])
    assert V.mots_hors_des_faits("Enrique Fernando was born in saxophonist.", e) == ["saxophonist"]
    assert V.mots_hors_des_faits("Enrique Fernando was born in Manila.", e) == []
    e = V.Entree([("Mortal Thoughts", "cast member", "Demi Moore"), ("Mortal Thoughts", "cast member", "Bruce Willis")])
    assert V.valeur_repetee("Mortal Thoughts stars Demi Moore, Bruce Willis and Demi Moore.", e) == ["Demi Moore"]
    assert V.valeur_repetee("Mortal Thoughts stars Demi Moore and Bruce Willis.", e) == []


def test_lieu_fabrique_pour_un_sujet_qui_a_ses_lieux():
    faits = [("Al-Qurna District", "located in the administrative territorial entity", "Võru County"), ("Basra Governorate", "country", "Iraq"),
             ("Iraq", "contains the administrative territorial entity", "Basra Governorate"), ("Al-Qurna District", "country", "Iraq")]
    assert V.lieux_du_sujet("Al-Qurna District", faits) == ["Võru County", "Iraq"]

    class Lit:
        def lire(self, demandes):
            return [FauxLecteur.Lecture([("Al-Qurna District", "located in the administrative territorial entity", "Basra Governorate")])
                    for _ in demandes]
    r = V.Verificateur(lecteur=Lit()).relire(["Al-Qurna District is a district of the Basra Governorate, Iraq."], [V.Entree(faits)])[0]
    assert not r.verifiee


def test_gabarit_sans_fausse_alerte():
    e = V.Entree([("Central Jakarta", "country", "Indonesia"), ("Plaza Senayan", "instance of", "shopping mall"),
                  ("Plaza Senayan", "country", "Indonesia"), ("Plaza Senayan", "located in the administrative territorial entity", "Central Jakarta")])
    assert not V.proposition_repetee("Central Jakarta is in Indonesia and Plaza Senayan is a shopping mall and is in Indonesia and is "
                                     "located in Central Jakarta.", e)
    e = V.Entree([("Komodo", "genre", "horror film")])
    assert V.mots_hors_des_faits("The genre of Komodo is horror film.", e) == []


def test_date_pretee_au_mauvais_sujet():
    # (v2) lu dans les réponses : « … and the Bag Man was released in 1970 » (2014 dans les faits), vérifiée par la v1 des règles
    q = "Which film came out first, Una Prostituta or The Bag Man?"
    e = V.Entree([("Una prostituta", "publication date", "1970"), ("The Bag Man", "publication date", "2014")], q)
    assert V.dates_pretees("Una prostituta came out first: Una prostituta was released in 1970 and the Bag Man was released in 1970.", e) \
        == ["1970 (The Bag Man)"]
    assert V.dates_pretees("Una prostituta came out first: Una prostituta was released in 1970 and the Bag Man was released in 2014.", e) \
        == []
    e = V.Entree([("X Y", "date of birth", "1900-05-12"), ("X Y", "place of birth", "Paris")])
    assert V.dates_pretees("X Y was born in Paris on 12 May 1900.", e) == []


def test_morceau_du_nom_pris_pour_un_lieu():
    # (v2) lu : « Newcomb High School is a high school located in Newcomb, New Mexico, USA. » — Newcomb n'est dans aucun fait
    faits = [("Newcomb High School", "located in the administrative territorial entity", "New Mexico"), ("Newcomb High School", "country", "USA")]
    assert V.noms_coupes("Newcomb High School is a high school located in Newcomb, New Mexico, USA.", faits) == ["Newcomb"]
    assert V.noms_coupes("Newcomb High School is a high school in New Mexico, USA.", faits) == []


def test_nom_compose_de_deux_valeurs():
    # (v2) lu : « Princess Margaret of Connaught's father is Prince Arthur, Duke of Connaught, and Princess Arthur, Duke of Connaught. »
    e = V.Entree([("Princess Margaret of Connaught", "father", "Prince Arthur, Duke of Connaught")])
    assert V.relire_mots("Princess Margaret of Connaught's father is Prince Arthur, Duke of Connaught, and Princess Arthur, Duke of "
                         "Connaught.", e) == ["nom composé : Princess Arthur, Duke of Connaught"]
    assert V.relire_mots("Princess Margaret of Connaught's father is Prince Arthur, Duke of Connaught.", e) == []


def test_agent_metier_et_genre_pretes():
    # (v2) lus : « written and directed by Michael Keusch » (le scénariste est Steven Seagal), « the actor Claude Rains » (le métier est
    # celui de Fred Rains), « Asunción Balaguer is the father of … » (la relation child ne dit pas le sexe)
    e = V.Entree([("Attack Force", "director", "Michael Keusch"), ("Attack Force", "screenwriter", "Steven Seagal"),
                  ("Attack Force", "cast member", "Steven Seagal")])
    assert V.agents_pretes("Attack Force is a film written and directed by Michael Keusch, and starring Steven Seagal.", e) == \
        ["written by Michael Keusch"]
    assert V.agents_pretes("Attack Force is a film directed by Michael Keusch and starring Steven Seagal.", e) == []
    e = V.Entree([("Fred Rains", "child", "Claude Rains"), ("Fred Rains", "occupation", "actor")])
    assert V.metiers_pretes("Fred Rains was the father of the actor Claude Rains.", e) == ["actor Claude Rains"]
    assert V.metiers_pretes("Fred Rains is an actor; Fred Rains' child is Claude Rains.", e) == []
    e = V.Entree([("Asunción Balaguer", "child", "Teresa Rabal")])
    assert V.genres_inventes("Asunción Balaguer is the father of Teresa Rabal.", e) == ["father"]
    assert V.genres_inventes("Asunción Balaguer's child is Teresa Rabal.", e) == []
    assert V.genres_inventes("Who is X's husband? X's husband is Y.", V.Entree([("X", "spouse", "Y")], "Who is X's husband?")) == []


def test_essais_relus():
    # (v2) lus dans les 23 essais avec le modèle v2 : « … married to Pierre Curie, France. » et « Paris is located in Paris, Japan. »
    curie = [("Marie Curie", "place of birth", "Warsaw"), ("Marie Curie", "country of citizenship", "France"),
             ("Marie Curie", "spouse", "Pierre Curie")]
    assert V.juxtapositions("Marie Curie was born in Warsaw, and was married to Pierre Curie, France.", curie) == [("Pierre Curie", "France")]
    assert V.juxtapositions("Respect is a political party in Haiti.", [("Respect", "country", "Haiti"),
                                                                       ("Respect", "instance of", "political party")]) == []
    assert V.valeur_repetee("Paris is located in Paris, Japan.", V.Entree([("Paris", "country", "Japan")])) == ["Paris"]
    assert V.valeur_repetee("Fred Rains' child is Claude Rains and Fred Rains is an actor.",
                            V.Entree([("Fred Rains", "child", "Claude Rains"), ("Fred Rains", "occupation", "actor")])) == []


def test_lieu_non_atteint():
    # (v2) lu dans l'éditabilité : « Zentbach is a river of Upper Franconia, Bavaria » (rien ne met Zentbach dans Upper Franconia)
    e = V.Entree([("Upper Franconia", "located in the administrative territorial entity", "Bavaria"), ("Zentbach", "country", "Germany"),
                  ("Zentbach", "located in the administrative territorial entity", "Bavaria"), ("Bavaria", "country", "Germany")])
    assert V.lieux_non_atteints("Zentbach is a river of Upper Franconia, Bavaria, Germany.", e) == ["Upper Franconia (Zentbach)"]
    assert V.lieux_non_atteints("Zentbach is a river in Bavaria, Germany.", e) == []
    e = V.Entree([("Marie Curie", "place of birth", "Warsaw"), ("Warsaw", "country", "Poland")])
    assert V.lieux_non_atteints("Marie Curie was born in Warsaw, Poland.", e) == []
