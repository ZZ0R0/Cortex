"""Vérifie les lieux et les pays (ingestion/regles/lieux.py) : découpe des chaînes, adjectifs de nationalité, liens sur des phrases
réelles de 2Wiki, écriture dans takalaya et résolution dans la mesure."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from cortex.extraction import index_groupes
from ingestion.dates import detecter_dates
from ingestion.entites import fusionner_groupes_contigus, fusionner_noms_propres, fusionner_titre, propager_sujet_relatives, ramener_pronoms
from ingestion.regles.lieux import decouper_chaine, nationalites_du_texte, regle
from ingestion.vers_takalaya import FAMILLES, REGLES_RELATIONS, Ingestion
from mesures.couverture import Chemins, Resolveur

# les groupes nominaux que le comptage retient sur le corpus 2Wiki (seuil 3) et qui avalent l'adjectif de nationalité
GROUPES = {"film director", "american film director", "chinese film", "film producer", "alternative rock band",
           "australian alternative rock band", "rural locality", "high school", "senior high school"}


def _pipeline(phrases: list[str], titre: str) -> list[list]:
    """Le même enchaînement que `Ingestion.document`, sans la base : dates, noms propres, titre, pronoms, groupes, relatives."""
    connus, index = index_groupes(GROUPES)
    sortie = []
    for mots in analyser(phrases):
        mots = detecter_dates(mots)
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(mots), titre), titre)
        mots = fusionner_groupes_contigus(mots, connus, index["lg_max"])
        sortie.append(propager_sujet_relatives(mots))
    return sortie


def _liens(phrase: str, titre: str) -> set[tuple[str, str, str]]:
    return set(regle(_pipeline([phrase], titre)[0], titre)[1])


def test_regle_inscrite():
    assert regle in REGLES_RELATIONS


def test_decouper_chaine():
    assert decouper_chaine("del norte colorado") == ["del norte", "colorado"]
    assert decouper_chaine("new hyde park new york") == ["new hyde park", "new york"]
    assert decouper_chaine("shipunovsky district altai krai russia") == ["shipunovsky district", "altai krai", "russia"]
    assert decouper_chaine("mount olive butler county alabama") == ["mount olive", "butler county", "alabama"]
    assert decouper_chaine("jerusalem") == ["jerusalem"]
    assert decouper_chaine("northwestern syria") == ["syria"]           # une orientation seule n'est pas un maillon
    assert decouper_chaine("new york new york") == ["new york", "new york"]


def test_nationalites_du_texte():
    assert nationalites_du_texte("american film director") == ["american"]
    assert nationalites_du_texte("austrian- born american") == ["austrian", "american"]   # le tiret collé par l'analyse
    assert nationalites_du_texte("south korean film") == ["south korean"]
    assert nationalites_du_texte("english language french belgian film") == ["french", "belgian"]
    assert nationalites_du_texte("professional road bicycle racer") == []


def test_naissance_et_mort_par_le_verbe():
    # un paragraphe nomme son sujet dans sa première phrase ; « he » est ramené au titre par `ramener_pronoms`
    liens = _liens("James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer. "
                   "He was born in Del Norte, Colorado, and died in Hollywood, California.", "J. Searle Dawley")
    # une seule graphie par fait (quatrième campagne) : la chaîne entière ; le maillon court est un `alias`, l'englobant un `dans`
    assert liens >= {("j. searle dawley", "lieu_naissance", "del norte colorado"), ("del norte colorado", "alias", "del norte"),
                     ("del norte colorado", "dans", "colorado"), ("j. searle dawley", "lieu_mort", "hollywood california"),
                     ("hollywood california", "alias", "hollywood"), ("hollywood california", "dans", "california")}
    assert not any(c in ("del norte", "colorado", "hollywood", "california") for _, r, c in liens if r in ("lieu_naissance", "lieu_mort"))
    # le sujet est porté par la principale (« Born in …, D'Angelo taught ») ; le titre reçoit aussi le lien quand le sujet ouvre la phrase
    liens = _liens("Born in Richmond, Virginia, the son of a Pentecostal minister, D'Angelo taught himself piano as a child.", "D'Angelo")
    assert {("d'angelo", "lieu_naissance", "richmond virginia"), ("richmond virginia", "alias", "richmond"), ("richmond virginia", "dans", "virginia")} <= liens
    liens = _liens("Dear was born in Toronto, Ontario.", "William Dear")
    assert {("dear", "lieu_naissance", "toronto ontario"), ("william dear", "lieu_naissance", "toronto ontario"),
            ("toronto ontario", "alias", "toronto"), ("toronto ontario", "dans", "ontario")} <= liens
    liens = _liens("Ermengol went on a pilgrimage to the Holy Land and died in 1038 at Jerusalem.", "Ermengol II, Count of Urgell")
    assert ("ermengol", "lieu_mort", "jerusalem") in liens
    assert not any(c.startswith("d:") for _, _, c in liens)             # la date n'est pas un lieu
    liens = _liens("Hans Christoff von Königsmarck was a Swedish field marshal. He died, aged 63, in Stockholm.", "Hans Christoff von Königsmarck")
    assert ("hans christoff von königsmarck", "lieu_mort", "stockholm") in liens


def test_naissance_et_mort_par_la_parenthese():
    liens = _liens("Gianfranco Parolini (20 February 1925 in Rome, Italy – 26 April 2018 in Rome, Italy) was an Italian film director.",
                   "Gianfranco Parolini")
    assert {("gianfranco parolini", "lieu_naissance", "rome italy"), ("gianfranco parolini", "lieu_mort", "rome italy"), ("rome italy", "alias", "rome"),
            ("rome italy", "dans", "italy"), ("gianfranco parolini", "nationalite", "italy"), ("italy", "alias", "italian")} <= liens
    # le lieu collé au nom par la fusion des noms propres : « primo mori san miniato »
    liens = _liens("Primo Mori (San Miniato, 7 April 1944) was an Italian professional road bicycle racer.", "Primo Mori")
    assert ("primo mori", "lieu_naissance", "san miniato") in liens
    # un nom de naissance avant la date n'est pas un lieu ; le lieu après la deuxième date est celui de la mort
    liens = _liens("Prince Alfred Louis of Liechtenstein( Alfred Aloys Eduard; 11 June 1842 in Prague – 8 October 1907 in Frauenthal castle) "
                   "was the son of Prince Franz.", "Prince Alfred of Liechtenstein")
    assert ("prince alfred of liechtenstein", "lieu_naissance", "prague") in liens
    assert ("prince alfred of liechtenstein", "lieu_mort", "frauenthal") in liens
    assert not any(c == "alfred aloys eduard" for _, _, c in liens)
    # une liste de films datés n'est pas une parenthèse biographique
    liens = _liens("Branagh directed Henry V (1989), Much Ado About Nothing (1993), Othello (1995) and Hamlet (1996).", "Kenneth Branagh")
    assert not any(r in ("lieu_naissance", "lieu_mort") for _, r, _ in liens)


def test_nationalite_et_pays():
    liens = _liens("Sidney Olcott (September 20, 1872 – December 16, 1949) was a Canadian-born film producer, director, actor and screenwriter.",
                   "Sidney Olcott")
    # le pays est la graphie canonique, l'adjectif son alias (quatrième campagne : plus de faits jumeaux « canadian » / « canada »)
    assert {("sidney olcott", "nationalite", "canada"), ("canada", "alias", "canadian")} <= liens
    assert ("sidney olcott", "nationalite", "canadian") not in liens
    liens = _liens("Blind Shaft is a 2003 Chinese film about a pair of brutal con artists.", "Blind Shaft")
    assert {("blind shaft", "pays", "china"), ("china", "alias", "chinese")} <= liens
    assert not any(r == "nationalite" for _, r, _ in liens)
    # deux nationalités, l'une collée au tiret ; le titre de l'article reçoit les liens (« Alfred » / « Fred » partagent « zinnemann »)
    liens = _liens("Alfred Zinnemann( April 29, 1907 – March 14, 1997) was an Austrian- born American film director.", "Fred Zinnemann")
    assert {("fred zinnemann", "nationalite", "austria"), ("fred zinnemann", "nationalite", "united states"),
            ("united states", "alias", "american"), ("united states", "alias", "america"), ("united states", "alias", "u.s.")} <= liens
    liens = _liens("Iceman is a 2017 German- Italian- Austrian adventure film directed by Felix Randau.", "Iceman (2017 film)")
    assert {("iceman", "pays", "germany"), ("iceman", "pays", "italy"), ("iceman", "pays", "austria")} <= liens
    liens = _liens("The Church, an Australian alternative rock band, formed in Sydney in 1980.", "The Church (band)")
    assert {("the church", "pays", "australia"), ("australia", "alias", "australian")} <= liens
    # le sujet de la copule est porté par la proposition « born … » (csubj)
    liens = _liens("Pierce Brendan Brosnan( born 16 May 1953) is an Irish – American actor, film producer, activist and architect.", "Pierce Brosnan")
    assert {("pierce brosnan", "nationalite", "ireland"), ("pierce brosnan", "nationalite", "united states")} <= liens
    assert not any(r == "pays" for _, r, _ in liens)                   # « actor » l'emporte sur « film » : une personne
    # « English » vaut aussi « British » dans les preuves
    liens = _liens("Charlotte Aitchison is an English singer and songwriter.", "Charli XCX")
    assert ("charlotte aitchison", "nationalite", "england") in liens and ("england", "alias", "british") in liens


def test_pays_d_un_lieu_et_origine_d_une_personne():
    liens = _liens("Kosobokovo is a rural locality( a selo) in Shipunovsky District, Altai Krai, Russia.", "Kosobokovo")
    assert ("kosobokovo", "pays", "russia") in liens
    assert not any(c in ("shipunovsky district", "altai krai") for _, _, c in liens)   # seul un pays connu reçoit `pays`
    liens = _liens("Stephen Lewis Secondary School is a public semestered high school in Vaughan, Ontario, Canada.", "Stephen Lewis Secondary School (Vaughan)")
    assert ("stephen lewis secondary school", "pays", "canada") in liens
    liens = _liens("Salluit Airport is located near the community of Salluit, Quebec, Canada.", "Salluit Airport")
    assert ("salluit airport", "pays", "canada") in liens
    liens = _liens("Lauren Alaina (born Lauren Alaina Kristine Suddeth on November 8, 1994) is an American singer, songwriter, and actress "
                   "from Rossville, Georgia.", "Lauren Alaina")
    assert {("lauren alaina", "nationalite", "united states"), ("lauren alaina", "lieu_naissance", "rossville georgia"),
            ("rossville georgia", "alias", "rossville"), ("rossville georgia", "dans", "georgia")} <= liens


def test_titre_jamais_ecrit():
    """Le garde-fou : quand aucun nom du document ne partage un mot avec le titre, le titre ne reçoit rien — c'est ce qui arrive quand le
    titre et le texte ne vont pas ensemble (cache d'analyse décalé d'un document)."""
    # le document « Seleucus I Nicator » sous le titre « Sibi Malayil » (ce qui arrive après le document perdu du cache d'analyse)
    liens = _liens("Seleucus I Nicator was a Macedonian general. He was born in Europos and died in Thrace.", "Sibi Malayil")
    assert not any(s == "sibi malayil" for s, _, _ in liens)
    assert ("seleucus i nicator", "nationalite", "macedonia") in liens


def test_ingestion_et_resolution():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t, GROUPES)
    phrases = ["James Searle Dawley was an American producer. He was born in Del Norte, Colorado, and died in Hollywood, California.",
               "Sidney Olcott (September 20, 1872 – December 16, 1949) was a Canadian-born film producer, director, actor and screenwriter.",
               "Blind Shaft is a 2003 Chinese film about a pair of brutal con artists."]
    titres = ["J. Searle Dawley", "Sidney Olcott", "Blind Shaft"]
    for mots, titre in zip(analyser(phrases), titres):
        ing.document(mots, titre)
    r = Resolveur(t)
    chemins = Chemins(t, 50)
    dawley, _ = r.resoudre("J. Searle Dawley")
    colorado, _ = r.resoudre("Colorado")
    chaine, _ = r.resoudre("Del Norte, Colorado")
    # un seul fait : dawley →lieu_naissance→ « del norte colorado » ; « colorado » est à deux sauts par `dans` (ce que la couverture mesure)
    assert dawley and colorado and chaine and t.weight(dawley[0], t.vocabulary_id("lieu_naissance"), chaine[0]) == 1
    assert t.weight(dawley[0], t.vocabulary_id("lieu_naissance"), colorado[0]) is None
    # `dans` et `alias` ne comptent pas de saut (couverture.py, 26 octobre 2026) : « colorado » est à UN saut de dawley, par la chaîne
    assert t.weight(chaine[0], t.vocabulary_id("dans"), colorado[0]) == 1 and chemins.relies(dawley, colorado, 2) == 1
    assert Chemins(t, 50, alias=False).relies(dawley, colorado, 2) == 2  # la mesure d'avant : deux sauts
    hollywood, _ = r.resoudre("Hollywood")
    assert chemins.relies(dawley, hollywood, 2) == 1                     # par l'alias « hollywood california →alias→ hollywood »
    chaine_h, _ = r.resoudre("Hollywood, California")
    assert chaine_h[0] in hollywood                                       # le résolveur ramène « Hollywood » à sa canonique « hollywood california »
    olcott, _ = r.resoudre("Sidney Olcott")
    canadian, _ = r.resoudre("Canadian")
    canada, _ = r.resoudre("Canada")
    assert t.weight(olcott[0], t.vocabulary_id("nationalite"), canada[0]) == 1
    assert t.weight(olcott[0], t.vocabulary_id("nationalite"), canadian[0]) is None
    assert t.weight(canada[0], t.vocabulary_id("alias"), canadian[0]) >= 1 and chemins.relies(olcott, canadian, 2) == 1
    assert canada[0] in canadian                                          # « Canadian » → « canadian » ET sa canonique « canada »
    shaft, _ = r.resoudre("Blind Shaft")
    china, _ = r.resoudre("China")
    assert t.weight(shaft[0], t.vocabulary_id("pays"), china[0]) == 1


def test_mort_donnee_ou_accidentelle():
    """Forme 1 bis : le lieu d'une mort que `die` ne porte pas (exécution, assassinat au passif ; accident ; « where » ; « found dead »)."""
    liens = _liens("Vidkun Quisling was a Norwegian politician. He was executed by firing squad at Akershus Fortress, Oslo, on 24 October 1945.",
                   "Vidkun Quisling")
    assert any(s == "vidkun quisling" and r == "lieu_mort" and "akershus" in c for s, r, c in liens), liens
    liens = _liens("Jenni Rivera was an American singer. Rivera, along with six others, died in a plane crash near Monterrey, on December 9, 2012.",
                   "Jenni Rivera")
    assert any(r == "lieu_mort" and c == "monterrey" for _, r, c in liens), liens
    liens = _liens("Juliana was a German countess. In 1550 she moved to Dillenburg, where she died in 1580.", "Juliana of Stolberg")
    assert any(r == "lieu_mort" and c == "dillenburg" for _, r, c in liens), liens
    # à l'actif, le sujet a tué : rien sur sa propre mort
    liens = _liens("John Smith was an English soldier. In 1650 he killed a man in Paris.", "John Smith")
    assert not any(r == "lieu_mort" for _, r, _ in liens), liens
    # « belonging to her son John, where she died » : l'antécédent de « where » est une personne
    liens = _liens("Anna was a German countess. She lived at the castle belonging to her son John, where she died in 1580.", "Anna of Nassau")
    assert not any(r == "lieu_mort" and c == "john" for _, r, c in liens), liens
