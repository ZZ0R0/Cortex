"""Vérifie le lecteur appris (ingestion/lecteur.py, entrainer_lecteur.py, regles/lecteur_appris.py) : les jetons et les marques, les candidats
d'un paragraphe analysé, un petit lecteur qui apprend dix phrases en quelques pas, les seuils, et la règle qui écrit au format des règles."""
from __future__ import annotations

import numpy as np
import torch

from cortex.analyse import analyser
from ingestion.dates import detecter_dates
from ingestion.entites import fusionner_noms_propres, fusionner_titre, propager_sujet_relatives, ramener_pronoms, ramener_sujet_au_titre
from ingestion.entrainer_lecteur import caler_seuils, couper_validation, mesurer
from ingestion.lecteur import (AUCUNE, CLASSES, INDICE_CLASSE, MARQUE_ENTRE, MARQUE_OBJET, MARQUE_SUJET, MARQUE_TITRE, MARQUE_TITRE_SUJET,
                               Entree, Lecteur, PetitLecteur, TablePlongements, candidats, entree_du_jeu, etendue_en_jetons, jetons,
                               jetons_des_mots, texte_de_date)
from ingestion.regles import lecteur_appris
from ingestion.regles.lieux import PAYS_DE_L_ADJECTIF
from ingestion.vers_takalaya import REGLES_RELATIONS

LIGNE = {"phrase": "Pervert! is a 2005 comedy horror film directed by Jonathan Yudis.", "titre_article": "Pervert!", "sujet": "Pervert!",
         "debut_sujet": 0, "fin_sujet": 8, "sujet_mode": "explicite", "phrase_de_preuve": True, "objet": "Jonathan Yudis", "debut_objet": 50,
         "fin_objet": 64, "relation": "director"}


def preparer(mots, titre):
    """Le même prétraitement que `operations_du_document`, sans les groupes : dates, noms propres, titre, pronoms, sujet au titre, relatives."""
    mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
    mots, _ = ramener_sujet_au_titre(mots, titre)
    return propager_sujet_relatives(mots)


def test_jetons_etendues_et_dates():
    jt = jetons("Jason Mewes( born June 12, 1974) is an actor.")
    assert [j for j, _, _ in jt] == ["jason", "mewes", "born", "june", "12", "1974", "is", "an", "actor"]
    assert etendue_en_jetons(jt, 18, 31) == (3, 6)
    assert etendue_en_jetons(jt, 100, 110) is None
    assert texte_de_date("d:1974-06-12") == "june 12 1974"
    assert texte_de_date("d:1980-06-00") == "june 1980"
    assert texte_de_date("d:2003-00-00") == "2003"


def test_entree_du_jeu_et_marques():
    e = entree_du_jeu(LIGNE)
    assert e.sujet == (0, 1) and e.objet == (9, 11) and e.classe == INDICE_CLASSE["director"] and e.objet_date is False
    suite, marques = e.marques()
    assert suite[:3] == ["[CLS]", "pervert", "[SEP]"] and marques[1] == MARQUE_TITRE
    assert marques[3] == MARQUE_SUJET and marques[4] == MARQUE_ENTRE and marques[-2:] == [MARQUE_OBJET, MARQUE_OBJET]
    assert e.texte_marque() == "pervert [SEP] [S] pervert [/S] is a 2005 comedy horror film directed by [O] jonathan yudis [/O]"
    # le sujet sous-entendu (mode « titre ») : le titre porte la marque de sujet
    implicite = entree_du_jeu({**LIGNE, "sujet_mode": "titre", "debut_sujet": None, "fin_sujet": None})
    assert implicite.sujet is None and implicite.marques()[1][1] == MARQUE_TITRE_SUJET
    assert implicite.texte_marque().startswith("[S] pervert [/S] [SEP]")
    # le sujet explicite remplacé par la forme du titre, l'objet décalé d'autant
    ligne = {**LIGNE, "phrase": "Jason Edward Mewes directed Pervert! in 2005.", "titre_article": "Jason Mewes", "debut_sujet": 0, "fin_sujet": 18,
             "debut_objet": 28, "fin_objet": 36, "objet": "Pervert!"}
    r = entree_du_jeu(ligne, remplacer_sujet_par_le_titre=True)
    assert r.mots[:3] == ["jason", "mewes", "directed"] and r.sujet == (0, 2) and r.mots[r.objet[0]:r.objet[1]] == ["pervert"]


def test_fenetre_garde_les_deux_entites():
    longue = Entree(["x"], [str(i) for i in range(100)], (50, 52), (5, 6), 3, False)
    f = longue.fenetre()
    assert len(f.mots) == 64 and f.mots[f.sujet[0]:f.sujet[1]] == ["50", "51"] and f.mots[f.objet[0]:f.objet[1]] == ["5"]
    f2 = Entree(["x"], [str(i) for i in range(100)], (2, 3), (95, 96), 3, False).fenetre()
    assert f2.mots[f2.sujet[0]:f2.sujet[1]] == ["2"]   # trop long pour tout garder : le sujet est gardé, l'objet est rabattu au bord


def test_candidats_du_paragraphe():
    titre = "Jason Mewes"
    phrases = ["Jason Edward Mewes( born June 12, 1974) is an American television and film actor. He married Jordan Monsanto in 2009."]
    for mots in analyser(phrases):
        mots = preparer(mots, titre)
        jt, etendues = jetons_des_mots(mots)
        assert jt[:2] == ["jason", "mewes"] and "june" in jt and "12" in jt and "he" in jt
        paires = {(e.infos["sujet"], e.infos["objet"], e.infos["nature"]) for e in candidats(mots, titre, PAYS_DE_L_ADJECTIF)}
        assert ("jason mewes", "d:1974-06-12", "date") in paires
        assert ("jason mewes", "american", "pays") in paires
        assert ("jason mewes", "jordan monsanto", "nom") in paires
        assert ("jason mewes", "d:2009-00-00", "date") in paires
        for e in candidats(mots, titre, PAYS_DE_L_ADJECTIF):
            assert e.objet_date == (e.infos["nature"] == "date")
            assert e.mots[e.objet[0]:e.objet[1]]   # chaque objet tombe sur des jetons


def _phrases_synthetiques() -> list[dict]:
    """Dix phrases de trois tournures (réalisateur, père, date de naissance), étiquetées."""
    films = [("Blue River", "Anna Kowalski"), ("Red Hill", "Omar Haddad"), ("Green Door", "Lea Fontaine"), ("Black Sea", "Ivo Petrov")]
    lignes = []
    for film, real in films:
        phrase = f"{film} is a film directed by {real}."
        lignes.append({"phrase": phrase, "titre_article": film, "sujet_mode": "explicite", "debut_sujet": 0, "fin_sujet": len(film),
                       "debut_objet": phrase.index(real), "fin_objet": phrase.index(real) + len(real), "relation": "director"})
    for enfant, pere in [("Karl Brandt", "Hugo Brandt"), ("Mia Sol", "Tomas Sol"), ("Nils Berg", "Erik Berg")]:
        phrase = f"{enfant} is the son of {pere}."
        lignes.append({"phrase": phrase, "titre_article": enfant, "sujet_mode": "explicite", "debut_sujet": 0, "fin_sujet": len(enfant),
                       "debut_objet": phrase.index(pere), "fin_objet": phrase.index(pere) + len(pere), "relation": "father"})
    for nom, date in [("Ana Ruiz", "March 3, 1950"), ("Bo Lind", "May 9, 1961"), ("Ida Holm", "July 1, 1972")]:
        phrase = f"{nom} was born on {date} in Oslo."
        lignes.append({"phrase": phrase, "titre_article": nom, "sujet_mode": "explicite", "debut_sujet": 0, "fin_sujet": len(nom),
                       "debut_objet": phrase.index(date), "fin_objet": phrase.index(date) + len(date), "relation": "date of birth"})
    return lignes


def test_petit_lecteur_apprend_dix_phrases():
    torch.manual_seed(0)
    lignes = _phrases_synthetiques()
    entrees = [entree_du_jeu(l) for l in lignes]
    table = TablePlongements.vide()
    reseau = PetitLecteur.construire(table, d=32, couches=1, tetes=2, abandon=0.0)
    optimiseur = torch.optim.AdamW(reseau.parameters(), lr=3e-3)
    cibles = torch.tensor([e.classe for e in entrees])
    tableaux = [torch.as_tensor(t) for t in PetitLecteur.tableaux(entrees, table)]
    for _ in range(40):
        perte = torch.nn.functional.cross_entropy(reseau(*tableaux), cibles)
        optimiseur.zero_grad()
        perte.backward()
        optimiseur.step()
    reseau.eval()
    lecteur = Lecteur(reseau, "petit", table, None, {}, "cpu", {})
    predictions = lecteur.predire(entrees)
    assert [r for r, _ in predictions] == [l["relation"] for l in lignes]
    # une phrase nouvelle de la même tournure, et le masque des classes : une date ne peut pas être un réalisateur
    nouvelle = entree_du_jeu({"phrase": "White Moon is a film directed by Sara Ekl.", "titre_article": "White Moon", "sujet_mode": "explicite",
                              "debut_sujet": 0, "fin_sujet": 10, "debut_objet": 33, "fin_objet": 41, "relation": AUCUNE})
    assert lecteur.predire([nouvelle])[0][0] == "director"
    nouvelle.objet_date = True
    assert lecteur.predire([nouvelle])[0][0] in ("date of birth", "date of death", "publication date", "inception", AUCUNE)


def test_mesure_et_seuils():
    d, f, a = INDICE_CLASSE["director"], INDICE_CLASSE["father"], 0
    m = mesurer([d, d, f, a, d], [d, d, f, a, a])     # 3 vrais positifs, un négatif pris pour director
    assert m["par_relation"]["director"]["precision"] == 2 / 3 and m["par_relation"]["director"]["rappel"] == 1.0
    assert m["micro"]["precision"] == 3 / 4 and m["micro"]["rappel"] == 1.0 and m["confusions"][0] == {"attendu": AUCUNE, "predit": "director", "n": 1}
    # dix prédictions « director » : les sept plus confiantes justes, puis une fausse, puis deux justes → le seuil garde les sept (100 %) ou
    # les dix (90 %) : le plus petit seuil à ≥ 90 % est la confiance de la dixième
    p = np.zeros((10, len(CLASSES)), np.float32)
    conf = np.array([0.99, 0.98, 0.97, 0.96, 0.95, 0.94, 0.93, 0.92, 0.91, 0.90])
    p[:, d] = conf
    attendus = [d] * 7 + [a] + [d, d]
    seuils = caler_seuils(p, attendus, 0.90)
    assert abs(seuils["director"] - 0.90) < 1e-6 and seuils["father"] == 2.0
    attendus = [d] * 5 + [a] * 5
    seuils = caler_seuils(p, attendus, 0.90)
    assert abs(seuils["director"] - 0.95) < 1e-6
    # la coupe apprentissage / validation est par article
    lignes = [{"titre_article": f"Article {i}"} for i in range(200)]
    app, val = couper_validation(lignes)
    assert len(app) + len(val) == 200 and 5 <= len(val) <= 40


class _LecteurFixe:
    """Un lecteur de test : répond selon la nature de l'objet et un nom reconnu."""

    def lire(self, entrees):
        sortie = []
        for e in entrees:
            if e.infos["nature"] == "date":
                sortie.append(("publication date" if e.infos["sujet"] == "pervert" else "date of birth", 0.99))
            elif e.infos["objet"] == "jonathan yudis":
                sortie.append(("director", 0.99))
            elif e.infos["nature"] == "pays":
                sortie.append(("country of citizenship", 0.95))
            else:
                sortie.append((AUCUNE, 0.5))
        return sortie


def test_regle_ecrit_au_format_des_regles():
    assert lecteur_appris.regle in REGLES_RELATIONS
    lecteur_appris.forcer_lecteur(_LecteurFixe())
    try:
        for mots in analyser(["Pervert! is a 2005 comedy horror film directed by Jonathan Yudis."]):
            evenements, liens = lecteur_appris.regle(preparer(mots, "Pervert!"), "Pervert!")
        assert ("direct", [("agent", "jonathan yudis"), ("patient", "pervert")], False) in evenements
        assert ("pervert", "publication", "d:2005-00-00") in liens
        for mots in analyser(["Jason Edward Mewes( born June 12, 1974) is an American actor."]):
            evenements, liens = lecteur_appris.regle(preparer(mots, "Jason Mewes"), "Jason Mewes")
        assert ("jason mewes", "naissance", "d:1974-06-12") in liens
        assert ("jason mewes", "nationalite", "united states") in liens and ("united states", "alias", "american") in liens
        assert evenements == []
    finally:
        lecteur_appris.forcer_lecteur(None)
    # sans lecteur (sous pytest, sans CORTEX_LECTEUR), la règle n'écrit rien
    assert lecteur_appris.lecteur_courant() is None
    assert lecteur_appris.regle([], "X") == ([], [])


def test_ecrire_respecte_les_natures():
    ev, li = [], []
    lecteur_appris.ecrire("father", "xawery żuławski", "andrzej żuławski", "nom", ev, li)
    assert ev == [("parent", [("enfant", "xawery żuławski"), ("pere", "andrzej żuławski")], False)]
    lecteur_appris.ecrire("father", "x", "d:1990-00-00", "date", ev, li)          # une date n'est pas un père
    lecteur_appris.ecrire("spouse", "x", "american", "pays", ev, li)               # un adjectif de pays n'est pas un époux
    lecteur_appris.ecrire("date of birth", "x", "paris", "nom", ev, li)             # un nom n'est pas une date
    assert len(ev) == 1 and li == []
    lecteur_appris.ecrire("place of birth", "j. searle dawley", "del norte colorado", "nom", ev, li)
    assert ("j. searle dawley", "lieu_naissance", "del norte colorado") in li and ("del norte colorado", "dans", "colorado") in li
    lecteur_appris.ecrire("spouse", "a", "b", "nom", ev, li)
    assert ("conjoint", [("epoux", "a"), ("epoux", "b")], False) in ev


def test_predictions_par_empreinte_et_seuils():
    """La règle retrouve une prédiction par l'empreinte de l'entrée ; le seuil de la relation s'applique ; un candidat inconnu est compté."""
    from ingestion.lecteur import Entree, cle_entree
    from ingestion.regles.lecteur_appris import PredictionsDuLecteur, chemin_predictions
    e1 = Entree(["pervert"], ["pervert", "is", "a", "film", "directed", "by", "jonathan", "yudis"], (0, 1), (6, 8))
    e2 = Entree(["pervert"], ["pervert", "is", "a", "film", "directed", "by", "jonathan", "yudis"], (0, 1), (3, 4))
    e3 = Entree(["x"], ["x", "met", "y"], None, (2, 3))
    assert cle_entree(e1) != cle_entree(e2) and len(cle_entree(e1)) == 16
    assert cle_entree(e1) == cle_entree(Entree(list(e1.titre), list(e1.mots), (0, 1), (6, 8), infos={"autre": 1}))
    p = PredictionsDuLecteur({cle_entree(e1): ("director", 0.99), cle_entree(e2): ("director", 0.20)}, {"director": 0.29},
                             noter_manquantes=True)
    assert p.lire([e1, e2, e3]) == [("director", 0.99), (AUCUNE, 0.20), (AUCUNE, 0.0)]
    assert (p.trouves, p.manquants, list(p.manquantes)) == (2, 1, [cle_entree(e3)])
    assert str(chemin_predictions("/d/2wiki/part0007.gz")) == "/d/2wiki/lecteur/part0007.jsonl.gz"


def _petit_modele_sauve(chemin):
    """Un petit lecteur appris en 40 pas sur les phrases synthétiques, sauvé au format de `entrainer_lecteur.py`, seuils à 0."""
    torch.manual_seed(0)
    lignes = _phrases_synthetiques()
    entrees = [entree_du_jeu(l) for l in lignes]
    table = TablePlongements.vide()
    reseau = PetitLecteur.construire(table, d=32, couches=1, tetes=2, abandon=0.0)
    optimiseur = torch.optim.AdamW(reseau.parameters(), lr=3e-3)
    cibles = torch.tensor([e.classe for e in entrees])
    tableaux = [torch.as_tensor(t) for t in PetitLecteur.tableaux(entrees, table)]
    for _ in range(40):
        perte = torch.nn.functional.cross_entropy(reseau(*tableaux), cibles)
        optimiseur.zero_grad()
        perte.backward()
        optimiseur.step()
    torch.save({"genre": "petit", "etat": reseau.state_dict(), "seuils": {r: 0.0 for r in CLASSES}, "infos": {}, "classes": list(CLASSES),
                "config": {"d": 32, "couches": 1, "tetes": 2}, "table_mots": table.mots, "table_vecteurs": table.vecteurs}, chemin)


def test_passe_de_lecture_puis_regle(tmp_path, monkeypatch):
    """La passe prédit les candidats d'une petite source et les écrit ; l'ingestion de la même part retrouve TOUS ses candidats."""
    import gzip
    import json

    from cortex.analyse import ecrire_analyse, lire_analyse
    from ingestion import passe_lecteur, vers_takalaya
    monkeypatch.setenv("CORTEX_LECTEUR_APPAREIL", "cpu")
    textes = ["Blue River is a film directed by Anna Kowalski.", "Karl Brandt is the son of Hugo Brandt. He was born in Oslo, Norway.",
              "Ana Ruiz was born on March 3, 1950 in Oslo."]
    titres = ["Blue River", "Karl Brandt", "Ana Ruiz"]
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "essai.titres.txt").write_text("\n".join(titres), encoding="utf-8")
    part = tmp_path / "analyse" / "essai" / "part0000.gz"
    ecrire_analyse(textes, part)
    modele = tmp_path / "petit.pt"
    _petit_modele_sauve(modele)
    monkeypatch.setattr(passe_lecteur, "DONNEES", tmp_path)
    monkeypatch.setitem(vers_takalaya.SOURCES, "essai", {"seuil_groupe": 3})
    rapport = passe_lecteur.passe("essai", modele, processus=1)
    assert [t["parts"] for t in rapport["tours"]] == [1, 1] and rapport["tours"][0]["candidats_nouveaux"] > 0
    with gzip.open(tmp_path / "analyse" / "essai" / "lecteur" / "part0000.jsonl.gz", "rt") as f:
        lignes = [json.loads(l) for l in f]
    assert len(lignes) == rapport["tours"][0]["candidats_nouveaux"] + rapport["tours"][1]["candidats_nouveaux"]
    assert all({"document", "relation", "confiance", "cle"} <= set(l) for l in lignes)
    assert all({"phrase", "sujet", "objet"} <= set(l) for l in lignes if l["relation"] != AUCUNE)
    assert any(l.get("sujet") == "blue river" and l.get("objet") == "anna kowalski" for l in lignes)
    # reprise : rien à refaire
    assert [t["parts"] for t in passe_lecteur.passe("essai", modele, processus=1)["tours"]] == [0, 0]
    # l'ingestion de la part : la règle lit le fichier, trouve chaque candidat, écrit
    vers_takalaya.charger_regles()
    monkeypatch.setitem(vers_takalaya._CONTEXTE_INGESTION, "part_en_cours", str(part))
    lecteur_appris.forcer_lecteur(None)
    monkeypatch.setitem(lecteur_appris._ETAT, "part", None)
    monkeypatch.setitem(lecteur_appris._ETAT, "predictions", None)
    operations = [op for mots, titre in zip(lire_analyse(part), titres) for op in vers_takalaya.operations_du_document(mots, titre, set())]
    lues = lecteur_appris._ETAT["predictions"]
    assert lues is not None and lues.trouves > 0 and lues.manquants == 0
    assert any(op[0] == "evenement" and op[1] == "direct" for op in operations)


def test_lieu_allonge_de_sa_chaine():
    """« born in St Austell, Cornwall » : l'objet d'un lieu couvre la chaîne entière, comme le mot fusionné de l'ingestion."""
    from ingestion.lecteur import fin_de_la_chaine_de_lieux
    p = "He was born in St Austell, Cornwall, England. He died in Oslo and lived in Bergen."
    assert p[15:fin_de_la_chaine_de_lieux(p, 25)] == "St Austell, Cornwall, England"
    assert fin_de_la_chaine_de_lieux(p, p.index("Oslo") + 4) == p.index("Oslo") + 4
    ligne = {"phrase": p, "titre_article": "Karl Brandt", "sujet_mode": "pronom", "debut_sujet": 0, "fin_sujet": 2, "debut_objet": 15,
             "fin_objet": 25, "relation": "place of birth"}
    e = entree_du_jeu(ligne)
    assert e.mots[e.objet[0]:e.objet[1]] == ["st", "austell", "cornwall", "england"]
    assert entree_du_jeu({**ligne, "relation": "director"}).objet[1] - entree_du_jeu({**ligne, "relation": "director"}).objet[0] == 2


def test_declencheurs_surs():
    """Les positifs des déclencheurs : le bon objet, rien pour une autre personne, ni pour une autre proposition."""
    from jeux.supervision_distante import exemples_par_declencheurs
    phrases = ["Karl Brandt (1904–1948) was a German physician.", "He was born in Mülhausen, Alsace, and died at his home in Bergen.",
               "He was the son of Hugo Brandt and his wife Ida Berg.", "His younger brother Erik Brandt studied at Cairo University.",
               "His mother, actress Anna Holm, worked for the BBC.", "He died in 1910, and is buried in Belfast City Cemetery.",
               "He married Frances Grey, daughter of Lord John Grey and Mary Browne.", "His father was Puerto Rican."]
    lus = {(e["relation"], e["objet"]) for e in exemples_par_declencheurs("Karl Brandt", phrases)}
    assert lus == {("place of birth", "Mülhausen"), ("place of death", "Bergen"), ("father", "Hugo Brandt"), ("mother", "Ida Berg"),
                   ("sibling", "Erik Brandt"), ("mother", "Anna Holm"), ("place of burial", "Belfast City Cemetery")}
    film = exemples_par_declencheurs("Blue River (film)", ["Blue River is a 1950 film.", "The film's score was composed by Ivo Petrov.",
                                                           "The music was composed by Lea Fontaine."])
    assert [(e["relation"], e["objet"], e["sujet_mode"]) for e in film] == [("composer", "Ivo Petrov", "explicite")]


def test_contraintes_d_ecriture_du_lecteur():
    """Les contraintes de la règle : sens (« his son X »), sexe (prénom ou titre), type de lieu, carrefour, génération, pronom."""
    from cortex.extraction import Mot
    from ingestion.regles.lecteur_appris import (ordinal, parente_possible, relation_corrigee, sexe_du_nom, sujet_compatible,
                                                 est_un_lieu, lexiques)
    def mot(base, forme=None):
        return Mot(forme or base, base, "NOUN", "dep", -1)
    mots = [mot("his"), mot("son"), mot("lamberto bava")]
    assert relation_corrigee("father", mots, 2, "lamberto bava", "nom", "mario bava") == "child"
    assert sexe_du_nom("queen rania") == "f" and sexe_du_nom("king edward") == "m"
    if lexiques()["present"]:
        assert sexe_du_nom("constance") == "f"
        assert relation_corrigee("father", [mot("of"), mot("constance")], 1, "constance", "nom", "ermengol iii") == "mother"
        assert not est_un_lieu("festival paris cinéma") and est_un_lieu("paris") and est_un_lieu("eridge castle")
    assert not parente_possible("father", "president", "john smith") and not parente_possible("father", "duke savoy", "amadeus")
    assert parente_possible("father", "tiye", "yuya", sujet_de_l_article=True)
    assert ordinal("henry iii") == 3 and ordinal("2nd earl of x") == 2 and ordinal("john") is None
    assert not parente_possible("father", "adolf iii of the marck", "adolf iii von der mark")
    assert parente_possible("father", "bermudo iii of león", "alfonso v of león")
    assert not sujet_compatible("director", [mot("x", "he")], 0) and sujet_compatible("father", [mot("x", "he")], 0)
    assert not sujet_compatible("father", [mot("x", "it")], 0)


def test_phrase_coupee_au_tiret_recollee():
    """« … a 1945 black- and- white American spy film directed by Henry Hathaway » : la coupure de l'analyse après « black- » est recollée."""
    from cortex.extraction import Mot
    from ingestion.lecteur import phrases_recollees
    mots = [Mot("film", "film", "NOUN", "ROOT", -1), Mot("black-", "black-", "ADJ", "amod", 0),
            Mot("white", "white", "ADJ", "ROOT", -1), Mot("directed", "direct", "VERB", "acl", 2)]
    assert phrases_recollees(mots) == [(0, 4)]


def test_tour_2_ne_relit_que_les_documents_touches(tmp_path):
    """`passe_lecteur.documents_a_relire` : seuls les documents dont une entrée lue par `faits_avant` est acceptée ; `documents_de_la_part`
    rend les rangs demandés (les autres lignes ne sont pas décodées) et le nombre de lignes à la fin."""
    from cortex.analyse import ecrire_analyse
    from ingestion import passe_lecteur
    assert passe_lecteur.documents_a_relire({3: ["a1"], 9: ["b2", "c3"]}, {"c3"}) == [9]
    assert passe_lecteur.documents_a_relire({}, {"c3"}) == []
    part = tmp_path / "part0000.gz"
    ecrire_analyse(["Cats eat fish.", "Dogs bark.", "Birds sing loudly."], part)
    tous = list(passe_lecteur.documents_de_la_part(part, None))
    choisis = list(passe_lecteur.documents_de_la_part(part, [2]))
    assert [n for n, _ in tous] == [0, 1, 2, 3] and tous[-1][1] is None
    assert [n for n, _ in choisis] == [2, 3] and choisis[0][1] == tous[2][1]
