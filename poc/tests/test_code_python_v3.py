"""Vérifie le branchement de l'analyseur sur takalaya V3 (code_python/vers_v3.py) : le module V3 se charge à côté de l'ancien sans le
remplacer ; un petit dépôt (le vrai `dates.py`, plus un fichier qui a une méthode homonyme d'un nom importé et des natifs) se traduit
sans erreur de schéma ; l'aller-retour est exact ; chaque occurrence a son nœud (D74) ; la portée de V3 rend les renvois de l'analyseur
(D75) et ne les rend plus sans les règles ; les questions sont répondues par les lectures V3 ; le motif de FORME_DATE et le renommage du
`n` d'`est_annee` passent par une version.

Le test se saute si `poc/data/code_python/v3/takalaya.so` manque (cargo build --release --features python, puis copier
libtakalaya.so).
"""
from __future__ import annotations

import subprocess
import sys

import pytest

from code_python.analyseur import RACINE_POC, analyser_sources
from code_python.questions import generer
from code_python import vers_v3

TK = vers_v3.charger_takalaya_v3()
pytestmark = pytest.mark.skipif(TK is None, reason=f"{vers_v3.CHEMIN_DU_MODULE_V3} manque")

# `hacher` lu dans la méthode `Schema.hacher` : Python le lit dans le fichier (la fonction importée), pas dans la classe (le cas réel de
# poc/ingestion/lecteur_paragraphe.py, ligne 173) ; `len` est un natif ; `Interne` est une classe dans une classe.
SOURCE_PORTEE = (
    "from ingestion.dates import est_annee as hacher\n\n\n"
    "class Schema:\n"
    "    taille = 3\n\n"
    "    def hacher(self, jeton):\n"
    "        return hacher(jeton) and len(jeton) > taille_globale\n\n"
    "    class Interne:\n"
    "        valeur = len('abc')\n\n\n"
    "taille_globale = 1\n"
)


@pytest.fixture(scope="module")
def petit_depot():
    """Le vrai dates.py et le fichier de portée, analysés en mémoire, traduits dans une base V3."""
    sources = {"poc/ingestion/dates.py": (RACINE_POC / "ingestion" / "dates.py").read_text(encoding="utf-8"),
               "poc/portee.py": SOURCE_PORTEE}
    projet = analyser_sources(sources, modules="poc")
    operations = projet.operations()
    t, mesure = vers_v3.construire(TK, {"essai": operations})
    return projet, operations, t, mesure


def test_le_module_v3_ne_remplace_pas_l_ancien():
    """Le V3 de ce chantier se charge par son fichier (`poc/data/code_python/v3/takalaya.so`), sans remplacer le module du `.venv` (l'ancien
    jusqu'au 28 octobre 2026 à 6 h 36, puis le V3 de la bascule, PLAN-REFLEXION §4.3) : deux modules distincts."""
    sortie = subprocess.run([sys.executable, "-c", "import takalaya; print(takalaya.__file__, hasattr(takalaya.Takalaya, 'occurrence_in'))"],
                            capture_output=True, text=True, timeout=60)
    if sortie.returncode == 0:                                   # le module du `.venv` n'est pas celui de ce chantier
        chemin, _ = sortie.stdout.split()
        assert "code_python/v3" not in chemin
    assert hasattr(TK.Takalaya, "occurrence_in") and "code_python/v3" in TK.__file__
    assert sys.modules.get("takalaya") is not TK
    m = TK.Takalaya("en", **vers_v3.FAMILLES)
    assert (m.vocabulary_id("invisible_depuis"), m.vocabulary_id("puis"), m.vocabulary_id("octet")) == (29, 30, 14)   # D84 : 38 réservés


def test_traduction_sans_erreur_et_aller_retour_exact(petit_depot):
    _, _, t, mesure = petit_depot
    assert "occurrences fusionnées avec une autre (attendu 0)" not in mesure["bilan"]
    assert mesure["bilan"]["occurrences (occurrence_in)"] > 4000
    bilan = vers_v3.aller_retour(t)
    assert bilan["fichiers"] == 2 and bilan["render_source_identiques"] == 2 and bilan["par_les_feuilles_identiques"] == 2
    assert bilan["defauts"] == 0 and bilan["non_atteints"] == 0


def test_une_occurrence_par_lecture(petit_depot):
    """D74 : les trois `n` d'`est_annee` (écrit à l'octet 4150, lu à 4180 et 4206) sont trois nœuds, chacun son étendue ; le profil compte
    toujours « `n` lu 2 fois » ; sans la partie `octet`, des milliers de nœuds fusionneraient."""
    _, operations, t, _ = petit_depot
    repondeur = vers_v3.RepondeurV3(t, "essai")
    est_annee = repondeur.calque("poc/ingestion/dates.py", "est_annee")
    symbole = t.m.resolve_name("n", est_annee)
    occurrences = sorted(t.m.sources_in_family(symbole, t.stats, t.role("référence")), key=lambda o: t.m.span(o)[1])
    texte = t.m.source(repondeur.fichier_par_chemin("poc/ingestion/dates.py")).encode()
    assert len(set(occurrences)) == 3
    assert [texte[t.m.span(o)[1]:t.m.span(o)[2]] for o in occurrences] == [b"n", b"n", b"n"]
    assert [t.attribut(o, "contexte") for o in occurrences] == ["écriture", "lecture", "lecture"]
    lecture, nom = t.m.id("lecture"), t.types["nom"]
    n = t.m.id("n")
    lus = t.m.matching(nom, [(t.role("attribut:nom"), n), (t.role("attribut:contexte"), lecture)], [], [])
    assert sum(1 for o in lus if t.m.calque_parent(o) == est_annee) == 2
    assert t.m.subtree_weight(est_annee, n, t.role("attribut:nom"), nom) == 3
    _, sans_octet = vers_v3.construire(TK, {"essai": operations}, compter_fusions_sans_octet=True)
    assert sans_octet["bilan"]["fusions sans octet"] > 500


def test_la_portee_de_v3_rend_les_renvois_de_l_analyseur(petit_depot):
    """D75 : 0 désaccord avec les règles ; sans elles, chaque natif et le `hacher` de la méthode seraient faux."""
    _, operations, t, _ = petit_depot
    bilan = vers_v3.comparer_portee(t, "essai", operations)
    assert bilan["occurrences"] > 1000 and bilan.get("désaccords", 0) == 0, bilan["exemples_de_desaccords"][:3]
    sans = vers_v3.portee_sans_les_regles(t, "essai", operations)
    assert sans["désaccords sans les règles D75"] == bilan["vers un natif"] + 1        # les natifs, et `hacher` dans la méthode
    repondeur = vers_v3.RepondeurV3(t, "essai")
    methode = repondeur.calque("poc/portee.py", "Schema.hacher")
    importe = t.m.resolve_name("hacher", repondeur.fichier_par_chemin("poc/portee.py"))
    assert t.m.resolve_name("hacher", methode) == importe != methode
    assert t.type_de(t.m.resolve_name("len", methode)) == "natif"
    assert t.m.resolve_name("taille", methode) is None                                # le `taille` de la classe n'est pas vu
    assert t.m.resolve_name("valeur", repondeur.calque("poc/portee.py", "Schema.Interne")) is not None


def test_les_questions_par_les_lectures_v3(petit_depot):
    projet, _, t, _ = petit_depot
    questions = generer(projet, nombre=45)
    bilan = vers_v3.repondre_aux_questions(t, questions, projet="essai")
    assert bilan["questions"] >= 20 and bilan["justes"] == bilan["questions"], bilan["fausses"][:3]


def test_les_modifications_par_une_version(petit_depot):
    projet, operations, t, _ = petit_depot
    bilan = vers_v3.modifications(t, "essai", operations, None, avec_tests=False)
    for essai in ("motif de FORME_DATE", "renommage du n d'est_annee"):
        resultat = bilan[essai]
        assert resultat["rendu = rendu de l'analyseur"] and resultat["octets hors des nœuds visés"] == []
        assert resultat["base inchangée pendant la version"] and resultat["compile"] is True
        assert resultat["rewind_version : fichier identique"]
    assert bilan["renommage du n d'est_annee"]["occurrences renommées"] == 3
    final = bilan["fold_into des deux"]
    assert final["texte de la base = rendu de l'analyseur"] and final["render_source sans version"] and final["le motif neuf à sa place"]
    assert final["les occurrences neuves à leur place"] == ["nombre"] * 3
    assert [list(e) for e in final["étendues des occurrences neuves"]] == [[4150, 4156], [4185, 4191], [4216, 4222]]
    # D78 : après fold_into, l'arbre suit le texte — le texte refait depuis les feuilles est celui du fichier, aucune feuille atteinte
    # n'est un ancien `n` ni l'ancien motif ; la portée lue sur l'arbre et les questions restent justes
    arbre = bilan["arbre après fold_into (D78)"]
    for essai in arbre.values():
        assert essai["texte par les feuilles = texte du fichier"] and essai["défauts"] == 0 and essai["anciens atteints"] == 0, essai
    assert arbre["motif de FORME_DATE"]["neufs atteints"] == 1 and arbre["renommage du n d'est_annee"]["neufs atteints"] == 3
    portee = vers_v3.portee_par_l_arbre(t, "essai")
    assert portee["occurrences"] > 1000 and portee.get("désaccords", 0) == 0, portee["exemples_de_desaccords"]
    retour = vers_v3.aller_retour(t)
    assert retour["par_les_feuilles_identiques"] == 2 and retour["defauts"] == 0, retour
    questions = vers_v3.repondre_aux_questions(t, generer(projet, nombre=45), projet="essai")   # aucun composé retiré ne laisse de lien
    assert questions["justes"] == questions["questions"], questions["fausses"][:3]


def test_un_type_et_un_role_de_meme_nom(petit_depot):
    """D76 : les six noms que l'analyseur donne à un type ET à un rôle (cas, commentaire, fonction, gestionnaire, nom, paramètre) sont
    deux entrées de `schéma:python`, distinguées par leur nature ; dans `def est_date(base: str)`, la fonction vise le nœud `base` par
    le rôle `paramètre#1`, et ce nœud a pour type le type `paramètre`. Une recherche par nom sans nature est refusée."""
    _, _, t, _ = petit_depot
    m = t.m
    for nom in ("cas", "commentaire", "fonction", "gestionnaire", "nom", "paramètre"):
        assert m.schema_type(t.schema, nom) == t.types[nom] != m.schema_role(t.schema, nom) == t.role(nom)
        assert m.name(t.types[nom]) == m.name(t.role(nom)) == nom
        with pytest.raises(TK.TakalayaError):
            m.resolve_name_in("vocabulaire", nom, t.schema)
    est_date = vers_v3.RepondeurV3(t, "essai").calque("poc/ingestion/dates.py", "est_date")
    [(base, _)] = m.links_in_family(est_date, t.stats, t.role("paramètre#1"))
    assert m.general_role(t.role("paramètre#1")) == m.schema_role(t.schema, "paramètre")
    assert m.calque_type(base) == m.schema_type(t.schema, "paramètre") and t.attribut(base, "nom") == "base"


def test_les_regles_sont_des_noeuds_completes(petit_depot):
    """takalaya D79 : les règles `contient` de schéma:python sont complètes, réflexives comprises (`dossier contient dossier`,
    `fonction contient fonction` : des règles-nœuds rangées dans le type, aucune arête réflexive) ; un dossier mis dans une fonction est
    refusé ; une fonction dans une fonction passe ; « une au plus » est `accepte{au_plus: 1}`."""
    _, _, t, mesure = petit_depot
    m = t.m
    contient = m.vocabulary_id("contient")
    fonction, dossier, fichier = t.types["fonction"], t.types["dossier"], t.types["fichier"]
    regles = lambda type_: [m.rule(r) for r in m.rules_of(type_)]
    assert any(r["sorte"] == contient and r["cible"] == fonction for r in regles(fonction))
    assert any(r["sorte"] == contient and r["cible"] == dossier for r in regles(dossier))
    assert all(r["calque"] == fonction for r in regles(fonction))
    assert mesure["regles_noeuds"] > 100 and "règles contient non écrites (le type se contient lui-même)" not in mesure["schema"]
    est_date = vers_v3.RepondeurV3(t, "essai").calque("poc/ingestion/dates.py", "est_date")
    avant = m.allocated()
    with pytest.raises(TK.TakalayaError, match="ne contient pas"):
        m.create_calque(est_date, dossier, "un dossier dans une fonction")
    with pytest.raises(TK.TakalayaError, match="ne contient pas"):
        m.create_calque(est_date, fichier, "un fichier dans une fonction")
    assert m.allocated() == avant
    interne = m.create_calque(est_date, fonction, "interne")                   # une fonction dans une fonction
    assert m.calque_parent(interne) == est_date
    unes = [r for r in regles(t.types["appel"]) if r["sorte"] == m.vocabulary_id("accepte") and r["au_plus"] == 1]
    assert unes, "« une au plus » s'écrit accepte{au_plus: 1}"
