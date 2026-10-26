"""Vérifie `ingestion/identite.py` : l'index des articles (formes d'un titre, recherche, sauvegarde), le rattachement d'une mention (exact,
sans parenthèse, forme dérivée, ambiguïté → rien, un seul mot → forme exacte seulement), et l'ingestion d'un paragraphe où le père est écrit
« Edward IV » pendant que son article s'appelle « Edward IV of England » : le fait `parent` est écrit vers la graphie de l'article, la graphie
lue devient un alias."""
from __future__ import annotations

from cortex.analyse import analyser
from ingestion.identite import (Index, avec_index, formes_du_titre, rattacher, rattacher_detail, rattacher_document,
                                sans_deuxieme_prenom, variantes_de_la_mention)
from ingestion.vers_takalaya import operations_du_document

TITRES = ["Edward IV of England", "Charles Saunders (director)", "Charles Saunders (footballer)", "Philip II of Spain", "Philip II of France",
          "Richard of Shrewsbury, Duke of York", "Paris, Texas", "New York City", "Xawery Żuławski"]


def test_formes_du_titre():
    assert formes_du_titre("Edward IV of England") == [("edward iv of england", 0), ("edward iv", 1)]
    assert formes_du_titre("Richard of Shrewsbury, Duke of York") == [("richard of shrewsbury duke of york", 0), ("richard of shrewsbury", 1)]
    assert formes_du_titre("Charles Saunders (director)") == [("charles saunders", 0)]
    assert formes_du_titre("Charles Joel Saunders") == [("charles joel saunders", 0), ("charles saunders", 2)]
    assert formes_du_titre("Pope John Paul II") == [("pope john paul ii", 0), ("john paul ii", 1)]
    assert sans_deuxieme_prenom("new york city") is None          # un nom de lieu de trois mots n'a pas de deuxième prénom
    assert sans_deuxieme_prenom("ulysses s. grant") == "ulysses grant"
    assert variantes_de_la_mention("king edward iv of england") == [("king edward iv of england", 0), ("edward iv of england", 1)]
    assert variantes_de_la_mention("charles i duke") == [("charles i duke", 0), ("charles i", 1)]


def test_index_et_rattachement(tmp_path):
    index = Index.construire(TITRES)
    assert len(index) == 8                                              # les deux Charles Saunders sont une seule canonique
    # exact, sans parenthèse, sans titre de personne, forme dérivée du titre (régnale, coupure à la virgule), deuxième prénom
    assert rattacher("edward iv of england", index) == "Edward IV of England"
    assert rattacher("king edward iv of england", index) == "Edward IV of England"
    assert rattacher("edward iv", index) == "Edward IV of England"
    assert rattacher("charles saunders", index) == "Charles Saunders (director)"
    # le deuxième prénom retiré ne vaut que pour l'article courant (« frank baden powell » n'est pas « Frank Powell »)
    assert rattacher("charles joel saunders", index) is None
    assert rattacher("charles joel saunders", index, contexte="Charles Saunders (director)") == "Charles Saunders (director)"
    assert rattacher("richard of shrewsbury", index) == "Richard of Shrewsbury, Duke of York"
    assert formes_du_titre("Paris, Texas") == [("paris texas", 0)]      # la virgule d'un lieu ne fait pas une forme « paris »
    # le monde : « william haines » est un article de Wikipédia à lui seul → la mention n'est pas l'écrivain « William Wister Haines »
    monde = Index.construire(TITRES + ["William Wister Haines"])
    assert rattacher("william haines", monde, contexte="X") is None     # niveau 2 hors de l'article courant : déjà refusé
    monde = Index.construire(["Walter Aston, 2nd Lord Aston of Forfar", "Robert Cullen, Lord Cullen"])
    assert rattacher("robert cullen", monde) == "Robert Cullen, Lord Cullen"
    monde.poser_monde(["Robert Cullen", "Robert Cullen, Lord Cullen", "Walter Aston (poet)"])
    assert rattacher("robert cullen", monde) is None                    # un homonyme a son propre article dans le monde
    assert rattacher("walter aston", monde) is None                     # « Walter Aston (poet) » : un autre Walter Aston existe
    # un nom régnal : « Edward IV (play) » est une œuvre sur le roi, pas un homonyme ; « Richard II » a plusieurs rois dans le monde
    monde = Index.construire(["Edward IV of England", "Richard II, Duke of Normandy"])
    monde.poser_monde(["Edward IV of England", "Edward IV (play)", "Richard II of England", "Richard II, Duke of Normandy", "Sigismund III Vasa"])
    assert rattacher("edward iv", monde) == "Edward IV of England"
    assert rattacher_detail("richard ii", monde).cause.startswith("homonyme dans le monde")
    assert monde.monde.chercher("sigismund iii") != []                 # la forme régnale sans « of » : « Sigismund III Vasa »
    # un ordinal distingue des personnes : aucune forme dérivée ne le perd (le père « 2nd Prince » et le fils « 3rd Prince » restent deux nœuds)
    wagram = Index.construire(["Alexandre Berthier, 3rd Prince of Wagram", "Napoléon Alexandre Berthier, 2nd Prince of Wagram", "Philip II of Spain",
                               "Philip III of Spain", "Humphrey I de Bohun"])
    assert formes_du_titre("Alexandre Berthier, 3rd Prince of Wagram") == [("alexandre berthier 3rd prince of wagram", 0), ("alexandre berthier", 3)]
    assert rattacher("alexandre berthier", wagram, contexte="Alexandre Berthier, 3rd Prince of Wagram") is None
    assert rattacher("napoléon alexandre berthier", wagram, contexte="Alexandre Berthier, 3rd Prince of Wagram") is None
    assert rattacher("philip ii", wagram) == "Philip II of Spain" and rattacher("philip iii", wagram) == "Philip III of Spain"
    assert rattacher("king philip ii of spain", wagram) == "Philip II of Spain"
    assert rattacher("humphrey", wagram, contexte="Humphrey I de Bohun") is None
    assert rattacher("humphrey i", wagram, contexte="Humphrey I de Bohun") == "Humphrey I de Bohun"
    assert rattacher("philip ii", wagram) != rattacher("philip iii", wagram)
    # les marques de génération comme l'ordinal : « john smith » (le père) n'est pas « John Smith Jr. », « pieter brueghel » n'est pas « the Younger »
    generations = Index.construire(["John Smith Jr.", "Pieter Brueghel the Younger", "John Henry Smith Junior", "Stephen Moore, 1st Earl Mount Cashell"])
    assert rattacher("john smith", generations, contexte="John Smith Jr.") is None
    assert rattacher("pieter brueghel", generations, contexte="Pieter Brueghel the Younger") is None
    assert rattacher("stephen moore", generations, contexte="Stephen Moore, 1st Earl Mount Cashell") is None
    assert rattacher("john smith jr.", generations) == "John Smith Jr."
    assert sans_deuxieme_prenom("john henry smith junior") is None and ("john junior", 2) not in formes_du_titre("John Henry Smith Junior")
    assert formes_du_titre("Sammy Davis, Jr.") == [("sammy davis jr", 0), ("sammy davis", 3)]
    assert ("pieter brueghel", 3) in formes_du_titre("Pieter Brueghel the Younger")
    # le niveau 3 n'est jamais une cible, mais il dit qu'il y a d'autres John Grey : « sir john grey » n'est pas rattaché à l'article « John Grey »
    greys = Index.construire(["John Grey", "John Grey, 1st Baron Grey of Codnor"])
    assert rattacher("john grey", greys) == "John Grey"
    assert rattacher_detail("sir john grey", greys).cause.startswith("homonyme")
    assert rattacher("alexandre berthier", wagram) is None
    with avec_index(greys):
        from ingestion.regles.parente import canonique
        assert canonique(["sir john grey", "john grey"]) == "sir john grey"
    # la mention coupée avant sa marque de génération est laissée à la règle de parenté (« pieter brueghel [the elder] »)
    from cortex.extraction import Mot
    from ingestion.identite import suite_incomplete
    phrase = [Mot(forme=f, base=f.lower(), categorie=c, relation="", gouverneur=-1, traits="", prefixe="")
              for f, c in [("Pieter Brueghel", "PROPN"), ("the", "DET"), ("Elder", "PROPN"), ("painted", "VERB")]]
    assert suite_incomplete(phrase, [0]) and not suite_incomplete(phrase, [2])
    # une œuvre n'est pas un prénom-nom : « star wars » n'est pas l'article « Star Wars: Clone Wars », même dans cet article
    assert sans_deuxieme_prenom("star wars: clone wars") is None
    assert rattacher("star wars", Index.construire(["Star Wars: Clone Wars (2003 TV series)"]), contexte="Star Wars: Clone Wars (2003 TV series)") is None
    assert rattacher("johann christoph", Index.construire(["Johann Christoph Bach", "Johann Christoph, Count of Hohenzollern-Haigerloch"]),
                     contexte="Johann Christoph Bach") == "Johann Christoph Bach"
    assert formes_du_titre("Grand Prize of the Danish Academy") == [("grand prize of the danish academy", 0)]
    assert formes_du_titre("Carol II of Romania's cult of personality") == [("carol ii of romania's cult of personality", 0)]
    assert all(n != 1 for _, n in variantes_de_la_mention("sajid ali khan"))   # « khan » est un nom, pas un titre en bout
    # le sexe des titres : « prince michael of kent » n'est pas l'article « Princess Michael of Kent » (sa femme)
    kent = Index.construire(["Princess Michael of Kent", "Lord William Paget"])
    assert rattacher_detail("prince michael of kent", kent).cause.startswith("autre sexe")
    assert rattacher_detail("lady william paget", kent).titre is None
    assert rattacher("sir william paget", kent) == "Lord William Paget"
    # ambiguë : deux Philippe II → rien ; sauf si l'un est l'article courant
    r = rattacher_detail("philip ii", index)
    assert r.titre is None and r.cause.startswith("ambiguë")
    assert rattacher("philip ii", index, contexte="Philip II of Spain") == "Philip II of Spain"
    # un seul mot : jamais par une forme dérivée (« paris » n'est pas « Paris, Texas »), et une inconnue reste inconnue
    assert rattacher("paris", index) is None
    assert rattacher("new city", index) is None
    assert rattacher_detail("saunders", index, contexte="Charles Saunders (director)").titre is None
    # sauvé puis rechargé par mmap : les mêmes réponses
    index.sauver(tmp_path / "essai.identite")
    relu = Index.charger(tmp_path / "essai.identite")
    assert len(relu) == 8 and rattacher("edward iv", relu) == "Edward IV of England"
    assert relu.chercher("inexistant") == []


def test_ingestion_pere_vers_la_graphie_de_son_article():
    """« He was the son of Edward IV and Elizabeth Woodville. » dans l'article de Richard : le père est `edward iv of england`, et `edward iv`
    en alias ; « King Edward IV of England » (trois mots après la fusion des noms propres) est fusionné et rattaché aussi."""
    index = Index.construire(TITRES + ["Elizabeth Woodville"])
    titre = "Richard of Shrewsbury, Duke of York"
    textes = ["Richard of Shrewsbury, Duke of York was born in 1473. He was the son of Edward IV and Elizabeth Woodville.",
              "Richard of Shrewsbury, Duke of York was born in 1473. He was the son of King Edward IV of England and Elizabeth Woodville."]
    for n, mots in enumerate(analyser(textes)):
        with avec_index(index):
            operations = operations_du_document(mots, titre, set())
        parents = [op for op in operations if op[0] == "evenement" and op[1] == "parent"]
        roles = {valeur: role for op in parents for role, valeur in op[2] if role != "enfant"}
        assert "edward iv of england" in roles, operations
        assert not ({"edward iv", "king edward iv of england"} & set(roles))      # plus aucun fait vers la graphie lue
        alias = {(op[1], op[3]) for op in operations if op[0] == "lien" and op[2] == "alias"}
        if n == 0:
            assert ("edward iv of england", "edward iv") in alias
        else:
            # « King » retiré de la graphie reste un mot devant le nom : la règle de parenté lit encore le sexe (`pere`, et `mere` pour l'autre)
            assert ("edward iv of england", "king edward iv of england") in alias
            assert roles == {"edward iv of england": "pere", "elizabeth woodville": "mere"}
    # une mention suivie d'un ordinal ou d'un titre n'est pas rattachée : « son of Walter Aston, 1st Lord Aston » dans l'article du 2e lord
    index2 = Index.construire(["Walter Aston, 2nd Lord Aston of Forfar", "Gertrude Sadleir"])
    mots = next(iter(analyser(["Walter Aston was the son of Walter Aston, 1st Lord Aston of Forfar and Gertrude Sadleir."])))
    with avec_index(index2):
        operations = operations_du_document(mots, "Walter Aston, 2nd Lord Aston of Forfar", set())
    parents = [dict(op[2]) for op in operations if op[0] == "evenement" and op[1] == "parent"]
    assert not any(v == "walter aston 2nd lord aston of forfar" for d in parents for k, v in d.items() if k != "enfant"), parents
    # la règle de parenté écrit vers la canonique connue de l'index, pas vers la désignation la plus longue
    from ingestion.identite import canonique_connue
    from ingestion.regles.parente import canonique
    with avec_index(index):
        assert canonique_connue(["edward iv of england king of england", "edward iv of england", "edward iv"]) == "edward iv of england"
        assert canonique(["edward iv of england king of england", "edward iv of england"]) == "edward iv of england"
        assert canonique(["john ii", "john ii prince of anhalt zerbst"]) == "john ii prince of anhalt zerbst"   # inconnue de l'index : la plus longue
    # jamais un mot seul ni une forme qui perd l'ordinal d'une désignation plus longue
    with avec_index(Index.construire(["Charles", "John Grey", "Edward IV of England"])):
        assert canonique(["charles x of france", "charles"]) == "charles x of france"
        assert canonique(["john grey 1st baron grey of codnor", "john grey"]) == "john grey 1st baron grey of codnor"
        assert canonique(["king edward iv of england", "edward iv of england"]) == "edward iv of england"
    with avec_index(None):
        assert canonique(["edward iv of england king of england", "edward iv of england"]) == "edward iv of england king of england"
    # sans index : rien ne change
    mots = next(iter(analyser([textes[0]])))
    with avec_index(None):
        assert rattacher_document(mots, titre, []) is mots
