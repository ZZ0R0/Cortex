"""Les tests du pilote sur les vrais commits (PLAN-REFLEXION §17) : la demande dans l'état (`pilote/code_demande.py`), la tête texte
(`pilote/code_texte.py`), le jeu et le juge (`pilote/code_commits.py`), les démonstrations (`pilote/code_commits_demonstrations.py`).

Ce qu'on vérifie, sur un petit fichier et un commit fabriqué dont le message nomme la fonction : (1) les mots du message deviennent des
éléments pointables et le trait « nom dans le message » se lit sur les nœuds ; (2) les masques de la tête texte (identifiant, littéral par
sorte, module) ; (3) le solveur guidé par le message va à la fonction par `chercher`, et chacune de ses actions se lit en choix du
constructeur à tête texte puis se réécrit à l'identique (`strict` recopié du message, `False` constante, un nom neuf écrit par jetons) ;
(4) toute suite de choix (toujours le premier candidat, toujours le dernier) finit sur une action que le masque accepte — la tête texte
ne boucle pas ; (5) le juge : arbre identique, mesure faible, unités changées ; (6) les catégories de la couverture (a1 / a2 / b).
Les tests tournent sur l'environnement vivant de la réflexion et son module takalaya (`reflexion/module.py`) ; sautés s'il manque.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

AVANT = '''\
import os

LIMITE = 3


def f1(x):
    return x + 1


def f2(x):
    return x + 2


def f3(x):
    return x + 3


def f4(x):
    return x + 4


def f5(x):
    return x + 5


def f6(x):
    return x + 6


def f7(x):
    return x + 7


def f8(x):
    return x + 8


def f9(x):
    return x + 9


def f10(x):
    return x + 10


def f11(x):
    return x + 11


def f12(x):
    return x + 12


def compter(mots):
    n = 0
    for m in mots:
        n += 1
    return n


def saluer(nom):
    return "Bonjour " + nom
'''

APRES = '''\
import os

LIMITE = 3


def f1(x):
    return x + 1


def f2(x):
    return x + 2


def f3(x):
    return x + 3


def f4(x):
    return x + 4


def f5(x):
    return x + 5


def f6(x):
    return x + 6


def f7(x):
    return x + 7


def f8(x):
    return x + 8


def f9(x):
    return x + 9


def f10(x):
    return x + 10


def f11(x):
    return x + 11


def f12(x):
    return x + 12


def compter(mots, strict=False):
    n = 0
    for m in mots:
        if m:
            n += 1
    return n


def saluer(nom):
    return "Bonjour " + nom
'''

APRES_NOM_NEUF = '''\
import os

LIMITE = 3


def f1(x):
    return x + 1


def f2(x):
    return x + 2


def f3(x):
    return x + 3


def f4(x):
    return x + 4


def f5(x):
    return x + 5


def f6(x):
    return x + 6


def f7(x):
    return x + 7


def f8(x):
    return x + 8


def f9(x):
    return x + 9


def f10(x):
    return x + 10


def f11(x):
    return x + 11


def f12(x):
    return x + 12


def compter(mots):
    total_vus = 0
    for m in mots:
        total_vus += 1
    return total_vus


def saluer(nom):
    return "Bonjour " + nom
'''

MESSAGE = "compter : ignorer les mots vides et ajouter le paramètre strict"


def module():
    from reflexion.module import charger
    tk = charger()
    if tk is None:
        pytest.skip("le module takalaya de la réflexion n'est pas construit")
    return tk


def paquet(apres: str = APRES, message: str = MESSAGE) -> dict:
    return {"source": "test", "sha": "0" * 40, "message": message, "chemin": "poc/essai/compte.py", "avant": AVANT, "apres": apres,
            "cibles_pytest": [], "split": "dev", "depot": "test"}


def tache(apres: str = APRES, message: str = MESSAGE) -> dict:
    return {"id": "commit:0000000:poc/essai/compte.py", "famille": "commit", "split": "dev", "paquet": paquet(apres, message),
            "erreur": None, "N": 0, "fichier": "poc/essai/compte.py", "source": "test"}


@pytest.fixture(scope="module")
def outils():
    """Le tokeniseur du pilote, l'alphabet et un vocabulaire neuf (amorcé sur un environnement du petit fichier)."""
    from reflexion.environnement import Environnement
    from pilote import code_commits
    from pilote.code_commits_demonstrations import TOKENISEUR, valeurs_du_train, vocabulaire_etendu
    from pilote.code_etat import Jetons
    from pilote.code_texte import alphabet
    from pilote.jetons import charger
    if not TOKENISEUR.exists():
        pytest.skip("le tokeniseur du pilote sur le code manque")
    tk = module()
    code_commits.installer_controle_neutre()
    tok = charger(TOKENISEUR)
    monde, preparee = code_commits.monde_de_la_tache(tk, tache())
    ops = [o for _, suite in preparee["morceaux"] for o in suite]
    env = Environnement(monde, preparee)
    alpha = alphabet(tok, ["strict", "total_vus", "False", "'x'"], k=16)
    comptes = valeurs_du_train([(paquet(), ops)] * 25)                 # les valeurs du commit vues 25 fois : des constantes
    v = vocabulaire_etendu(None, comptes, alpha, env=env)
    env.fermer()
    return {"tk": tk, "tok": tok, "jetons": Jetons(tok), "alphabet": alpha, "vocabulaire": v}


def test_les_mots_du_message_et_le_trait():
    from pilote.code_demande import nom_dans_le_message, pieces_du_message
    pieces = pieces_du_message("Add fuel-download to installed scripts")
    assert pieces[:5] == ["Add", "fuel", "download", "installed", "scripts"] and pieces[-1] == "to"
    bas = {p.lower() for p in pieces}
    assert nom_dans_le_message("download", pieces, bas) == 1 and nom_dans_le_message("Download", pieces, bas) == 1
    assert nom_dans_le_message("fuel_download", pieces, bas) == 2 and nom_dans_le_message("scripts_dir", pieces, bas) == 2
    assert nom_dans_le_message("preinstalled", pieces, bas) in (2, 3) and nom_dans_le_message("ascripts", pieces, bas) in (2, 3)
    assert nom_dans_le_message("os", pieces, bas) == 0 and nom_dans_le_message(None, pieces, bas) == 0


def test_les_masques_de_la_tete_texte():
    from pilote.code_texte import fin_permise, prefixe_permis
    assert prefixe_permis("nom", "nom", None, "get_") and not prefixe_permis("nom", "nom", None, "get-")
    assert fin_permise("nom", "nom", None, "get_name") and not fin_permise("nom", "nom", None, "")
    assert prefixe_permis("nom", "nom_importé", None, "os.") and fin_permise("nom", "nom_importé", None, "os.path")
    assert prefixe_permis("texte", "littéral", "str", "'bin/") and not fin_permise("texte", "littéral", "str", "'bin/")
    assert fin_permise("texte", "littéral", "str", "'bin/fuel'") and not prefixe_permis("texte", "littéral", "str", "bin")
    assert prefixe_permis("texte", "littéral", "int", "12") and not prefixe_permis("texte", "littéral", "int", "1a")
    assert fin_permise("texte", "littéral", "bool", "True") and not fin_permise("texte", "littéral", "bool", "Tru")
    assert prefixe_permis("module", "import_depuis", None, "django.conf.") and not prefixe_permis("module", "import_depuis", None, "django-conf")
    assert prefixe_permis("texte", "commentaire", None, "# un mot") and not prefixe_permis("texte", "commentaire", None, "un mot")


def test_le_juge_et_les_unites():
    from pilote.code_commits import juger_fichier, unites_changees
    j = juger_fichier(APRES.replace("strict=False", "strict = False"), AVANT, APRES)
    assert j["ast identique"] and j["compile"] and j["diffère"] and j["faible"]
    assert not juger_fichier(AVANT, AVANT, APRES)["ast identique"] and not juger_fichier(AVANT, AVANT, APRES)["faible"]
    assert not juger_fichier("def (", AVANT, APRES)["compile"]
    assert unites_changees(AVANT, APRES) == {"compter"} and unites_changees(AVANT, AVANT) == set()
    assert "saluer" in unites_changees(AVANT, AVANT.replace("Bonjour", "Salut"))


def rejouer(outils, t: dict):
    """Le solveur guidé par le message, chaque pas lu par le pilote ; rend (env, enregistreur, tâche préparée)."""
    from reflexion.environnement import Environnement
    from pilote import code_commits
    from pilote.code_commits_demonstrations import EnregistreurCommits
    from pilote.code_texte import attributs_ordonnes
    monde, preparee = code_commits.monde_de_la_tache(outils["tk"], t)
    preparee["morceaux"] = [(p, [attributs_ordonnes(o) for o in ops]) for p, ops in preparee["morceaux"]]
    env = Environnement(monde, preparee)
    rec = EnregistreurCommits(env, preparee, outils["vocabulaire"], outils["jetons"], outils["alphabet"], outils["tok"], frozenset({"nom_du_but"}))
    code_commits.solveur_commit_demande(rec, preparee)
    return env, rec, preparee, monde


def test_le_solveur_va_a_la_fonction_par_chercher_et_chaque_pas_se_lit(outils):
    from pilote import code_commits
    env, rec, preparee, monde = rejouer(outils, tache())
    try:
        actions = [a for a, _ in rec.actions]
        assert any(a == f"chercher compter in #{monde.attache}" for a in actions), actions[:6]
        assert any(a.startswith("ouvrir_sous_tâche modifier_portée") and "partie=compter" in a for a in actions)
        exclus = [(p["action"][:80], p["exclu"]) for p in rec.pas if p["exclu"] and "op:texte" not in p["exclu"]]
        assert not exclus, exclus
        # `strict` : recopié du message (un morceau pointé, aucun jeton libre) ; `False` : une constante ou un jeton
        strict = next(p for p in rec.pas if "nom=strict" in p["action"] and p["action"].startswith("<op> créer"))
        assert strict["texte du pilote"] == strict["action"]
        rendu = env.m.render_source(monde.attache, env.v_code)
        assert code_commits.juger_fichier(rendu, AVANT, APRES)["ast identique"], rendu
        reference = code_commits.portees_de_reference(monde, preparee)
        assert reference["noms"] == ["compter"]
        endroits = code_commits.endroits_d_une_trajectoire([{"action": a, "retour": r} for a, r in rec.actions], env)
        assert set(endroits["portées visées"]) & set(reference["ids"])
    finally:
        env.fermer()


def test_un_nom_neuf_s_ecrit_par_morceaux(outils):
    """`total_vus` n'est ni dans le message ni dans le fichier : la tête texte l'écrit par jetons (et FIN), et l'action se réécrit à
    l'identique ; les décisions de texte sont comptées."""
    env, rec, preparee, monde = rejouer(outils, tache(APRES_NOM_NEUF, "compter : renommer le compteur"))
    try:
        pas = [p for p in rec.pas if "total_vus" in p["action"] and not p["exclu"]]
        assert pas, [(p["action"][:60], p["exclu"]) for p in rec.pas if "total_vus" in p["action"]]
        assert all(p["texte du pilote"] == p["action"] for p in pas)
        assert any(p["décisions de texte"] >= 3 for p in pas)          # ⟨texte⟩ puis au moins un jeton et FIN
        from pilote import code_commits
        rendu = env.m.render_source(monde.attache, env.v_code)
        assert code_commits.juger_fichier(rendu, AVANT, APRES_NOM_NEUF)["ast identique"], rendu
    finally:
        env.fermer()


def test_toute_suite_de_choix_finit_dans_le_masque(outils):
    """À chaque pas du solveur, pour chaque sorte permise, « toujours le premier candidat » et « toujours le dernier » finissent sur une
    action complète que `solveurs.dans_le_masque` accepte ; un texte libre finit (MORCEAUX_MAX)."""
    from reflexion.environnement import Environnement
    from reflexion.solveurs import dans_le_masque
    from pilote import code_commits
    from pilote.code_demande import EtatDemande
    from pilote.code_texte import ConstructeurTexte, MORCEAUX_MAX
    monde, preparee = code_commits.monde_de_la_tache(outils["tk"], tache())
    env = Environnement(monde, preparee)
    essais = []

    class Verifie:
        def __init__(self, env):
            self.env = env

        def faire(self, action):
            obs = env.observer()
            etat = EtatDemande(env, obs, outils["vocabulaire"], outils["jetons"])
            assert any(e.cle == "message" and e.texte == "strict" for e in etat.elements)
            c = ConstructeurTexte(env, etat, outils["alphabet"], outils["tok"])
            for sorte in c.sortes_permises():
                for premier in (True, False):
                    c.commencer(sorte)
                    n = 0
                    while (d := c.decision()) is not None:
                        assert d.candidats, (sorte, d.sorte)
                        c.choisir(0 if premier else len(d.candidats) - 1)
                        n += 1
                        assert n < 40 * (MORCEAUX_MAX + 2), sorte
                    texte = c.texte()
                    essais.append((texte, dans_le_masque(env, texte, obs["permis"], obs["éléments"])))
            return env.agir(action)
    try:
        code_commits.solveur_commit_demande(Verifie(env), preparee)
    finally:
        env.fermer()
    hors = [(t, r) for t, (ok, r) in essais if not ok]
    assert len(essais) > 40 and not hors, hors[:5]


def test_les_categories_de_la_couverture():
    from pilote.code_texte import classer_valeur, identifiants_du_texte, litteraux_du_texte, valeurs_neuves
    mots = {"ajouter", "strict", "compter"}
    idents, lits = identifiants_du_texte(AVANT), litteraux_du_texte(AVANT)
    assert {"compter", "mots", "LIMITE", "os"} <= idents and '"Bonjour "' in lits
    assert classer_valeur("nom", "strict", mots, idents, lits)[0] == "a1 message"
    assert classer_valeur("nom", "LIMITE", mots, idents, lits)[0] == "a1 fichier"
    assert classer_valeur("nom", "compter_strict", mots, idents, lits)[0] == "a2 composition"
    assert classer_valeur("texte", "'Bonjour '", mots, idents, lits)[0] == "a2 composition"
    assert classer_valeur("nom", "total_vus", mots, idents, lits)[0] == "b jetons"
    ops = [{"op": "créer", "type": "nom", "parties": [], "attributs": {"nom": "strict", "contexte": "paramètre"}},
           {"op": "créer_calque", "type": "fonction", "nom": "g", "parent": 1}, {"op": "renommer", "nœud": 3, "nom": "n2", "id": "$4"}]
    assert [(k, v) for k, _, v in valeurs_neuves(ops)] == [("nom", "strict"), ("nom", "g"), ("nom_neuf", "n2")]
