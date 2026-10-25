"""Vérifie le répondeur composé (intellect/compose.py) sur une petite base : deux sauts, une comparaison de dates, les raisons d'échec ;
sur une base construite à la main au format fixé par l'ingestion (événements `parent`, `conjoint`, `frere_soeur` ; liens `nationalite`,
`pays`, `lieu_naissance`) : la parenté dérivée, les pays, les réponses oui/non."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from intellect.compose import AMBIGU, RepondeurCompose, est_nom_commun, meme_reponse


def base_test():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    docs = [("Blind Shaft", "Blind Shaft is a 2003 film directed by Li Yang."),
            ("The Mask of Fu Manchu", "The Mask of Fu Manchu is a 1932 pre-Code adventure film directed by Charles Brabin."),
            ("Charles Brabin", "Charles Brabin (April 17, 1882 – November 3, 1957) was an English film director. He was born in Liverpool."),
            ("Li Yang", "Li Yang (born 1959) is a Chinese film director. He was born in Xi'an.")]
    for titre, texte in docs:
        ing.document(next(iter(analyser([texte]))), titre)
    return t


def test_sauts_et_comparaisons():
    rep = RepondeurCompose(base_test())
    r = rep.repondre("Who is the director of film The Mask of Fu Manchu?")
    assert r["reponse"] == "charles brabin", r
    r = rep.repondre("When was the director of film The Mask of Fu Manchu born?")
    assert r["reponse"] == "1882-04-17" and [s["saut"] for s in r["sauts"]] == ["entite", "director", "naissance"]
    assert rep.repondre("Where was the director of film Blind Shaft born?")["reponse"] == "xi'an"
    assert rep.repondre("Which film came out first, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "the mask of fu manchu"
    assert rep.repondre("Which film was released more recently, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "blind shaft"
    assert rep.repondre("Which film has the director who was born later, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "blind shaft"
    assert rep.repondre("Who is the mother of the director of film Blind Shaft?")["raison"].startswith("saut vide")
    assert rep.repondre("Who directed the film Nowhere Land?")["raison"] == "entité absente"
    assert rep.repondre("Is the sky blue?")["raison"] == "gabarit inconnu"
    assert meme_reponse("1882-04-17", "April 17, 1882") and meme_reponse("the mask of fu manchu", "The Mask Of Fu Manchu")
    assert not meme_reponse("1882-04-17", "April 18, 1882")


def base_parente():
    """La base de test, plus les faits de parenté et de pays au format fixé par l'ingestion : événements `parent{enfant, pere|mere}`,
    `conjoint{epoux, epoux}`, `frere_soeur{membre, membre}` ; liens `nationalite` (personne), `pays` (œuvre), `lieu_naissance`."""
    t = base_test()
    brabin, li_yang = t.id("charles brabin"), t.id("li yang")
    pere_b, mere_b, grand_pere, grand_mere = (t.intern(n) for n in ("john brabin", "mary brabin", "william brabin", "ann brabin"))
    epouse, pere_epouse, frere_epouse, oncle = (t.intern(n) for n in ("theda bara", "bernard goodman", "marque goodman", "henry brabin"))
    fils, bru = t.intern("peter brabin"), t.intern("jane doe")
    enfant, pere, mere, epoux, membre = (t.role(r) for r in ("enfant", "pere", "mere", "epoux", "membre"))
    parent, conjoint, frere_soeur = (t.intern(n) for n in ("parent", "conjoint", "frere_soeur"))
    t.event(parent, [(enfant, brabin), (pere, pere_b), (mere, mere_b)])
    t.event(parent, [(enfant, pere_b), (pere, grand_pere), (mere, grand_mere)])
    t.event(parent, [(enfant, fils), (pere, brabin), (mere, epouse)])
    t.event(conjoint, [(epoux, brabin), (epoux, epouse)])
    t.event(conjoint, [(epoux, fils), (epoux, bru)])
    t.event(parent, [(enfant, epouse), (pere, pere_epouse)])
    t.event(frere_soeur, [(membre, epouse), (membre, frere_epouse)])
    t.event(frere_soeur, [(membre, pere_b), (membre, oncle)])
    uk, usa, chine, liverpool = (t.intern(n) for n in ("england", "united states", "china", "liverpool"))
    t.accumulate(brabin, t.role("nationalite"), uk, 1)
    t.accumulate(li_yang, t.role("nationalite"), chine, 1)
    t.accumulate(epouse, t.role("lieu_naissance"), t.intern("cincinnati"), 2)   # le lieu le plus pesé est lu en premier
    t.accumulate(epouse, t.role("lieu_naissance"), usa, 1)
    t.accumulate(t.id("blind shaft"), t.role("pays"), chine, 1)
    t.accumulate(t.id("the mask of fu manchu"), t.role("pays"), usa, 1)
    t.accumulate(brabin, t.role("lieu_naissance"), liverpool, 1)
    return t


def test_parente_et_pays():
    rep = RepondeurCompose(base_parente())
    reponses = {
        "Who is the father of Charles Brabin?": "john brabin",
        "Who is Charles Brabin's mother?": "mary brabin",
        "Who is the paternal grandfather of Charles Brabin?": "william brabin",
        "Who is Charles Brabin's paternal grandmother?": "ann brabin",
        "Who is the spouse of the director of film The Mask of Fu Manchu?": "theda bara",
        "Who is the child of the director of film The Mask of Fu Manchu?": "peter brabin",
        "Who is the father-in-law of Charles Brabin?": "bernard goodman",
        "Who is Charles Brabin's sibling-in-law?": "marque goodman",
        "Who is Charles Brabin's child-in-law?": "jane doe",
        "Who is the uncle of Charles Brabin?": "henry brabin",
        "Who is the father of the spouse of the director of film The Mask of Fu Manchu?": "bernard goodman",
        "What nationality is the director of film The Mask of Fu Manchu?": "england",
        "Which country Charles Brabin's spouse is from?": "united states",   # deux lieux de naissance : le pays l'emporte
        "Where was Charles Brabin's wife born?": "cincinnati",               # sans « country » : le lieu le plus pesé
        "Where was the director of film The Mask of Fu Manchu born?": "liverpool",   # le lien lieu_naissance avant l'événement
        "Are The Mask of Fu Manchu and Blind Shaft from the same country?": "no",
        "Do both directors of films The Mask of Fu Manchu and Blind Shaft have the same nationality?": "no",
        "Does Charles Brabin have the same nationality as Li Yang?": "no",
        "Are Charles Brabin and Theda Bara from the same country?": "no",
        "Do Charles Brabin and John Brabin share the same nationality?": None,   # John Brabin n'a pas de pays → saut vide
    }
    for question, attendu in reponses.items():
        r = rep.repondre(question)
        assert r["reponse"] == attendu, (question, r)
    r = rep.repondre("Do Charles Brabin and John Brabin share the same nationality?")
    assert r["raison"] == "saut vide : pays"
    assert rep.repondre("What is the award that the director of film Blind Shaft got?")["raison"] == "relation sans lecteur : recompense"
    assert rep.repondre("Where did Charles Brabin's father graduate from?")["raison"] == "relation sans lecteur : travail_formation"
    assert rep.repondre("Where was the founder of Blind Shaft born?")["raison"] == "gabarit inconnu"
    # les pays se valent par leur nom canonique, l'adjectif comme le nom
    assert meme_reponse("england", "English") and meme_reponse("united states", "American") and meme_reponse("united states", "America")
    assert not meme_reponse("england", "French") and not meme_reponse("liverpool", "English")
    assert meme_reponse("yes", "yes") and not meme_reponse("no", "yes")


def test_separateurs_et_comparaisons():
    rep = RepondeurCompose(base_test())
    # « and » / « or » en minuscules séparent les deux entités ; « And » dans un nom n'est pas un séparateur
    assert rep.repondre("Was Li Yang or Charles Brabin born first?")["reponse"] == "charles brabin"
    assert rep.repondre("Who died later, Li Yang or Charles Brabin?")["raison"] == "saut vide : comparaison"
    assert rep.repondre("Which album came out first, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "the mask of fu manchu"
    assert rep.repondre("Which film has the director who is older than the other, Blind Shaft or The Mask of Fu Manchu?")["reponse"] == "the mask of fu manchu"
    r = rep.repondre("Are both Blind Shaft and The Mask of Fu Manchu from the same country?")
    assert r["raison"] == "saut vide : pays" and [s["texte"] for s in r["sauts"] if s["saut"] == "entite"] == ["Blind Shaft", "The Mask of Fu Manchu"]
    assert rep.repondre("What is the date of birth of the director of film The Mask of Fu Manchu?")["reponse"] == "1882-04-17"


def test_durees_et_formes_ajoutees():
    # « lived longer » : la plus grande durée de vie (Brabin 1882–1957, 75 ans ; Li Yang 1959–1990, 31 ans)
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for titre, texte in (("Charles Brabin", "Charles Brabin (April 17, 1882 – November 3, 1957) was an English film director."),
                         ("Li Yang", "Li Yang (3 May 1959 – 2 March 1990) was a Chinese film director.")):
        ing.document(next(iter(analyser([texte]))), titre)
    rep = RepondeurCompose(t)
    assert rep.repondre("Who lived longer, Li Yang or Charles Brabin?")["reponse"] == "charles brabin"
    assert rep.repondre("Who died later, Li Yang or Charles Brabin?")["reponse"] == "li yang"
    assert rep.repondre("Who died first, Li Yang or Charles Brabin?")["reponse"] == "charles brabin"
    rep2 = RepondeurCompose(base_parente())
    assert rep2.repondre("Who is the mother of the director of film Blind Shaft?")["raison"] == "saut vide : mother"   # plus de repli hasardeux
    assert rep2.repondre("When is Charles Brabin's birthday?")["reponse"] == "1882-04-17"
    assert rep2.repondre("When is the director of film The Mask of Fu Manchu 's birthday?")["reponse"] == "1882-04-17"
    assert rep2.repondre("Where was the place of birth of Peter Brabin's father?")["reponse"] == "liverpool"
    assert rep2.repondre("Where was the place of death of Charles Brabin?")["raison"] == "saut vide : lieu_die"
    assert rep2.repondre("Which film has more directors, Blind Shaft or The Mask of Fu Manchu?")["raison"] == "égalité"


def test_meme_reponse_lieux_personnes_pays():
    """La précision (§7.4) : une réponse qui désigne la même entité, écrite autrement, est juste ; une autre entité ne l'est pas."""
    # le tiret : la base écrit les noms sans tiret
    assert meme_reponse("yuen siu tien", "Yuen Siu-tien") and meme_reponse("le plessis bouchard", "Le Plessis-Bouchard")
    # un lieu avec ou sans ses englobants (État, pays), dans les deux sens ; plus fin que l'attendu accepté
    assert meme_reponse("saginaw michigan", "Saginaw, Michigan") and meme_reponse("hollywood california", "Hollywood")
    assert meme_reponse("los angeles", "Los Angeles, California") and meme_reponse("naples florida united states", "Florida")
    assert meme_reponse("valparaíso chile", "Valparaíso") and meme_reponse("del norte colorado", "Colorado")
    assert not meme_reponse("germany", "Hamburg, Germany") and not meme_reponse("tennessee", "Memphis, Tennessee")
    assert not meme_reponse("istanbul turkey", "Constantinople") and not meme_reponse("new york city", "New York")
    # une personne avec ou sans ses titres et ses particules ; un nom plus court ou plus long n'est pas la même personne
    assert meme_reponse("king talal jordan", "Talal of Jordan") and meme_reponse("margrave philibert of baden baden", "Philibert, Margrave of Baden-Baden")
    assert meme_reponse("princess margriet netherlands", "Princess Margriet of the Netherlands")
    assert not meme_reponse("sir thomas lawley", "Sir Thomas Lawley, 1st Baronet") and not meme_reponse("eleanor", "Eleanor of Arborea")
    # une nation du Royaume-Uni désigne la nationalité britannique, plus finement ; pas l'inverse
    assert meme_reponse("wales", "British") and not meme_reponse("british", "Welsh")
    # un agent qui n'est pas un nom
    assert est_nom_commun("old brother") and est_nom_commun("son") and est_nom_commun("road accident")
    assert not est_nom_commun("n. t. rama rao") and not est_nom_commun("david") and not est_nom_commun("general sherman")


def base_precision():
    """Les cas de la précision, au format fixé par l'ingestion : un réalisateur écrit « son » puis par son nom ; une personne à deux
    nationalités ; un lieu de naissance écrit par maillons et en chaîne ; un père carrefour (deux pères incompatibles) ; une mère à deux
    graphies compatibles dont une seule a des dates ; un lieu de naissance qui n'est qu'un État."""
    t = base_parente()
    mazdoor, ravi, fils = t.intern("mazdoor"), t.intern("ravi chopra"), t.intern("son")
    agent, patient, enfant, pere, mere = (t.role(r) for r in ("agent", "patient", "enfant", "pere", "mere"))
    direct, parent = t.intern("direct"), t.intern("parent")
    t.event(direct, [(agent, fils), (patient, mazdoor)])
    t.event(direct, [(agent, fils), (patient, mazdoor)])          # le plus compté : « son »
    t.event(direct, [(agent, ravi), (patient, mazdoor)])
    nationalite, lieu_naissance = t.role("nationalite"), t.role("lieu_naissance")
    t.accumulate(ravi, nationalite, t.intern("indian"), 1)
    t.accumulate(ravi, nationalite, t.intern("american"), 1)        # naturalisé : deux pays
    henry_ii = t.intern("henry ii")
    t.event(parent, [(enfant, henry_ii), (pere, t.intern("geoffrey plantagenet"))])
    t.event(parent, [(enfant, henry_ii), (pere, t.intern("william marshal"))])
    t.event(parent, [(enfant, t.intern("richard i")), (pere, henry_ii)])
    verney, williams, williams_2nd = t.intern("margaret verney"), t.intern("john hay williams"), t.intern("john hay williams 2nd")
    t.event(parent, [(enfant, verney), (pere, williams)])
    t.event(parent, [(enfant, verney), (pere, williams_2nd)])
    t.accumulate(williams, nationalite, t.intern("english"), 1)   # la graphie courte est la seule documentée
    t.event(parent, [(enfant, t.intern("marianus v"), ), (mere, t.intern("eleanor"))])
    bona, bona_savoy, bianca = t.intern("bona"), t.intern("bona of savoy"), t.intern("bianca maria sforza")
    t.event(parent, [(enfant, bianca), (mere, bona)])
    t.event(parent, [(enfant, bianca), (mere, bona_savoy)])
    t.accumulate(bona, nationalite, t.intern("italian"), 1)       # le carrefour « bona » est le mieux documenté
    clemens = t.intern("william clemens")
    t.accumulate(clemens, lieu_naissance, t.intern("michigan"), 2)
    t.accumulate(clemens, lieu_naissance, t.intern("saginaw"), 1)
    t.accumulate(clemens, lieu_naissance, t.intern("saginaw michigan"), 1)
    palmer = t.intern("richard n. palmer")
    t.accumulate(palmer, lieu_naissance, t.intern("hartford"), 1)
    t.accumulate(palmer, lieu_naissance, t.intern("connecticut"), 1)
    return t


def test_precision_du_repondeur():
    rep = RepondeurCompose(base_precision())
    # « son » n'est pas un nom : le réalisateur est le nom qui suit, même moins compté
    assert rep.repondre("Who directed the film Mazdoor?")["reponse"] == "ravi chopra"
    # deux nationalités : « même pays » dès qu'un pays est commun
    assert rep.repondre("Does Ravi Chopra have the same nationality as Charles Brabin?")["reponse"] == "no"
    assert rep.repondre("Does Ravi Chopra have the same nationality as Theda Bara?")["reponse"] == "yes"   # américaine par son lieu de naissance
    # un lieu de naissance qui n'est qu'un État : le pays qu'il désigne
    assert rep.repondre("Which country is Richard N. Palmer from?")["reponse"] == "united states"
    # la chaîne entière passe devant le maillon le plus compté
    assert rep.repondre("Where was William Clemens born?")["reponse"] == "saginaw michigan"
    # un père carrefour : deux pères incompatibles → ambigu, pas une réponse
    r = rep.repondre("Who is the paternal grandfather of Richard I?")
    assert r["reponse"] is None and r["raison"] == "ambigu : father"
    assert rep.parent(rep.entite("Henry II"), "father") is AMBIGU
    # deux graphies compatibles : la plus longue pour la réponse, la mieux documentée pour un saut intermédiaire
    assert rep.repondre("Who is the mother of Bianca Maria Sforza?")["reponse"] == "bona of savoy"
    assert rep.parent(rep.entite("Bianca Maria Sforza"), "mother", dernier=False) == rep.entite("bona")
    assert rep.repondre("Who is Margaret Verney's father?")["reponse"] == "john hay williams 2nd"
    assert rep.parent(rep.entite("Margaret Verney"), "father", dernier=False) == rep.entite("john hay williams")
    # un prénom seul n'identifie pas une personne
    r = rep.repondre("Who is the mother of Marianus V?")
    assert r["reponse"] is None and r["raison"] == "nom incomplet : mother"
    # des dates de précisions différentes dans la même année ne se comparent pas
    assert RepondeurCompose.comparables(20150318.0, 20160000.0) and not RepondeurCompose.comparables(20150318.0, 20150000.0)
    assert not RepondeurCompose.comparables(20150318.0, 20150300.0) and RepondeurCompose.comparables(20150318.0, 20150319.0)


def test_meme_reponse_par_alias():
    """Avec la base : une graphie liée par `alias` à l'attendu vaut la réponse, dans les deux sens (quatrième campagne de l'extracteur :
    une graphie canonique par fait, les autres en alias) ; `pays()` suit « dans » quand seul le lieu de naissance est connu."""
    import takalaya
    from cortex.analyse import analyser
    from ingestion.vers_takalaya import FAMILLES, Ingestion
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for mots, titre in zip(analyser(["Richard of Shrewsbury was the son of King Edward IV of England and Elizabeth Woodville.",
                                     "Tim Sullivan is a singer. He was born in Plainfield, New Jersey."]),
                           ["Richard of Shrewsbury, Duke of York", "Tim Sullivan"]):
        ing.document(mots, titre)
    assert meme_reponse("king edward iv of england", "Edward IV of England", t) and meme_reponse("edward iv of england", "King Edward IV of England", t)
    assert not meme_reponse("elizabeth woodville", "Edward IV of England", t)
    rep = RepondeurCompose(t)
    assert rep.pays(t.id("tim sullivan")) == "united states"               # plainfield new jersey →dans→ new jersey → États-Unis
