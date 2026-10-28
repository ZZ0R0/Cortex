"""Vérifie `ingestion/vers_takalaya.py` sur quelques phrases : ce que takalaya doit contenir après les avoir lues.

Chaque cas correspond à un point du JALON-EXTRACTEUR repris par la phase 3 : un événement par verbe, la négation comme partie,
les liens de profil pour les gouverneurs non verbaux, les groupes fusionnés, le hash-consing (deux lectures = compte 2), la
provenance.
"""
from __future__ import annotations

import pytest
import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion, compter_groupes, exporter_corpus


@pytest.fixture(scope="module")
def phrases():
    textes = [
        "The United States Army built the dam. The United States Army built the dam.",
        "Cats do not eat vegetables.",
        "The black cat quickly ate the small mouse in the kitchen.",
    ]
    return list(analyser(textes))


def test_evenements_negation_et_liens(phrases):
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for n, mots in enumerate(phrases):
        ing.document(mots, f"doc{n}")
    agent, patient, polarite, non = (t.vocabulary_id(r) for r in ("agent", "patient", "polarité", "non"))
    army, build, dam = t.id("united states army"), t.id("build"), t.id("dam")      # la suite de noms propres est une notion
    e = t.find(build, [(agent, army), (patient, dam)])
    assert e is not None and t.compound_count(e) == 2                      # lue deux fois : hash-consée, compte 2
    assert t.weight(army, agent, build) == 2                               # la projection
    cat, eat, vegetable = t.id("cat"), t.id("eat"), t.id("vegetable")
    nie = t.find(eat, [(agent, cat), (patient, vegetable), (polarite, non)])
    assert nie is not None and t.is_negated(nie)
    assert t.matching(eat, [(agent, cat)], [(polarite, non)], []) == [t.find(eat, [(agent, cat), (patient, t.id("mouse")), (t.vocabulary_id("lieu"), t.id("kitchen")), (t.vocabulary_id("maniere"), t.id("quickly"))])]
    assert t.weight(t.id("black"), t.vocabulary_id("attribut"), cat) == 1  # gouverneur nom : un lien de profil
    assert ing.rapport()["evenements"] == 4 and ing.rapport()["evenements_distincts"] == 3
    docs = t.provenance(e)
    assert len(docs) == 1 and t.name_in(docs[0], "doc") == "doc0"


def test_groupes_fusionnes(phrases):
    connus = compter_groupes(phrases, seuil=2)
    assert "united states army" in connus and "united states" in connus
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t, connus)
    ing.document(phrases[0])
    usa = t.id("united states army")
    assert usa is not None
    assert t.find(t.id("build"), [(t.vocabulary_id("agent"), usa), (t.vocabulary_id("patient"), t.id("dam"))]) is not None


def test_exporter_corpus(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq
    d = tmp_path / "pq"; d.mkdir()
    pq.write_table(pa.table({"title": ["A", "B", "C"], "text": ["un\ndeux", "align=left trois", "quatre"]}), d / "x.parquet")
    n = exporter_corpus(d, tmp_path / "c.txt", tmp_path / "t.txt", limite=2)
    assert n == 2
    assert [l.split() for l in (tmp_path / "c.txt").read_text().splitlines()] == [["un", "deux"], ["trois"]]
    assert (tmp_path / "t.txt").read_text().splitlines() == ["A", "B"]


def test_entites_noms_propres_et_pronoms():
    from ingestion.entites import forme_du_titre, fusionner_noms_propres, ramener_pronoms
    assert forme_du_titre("Charles Saunders (director)") == "charles saunders"
    docs = list(analyser(["Xawery Żuławski is a Polish film director. He is the son of actress Małgorzata Braunek."]))
    mots = ramener_pronoms(fusionner_noms_propres(docs[0]), "Xawery Żuławski")
    bases = [m.base for m in mots]
    assert "xawery żuławski" in bases and "małgorzata braunek" in bases
    assert bases.count("xawery żuławski") == 2 and "he" not in bases          # le pronom est devenu le sujet de l'article
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    ing.document(docs[0], "Xawery Żuławski")
    zul, son, braunek = t.id("xawery żuławski"), t.id("son"), t.id("małgorzata braunek")
    assert zul and son and braunek
    assert t.weight(zul, t.vocabulary_id("qualite"), son) == 1   # « the son of … » : un rapport, `qualite` (PLAN §8.14)
    assert t.weight(braunek, t.vocabulary_id("possession"), son) == 1             # małgorzata braunek →possession→ son (« son of »)


def test_fusion_contigue_et_noms_propres_lies():
    from ingestion.entites import fusionner_groupes_contigus, fusionner_noms_propres
    docs = list(analyser(["He is the son of actress Małgorzata Braunek. The novel by Leopold Tyrmand. Żuławski and his wife had children."]))
    mots = fusionner_noms_propres(docs[0])
    bases = [m.base for m in mots]
    assert "małgorzata braunek" in bases and "leopold tyrmand" in bases and "żuławski" in bases   # pas « leopold tyrmand żuławski »
    fusion = fusionner_groupes_contigus(mots, {"son actress", "polish film director"})
    assert "son" in [m.base for m in fusion] and "son actress" not in [m.base for m in fusion]    # « of » sépare : pas de fusion
    docs2 = list(analyser(["He is a Polish film director."]))
    assert "polish film director" in [m.base for m in fusionner_groupes_contigus(docs2[0], {"polish film director"})]


def test_titre_et_relatives():
    from ingestion.entites import fusionner_noms_propres, fusionner_titre, propager_sujet_relatives
    from cortex.extraction import triplets
    phrases = ["The Mask of Fu Manchu is a 1932 adventure film directed by Charles Brabin.", "Polish-Russian War is a 2009 film."]
    docs = list(analyser(phrases))
    m = fusionner_titre(fusionner_noms_propres(docs[0]), "The Mask of Fu Manchu")
    assert m[0].base == "the mask of fu manchu" and m[0].categorie == "PROPN"
    m = propager_sujet_relatives(m)
    assert ("the mask of fu manchu", "patient", "direct") in {(t.source, t.role, t.cible) for t in triplets(m)}
    assert ("charles brabin", "agent", "direct") in {(t.source, t.role, t.cible) for t in triplets(m)}
    m2 = fusionner_titre(docs[1], "Polish-Russian War (film)")
    assert m2[0].base == "polish russian war"
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    ing.document(docs[0], "The Mask of Fu Manchu")
    direct, agent, patient = t.id("direct"), t.vocabulary_id("agent"), t.vocabulary_id("patient")
    assert t.find(direct, [(agent, t.id("charles brabin")), (patient, t.id("the mask of fu manchu"))]) is not None


def test_cache_garde_la_forme_ecrite(tmp_path):
    """Le cache d'analyse (analyse.ecrire_analyse / lire_analyse) garde la forme écrite : « Destinies » relu n'est pas « destiny »."""
    from cortex.analyse import ecrire_analyse, lire_analyse
    chemin = tmp_path / "part.gz"
    assert ecrire_analyse(["Tangled Destinies is a 1932 American film directed by Frank R. Strayer."], chemin) == 1
    mots = next(lire_analyse(chemin))
    assert (mots[1].forme, mots[1].base) == ("destinies", "destiny")
    assert mots[0].forme == mots[0].base == "tangled"
    # une ligne à six champs (les parts d'avant) se relit : la forme est la base
    from cortex.analyse import _decoder
    anciens = _decoder("destiny|NOUN|nsubj|2||Number=Plur be|AUX|ROOT|-1||")
    assert (anciens[0].forme, anciens[0].base, anciens[1].gouverneur) == ("destiny", "destiny", -1)


def test_decoupage_en_parts_ne_perd_aucune_ligne(tmp_path):
    """corpus.fichier : les parts mises bout à bout redonnent toutes les lignes, quelle que soit la frontière d'octets."""
    from cortex.corpus import fichier
    chemin = tmp_path / "corpus.txt"
    lignes = [f"document {i} " + "x" * (i % 7) + "\n" for i in range(200)]
    chemin.write_text("".join(lignes), encoding="utf-8")
    for parts in (1, 2, 3, 7, 13, 50, 199):
        lues = [l for k in range(parts) for l in fichier(chemin, (k, parts))]
        assert lues == lignes, parts


RAPPORT_DU_PARALLELE = {"memoire_ouvrier_mo", "duree_decodage_s", "duree_ecriture_s", "ecriture"}   # les clés que seul le parallèle a


def test_ingestion_parallele_donne_la_meme_base(tmp_path):
    """`ingerer_parallele` (2 processus, 2 parts) donne la même base que `ingerer` : mêmes groupes, même rapport, même fichier sauvé."""
    from cortex.analyse import ecrire_analyse
    from ingestion.vers_takalaya import compter_groupes_parallele, documents_analyses, ingerer, ingerer_parallele
    dossier = tmp_path / "analyse"
    dossier.mkdir()
    textes = ["The United States Army built the dam. The United States Army built the dam.", "Cats do not eat vegetables.",
              "The black cat quickly ate the small mouse in the kitchen.",
              "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. He is the son of actress Małgorzata Braunek.",
              "The Mask of Fu Manchu is a 1932 adventure film directed by Charles Brabin."]
    assert ecrire_analyse(textes[:3], dossier / "part0000.gz") == 3 and ecrire_analyse(textes[3:], dossier / "part0001.gz") == 2
    titres = ["Dam", "Cat", "Kitchen", "Xawery Żuławski", "The Mask of Fu Manchu"]
    groupes, documents_par_part, _ = compter_groupes_parallele(dossier, 2, 2)
    assert documents_par_part == [3, 2]                                            # la part 0 a trois documents : ses titres sont les trois premiers
    assert groupes == compter_groupes(documents_analyses(dossier), 2) and "united states army" in groupes
    sequentielle = takalaya.Takalaya("en", **FAMILLES)
    rapport_seq = ingerer(sequentielle, documents_analyses(dossier), titres, groupes)
    parallele = takalaya.Takalaya("en", **FAMILLES)
    rapport_par = ingerer_parallele(parallele, dossier, titres, groupes, documents_par_part, 2)
    assert rapport_par.pop("memoire_ouvrier_mo") > 0
    assert rapport_par.pop("ecriture") in ("un_a_un", "write_batch")
    rapport_par.pop("duree_decodage_s"), rapport_par.pop("duree_ecriture_s")
    assert rapport_seq == rapport_par and rapport_seq["evenements"] >= 6
    assert (sequentielle.notion_count(), sequentielle.global_links_count(), sequentielle.allocated()) == \
           (parallele.notion_count(), parallele.global_links_count(), parallele.allocated())
    zul = parallele.id("xawery żuławski")
    assert zul is not None and parallele.weight(zul, parallele.vocabulary_id("qualite"), parallele.id("son")) == 1   # le titre de la part 1 est bien tombé sur son document
    sequentielle.save(str(tmp_path / "s.rkyv"))
    parallele.save(str(tmp_path / "p.rkyv"))
    assert (tmp_path / "s.rkyv").read_bytes() == (tmp_path / "p.rkyv").read_bytes()   # mêmes ids, dans le même ordre


def test_ingestion_parallele_par_lots_nommes_donne_la_meme_base(tmp_path, monkeypatch):
    """takalaya D129 : l'ingestion parallèle par lots nommés (`CORTEX_ECRITURE=write_batch` : les ouvriers construisent les lots, l'écrivain
    fait un `write_batch` par tâche) et la séquentielle par lots nommés donnent la base de l'ingestion séquentielle un à un, octet pour
    octet, et son rapport (sans `notions_internees` ni `roles`, les caches de l'écrivain un à un)."""
    from cortex.analyse import ecrire_analyse
    from ingestion.vers_takalaya import compter_groupes_parallele, documents_analyses, ingerer, ingerer_parallele
    if not hasattr(takalaya.Takalaya, "write_batch"):
        pytest.skip("le module n'a pas write_batch (D129)")
    dossier = tmp_path / "analyse"
    dossier.mkdir()
    textes = ["The United States Army built the dam. The United States Army built the dam.", "Cats do not eat vegetables.",
              "The black cat quickly ate the small mouse in the kitchen.",
              "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. He is the son of actress Małgorzata Braunek.",
              "The Mask of Fu Manchu is a 1932 adventure film directed by Charles Brabin."]
    assert ecrire_analyse(textes[:3], dossier / "part0000.gz") == 3 and ecrire_analyse(textes[3:], dossier / "part0001.gz") == 2
    titres = ["Dam", "Cat", "Kitchen", "Xawery Żuławski", "The Mask of Fu Manchu"]
    groupes, documents_par_part, _ = compter_groupes_parallele(dossier, 2, 2)
    bases, rapports = [], []
    for mode, processus in (("un_a_un", 1), ("write_batch", 1), ("write_batch", 2)):
        monkeypatch.setenv("CORTEX_ECRITURE", mode)
        base = takalaya.Takalaya("en", **FAMILLES)
        if processus == 1:
            rapport = ingerer(base, documents_analyses(dossier), titres, groupes)
        else:
            rapport = ingerer_parallele(base, dossier, titres, groupes, documents_par_part, processus)
            assert rapport.pop("memoire_ouvrier_mo") > 0 and rapport.pop("ecriture") == mode
            rapport.pop("duree_decodage_s"), rapport.pop("duree_ecriture_s")
        assert (rapport.pop("notions_internees") is None) == (mode == "write_batch")
        rapport.pop("roles")
        rapports.append(rapport)
        base.save(str(tmp_path / f"{mode}-{processus}.rkyv"))
        bases.append((tmp_path / f"{mode}-{processus}.rkyv").read_bytes())
    assert rapports[0] == rapports[1] == rapports[2] and rapports[0]["evenements"] >= 6
    assert bases[0] == bases[1] == bases[2]


def test_ingestion_sequentielle_lit_le_lecteur_du_paragraphe(tmp_path, monkeypatch):
    """L'ingestion à un processus (`ingerer_parallele(…, 1)`, le chemin de `--processus-ingestion 1`) pose la part en cours comme un
    ouvrier : la règle du lecteur au niveau du paragraphe lit les prédictions de la part et écrit ses faits ; la base est celle du
    parallèle à 2 ouvriers, octet pour octet, avec le même rapport. Jusqu'au 28 octobre 2026, le séquentiel passait par `ingerer`, qui ne
    pose pas la part : le fait du lecteur manquait (c'est ce que vérifie le témoin `ingerer` ici)."""
    import gzip
    import json
    from cortex.analyse import ecrire_analyse
    from ingestion.vers_takalaya import compter_groupes_parallele, documents_analyses, ingerer, ingerer_parallele
    monkeypatch.delenv("CORTEX_LECTEUR_PARAGRAPHE_DOSSIER", raising=False)
    monkeypatch.delenv("CORTEX_LECTEURS", raising=False)
    dossier = tmp_path / "analyse"
    dossier.mkdir()
    textes = ["The Mask of Fu Manchu is a 1932 adventure film.", "Cats do not eat vegetables.",
              "Il ladro di Bagdad is a 1961 Italian film. It was written by Nino Stresa."]
    assert ecrire_analyse(textes[:2], dossier / "part0000.gz") == 2 and ecrire_analyse(textes[2:], dossier / "part0001.gz") == 1
    titres = ["The Mask of Fu Manchu", "Cat", "Il ladro di Bagdad"]
    predictions = dossier / "lecteur_paragraphe"   # le dossier V1 (pas de seuils V2 dans ce dossier de parts)
    predictions.mkdir()
    (predictions / "seuils.json").write_text(json.dumps({"seuils": {"director": 0.5}}), encoding="utf-8")
    faits = {"part0000": [("The Mask of Fu Manchu", [["titre", "director", "Charles Brabin", "nom", 0.97]])],
             "part0001": [("Il ladro di Bagdad", [["titre", "director", "Giuseppe Vari", "nom", 0.98]])]}
    for part, documents in faits.items():
        with gzip.open(predictions / f"{part}.jsonl.gz", "wt", encoding="utf-8") as f:
            for titre, liste in documents:
                f.write(json.dumps({"titre": titre, "faits": liste}) + "\n")
    groupes, documents_par_part, _ = compter_groupes_parallele(dossier, 2, 1)
    assert (groupes, documents_par_part) == compter_groupes_parallele(dossier, 2, 2)[:2] and documents_par_part == [2, 1]
    fichiers, rapports = [], []
    for processus in (1, 2):
        base = takalaya.Takalaya("en", **FAMILLES)
        rapport = ingerer_parallele(base, dossier, titres, groupes, documents_par_part, processus)
        rapport.pop("memoire_ouvrier_mo"), rapport.pop("duree_decodage_s"), rapport.pop("duree_ecriture_s")
        rapports.append(rapport)
        direct, agent, patient = base.id("direct"), base.vocabulary_id("agent"), base.vocabulary_id("patient")
        for realisateur, film in (("giuseppe vari", "il ladro di bagdad"), ("charles brabin", "the mask of fu manchu")):
            assert base.find(direct, [(agent, base.id(realisateur)), (patient, base.id(film))]) is not None, (processus, realisateur)
        base.save(str(tmp_path / f"p{processus}.rkyv"))
        fichiers.append((tmp_path / f"p{processus}.rkyv").read_bytes())
    assert rapports[0] == rapports[1] and fichiers[0] == fichiers[1]
    temoin = takalaya.Takalaya("en", **FAMILLES)   # `ingerer` sur les mêmes documents : sans part en cours, le lecteur n'écrit rien
    ingerer(temoin, documents_analyses(dossier), titres, groupes)
    assert temoin.id("giuseppe vari") is None


def test_ingestion_par_tranches_donne_la_meme_base(tmp_path):
    """Les tâches de la passe 2 coupées en tranches de documents (au plus 2 documents ou 12 mots), avec le texte brut du corpus : même
    rapport et même fichier sauvé que la version séquentielle ; les tailles par document viennent de la passe 1."""
    from cortex.analyse import ecrire_analyse
    from ingestion.vers_takalaya import (compter_groupes_parallele, decalages_des_parts, documents_analyses, ingerer, ingerer_parallele,
                                         tailles_des_tranches, taches_d_ingestion, tranches_d_une_part)
    dossier = tmp_path / "analyse"
    dossier.mkdir()
    textes = ["The United States Army built the dam.", "Cats do not eat vegetables.", "The black cat quickly ate the small mouse in the kitchen.",
              "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director.", "He is the son of actress Małgorzata Braunek.",
              "The Mask of Fu Manchu is a 1932 adventure film directed by Charles Brabin."]
    assert ecrire_analyse(textes[:4], dossier / "part0000.gz") == 4 and ecrire_analyse(textes[4:], dossier / "part0001.gz") == 2
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("".join(t + "\n" for t in textes), encoding="utf-8")
    titres = ["Dam", "Cat", "Kitchen", "Xawery Żuławski", "Xawery Żuławski", "The Mask of Fu Manchu"]
    tailles: list = []
    groupes, documents_par_part, _ = compter_groupes_parallele(dossier, 2, 2, tailles=tailles)
    assert documents_par_part == [4, 2] and [len(t) for t in tailles] == [4, 2] and all(n > 0 for t in tailles for n in t)
    assert tranches_d_une_part([100, 150_000, 80_000, 10], 4, 1000, 200_000) == [(0, 2), (2, 4)]
    taches = taches_d_ingestion(documents_par_part, tailles, 2, 12)
    assert len(taches) >= 4 and tailles_des_tranches(taches) and sum(tailles_des_tranches(taches)) == 6
    sequentielle = takalaya.Takalaya("en", **FAMILLES)
    rapport_seq = ingerer(sequentielle, documents_analyses(dossier), titres, groupes)
    parallele = takalaya.Takalaya("en", **FAMILLES)
    decalages = decalages_des_parts(corpus, tailles_des_tranches(taches))
    rapport_par = ingerer_parallele(parallele, dossier, titres, groupes, documents_par_part, 2, corpus=corpus, decalages=decalages,
                                    tailles=tailles, documents_max=2, mots_max=12)
    rapport_par.pop("memoire_ouvrier_mo"), rapport_par.pop("ecriture"), rapport_par.pop("duree_decodage_s"), rapport_par.pop("duree_ecriture_s")
    temoin = takalaya.Takalaya("en", **FAMILLES)   # le texte brut ne change rien sur ces phrases : la même chose sans corpus, une part par tâche
    assert ingerer_parallele(temoin, dossier, titres, groupes, documents_par_part, 2)["documents"] == 6
    assert rapport_seq == rapport_par
    for b, nom in ((sequentielle, "s"), (parallele, "p"), (temoin, "t")):
        b.save(str(tmp_path / f"{nom}.rkyv"))
    assert (tmp_path / "s.rkyv").read_bytes() == (tmp_path / "p.rkyv").read_bytes() == (tmp_path / "t.rkyv").read_bytes()


def test_parts_max_lit_les_premieres_parts(tmp_path):
    """`--parts-max N` : les deux passes ne lisent que les N premières parts, et les titres restent ceux des premiers documents."""
    from cortex.analyse import ecrire_analyse
    from ingestion.vers_takalaya import (LANGUE_DOCUMENTS, compter_groupes_parallele, documents_analyses, ingerer, ingerer_parallele,
                                         parts_a_lire)
    dossier = tmp_path / "analyse"
    dossier.mkdir()
    ecrire_analyse(["The Mask of Fu Manchu is a 1932 adventure film directed by Charles Brabin.", "Cats do not eat vegetables."],
                   dossier / "part0000.gz")
    ecrire_analyse(["Xawery Żuławski is a Polish film director. He is the son of actress Małgorzata Braunek."], dossier / "part0001.gz")
    titres = ["The Mask of Fu Manchu", "Cat", "Xawery Żuławski"]
    assert [p.name for p in parts_a_lire(dossier, 1)] == ["part0000.gz"] and len(parts_a_lire(dossier)) == 2
    assert len(list(documents_analyses(dossier, parts_max=1))) == 2
    groupes, documents_par_part, _ = compter_groupes_parallele(dossier, 2, 2, parts_max=1)
    assert documents_par_part == [2]
    base = takalaya.Takalaya("en", **FAMILLES)
    rapport = ingerer_parallele(base, dossier, titres, groupes, documents_par_part, 2, parts_max=1)
    assert rapport["documents"] == 2
    titres_dans_la_base = {base.name_in(i, LANGUE_DOCUMENTS) for i in range(base.allocated())} - {None}
    assert titres_dans_la_base == {"The Mask of Fu Manchu", "Cat"} and base.id("xawery żuławski") is None   # la part 1 n'est pas lue
    sequentielle = takalaya.Takalaya("en", **FAMILLES)
    assert ingerer(sequentielle, documents_analyses(dossier, parts_max=1), titres, groupes) == {k: v for k, v in rapport.items()
                                                                                              if k not in RAPPORT_DU_PARALLELE}
    assert (sequentielle.notion_count(), sequentielle.allocated()) == (base.notion_count(), base.allocated())


def test_exporter_contextes_2wiki_plusieurs_fichiers(tmp_path):
    """La source `2wiki-tout` : dev puis train, un paragraphe par titre, un titre du train déjà vu dans le dev n'est pas réécrit."""
    import json
    from ingestion.vers_takalaya import exporter_contextes_2wiki
    dev = tmp_path / "dev.json"
    train = tmp_path / "train.json"
    dev.write_text(json.dumps([{"context": [["A", ["Phrase a1.", "Phrase a2."]], ["B", ["Phrase b."]]]},
                               {"context": [["A", ["Phrase a1."]]]}]), encoding="utf-8")
    train.write_text(json.dumps([{"context": [["B", ["Autre b."]], ["C", ["Phrase c."]]]}]), encoding="utf-8")
    n = exporter_contextes_2wiki([dev, train], tmp_path / "c.txt", tmp_path / "t.txt")
    assert n == 3
    assert (tmp_path / "t.txt").read_text(encoding="utf-8").splitlines() == ["A", "B", "C"]          # dev d'abord, puis le train
    assert (tmp_path / "c.txt").read_text(encoding="utf-8").splitlines() == ["Phrase a1. Phrase a2.", "Phrase b.", "Phrase c."]
    assert exporter_contextes_2wiki(dev, tmp_path / "c2.txt", tmp_path / "t2.txt") == 2                  # un seul fichier : comme avant


def test_parts_debut_titres_alignes_par_le_cache(tmp_path):
    """`--parts-debut K` : les parts K.. sont lues, et leurs titres commencent à la ligne d_K donnée par `comptes_par_part` (cache comptes.json)."""
    from cortex.analyse import ecrire_analyse
    from ingestion.vers_takalaya import (FICHIER_COMPTES, LANGUE_DOCUMENTS, compter_groupes_parallele, comptes_par_part, documents_analyses,
                                         ingerer_parallele, parts_a_lire)
    dossier = tmp_path / "analyse"
    dossier.mkdir()
    ecrire_analyse(["The Mask of Fu Manchu is a 1932 adventure film directed by Charles Brabin.", "Cats do not eat vegetables."],
                   dossier / "part0000.gz")
    ecrire_analyse(["Xawery Żuławski is a Polish film director. He is the son of actress Małgorzata Braunek."], dossier / "part0001.gz")
    ecrire_analyse(["Paris is the capital of France.", "Berlin is the capital of Germany."], dossier / "part0002.gz")
    titres = ["The Mask of Fu Manchu", "Cat", "Xawery Żuławski", "Paris", "Berlin"]
    comptes = comptes_par_part(dossier, 2)
    assert comptes == [2, 1, 2] and (dossier / FICHIER_COMPTES).exists()
    assert comptes_par_part(dossier) == [2, 1, 2]                                           # relu du cache
    assert [p.name for p in parts_a_lire(dossier, 2, 1)] == ["part0001.gz", "part0002.gz"]
    assert len(list(documents_analyses(dossier, 2, 1))) == 3
    groupes, documents_par_part, _ = compter_groupes_parallele(dossier, 2, 2, parts_max=2, parts_debut=1)
    assert documents_par_part == comptes[1:3]
    base = takalaya.Takalaya("en", **FAMILLES)
    decalage = sum(comptes[:1])
    rapport = ingerer_parallele(base, dossier, titres[decalage:], groupes, documents_par_part, 2, parts_max=2, parts_debut=1)
    assert rapport["documents"] == 3
    titres_dans_la_base = {base.name_in(i, LANGUE_DOCUMENTS) for i in range(base.allocated())} - {None}
    assert titres_dans_la_base == {"Xawery Żuławski", "Paris", "Berlin"}
    assert base.weight(base.id("xawery żuławski"), base.vocabulary_id("qualite"), base.id("son")) == 1   # le bon titre sur le bon document


def test_wikipedia_par_etapes_tranches():
    """Les 512 parts en bases de 24 : 22 tranches, la dernière de 8 parts ; la sélection `--bases`."""
    from ingestion.wikipedia_par_etapes import nom_base, numeros_demandes, tranches
    t = tranches(512, 24)
    assert len(t) == 22 and t[0] == (0, 0, 24) and t[2] == (2, 48, 24) and t[-1] == (21, 504, 8)
    assert sum(n for _, _, n in t) == 512
    assert nom_base(2) == "wikipedia-02"
    assert numeros_demandes(None, 22) == list(range(22)) and numeros_demandes("3-5", 22) == [3, 4, 5] and numeros_demandes("0,4,30", 22) == [0, 4]


def test_ingestion_par_lots_donne_la_meme_base(tmp_path):
    """takalaya D129 : l'écrivain par lots nommés (`write_batch`, les lots construits par `operations_nommees`, le défaut) écrit la même
    base, octet pour octet, et le même rapport (refus
    par motif compris) que l'écriture un à un, sur des documents réels et des opérations faites pour couvrir chaque chemin : mot neuf au
    milieu d'un lot, événement nié, date, événement déjà vu, plus de PARTIES_MAX parties, lien réflexif, refus de lien et d'événement."""
    from cortex.transition_v3 import est_v3
    from ingestion.vers_takalaya import PARTIES_MAX, operations_du_document
    if not est_v3():
        pytest.skip("l'ancien module n'a pas d'écriture par lots")
    textes = ["The United States Army built the dam. The United States Army built the dam.", "Cats do not eat vegetables.",
              "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. He is the son of actress Małgorzata Braunek.",
              "The Mask of Fu Manchu is a 1932 adventure film directed by Charles Brabin."]
    titres = ["Dam", "Cat", "Xawery Żuławski", "The Mask of Fu Manchu"]
    documents = [operations_du_document(mots, titre, set()) for mots, titre in zip(analyser(textes), titres)]
    faites = [("document",), ("lien", "a", "alias", "b"), ("lien", "b", "dans", "c"), ("lien", "a", "alias", "a"),
              ("lien", "a", "contient", "mot neuf"), ("lien", "cat", "polarité", "dog"),
              ("evenement", "build", [("agent", "army"), ("patient", "dam")], False),
              ("evenement", "build", [("agent", "army"), ("patient", "dam")], False),
              ("evenement", "eat", [("agent", "cat"), ("patient", "autre mot neuf")], True),
              ("evenement", "bear", [("agent", "x"), ("moment", "d:1971-12-22")], False),
              ("evenement", "dire", [("agent", "x"), ("polarité", "dog")], False),
              ("evenement", "star", [("agent", "film")] + [("patient", f"acteur {k}") for k in range(PARTIES_MAX + 1)], False),
              ("lien_date", "x", "naissance", "d:1971-12-22"), ("ecartes", 3), ("lien", "x", "dans", "warsaw")]
    bases, rapports = [], []
    modes = ["un_a_un"] + (["write_batch"] if hasattr(takalaya.Takalaya, "write_batch") else [])
    for mode in modes:
        base = takalaya.Takalaya("en", **FAMILLES)
        ing = Ingestion(base)
        ing.nommee = mode == "write_batch"
        for operations, titre in zip(documents + [faites], titres + ["Essai"]):
            ing.appliquer(operations, titre)
        base.save(str(tmp_path / f"{mode}.rkyv"))
        bases.append((tmp_path / f"{mode}.rkyv").read_bytes())
        rapport = ing.rapport()
        if mode == "write_batch":   # les caches de mots et de rôles de l'écrivain n'existent plus : takalaya les tient (`notion_count`)
            assert rapport.pop("notions_internees") is None and rapport.pop("roles") is None
        else:
            rapport.pop("notions_internees"), rapport.pop("roles")
        rapports.append(rapport)
    assert all(rapport == rapports[0] for rapport in rapports[1:])
    assert rapports[0]["erreurs_lien"] == 1 and rapports[0]["erreurs_evenement"] == 1 and rapports[0]["evenements_nies"] >= 2
    assert rapports[0]["evenements"] > rapports[0]["evenements_distincts"] and rapports[0]["liens_reflexifs_ignores"] >= 1
    assert all(octets == bases[0] for octets in bases[1:])
