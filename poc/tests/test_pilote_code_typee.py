"""Les tests de la génération typée du pilote sur le code (PLAN-INTELLIGENCE P1, `pilote/code_typee.py`).

Ce qu'on vérifie, sur le petit fichier des tests des commits (`test_pilote_commits.AVANT`) :
(1) le masque typé sur trois nœuds : le `nom` d'un `nom` lu propose les symboles de la portée (`os`, `nom`, `LIMITE`, le natif `len`) avec
    leur origine ; le `nom` d'un `attribut` dont l'objet est `os` propose `path` (origine bibliothèque : `dir(os)`) et pas une constante
    `CLD_EXITED` avant lui ; le `texte` d'un littéral `str` propose les chaînes du fichier et ⟨éditer⟩ ;
(2) l'aller-retour démonstration → opérations → texte sur trois commits fabriqués : chaque action du solveur se lit en choix du constructeur
    typé, se réécrit à l'identique, et le fichier rendu a l'arbre du texte d'après ; les valeurs sont pointées (typées) ou éditées, le nom
    nouveau seul passe par ⟨texte⟩ ;
(3) l'édition de littéral : les coupes d'une source, la meilleure édition pour une cible (`"Bonjour "` → `"Bonjour! "` garde `"Bonjour`) ;
(4) la prose en dernier : `reordonner_prose` + `renumeroter` gardent toutes les références cohérentes.
Les tests tournent sur l'environnement vivant de la réflexion et son module takalaya (`reflexion/module.py`) ; sautés s'il manque.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_pilote_commits as T  # noqa: E402 — le petit fichier, le module takalaya, les paquets

APRES_OS = T.APRES.replace('return "Bonjour " + nom', 'return "Bonjour! " + os.path.basename(nom)\n\n\n# fin')
TRAITS = frozenset({"nom_du_but", "sous_tests", "valeur_actuelle", "typee"})


@pytest.fixture(scope="module")
def outils():
    from reflexion.environnement import Environnement
    from pilote import code_commits
    from pilote.code_commits_demonstrations import TOKENISEUR, valeurs_du_train, vocabulaire_etendu
    from pilote.code_etat import Jetons
    from pilote.code_texte import alphabet
    from pilote.jetons import charger
    if not TOKENISEUR.exists():
        pytest.skip("le tokeniseur du pilote sur le code manque")
    tk = T.module()
    code_commits.installer_controle_neutre()
    tok = charger(TOKENISEUR)
    # le vocabulaire : amorcé sur un environnement du petit fichier ; les constantes sont celles du commit `strict` (pas des deux autres :
    # leurs valeurs doivent venir des origines typées, de l'édition ou du texte)
    monde, preparee = code_commits.monde_de_la_tache(tk, T.tache())
    ops = [o for _, suite in preparee["morceaux"] for o in suite]
    env = Environnement(monde, preparee)
    alpha = alphabet(tok, ["strict", "total_vus", "False", "'x'", '"Bonjour! "', "# fin"], k=16)
    sorte_str = [{"op": "créer", "id": "$1", "type": "littéral", "calque": 1, "parties": [], "attributs": {"sorte": "str", "texte": "'q'"}}]
    v = vocabulaire_etendu(None, valeurs_du_train([(T.paquet(), ops)] * 25 + [(T.paquet(), sorte_str)] * 25), alpha, env=env)
    env.fermer()
    return {"tk": tk, "tok": tok, "jetons": Jetons(tok), "alphabet": alpha, "vocabulaire": v}


def environnement(outils, apres=T.APRES, message=T.MESSAGE):
    from reflexion.environnement import Environnement
    from pilote import code_commits
    monde, preparee = code_commits.monde_de_la_tache(outils["tk"], T.tache(apres, message))
    return Environnement(monde, preparee), monde, preparee


def constructeur(outils, env):
    from pilote.code_demande import EtatDemande
    from pilote.code_typee import ConstructeurTypee
    etat = EtatDemande(env, env.observer(), outils["vocabulaire"], outils["jetons"], TRAITS)
    c = ConstructeurTypee(env, etat, outils["alphabet"], outils["tok"])
    c.sortes_permises()
    return c


def choisir(c, cle):
    d = c.decision()
    i = next(k for k, x in enumerate(d.candidats) if x.cle == cle)
    c.choisir(i)
    return d


# ═══════════════════════════════ (1) le masque typé ═══════════════════════════════

def test_le_masque_type_sur_trois_noeuds(outils):
    env, monde, _ = environnement(outils, APRES_OS, "x")
    try:
        saluer = env.m.resolve_name("saluer", monde.attache)
        env.agir(f"lire #{saluer}")
        # un `nom` lu dans `saluer` : la portée (le paramètre `nom`, l'import `os`, la variable de module `LIMITE`, le natif `len`)
        c = constructeur(outils, env)
        c.commencer("op:créer")
        choisir(c, ("noeud", saluer)); choisir(c, ("type", "nom")); choisir(c, ("attr", "contexte")); choisir(c, ("valeur", "lecture"))
        choisir(c, ("attr", "nom"))
        d = c.decision()
        par_texte = {x.texte: x.symbole for x in d.candidats if x.symbole and x.symbole.startswith("origine:")}
        assert par_texte.get("os") == "origine:portée" and par_texte.get("LIMITE") == "origine:portée", par_texte
        assert par_texte.get("len") == "origine:portée" and par_texte.get("compter") == "origine:portée"
        assert all(x.ligne_hors is not None or x.element >= 0 for x in d.candidats if x.symbole and x.symbole.startswith("origine:"))
        assert d.candidats[-1].cle == ("texte_libre",) and d.candidats[-1].symbole == "mot:texte"
        choisir(c, ("valeur", "os")); choisir(c, ("fin",))
        assert c.texte() == f"<op> créer $1 nom dans=#{saluer} contexte=lecture nom=os </op>"
        assert env.agir(c.texte()).startswith("ok")
        # l'attribut d'un module importé : `dir(os)`, les fonctions et sous-modules avant les constantes
        c = constructeur(outils, env)
        c.commencer("op:créer")
        choisir(c, ("noeud", saluer)); choisir(c, ("type", "attribut")); choisir(c, ("rôle", "objet")); choisir(c, ("noeud", env.neufs["$1"]))
        choisir(c, ("attr", "contexte")); choisir(c, ("valeur", "lecture")); choisir(c, ("attr", "nom"))
        d = c.decision()
        textes = [x.texte for x in d.candidats if x.symbole == "origine:bibliothèque"]
        assert "path" in textes and "getcwd" in textes, textes[:20]
        assert textes.index("path") < textes.index("CLD_EXITED") if "CLD_EXITED" in textes else True
        choisir(c, ("valeur", "path")); choisir(c, ("fin",))
        assert c.texte() == f"<op> créer $2 attribut dans=#{saluer} objet:$1 contexte=lecture nom=path </op>"
        # le texte d'un littéral str : les chaînes du fichier (origine fichier), le mot du message entre guillemets, ⟨éditer⟩ puis ⟨texte⟩
        c = constructeur(outils, env)
        c.commencer("op:créer")
        choisir(c, ("noeud", saluer)); choisir(c, ("type", "littéral"))
        d = c.decision()
        assert ("attr", "sorte") in [x.cle for x in d.candidats]
        choisir(c, ("attr", "sorte")); choisir(c, ("valeur", "str")); choisir(c, ("attr", "texte"))
        d = c.decision()
        origines = {x.texte: x.symbole for x in d.candidats if x.symbole and x.symbole.startswith("origine:")}
        assert origines.get('"Bonjour "') == "origine:fichier", origines
        assert "'x'" in origines and origines["'x'"] == "origine:message"
        assert [x.cle for x in d.candidats[-2:]] == [("éditer",), ("texte_libre",)]
        assert all(x.texte is None or x.texte[0] in "'\"" or x.texte[:2].lower() in ("r'", 'r"', "b'", 'b"', "f'", 'f"', "u'", 'u"')
                   for x in d.candidats if x.cle[0] == "valeur")
    finally:
        env.fermer()


# ═══════════════════════════════ (2) l'aller-retour ═══════════════════════════════

def rejouer(outils, apres, message):
    from pilote import code_commits
    from pilote.code_commits_demonstrations import EnregistreurCommits
    from pilote.code_texte import attributs_ordonnes
    from pilote.code_typee import renumeroter, reordonner_prose
    env, monde, preparee = environnement(outils, apres, message)
    preparee["morceaux"] = renumeroter([(p, reordonner_prose([attributs_ordonnes(o) for o in ops])) for p, ops in preparee["morceaux"]])
    rec = EnregistreurCommits(env, preparee, outils["vocabulaire"], outils["jetons"], outils["alphabet"], outils["tok"], TRAITS)
    code_commits.solveur_commit_demande(rec, preparee)
    rendu = env.m.render_source(monde.attache, env.v_code)
    env.fermer()
    return rec, code_commits.juger_fichier(rendu, T.AVANT, apres)["ast identique"], rendu


@pytest.mark.parametrize("nom,apres,message", [("strict", T.APRES, T.MESSAGE), ("nom neuf", T.APRES_NOM_NEUF, "compter : renommer le compteur"),
                                               ("os", APRES_OS, "saluer : basename et ponctuation")])
def test_aller_retour_demonstration_texte(outils, nom, apres, message):
    rec, identique, rendu = rejouer(outils, apres, message)
    assert identique, rendu
    ops = [p for p in rec.pas if p["action"].startswith("<op>")]
    # les seuls pas exclus admis : une constante que le petit vocabulaire n'a pas (`lignes=2`, `sorte=str` : des énumérations, pas des textes)
    exclus = [(p["action"][:70], p["exclu"]) for p in ops if p["exclu"] and "('2',)" not in p["exclu"] and "('str',)" not in p["exclu"]]
    assert not exclus, exclus
    assert all(p["texte du pilote"] == p["action"] for p in ops if not p["exclu"]), [p["action"] for p in ops if not p["exclu"] and p["texte du pilote"] != p["action"]]
    voies = {}
    for p in ops:
        for k, v in (p.get("voies") or {}).items():
            voies[k] = voies.get(k, 0) + v
    if nom == "strict":
        assert voies["texte"] == 0 and voies["éditée"] == 0        # tout est pointé : `strict` du message, `False` constante
    if nom == "nom neuf":
        # `total_vus` une fois par ⟨texte⟩ (le premier `renommer`), puis pointé : le nœud renommé est visible (un candidat typé de même
        # texte qu'un nom visible n'est pas répété : il compte comme pointé, pas comme typé)
        assert voies["texte"] == 1 and voies["pointée"] >= 2
    if nom == "os":
        assert voies["pointée typée"] >= 1                           # `os` par la portée
        assert voies["éditée"] == 1 and voies["prose"] == 1          # `"Bonjour! "` édité depuis `"Bonjour "` ; `# fin` par ⟨prose⟩
        assert voies["texte"] == 0
        # la prose en dernier dans sa portée : le `créer commentaire` vient après le `créer ligne_vide` du même morceau (la portée du fichier)
        actions = [p["action"] for p in ops]
        commentaire = next(i for i, a in enumerate(actions) if "commentaire" in a)
        assert "ligne_vide" in actions[commentaire - 1], actions[commentaire - 1:commentaire + 1]


# ═══════════════════════════════ (3) l'édition d'un littéral ═══════════════════════════════

def test_edition_de_litteral(outils):
    from pilote.code_typee import meilleure_edition
    env, monde, _ = environnement(outils, APRES_OS, "x")
    try:
        saluer = env.m.resolve_name("saluer", monde.attache)
        env.agir(f"lire #{saluer}")
        c = constructeur(outils, env)
        c.commencer("op:créer")
        choisir(c, ("noeud", saluer)); choisir(c, ("type", "littéral")); choisir(c, ("attr", "sorte")); choisir(c, ("valeur", "str"))
        choisir(c, ("attr", "texte"))
        coupes = c.coupes('"Bonjour "')
        assert coupes and all(len(p) >= 3 and '"Bonjour "'.startswith(p) for _, p in coupes) and coupes[-1][1] != '"Bonjour "'
        e = meilleure_edition(c, '"Bonjour! "', "littéral", "str")
        assert e is not None and e[2] == '"Bonjour' and c.sources_d_edition("littéral", "str")[e[0]].texte == '"Bonjour "'
        assert meilleure_edition(c, '"zzz"', "littéral", "str") is None                    # aucun préfixe commun assez long
        # la suite de décisions : ⟨éditer⟩, la source, la coupe, les morceaux, FIN ; l'action écrite porte le texte complet
        choisir(c, ("éditer",))
        d = c.decision()
        assert d.sorte == "source" and d.contexte == "mot:éditer"
        choisir(c, ("source_texte", '"Bonjour "'))
        d = c.decision()
        assert d.sorte == "rang" and d.contexte == "mot:coupe" and all(x.ligne_hors is not None for x in d.candidats)
        choisir(c, ("rang", e[1]))
        reste = '! "'
        while reste:
            d = c.decision()
            i = max((k for k, x in enumerate(d.candidats) if x.texte and reste.startswith(x.texte)), key=lambda k: len(d.candidats[k].texte))
            reste = reste[len(d.candidats[i].texte):]
            c.choisir(i)
        choisir(c, ("fin_texte",)); choisir(c, ("fin",))
        assert c.texte() == f'<op> créer $1 littéral dans=#{saluer} sorte=str texte="\\"Bonjour! \\"" </op>'
    finally:
        env.fermer()


# ═══════════════════════════════ (4) la prose en dernier ═══════════════════════════════

def test_la_prose_en_dernier_et_la_renumerotation():
    from pilote.code_typee import renumeroter, reordonner_prose
    ops = [{"op": "créer", "id": "$1", "type": "commentaire", "calque": 7, "parties": [], "attributs": {"texte": "# a"}},
           {"op": "lier", "de": 7, "rôle": "corps#2", "vers": "$1"},
           {"op": "créer", "id": "$2", "type": "nom", "calque": 7, "parties": [], "attributs": {"nom": "x", "contexte": "lecture"}},
           {"op": "créer", "id": "$3", "type": "appel", "calque": 7, "parties": [["fonction", "$2"]], "attributs": {}},
           {"op": "lier", "de": 7, "rôle": "corps#3", "vers": "$3"}]
    r = reordonner_prose(ops)
    assert [o.get("id", o["op"]) for o in r] == ["$2", "$3", "lier", "$1", "lier"]
    n = renumeroter([(7, r)])[0][1]
    assert [o.get("id") for o in n if "id" in o] == ["$1", "$2", "$3"]
    assert n[1]["parties"] == [["fonction", "$1"]] and n[2]["vers"] == "$2" and n[4]["vers"] == "$3" and n[3]["type"] == "commentaire"
    # un commentaire consommé par autre chose qu'un `lier` (une copie) ne bouge pas
    ops2 = ops[:2] + [{"op": "copier", "id": "$9", "source": 5, "changements": [("=", "commentaire#1", "$1")], "attributs": {}}]
    assert reordonner_prose(ops2) == ops2
