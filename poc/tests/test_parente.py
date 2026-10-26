"""Vérifie la parenté (ingestion/regles/parente.py) : les événements `parent`, `conjoint`, `frere_soeur` sur des phrases réelles de 2Wiki,
puis leur écriture dans takalaya (un chemin de deux sauts entre l'enfant et le parent, ce que la mesure de couverture cherche)."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.dates import detecter_dates
from ingestion.entites import fusionner_noms_propres, fusionner_titre, propager_sujet_relatives, ramener_pronoms
from ingestion.regles.parente import designations, regle
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures.couverture import Chemins, Resolveur


def preparer(mots, titre):
    """Le même prétraitement que `Ingestion.document`, sans les groupes nominaux : dates, noms propres, titre, pronoms, relatives."""
    mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
    return propager_sujet_relatives(mots)


CAS = [
    # 1. « X is the son of Y and Z » : le sexe par le titre devant le nom
    ("Xawery Żuławski", "He is the son of actress Małgorzata Braunek and director Andrzej Żuławski.",
     {("parent", "enfant", "xawery żuławski", "mere", "małgorzata braunek"),
      ("parent", "enfant", "xawery żuławski", "pere", "andrzej żuławski")}),
    # « son of Y and his wife Z » : Z est la mère, Y le père, et ils sont mariés
    ("Şehzade Yusuf Izzeddin", "Şehzade Yusuf Izzeddin (29 September 1857 – 1 February 1916) was an Ottoman prince, the son of Sultan Abdülaziz and his first wife Dürrünev Kadın.",
     {("parent", "enfant", "şehzade yusuf izzeddin", "pere", "abdülaziz"),
      ("parent", "enfant", "şehzade yusuf izzeddin", "mere", "dürrünev kadın"),
      ("conjoint", "epoux", "abdülaziz", "epoux", "dürrünev kadın")}),
    # la copule sans sujet direct (l'analyse l'a donné à « born ») ; le nom avec « of » ; le second parent coordonné au lieu du titre
    ("Richard of Shrewsbury, Duke of York", "Richard of Shrewsbury, Duke of York KG (born 17 August 1473), was the sixth child and second son of King Edward IV of England and Elizabeth Woodville, born in Shrewsbury.",
     {("parent", "enfant", "richard of shrewsbury duke of york", "pere", "edward iv of england"),
      ("parent", "enfant", "richard of shrewsbury duke of york", "mere", "elizabeth woodville")}),
    # « by his wife Z » accroché à la copule ; la désignation « Leopold I, Prince of Anhalt-Dessau » sous sa forme lemmes
    ("Anna Wilhelmine of Anhalt-Dessau", "She was the third (but second surviving) daughter of Leopold I, Prince of Anhalt-Dessau, by his morganatic wife Anna Louise Föhse.",
     {("parent", "enfant", "anna wilhelmine of anhalt dessau", "pere", "leopold i prince anhalt dessau"),
      ("parent", "enfant", "anna wilhelmine of anhalt dessau", "mere", "anna louise föhse")}),
    # le père porte le nom du fils à l'ordinal près : « George Compton » est un morceau du titre, mais « 4th » dit que c'est une autre personne
    ("George Compton, 6th Earl of Northampton", "Compton was the second son of George Compton, 4th Earl of Northampton, and Jane, daughter of Sir Stephen Fox of Farley, Wiltshire.",
     {("parent", "enfant", "george compton 6th earl of northampton", "pere", "george compton 4th earl of northampton")}),
    # le sujet est un morceau du titre (« Yuen ») ; le parent est décrit par une apposition avec déterminant (pas un titre)
    ("Yuen Woo-ping", "Yuen is also a son of Yuen Siu-tien, a renowned martial arts film actor.",
     {("parent", "enfant", "yuen woo ping", "parent", "yuen siu tien")}),
    # apposé à un lieu : le sujet de « born » ; le titre qui suit le nom (« 2nd Earl of Clancarty ») et la personne coordonnée à sa chaîne
    ("William Trench, 3rd Earl of Clancarty", "Trench was born in Castleton, County Kildare, Ireland the son of Richard Trench, 2nd Earl of Clancarty and Henrietta Margaret Staples.",
     # le sexe est lu dans la désignation (« 2nd Earl » → père), et l'autre parent est de l'autre sexe
     {("parent", "enfant", "william trench 3rd earl of clancarty", "pere", "richard trench 2nd earl clancarty"),
      ("parent", "enfant", "william trench 3rd earl of clancarty", "mere", "henrietta margaret staples")}),
    # 2. « His father was Y » ; « his mother Mary » (un prénom seul suffit)
    ("Charles Eugène Gabriel de Sombreuil", "His father was Charles François de Virot de Sombreuil.",
     {("parent", "enfant", "charles eugène gabriel de sombreuil", "pere", "charles françois de virot de sombreuil")}),
    ("Woody Guthrie", "Guthrie was brought up by middle-class parents in Okemah, Oklahoma, until he was 14, when his mother Mary was hospitalized.",
     {("parent", "enfant", "woody guthrie", "mere", "mary")}),
    ("Aaron Naparstek", "In 1999 he collaborated with his mother, Belleruth Naparstek, the noted social worker.",
     {("parent", "enfant", "aaron naparstek", "mere", "belleruth naparstek")}),
    # 3. « X is the father of Y » : la relation inverse
    ("Howard Bretherton", "Howard Bretherton was an American film director, film editor, and the father of film editor David Bretherton.",
     {("parent", "enfant", "david bretherton", "pere", "howard bretherton")}),
    # 4. « His parent Y and Z »
    ("Eduardo Notari", "His parent Elvira Notari and Nicola Notari ran the Dora Film studio.",
     {("parent", "enfant", "eduardo notari", "parent", "elvira notari"), ("parent", "enfant", "eduardo notari", "parent", "nicola notari")}),
    # 5. le mariage : verbe, « married to », « wife of », « his wife Y »
    ("James Franklin Perry", "James married Emily Austin Perry, operated Peach Point Plantation, and was involved in Texas land distribution.",
     {("conjoint", "epoux", "james franklin perry", "epoux", "emily austin perry")}),
    ("Sissel Lange-Nielsen", "She was married to barrister and judge Trygve Lange-Nielsen (1921–2014).",
     {("conjoint", "epoux", "sissel lange nielsen", "epoux", "trygve lange nielsen")}),
    ("Saskia van Uylenburgh", "Saskia van Uylenburgh (2 August 1612 – 14 June 1642) was the wife of painter Rembrandt van Rijn.",
     {("conjoint", "epoux", "saskia van uylenburgh", "epoux", "rembrandt van rijn")}),
    ("John Farrow", "He had seven children by his wife, actress Maureen O'Sullivan, including actress Mia Farrow.",
     {("conjoint", "epoux", "john farrow", "epoux", "maureen o'sullivan")}),
    ("Anna Maria of Hungary", "In January 1221 she married Tsar Ivan Asen II of Bulgaria as his second wife.",
     {("conjoint", "epoux", "anna maria of hungary", "epoux", "ivan asen ii of bulgaria")}),
    # 6. frère et sœur : « a brother of Y » (copule coordonnée à « born », nom avec initiale), « Y's younger brother »
    ("John Francis Dillon (director)", "He was born in New York, New York, was a brother of Robert A. Dillon, and died in Los Angeles, California from a heart attack.",
     {("frere_soeur", "membre", "john francis dillon", "membre", "robert a. dillon")}),
    ("Uskhal Khan Tögüs Temür", "Tögüs Temür was Biligtü Khan's younger brother and son of Toghon Temür, the last Yuan emperor in China.",
     {("frere_soeur", "membre", "biligtü khan", "membre", "uskhal khan tögüs temür"),
      ("parent", "enfant", "uskhal khan tögüs temür", "parent", "toghon temür")}),
    # ── la troisième campagne (25 octobre 2026, soir) : les « sans chemin » de father / mother ──
    # la seconde personne est coordonnée à l'apposition du nom commun (« the actor Richard Harris and socialite Elizabeth Rees-Williams »)
    ("Damian Harris", "He is the son of the actor Richard Harris and socialite Elizabeth Rees-Williams.",
     {("parent", "enfant", "damian harris", "pere", "richard harris"), ("parent", "enfant", "damian harris", "mere", "elizabeth rees williams")}),
    # le qualificatif devant le nom n'en fait pas partie (« U.S. President Ulysses S. Grant » → « ulysses s. grant ») ; « First Lady » dit le sexe
    ("Nellie Grant", "Nellie Grant (July 4, 1855 – August 30, 1922) was the third child and only daughter of U.S. President Ulysses S. Grant and First Lady Julia Grant.",
     {("parent", "enfant", "nellie grant", "pere", "ulysses s. grant")}),
    # l'épithète (« Edward the Elder ») accrochée par l'analyse au mot « son » et non au nom
    ("Edmund I", "Edmund was the son of Edward the Elder and his third wife Eadgifu of Kent, and a grandson of Alfred the Great.",
     {("parent", "enfant", "edmund i", "pere", "edward the elder"), ("parent", "enfant", "edmund i", "pere", "edward elder"),
      ("parent", "enfant", "edmund i", "mere", "eadgifu of kent")}),
    # « born » est la racine et « the youngest child » pend à l'auxiliaire « is » ; la mère est coordonnée au verbe ; « Prince » dit le sexe
    ("Princess Stéphanie of Monaco", "Princess Stéphanie of Monaco, Countess of Polignac( Stéphanie Marie Elisabeth Grimaldi; born 1 February 1965) is the youngest child of Rainier III, Prince of Monaco, and the American actress Grace Kelly.",
     {("parent", "enfant", "princess stéphanie of monaco", "pere", "rainier iii prince of monaco"),
      ("parent", "enfant", "princess stéphanie of monaco", "mere", "grace kelly")}),
    # « 4th » est un adjectif de « Earl of Northampton » : le titre qui suit la désignation
    ("James Compton, 5th Earl of Northampton", "Northampton was the eldest son of George Compton, 4th Earl of Northampton, and his wife Jane.",
     {("parent", "enfant", "james compton 5th earl of northampton", "pere", "george compton 4th earl of northampton")}),
    # 7. « born (in L) to Y and Z »
    ("Alexander Tom Cussons", "Born in Holbeck, Leeds, England to Thomas Tomlinson Cussons (1838–1927) and his wife Elizabeth Cussons.",
     {("parent", "enfant", "alexander tom cussons", "pere", "thomas tomlinson cussons"), ("parent", "enfant", "alexander tom cussons", "mere", "elizabeth cussons")}),
    ("Catherine de' Medici", "She was born in Florence to Lorenzo de' Medici, Duke of Urbino and Madeleine de La Tour d'Auvergne.",
     # l'apostrophe de « de' Medici » coupe le nom en deux pour l'analyse (« lorenzo de » + « medici duke ») : trois parents, aucun sexe déduit
     {("parent", "enfant", "catherine de' medici", "parent", "madeleine de la tour d'auvergne")}),
    # la personne apposée au nom de parenté après un nom commun qui n'est pas une personne (« singer »)
    ("Brooklyn Sudano", "She is the daughter of superstar singer Donna Summer and songwriter Bruce Sudano.",
     {("parent", "enfant", "brooklyn sudano", "parent", "donna summer"), ("parent", "enfant", "brooklyn sudano", "parent", "bruce sudano")}),
    # ── la quatrième campagne ──
    # un fragment sans verbe : « son » apposé à « d. », apposé au nom qui ouvre le document (= l'article) ; « his wife » est l'épouse du père
    ("Hugh, Count of Soissons", "Hugh of Nesle (d. after October 1305), son of John IV, Count of Soissons, and his wife Marguerite of Rumigny.",
     {("parent", "enfant", "hugh count of soissons", "pere", "john iv count of soissons"), ("parent", "enfant", "hugh count of soissons", "mere", "marguerite of rumigny"),
      ("conjoint", "epoux", "john iv count of soissons", "epoux", "marguerite of rumigny")}),
    # le « of » pend au modifieur coordonné (« heir- apparent of ») ; la forme courte « Philip II » est un alias de la longue
    ("Carlos, Prince of Asturias", "Carlos, Prince of Asturias, also known as Don Carlos( 8 July 1545 – 24 July 1568), was the eldest son and heir- apparent of King Philip II of Spain.",
     {("parent", "enfant", "carlos prince of asturias", "pere", "king philip ii of spain"), ("parent", "enfant", "carlos prince of asturias", "pere", "philip ii of spain"),
      ("parent", "enfant", "carlos prince of asturias", "pere", "philip ii")}),
    # « Peter I » (la forme courte, carrefour) n'est qu'un alias de « peter i duke of bourbon »
    ("Bonne of Bourbon", "Bonne of Bourbon (1341 – 19 January 1402) was a daughter of Peter I, Duke of Bourbon, and Isabella of Valois.",
     {("parent", "enfant", "bonne of bourbon", "pere", "peter i duke of bourbon"), ("parent", "enfant", "bonne of bourbon", "pere", "peter i"),
      ("parent", "enfant", "bonne of bourbon", "mere", "isabella of valois")}),
]

# ce qui ne doit RIEN donner : des parents sans nom, une belle-fille
SANS_EVENEMENT = [
    # « Her father was the son of John I » : John I est le père du père, pas celui de l'article (la base écrivait `parent{isabella, pere: john i}`)
    ("Isabella of Bourbon", "Her father was the son of John I, Duke of Bourbon and Marie, Duchess of Auvergne."),
    ("Reinhold Schünzel", "The son of a German father and a Jewish mother, he was born in St. Pauli, the poorest part of Hamburg."),
    ("Tarabai", "She was the queen of Chhatrapati Rajaram Bhosale, daughter-in-law of the empire's founder Shivaji."),
]


def _aplatir(evenements, liens=()):
    """Les événements à plat, et leurs variantes par les alias : un événement `parent{enfant: X, pere: edward iv of england}` avec le lien
    `edward iv of england →alias→ edward iv` vaut aussi pour « edward iv » (quatrième campagne : une graphie canonique par fait, les autres
    graphies en alias — plus de faits jumeaux)."""
    alias: dict[str, set[str]] = {}
    for source, role, cible in liens:
        if role == "alias":
            alias.setdefault(source, set()).add(cible)
    plat = set()
    for verbe, parties, _ in evenements:
        (rx, x), (ry, y) = parties[0], parties[1]
        for vx in {x} | alias.get(x, set()):
            for vy in {y} | alias.get(y, set()):
                plat.add((verbe, rx, vx, ry, vy))
    return plat


def test_formes_sur_phrases_reelles():
    phrases = [p for _, p, _ in CAS]
    for (titre, phrase, attendu), mots in zip(CAS, analyser(phrases)):
        evenements, liens = regle(preparer(mots, titre), titre)
        assert all(r == "alias" for _, r, _ in liens)                   # les seuls liens de la règle : les alias des graphies
        assert all(not nie for _, _, nie in evenements)
        assert _aplatir(evenements, liens) >= attendu, (phrase, sorted(_aplatir(evenements, liens)))
        # un seul événement par fait : jamais deux événements de même verbe et même rôles qui ne diffèrent que par la graphie d'une partie
        for v, parties, _ in evenements:
            jumeaux = [e for e in evenements if e[0] == v and e[1][0] == parties[0] and e[1][1][0] == parties[1][0] and e[1][1][1] != parties[1][1]
                       and (parties[1][1] in e[1][1][1] or e[1][1][1] in parties[1][1])]
            assert not jumeaux, (phrase, v, parties, jumeaux)


def test_rien_sans_personne_nommee():
    for (titre, phrase), mots in zip(SANS_EVENEMENT, analyser([p for _, p in SANS_EVENEMENT])):
        evenements, _ = regle(preparer(mots, titre), titre)
        assert evenements == [], (phrase, evenements)


def test_designations():
    """« King Edward IV of England » s'écrit sous six formes : avec et sans « of », avec et sans le titre de tête, et le nom fusionné seul
    (« king edward iv », « edward iv »). La canonique est la plus longue (`canonique`) ; les autres sont écrites en `alias`, jamais en
    événements jumeaux (« john ii », « henry ii » étaient des carrefours : trois pères pour « henry ii » dans la base)."""
    from ingestion.regles.parente import canonique
    mots = preparer(next(analyser(["Richard was the son of King Edward IV of England and Elizabeth Woodville."])), "Richard")
    p = next(i for i, m in enumerate(mots) if m.base.endswith("edward iv"))
    formes, coordonnes, _ = designations(mots, p)
    assert formes == ["king edward iv of england", "edward iv of england", "king edward iv england", "edward iv england", "king edward iv", "edward iv"]
    assert canonique(formes) == "king edward iv of england"
    assert [mots[c].base for c in coordonnes] == ["elizabeth woodville"]


def test_ingestion_et_chemin():
    """Dans takalaya, l'enfant et le parent sont à deux sauts (enfant → événement → parent) : ce que la couverture mesure."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for mots in analyser(["He is the son of actress Małgorzata Braunek and director Andrzej Żuławski."]):
        ing.document(mots, "Xawery Żuławski")
    enfant, mere, pere = t.vocabulary_id("enfant"), t.vocabulary_id("mere"), t.vocabulary_id("pere")
    e = t.find(t.id("parent"), [(enfant, t.id("xawery żuławski")), (mere, t.id("małgorzata braunek"))])
    assert e is not None and t.compound_count(e) == 1
    assert t.find(t.id("parent"), [(enfant, t.id("xawery żuławski")), (pere, t.id("andrzej żuławski"))]) is not None
    r = Resolveur(t)
    assert Chemins(t, 50).relies(r.resoudre("Xawery Żuławski")[0], r.resoudre("Małgorzata Braunek")[0], 2) == 2


def test_mere_par_qui():
    """L'autre parent que la phrase ne coordonne pas au premier : « by Y », « and his queen, Y » ; pas « by marriage to Y » sans possesseur
    (c'est le mariage de l'article, pas celui du père)."""
    cas = [("Renée of Bourbon", "Renée of Bourbon was a French noblewoman. She was a daughter of Gilbert de Bourbon, Count of Montpensier by "
            "Clara Gonzaga, and sister of Charles de Bourbon, Duke of Bourbon.", "clara gonzaga"),
           ("Ermesinda", "Ermesinda was a queen of Asturias. She was the daughter of King Pelagius of Asturias and his queen, Gaudiosa.", "gaudiosa")]
    for (titre, phrase, mere), mots in zip(cas, analyser([p for _, p, _ in cas])):
        evenements, _ = regle(preparer(mots, titre), titre)
        meres = {dict(p).get("mere") for v, p, _ in evenements if v == "parent"}
        assert mere in meres, (titre, evenements)
    phrase = ("Beatrix of Berg was a German noblewoman. Beatrix of Berg was the daughter of Duke William II of Berg and Electress of the "
              "Palatinate by marriage to Rupert I, Elector Palatine.")
    evenements, _ = regle(preparer(next(analyser([phrase])), "Beatrix of Berg"), "Beatrix of Berg")
    assert not any("rupert" in (dict(p).get("pere", "") + dict(p).get("mere", "")) for v, p, _ in evenements if v == "parent"), evenements
