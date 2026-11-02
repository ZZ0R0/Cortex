"""Les tests des tuteurs du code branchés dans le pilote des commits (`pilote/code_tuteurs.py`, PLAN-REFLEXION §28), un par branchement,
sur le petit fichier des tests des commits (`test_pilote_commits.AVANT` : 14 fonctions, un import, une constante `LIMITE = 3`).

Ce qu'on vérifie :
(1) l'ordre d'un commit (G1 b, cas 18) — sur un commit fabriqué où `saluer` écrit `debut = "Bonjour "` puis `phrase = debut + nom`, les
    opérations de référence créent les lectures de `debut` et `phrase` avant leurs définitions (2 lectures) ; l'ordre du tuteur n'en a
    plus aucune, et les opérations rejouées dans cet ordre par le solveur des commits rendent le texte d'après (même arbre `ast`) ;
(2) où modifier (G3, cas 11) — le message « compter : … » met la portée `compter` en tête ; à la décision « cible » d'`ouvrir_sous_tâche
    modifier_portée`, l'ajout de l'a priori est le plus grand pour la fonction `compter`, et λ · ajout s'ajoute au score du réseau ;
(3) les tuteurs exacts de G1 comme masque — `grammaire` : le texte ` documents,` sort de la liste des valeurs d'un littéral, `'x'` reste ;
    à la place du `nom` d'une fonction, un littéral sort, un `nom` reste ; `bloc` : délier la seule instruction d'un corps n'est plus
    proposé, délier un paramètre l'est ; `lié` : un nom lu que rien ne lie sort (`inconnu_xyz`), `mots` (le paramètre de `compter`) reste ; `appels` : une
    fonction qui gagne un paramètre est vue, et sans appel dans le fichier, rien n'est à revisiter.
Les tests tournent sur l'environnement vivant de la réflexion et son module takalaya ; sautés s'il manque.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_pilote_commits as T  # noqa: E402 — le petit fichier, le module takalaya, les paquets
from test_pilote_code_graphe_corrections import TRAITS, etat, outils  # noqa: E402,F401 — la fixture `outils` (vocabulaire, jetons)

APRES_SALUER = T.AVANT.replace('''def saluer(nom):
    return "Bonjour " + nom
''', '''def saluer(nom):
    debut = "Bonjour "
    phrase = debut + nom
    return phrase
''')


class Enregistreur:
    """Le plus petit enregistreur du solveur : chaque action va à l'environnement."""

    def __init__(self, env):
        self.env = env

    def faire(self, action: str) -> str:
        return self.env.agir(action)


def test_l_ordre_du_tuteur_met_la_definition_avant_la_lecture():
    from reflexion.environnement import Environnement
    from pilote import code_commits
    from pilote.code_tuteurs import ordre_du_tuteur
    tk = T.module()
    code_commits.installer_controle_neutre()
    t = T.tache()
    t["paquet"] = dict(t["paquet"], apres=APRES_SALUER, message="saluer : la phrase en deux temps")
    monde, preparee = code_commits.monde_de_la_tache(tk, t)
    morceaux, bilan = ordre_du_tuteur(monde, preparee, T.AVANT)
    assert bilan["noms neufs"] == 2 and bilan["lus avant d'être définis (origine)"] == 2
    assert bilan["lus avant d'être définis (proposé)"] == 0 and not bilan["cycle"] and bilan["déplacées"] > 0
    ops = [o for _, suite in morceaux for o in suite]
    # chaque lecture de `debut` / `phrase` est créée après une définition du même nom ; les `$k` suivent l'ordre de création
    vus = set()
    for o in ops:
        a = o.get("attributs") or {}
        if o["op"] == "créer" and o["type"] == "nom" and a.get("nom") in ("debut", "phrase"):
            if a.get("contexte") == "écriture":
                vus.add(a["nom"])
            else:
                assert a["nom"] in vus
    crees = [o["id"] for o in ops if o["op"] in ("créer", "créer_calque", "renommer")]
    assert crees == [f"${k}" for k in range(1, len(crees) + 1)]
    # rejouées dans cet ordre par le solveur des commits, les opérations rendent le texte d'après
    preparee["morceaux"] = morceaux
    env = Environnement(monde, preparee)
    try:
        code_commits.solveur_commit_demande(Enregistreur(env), preparee)
        rendu = env.m.render_source(monde.attache, env.v_code)
    finally:
        env.fermer()
    assert ast.dump(ast.parse(rendu)) == ast.dump(ast.parse(APRES_SALUER))
    # sans la règle (5) : les `délier` / `lier` du corps de `saluer` gardent leur ordre d'origine, la définition passe toujours d'abord
    monde, preparee = code_commits.monde_de_la_tache(tk, t)
    morceaux5, bilan5 = ordre_du_tuteur(monde, preparee, T.AVANT, regle_5=False)
    assert bilan5["lus avant d'être définis (proposé)"] == 0 and not bilan5["cycle"]
    sortes = [(o["op"], o.get("rôle")) for _, suite in morceaux5 for o in suite if o["op"] in ("lier", "délier")]
    assert sortes[0] == ("délier", "corps#1")
    preparee["morceaux"] = morceaux5
    env = Environnement(monde, preparee)
    try:
        code_commits.solveur_commit_demande(Enregistreur(env), preparee)
        rendu = env.m.render_source(monde.attache, env.v_code)
    finally:
        env.fermer()
    assert ast.dump(ast.parse(rendu)) == ast.dump(ast.parse(APRES_SALUER))


def test_l_a_priori_ou_modifier_s_ajoute_au_score_du_reseau(outils):  # noqa: F811
    import numpy as np
    from pilote.code_tuteurs import ConstructeurTuteurs, PrioriOuModifier
    from test_pilote_code_graphe_corrections import environnement
    env = environnement(outils)
    try:
        fichier = env.pile[0].cible
        env.agir(f"lire #{fichier}")
        compter = next(x for r, x in env.parties(fichier) if env.nom_de(x) == "compter")
        priori = PrioriOuModifier(2.0)
        p = priori.de_la_tache(env)
        assert p["liste"][0][0].startswith("fonction:compter")           # le mot « compter » du message est le nom de la fonction
        assert p["portée"][compter] == p["liste"][0][0]
        assert env.agir(f"chercher compter in #{fichier}").startswith("ok")          # comme le solveur : la fonction devient visible
        e = etat(outils, env, TRAITS)
        c = ConstructeurTuteurs(env, e, outils["alphabet"], outils["tok"])
        c.commencer("ouvrir_sous_tâche")
        d = c.decision()
        c.choisir(next(i for i, x in enumerate(d.candidats) if x.cle == ("but", "modifier_portée")))
        d = c.decision()
        assert d.sorte == "cible"
        ajouts = priori.ajouts(c, d)
        noeuds = [x.cle[1] for x in d.candidats]
        assert compter in noeuds
        k = noeuds.index(compter)
        assert ajouts[k] == max(ajouts) > 0
        scores = np.zeros(len(d.candidats))
        nouveaux = priori.ajuster(c, d, scores)
        assert int(np.argmax(nouveaux)) == k and nouveaux[k] == pytest.approx(2.0 * ajouts[k])
        assert env.stats_tuteurs["priori : décisions jugées"] == 1
    finally:
        env.fermer()


def test_les_tuteurs_exacts_de_g1_retirent_ce_qui_ne_compile_pas(outils):  # noqa: F811
    from pilote.code_etat import Candidat, Decision
    from pilote.code_tuteurs import ConstructeurTuteurs, MasqueG1, appels_a_revisiter, fonctions_qui_gagnent_un_parametre
    from test_pilote_code_graphe_corrections import environnement
    env = environnement(outils)
    try:
        fichier = env.pile[0].cible
        env.agir(f"lire #{fichier}")
        parties = dict((env.nom_de(x), x) for _, x in env.parties(fichier) if env.type_de(x) in ("fonction", "affectation"))
        f1, compter = parties["f1"], parties["compter"]
        limite = next(x for _, x in env.parties(fichier) if env.type_de(x) == "affectation")
        litteral = next(x for r, x in env.parties(limite) if env.type_de(x) == "littéral")
        nom_de_f1 = next(x for r, x in env.parties(f1) if r == "nom")
        e = etat(outils, env, TRAITS)
        c = ConstructeurTuteurs(env, e, outils["alphabet"], outils["tok"])
        masque = MasqueG1()
        # grammaire : le texte d'un littéral copié se relit comme un littéral
        c.commencer("op:copier")
        c.choix = [c.candidat_noeud(litteral)]
        d = Decision("valeur", [Candidat(("valeur", '" documents,"'), texte='" documents,"'), Candidat(("valeur", "'x'"), texte="'x'")],
                     "attr:texte")
        assert [x.texte for x in masque.filtrer(c, d).candidats] == ["'x'"]
        # … et, morceau par morceau, rien ne suit le guillemet fermant
        from pilote.code_tuteurs import prefixe_de_constante
        assert prefixe_de_constante('"1.0.3"') and prefixe_de_constante('"baptize96') and not prefixe_de_constante("'1.0'.3")
        assert not prefixe_de_constante(",.0")
        # grammaire : à la place du nom d'une fonction, seul un `nom`
        c.commencer("op:remplacer")
        c.choix = [c.candidat_noeud(nom_de_f1)]
        un_nom = next(x for r, x in env.parties(compter) if r == "nom")
        d = Decision("nouveau", [c.candidat_noeud(litteral), c.candidat_noeud(un_nom)])
        assert [x.cle[1] for x in masque.filtrer(c, d).candidats] == [un_nom]
        # bloc : la seule instruction du corps de f1 ne se délie pas, son paramètre si
        c.commencer("op:délier")
        c.choix = [c.candidat_noeud(f1)]
        liens = [(r, x) for r, x in env.parties(f1) if r.startswith(("corps", "paramètre"))]
        d = Decision("lien", [Candidat(("lien", r, x)) for r, x in liens])
        assert [x.cle[1] for x in masque.filtrer(c, d).candidats] == ["paramètre#1"]
        # lié : un nom lu doit être lié quelque part
        c.commencer("op:créer")
        c.choix = [c.candidat_noeud(compter), Candidat(("type", "nom"))]
        c.etat_machine["valeurs"] = [("contexte", Candidat(("valeur", "lecture"), texte="lecture"))]
        d = Decision("valeur", [Candidat(("valeur", "inconnu_xyz"), texte="inconnu_xyz"), Candidat(("valeur", "mots"), texte="mots")],
                     "attr:nom")
        assert [x.texte for x in masque.filtrer(c, d).candidats] == ["mots"]
        assert env.stats_tuteurs["masque grammaire : candidats retirés"] == 2 and env.stats_tuteurs["masque bloc : décisions touchées"] == 1
        assert env.stats_tuteurs["masque lié : candidats retirés"] == 1
        # appels : `compter` gagne un paramètre (l'opération de référence) ; aucun appel dans le fichier, rien à revisiter
        env.agir(f"ouvrir_sous_tâche modifier_portée #{compter} partie=compter")
        for o in ("<op> créer $1 littéral dans=#{c} texte=False sorte=bool </op>", "<op> créer $2 nom dans=#{c} nom=strict contexte=paramètre </op>",
                  "<op> créer $3 paramètre dans=#{c} nom:$2 défaut:$1 nom=strict sorte=positionnel </op>", "<op> lier #{c} paramètre#2 $3 </op>"):
            assert env.agir(o.format(c=compter)).startswith("ok")
        assert fonctions_qui_gagnent_un_parametre(env) == [compter] and appels_a_revisiter(env) == []
    finally:
        env.fermer()
