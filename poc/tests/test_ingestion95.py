"""Les corrections du PLAN §8.15 (les faits « non écrit » que les paragraphes disent), sur des phrases réelles des contextes de 2Wiki : la
fusion des noms au « of », la parenthèse biographique lue dans le texte brut, la mort « there », la carrière nommée, la mère après le titre
du père, la mère par le mariage, l'année d'une œuvre, la parenté apposée ; et ce qui ne doit rien donner."""
from __future__ import annotations

from cortex.analyse import analyser
from ingestion import vers_takalaya as vt
from ingestion.dates import detecter_dates
from ingestion.entites import fusionner_noms_au_de, fusionner_noms_propres, prenoms_du_titre, ramener_prenom

vt.charger_regles()


def _operations(texte: str, titre: str, brut: str | None = None) -> list[tuple]:
    """Les opérations de l'ingestion pour un paragraphe (sans identité ni groupes connus, comme les autres tests) ; `brut` : le texte brut
    donné à l'ouvrier (`_CONTEXTE_INGESTION["texte_en_cours"]`)."""
    vt._CONTEXTE_INGESTION["texte_en_cours"] = brut
    try:
        return vt.operations_du_document(next(analyser([texte])), titre, set())
    finally:
        vt._CONTEXTE_INGESTION["texte_en_cours"] = None


def _noms(texte: str) -> list[str]:
    return [m.base for m in fusionner_noms_au_de(fusionner_noms_propres(detecter_dates(next(analyser([texte])))))]


def _evenements(ops: list[tuple], verbe: str) -> list[dict]:
    return [dict(o[2]) for o in ops if o[0] == "evenement" and o[1] == verbe]


def _liens(ops: list[tuple], role: str) -> set[tuple[str, str]]:
    return {(o[1], o[3]) for o in ops if o[0] in ("lien", "lien_date") and o[2] == role}


# ── la fusion des noms au « of » et au « 's » (`noms_au_de`) ──

def test_noms_au_de_fusionnes():
    assert "university of bergen" in _noms("He was a professor at the University of Bergen.")
    assert "member of the order of the british empire" in _noms("He was appointed a Member of the Order of the British Empire.")
    assert "st john's college cambridge" in _noms("He was educated at St John's College, Cambridge.")
    assert "rock and roll hall of fame" in _noms("She was inducted into the Rock and Roll Hall of Fame in 2018.")
    assert "china university of political science and law" in _noms("He taught at China University of Political Science and Law.")


def test_noms_au_de_pas_les_personnes_ni_les_titres(monkeypatch):
    # une personne (la parenté lit son « of »), un titre de noblesse, un lieu : inchangés
    assert "constance of austria" not in _noms("He was the son of Sigismund III Vasa and Constance of Austria.")
    noms = _noms("He is the Duke of York and lives in the Kingdom of Hungary.")
    assert "duke of york" not in noms and "kingdom of hungary" not in noms
    # deux établissements coordonnés restent deux
    assert {"university of virginia", "harvard university"} <= set(_noms("He studied at the University of Virginia and Harvard University."))
    monkeypatch.setenv("CORTEX_SANS_CORRECTION", "noms_au_de")
    assert "university of bergen" not in _noms("He was a professor at the University of Bergen.")


def test_lecteurs_recoivent_la_preparation_d_avant():
    """Les lecteurs appris lisent des prédictions faites sur les mots sans la fusion au « of » : `_preparer(nouvelles=False)`."""
    mots = next(analyser(["He was a professor at the University of Bergen."]))
    avec, _, change = vt._preparer(mots, "Bjørn Helland-Hansen", set(), 0, [], nouvelles=True)
    sans, _, _ = vt._preparer(mots, "Bjørn Helland-Hansen", set(), 0, [], nouvelles=False)
    assert change and "university of bergen" in [m.base for m in avec] and "university of bergen" not in [m.base for m in sans]


# ── la parenthèse biographique du texte brut (`parenthese_brute`) ──

def test_moities_de_la_parenthese():
    m = vt.moities_de_la_parenthese
    assert m("Matteo II Visconti (– Saronno, 29 September 1355) was co-ruler of Milan") == ("", "saronno 29 september 1355")
    assert m("Christina of Saxony (b. Torgau, 25 December 1461 – d. Odense, 8 December 1521), was Queen") == \
        ("b torgau 25 december 1461", "d odense 8 december 1521")
    assert m("Aleksandr Bibikov (Moscow – , Bugulma) was a Russian statesman") == ("moscow", "bugulma")
    assert m("Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director.") is None   # pas de tiret
    assert m("Roberto Rodríguez Ruelas (Mexico City, 1909-1995) was a Mexican film director.") is None   # une période, pas deux côtés


def test_lieu_apres_le_tiret_est_la_mort():
    texte = "Matteo II Visconti (– Saronno, 29 September 1355) was co-ruler of Milan together with his brothers Galeazzo II and Bernabò."
    sans_brut = _operations(texte, "Matteo II Visconti")
    avec_brut = _operations(texte, "Matteo II Visconti", brut=texte)
    assert ("matteo ii visconti", "saronno") in _liens(sans_brut, "lieu_naissance")      # le cache a perdu le tiret
    assert ("matteo ii visconti", "saronno") in _liens(avec_brut, "lieu_mort")
    assert ("matteo ii visconti", "saronno") not in _liens(avec_brut, "lieu_naissance")


def test_marque_de_naissance_apres_le_tiret():
    ops = [("lien", "lalla latifa", "lieu_naissance", "khenifra")]
    brut = "Princess Lalla Latifa Amahzoune (– born in 1946 in Khenifra) is the widow of King Hassan II."
    assert vt.lieux_par_la_parenthese_brute(ops, "Lalla Latifa", brut) == ops


def test_decalages_des_parts(tmp_path):
    corpus = tmp_path / "c.txt"
    corpus.write_bytes(b"un\ndeux\ntrois\nquatre\ncinq\n")
    assert vt.decalages_des_parts(corpus, [2, 3]) == [0, 8]
    assert vt.decalages_des_parts(corpus, [2], premiere_ligne=1) == [3]


# ── la mort au même endroit (`mort_la_meme`) ──

def test_mort_la_meme():
    ops = _operations("Amos Milburn was an American singer. He was born in Houston, Texas, and died there 52 years later.", "Amos Milburn")
    assert ("amos milburn", "houston texas") in _liens(ops, "lieu_mort")
    ops = _operations("Nitin Bose was an Indian film director. He was born in Calcutta and died in the same city.", "Nitin Bose")
    assert ("nitin bose", "calcutta") in _liens(ops, "lieu_mort")
    ops = _operations("Gerhard VI of Jülich was the son of William V. Gerhard died 18 May 1360 in a tournament in Düsseldorf.",
                      "Gerhard VI of Jülich, Count of Berg and Ravensberg")
    assert any(lieu == "düsseldorf" for _, lieu in _liens(ops, "lieu_mort"))
    # « died there » sans lieu de vie dans la phrase : rien
    ops = _operations("Paul Smith was a painter. He went to Paris to study. He died there in 1900.", "Paul Smith")
    assert not _liens(ops, "lieu_mort")


# ── la carrière nommée (`carriere_plus`) ──

def test_distinctions_conferees():
    ops = _operations("Ivan Graeme Ferguson is a Canadian filmmaker. Ferguson was appointed a Member of the Order of Canada in 1993.",
                      "Graeme Ferguson")
    assert {"agent": "graeme ferguson", "patient": "member of the order of canada"} in _evenements(ops, "receive")
    ops = _operations("Ishmael Bernal was a Filipino filmmaker. He was declared a National Artist of the Philippines in 2001.",
                      "Ishmael Bernal")
    assert {"agent": "ishmael bernal", "patient": "national artist of the philippines"} in _evenements(ops, "receive")
    # un poste n'est pas une distinction
    ops = _operations("John Smith was an American politician. He was appointed Governor of Texas in 1901.", "John Smith")
    assert not [e for e in _evenements(ops, "receive") if "governor" in e.get("patient", "")]


def test_etudes_nommees():
    ops = _operations("Sir Thomas Wyatt was an English poet. Thomas followed his father to court after his education at St John's "
                      "College, Cambridge.", "Thomas Wyatt (poet)")
    assert any(e.get("lieu") == "st john's college cambridge" for e in _evenements(ops, "study"))
    ops = _operations("Henry Willoughby, 5th Baron Middleton was an English nobleman. He was born at York in 1726 and entered Jesus "
                      "College, Cambridge, in 1745.", "Henry Willoughby, 5th Baron Middleton")
    assert any(e.get("lieu", "").startswith("jesus college") for e in _evenements(ops, "study"))
    # « when they were students at » : les parents, pas l'article
    ops = _operations("Keanolani was a Hawaiian chiefess. She was born during a liaison between the two when they were students at the "
                      "Chiefs' Children's School.", "Keanolani")
    assert not [e for e in _evenements(ops, "study") if e.get("agent") == "keanolani"]


def test_employeur_derriere_la_discipline():
    ops = _operations("Babbie Mason is an American gospel singer, songwriter, writer, and adjunct professor of songwriting at Point "
                      "University.", "Babbie Mason")
    assert {"agent": "babbie mason", "lieu": "point university"} in _evenements(ops, "work")


# ── la parenté (`mere_apres_titre`, `mere_par_mariage`, `parente_apposee`) ──

def _parents(ops: list[tuple]) -> set[tuple[str, str, str]]:
    return {(e.get("enfant"), r, v) for e in _evenements(ops, "parent") for r, v in e.items() if r != "enfant"}


def test_mere_apres_le_titre_du_pere():
    ops = _operations("John Osborne, 11th Duke of Leeds was a British peer. He was the son of George Godolphin Osborne, 10th Duke of "
                      "Leeds and Lady Katherine Frances Lambton.", "John Osborne, 11th Duke of Leeds")
    assert ("john osborne 11th duke of leeds", "mere", "lady katherine frances lambton") in _parents(ops)
    # une sœur coordonnée au titre de son père n'est pas un parent de l'article
    ops = _operations("Henry Percy, 2nd Baron Percy was the son of Henry de Percy, 1st Baron Percy of Alnwick, and Eleanor Fitzalan, "
                      "daughter of Sir Richard FitzAlan, 8th Earl of Arundel, and sister of Edmund FitzAlan, 9th Earl of Arundel.",
                      "Henry Percy, 2nd Baron Percy")
    assert not [p for p in _parents(ops) if "9th earl" in (p[2] or "")]


def test_mere_par_le_mariage():
    ops = _operations("Judith of Swabia was the youngest daughter of Emperor Henry III from his second marriage with Agnes of Poitou.",
                      "Judith of Swabia")
    assert ("judith of swabia", "mere", "agnes of poitou") in _parents(ops)
    # « from her first marriage to Gille Coemgáin » : le mariage de la mère — l'autre n'est pas la mère
    ops = _operations("Lulach was the son of Gruoch of Scotland, from her first marriage to Gille Coemgáin, Mormaer of Moray.", "Lulach")
    assert not [p for p in _parents(ops) if p[1] == "mere" and "gille" in p[2]]
    ops = _operations("King Cheng of Zhou was the second king of the Chinese Zhou Dynasty. His parents were King Wu of Zhou and Queen Yi "
                      "Jiang.", "King Cheng of Zhou")
    assert any("wu" in v for _, _, v in _parents(ops)) and any("yi jiang" in v for _, _, v in _parents(ops))


def test_parente_apposee():
    ops = _operations("Gia Coppola is an American film director. She is a granddaughter of Francis Ford Coppola, the daughter of "
                      "Gian-Carlo Coppola and the niece of Roman Coppola.", "Gia Coppola")
    assert ("gia coppola", "parent", "gian carlo coppola") in _parents(ops)
    assert not [p for p in _parents(ops) if p[0] == "francis ford coppola"]


# ── l'année d'une œuvre (`publication_oeuvre`) ──

def test_annee_de_l_oeuvre():
    ops = _operations("Pontius Pilate is an Italian drama film from 1962, directed by Gian Paolo Callegari and Irving Rapper.",
                      "Pontius Pilate (film)")
    assert ("pontius pilate", "d:1962-00-00") in _liens(ops, "publication")
    ops = _operations("In Bed with Santa is a Swedish black comedy film which was released to cinemas in Sweden on 26 November 1999.",
                      "In Bed with Santa")
    assert ("in bed with santa", "d:1999-11-26") in _liens(ops, "publication")
    ops = _operations("Pehla Pehla Pyaar is a Pakistani Urdu film directed by Mubasher Lucman which was released across theaters in "
                      "Pakistan in January 2006.", "Pehla Pehla Pyaar")
    assert ("pehla pehla pyaar", "d:2006-01-00") in _liens(ops, "publication")
    assert not [p for p, _ in _liens(ops, "publication") if p == "mubasher lucman"]
    # « Charles issued a new Church Order » : le sujet publie, il n'est pas publié
    ops = _operations("Charles II, Margrave of Baden-Durlach governed Durlach. On June 1, 1556, Charles issued a new Church Order.",
                      "Charles II, Margrave of Baden-Durlach")
    assert not _liens(ops, "publication")


# ── le prénom du titre (cas « prenom », hors défaut) ──

def test_prenoms_du_titre():
    assert prenoms_du_titre([], "Gerhard VI of Jülich, Count of Berg and Ravensberg") == {"gerhard"}
    assert prenoms_du_titre([], "Marie Henriette of Austria") == {"marie", "marie henriette"}
    assert prenoms_du_titre([], "Robert Henley, 2nd Earl of Northington") == {"robert"}   # « robert henley » est aussi le père
    assert prenoms_du_titre([], "The Blood of Fu Manchu") == set()


def test_ramener_prenom_et_l_homonyme():
    mots = next(analyser(["At the Battle of Arsuf, James was thrown from his saddle."]))
    assert "james of avesnes" in [m.base for m in ramener_prenom(fusionner_noms_propres(mots), "James of Avesnes")]
    # un autre Raoul nommé en entier dans le paragraphe : on ne devine pas
    mots = fusionner_noms_propres(next(analyser(["He was the son of Raoul I of Lusignan. Raoul went on crusade."])))
    assert "raoul ii of lusignan" not in [m.base for m in ramener_prenom(mots, "Raoul II of Lusignan")]
