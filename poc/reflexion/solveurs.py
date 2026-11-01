"""Les solveurs écrits à la main (PLAN-REFLEXION §6.4, §10.6) : la référence, qui produit les trajectoires de démonstration du pilote.

À quoi ça sert : comme la politique écrite du modèle d'interaction (`intellect/interaction_trajectoires.py`), chaque solveur joue une tâche
action après action dans l'environnement ; chaque pas est enregistré avec ce que le pilote verra (la fenêtre, ses éléments, le masque) et
ce qu'il devra choisir (l'action, en texte et en pointeurs). Un solveur ne lit que ce que la fenêtre lui montre ou pourrait lui montrer
par une action `lire` : les ids qu'il écrit sont ceux des éléments présents (le masque le vérifie à chaque pas : `dans_le_masque`).

Exemple réel (famille paramètre, N = 1) : `lire #f` ; `<op> créer $1 nom dans=#f nom=strict contexte=paramètre </op>` ;
`<op> créer $2 paramètre dans=#f nom:$1 nom=strict sorte=mot_clé_seul </op>` ; `<op> lier #f paramètre#2 $2 </op>` ; `essayer` ;
`appelants #f` ; `ouvrir_sous_tâche mettre_à_jour_appel #a nom=strict valeur=False` ; `lire #a` ; trois `<op> créer` (le littéral,
l'argument nommé, l'appel neuf avec ses parties recopiées et le mot-clé de plus) ; `<op> remplacer #a $5 </op>` ; `lancer_tests` ;
`essayer` ; `rendre fait` ; `lancer_tests` (à la racine : contrôle, compilation, pytest) ; `rendre fait`.

**Les erreurs injectées** (le champ `erreur` de la tâche) : le solveur fait l'erreur exprès sur `erreur_site`, lit l'échec dans le retour
de `lancer_tests`, et corrige — `rembobiner` puis refaire (faute de frappe), ou ouvrir la sous-tâche oubliée que le contrôle de la racine
nomme (appelant oublié).
"""

from __future__ import annotations

import re
import time

from code_python.convention import lire_op, valeur_en_texte
from reflexion import fenetre as F
from reflexion.environnement import SORTES_DE_NOTE, VERDICTS_DE_RENDU, Environnement, lire_copie

ID = re.compile(r"(?<![\w#$])#(\d+)")


# ═══════════════════════════════ l'enregistrement d'un pas ═══════════════════════════════

def pointer(env: Environnement, action: str, elements: list[dict]) -> dict:
    """L'action en pointeurs : chaque repère devient ⟨k⟩ (k = l'élément de la fenêtre qu'il désigne) ; le `$k` qu'une création nomme reste
    tel quel (c'est un nom neuf, pas un pointeur) ; un repère absent de la fenêtre devient ⟨?⟩ et est compté."""
    index = {e["repère"]: k for k, e in enumerate(elements)}
    neuf = None
    trouve = re.match(r"<op>\s+(créer|créer_calque|renommer|copier)\s+(\$\d+)", action)
    if trouve:
        neuf = trouve.group(2)
    pointeurs, absents = [], []
    morceaux, fin = [], 0
    for m in F.POINTEUR.finditer(action):
        rep = m.group(1)
        if rep == neuf and m.start() == trouve.start(2):
            continue
        n = env.noeud_du_repere(rep)
        k = index.get(f"#{n}") if n is not None else None
        morceaux.append(action[fin:m.start()])
        if k is None and rep.startswith("$") and rep in env.neufs:
            morceaux.append(rep)               # un nœud neuf désigné par son nom (`lire $22`, la liste `lire_neuf` du masque)
        else:
            morceaux.append(f"⟨{k}⟩" if k is not None else "⟨?⟩")
        fin = m.end()
        if k is None and not (rep.startswith("$") and rep in env.neufs):
            absents.append(rep)
        elif k is not None:
            pointeurs.append(k)
    morceaux.append(action[fin:])
    return {"gabarit": "".join(morceaux), "pointeurs": pointeurs, "absents": absents}


def dans_le_masque(env: Environnement, action: str, permis: dict, elements: list[dict]) -> tuple[bool, str]:
    """L'action est-elle dans ce que le masque permet ? Rend (oui/non, la raison du non)."""
    index = {e["repère"]: k for k, e in enumerate(elements)}

    def k_de(rep: str):
        n = env.noeud_du_repere(rep)
        return index.get(f"#{n}") if n is not None else None
    sorte = "op" if action.startswith("<op>") else action.split(None, 1)[0]
    if sorte not in permis.get("sortes", []):
        return False, f"sorte {sorte} non permise"
    mots = action.split()
    if sorte == "rendre":
        verdict = mots[1] if len(mots) > 1 else "fait"
        return (verdict in VERDICTS_DE_RENDU), f"rendre : verdict {verdict}"
    if sorte in ("essayer", "rembobiner", "lancer_tests"):
        return True, ""
    if sorte == "noter":
        if len(mots) < 3 or mots[1] not in SORTES_DE_NOTE:
            return False, "noter : sorte de note hors de la liste"
        if mots[2] == "-":
            return True, ""
        return (k_de(mots[2]) in permis["noter"]["cibles"]), "noter : cible hors du masque"
    if sorte == "lire" and len(mots) > 2:
        k = k_de(mots[1])
        if k in permis["lire_partie"]:
            return (mots[2] in permis["lire_partie"][k]), "lire : partie hors du masque"
        return (k in permis.get("lire_partie_de", [])), "lire : partie hors du masque"
    if sorte == "lire" and mots[1].startswith("$") and mots[1] in permis.get("lire_neuf", []):
        return True, ""
    if sorte == "membres":
        k = k_de(mots[1])
        if k not in permis["membres"]:
            return False, "membres : calque hors du masque"
        return (mots[2] in permis["membres"][k]), f"membres : {elements[k]['type']} ne contient pas {mots[2]}"
    if sorte in ("lire", "appelants", "lecteurs", "appelés"):
        if k_de(mots[1]) not in permis[sorte]:
            return False, f"{sorte} : {mots[1]} hors du masque"
        if "in" in mots and k_de(mots[mots.index("in") + 1]) is None:
            return False, "calque absent de la fenêtre"
        return True, ""
    if sorte == "chercher":
        return (k_de(mots[3]) in permis["chercher"]), "calque hors du masque"
    if sorte == "ouvrir_sous_tâche":
        cibles = permis["ouvrir_sous_tâche"].get(mots[1])
        if cibles is None:
            return False, f"sous-tâche {mots[1]} non permise"
        if k_de(mots[2]) not in cibles:
            return False, "cible hors du masque"
        for mot in mots[3:]:
            cle, _, valeur = mot.partition("=")
            if valeur.startswith(("#", "$")) and k_de(valeur) is None:
                return False, f"{cle} absent de la fenêtre"
        return True, ""
    g = env.grammaire
    ref = lambda x: x if isinstance(x, str) else f"#{x}"      # noqa: E731
    if mots[1] == "copier":
        o = lire_copie(action)
        k = k_de(ref(o["source"]))
        if k not in permis["copier"]:
            return False, "copier : source hors du masque"
        type_ = elements[k]["type"]
        roles = g.roles.get(type_, {})
        for mode, role, x in o["changements"]:
            base = role.partition("#")[0]
            if base not in roles:
                return False, f"copier : {type_} n'accepte pas {base}"
            if mode == "-":
                continue
            kx = k_de(ref(x))
            if kx is None:
                return False, f"copier : {x} absent de la fenêtre"
            if base in g.vers and elements[kx]["type"] not in g.vers[base]:
                return False, f"copier : {base} ne vise pas {elements[kx]['type']}"
        for cle in o["attributs"]:
            if f"attribut:{cle.partition('#')[0]}" not in roles:
                return False, f"copier : {type_} n'accepte pas l'attribut {cle}"
        return True, ""
    o = lire_op(action)
    verbe = o["op"]
    if verbe == "créer":
        k = k_de(str(o["calque"]) if isinstance(o["calque"], str) else f"#{o['calque']}")
        if k not in permis["créer"]:
            return False, "créer : calque hors du masque"
        if o["type"] not in g.contient.get(elements[k]["type"], []):
            return False, f"créer : {elements[k]['type']} ne contient pas {o['type']}"
        roles = g.roles.get(o["type"], {})
        for role, x in o["parties"]:
            base = role.partition("#")[0]
            if base not in roles:
                return False, f"créer : {o['type']} n'accepte pas {base}"
            kx = k_de(x if isinstance(x, str) else f"#{x}")
            if kx is None:
                return False, f"créer : {x} absent de la fenêtre"
            if base in g.vers and elements[kx]["type"] not in g.vers[base]:
                return False, f"créer : {base} ne vise pas {elements[kx]['type']}"
        for cle in o.get("attributs", {}):
            if f"attribut:{cle}" not in roles:
                return False, f"créer : {o['type']} n'accepte pas l'attribut {cle}"
        return True, ""
    if verbe == "créer_calque":
        if k_de(o["parent"] if isinstance(o["parent"], str) else f"#{o['parent']}") not in permis["créer_calque"]:
            return False, "créer_calque hors du masque"
        roles = g.roles.get(o["type"], {})
        for cle in o.get("attributs", {}):
            if f"attribut:{cle.partition('#')[0]}" not in roles:
                return False, f"créer_calque : {o['type']} n'accepte pas l'attribut {cle}"
        return True, ""
    if verbe == "lier":
        k = k_de(ref(o["de"]))
        if k not in permis["lier"]:
            return False, "lier : source hors du masque"
        if o["rôle"].partition("#")[0] not in g.roles.get(elements[k]["type"], {}):
            return False, f"lier : {elements[k]['type']} n'accepte pas {o['rôle']}"
        return (k_de(ref(o["vers"])) is not None), "lier : cible absente"
    if verbe == "délier":
        k = k_de(ref(o["de"]))
        return ([o["rôle"], k_de(ref(o["vers"]))] in permis["délier"].get(k, [])), "délier hors du masque"
    if verbe == "remplacer":
        k = k_de(ref(o["ancien"]))
        return (k_de(ref(o["nouveau"])) in permis["remplacer"].get(k, [])), "remplacer hors du masque"
    if verbe == "renommer":
        return (k_de(ref(o["nœud"])) in permis["renommer"]), "renommer hors du masque"
    if verbe == "attribut":
        return (k_de(ref(o["de"])) in permis["attribut"]), "attribut hors du masque"
    if verbe == "texte":
        return (k_de(ref(o["nœud"])) in permis["texte"]), "texte hors du masque"
    if verbe == "renommer_calque":
        return (k_de(ref(o["calque"])) in permis.get("renommer_calque", [])), "renommer_calque hors du masque"
    if verbe == "déplacer":
        k = k_de(ref(o["calque"]))
        return (k_de(ref(o["parent"])) in permis.get("déplacer", {}).get(k, [])), "déplacer hors du masque"
    return False, f"verbe inconnu {verbe}"


class Enregistreur:
    """Joue les actions d'un solveur et enregistre chaque pas : la fenêtre (texte, éléments, taille en caractères et en jetons), le masque,
    l'action (texte et pointeurs), si elle est dans le masque, le retour, la profondeur, et le coût de chaque morceau (µs)."""

    def __init__(self, env: Environnement, avec_fenetres: bool = True, avec_notes: bool = True):
        self.env = env
        self.pas: list[dict] = []
        self.avec_fenetres = avec_fenetres
        self.avec_notes = avec_notes          # le solveur écrit son plan en notes (`noter`, P4) ; faux : la trajectoire du jeu v2
        self.temoin = False

    def noter(self, sorte: str, cible: int | str | None, valeur: str) -> None:
        """Une note du plan du solveur (`noter`, PLAN-INTELLIGENCE §6.1), si les notes sont demandées ; la cible : un id, un `$k`, ou rien."""
        if self.avec_notes:
            rep = "-" if cible is None else (cible if isinstance(cible, str) else f"#{cible}")
            self.faire(f"noter {sorte} {rep} {valeur}")

    def faire(self, action: str) -> str:
        env = self.env
        obs = env.observer()
        dans, raison = dans_le_masque(env, action, obs["permis"], obs["éléments"])
        pointee = pointer(env, action, obs["éléments"])
        profondeur = env.cadre.profondeur
        cadre = env.cadre.nom
        tests_avant = len(env.couts_tests)
        retour = env.agir(action)
        cout = {**obs["coût"], **{k: v for k, v in env.dernier_cout.items()}}
        sorte = "op" if action.startswith("<op>") else action.split(None, 1)[0]
        pas = {"action": action, "sorte": sorte, "pointée": pointee, "dans_le_masque": dans, "raison": raison, "retour": retour,
               "profondeur": profondeur, "cadre": cadre, "caractères": obs["caractères"], "jetons": F.jetons(obs["fenêtre"]), "coût_µs": cout}
        if sorte == "lancer_tests" and len(env.couts_tests) > tests_avant:   # un `lancer_tests` refusé (borne) n'a pas de coût de tests
            pas["coût_tests_µs"] = env.couts_tests[-1]
            if (not retour.startswith("ok") and env.tache.get("erreur") and env.cadre.profondeur > 0 and not self.temoin
                    and env.lanceur_de_tests is not None):
                # une mesure, pas un pas : pytest aurait-il vu l'erreur que le contrôle de la sous-tâche a vue ?
                r = env.lanceur_de_tests(env)
                pas["pytest_témoin"] = {"ok": r["ok"], "détail": r["détail"][:200]}
                self.temoin = True
        if self.avec_fenetres:
            pas["fenêtre"] = obs["fenêtre"]
            pas["éléments"] = obs["éléments"]
            pas["permis"] = obs["permis"]
        self.pas.append(pas)
        return retour


# ═══════════════════════════════ les briques communes ═══════════════════════════════

def ops_d_un_appel_neuf(env: Environnement, appel: int, k: int, mot_cle: tuple[str, str] | None = None) -> tuple[list[str], int]:
    """Les opérations qui remplacent un appel par un appel neuf : la copie de l'appel (`copier`, ses parties et ses attributs gardés)
    avec en plus un mot-clé `nom=valeur` (un littéral, un argument nommé) au rang qui suit le dernier (lu dans la vue : la ligne
    « rangs ») ; `$k`… numérotés à partir de k. Rend (opérations, prochain k)."""
    calque = env.calque_de(appel)
    ops, changement = [], ""
    if mot_cle is not None:
        nom, valeur = mot_cle
        ops.append(f"<op> créer ${k} littéral dans=#{calque} texte={valeur} sorte=bool </op>")
        ops.append(f"<op> créer ${k + 1} argument_nommé dans=#{calque} valeur:${k} nom={valeur_en_texte(nom)} </op>")
        rang = 1 + max([int(r.partition("#")[2]) for r, _ in env.parties(appel) if r.startswith("mot_clé#")] or [0])
        changement = f" mot_clé#{rang}:${k + 1}"
        k += 2
    ops.append(f"<op> copier ${k} #{appel}{changement} </op>")
    ops.append(f"<op> remplacer #{appel} ${k} </op>")
    return ops, k + 1


def faire_toutes(rec: Enregistreur, ops: list[str]) -> bool:
    """Joue une suite d'opérations ; s'arrête au premier refus. Rend vrai si toutes ont réussi."""
    for op in ops:
        if not rec.faire(op).startswith("ok"):
            return False
    return True


def site_du_fait(env: Environnement, fait: int) -> int:
    return env.journal.partie(fait, "site")


def prochain_a_faire(env: Environnement, sauf: set[int] = frozenset()) -> int | None:
    """Le site du premier fait `à_faire` qui reste (celui que la fenêtre montre en premier), hors `sauf`."""
    restants, _ = env.a_faire_restants(env.cadre)
    for fait in restants:
        s = site_du_fait(env, fait)
        if s not in sauf:
            return s
    return None


def tester_et_corriger(rec: Enregistreur, refaire, essais: int = 2) -> bool:
    """`lancer_tests` ; en cas d'échec : `rembobiner`, `refaire()` (les opérations justes), `lancer_tests` ; au plus `essais` fois."""
    for _ in range(essais):
        if rec.faire("lancer_tests").startswith("ok"):
            return True
        if rec.env.ouvert.ecritures:
            rec.faire("rembobiner")
        if not refaire():
            return False
    return rec.faire("lancer_tests").startswith("ok")


def garder_et_rendre(rec: Enregistreur, ok: bool) -> None:
    env = rec.env
    if env.ouvert.ecritures:
        rec.faire("essayer" if ok else "rembobiner")
    rec.faire("rendre fait" if ok else "rendre échec")


# ═══════════════════════════════ paramètre ═══════════════════════════════

def solveur_parametre(rec: Enregistreur, tache: dict) -> None:
    env = rec.env
    but = tache["but"]
    f, nom, valeur = but["cible"], but["nom"], but["valeur"]
    rec.faire(f"lire #{f}")
    rec.noter("valeur_retenue", f, f"nom={nom} valeur={valeur}")
    parametres = [(r, x) for r, x in env.parties(f) if r.startswith("paramètre#")]
    rang = len(parametres) + 1
    ops = [f"<op> créer $1 nom dans=#{f} nom={nom} contexte=paramètre </op>",
           f"<op> créer $2 paramètre dans=#{f} nom:$1 nom={nom} sorte=mot_clé_seul </op>"]
    dernier = parametres[-1] if parametres else None
    if dernier is not None and env.t.attribut(dernier[1], "sorte") == "double_étoile":     # `**kwargs` reste le dernier
        r = len(parametres)
        ops += [f"<op> délier #{f} paramètre#{r} #{dernier[1]} </op>", f"<op> lier #{f} paramètre#{r} $2 </op>",
                f"<op> lier #{f} paramètre#{r + 1} #{dernier[1]} </op>"]
    else:
        ops.append(f"<op> lier #{f} paramètre#{rang} $2 </op>")
    if not faire_toutes(rec, ops):
        rec.faire("rembobiner")
        rec.faire("rendre échec")
        return
    rec.faire("essayer")
    rec.faire(f"appelants #{f}")
    rec.noter("étape", f, f"appelants={env.a_faire_restants(env.cadre)[1]}")
    oublie = tache.get("erreur_site") if tache.get("erreur") == "appelant_oublié" else None
    faute = tache.get("erreur_site") if tache.get("erreur") == "faute_de_frappe" else None
    k = 3

    def mettre_a_jour(a: int) -> None:
        nonlocal k
        rec.faire(f"ouvrir_sous_tâche mettre_à_jour_appel #{a} nom={nom} valeur={valeur}")
        rec.faire(f"lire #{a}")
        debut = k

        def juste() -> bool:
            nonlocal k
            ops, k = ops_d_un_appel_neuf(env, a, debut, (nom, valeur))
            return faire_toutes(rec, ops)
        if a == faute:                                     # l'erreur exprès : le mot-clé mal écrit
            ops, k = ops_d_un_appel_neuf(env, a, debut, (nom[:2] + nom[3] + nom[2] + nom[4:], valeur))
            ok = faire_toutes(rec, ops) and tester_et_corriger(rec, juste)
        else:
            ok = juste() and tester_et_corriger(rec, juste)
        garder_et_rendre(rec, ok)

    vus: set[int] = set()
    while (a := prochain_a_faire(env, vus | ({oublie} if oublie else set()))) is not None:
        vus.add(a)
        mettre_a_jour(a)
    ok = rec.faire("lancer_tests").startswith("ok")
    if not ok:                                             # lire l'échec : les appels que le contrôle nomme
        dernier = env.journal.rendre(env.journal.membres(env.cadre.calque, "retour")[-1])
        nommes = [int(x) for x in ID.findall(dernier.split("contrôle :", 1)[-1].split(";", 1)[0])]
        for a in nommes:
            if a in vus and a != oublie:
                continue
            vus.add(a)
            if str(a) in tache["contrôle"]["sites"]:
                rec.faire(f"lire #{a}")
                mettre_a_jour(a)
        if env.non_teste:                                  # rien n'a changé depuis l'échec : le relancer ne dirait rien de neuf
            ok = rec.faire("lancer_tests").startswith("ok")
    rec.faire("rendre fait" if ok else "rendre échec")


# ═══════════════════════════════ renommage ═══════════════════════════════

def solveur_renommage(rec: Enregistreur, tache: dict) -> None:
    env = rec.env
    but = tache["but"]
    s, ancien, nouveau = but["symbole"], but["ancien"], but["nouveau"]
    faute = tache.get("erreur_site") if tache.get("erreur") == "faute_de_frappe" else None
    etat = {"faute à faire": faute is not None, "k": 1}

    def renommer_les_occurrences() -> bool:
        """Chaque occurrence que la fenêtre montre en tête de À FAIRE, renommée l'une après l'autre (l'erreur exprès une seule fois)."""
        vus: set[int] = set()
        while (o := prochain_a_faire(env, vus)) is not None:
            vus.add(o)
            nom = nouveau
            if etat["faute à faire"] and o == faute:
                nom, etat["faute à faire"] = nouveau + "x", False
            if not rec.faire(f"<op> renommer ${etat['k']} #{o} {nom} </op>").startswith("ok"):
                return False
            etat["k"] += 1
        return True

    rec.faire(f"lire #{s}")
    rec.noter("valeur_retenue", s, f"ancien={ancien} nouveau={nouveau}")
    if tache["N"] <= 1:                                    # une seule portée : tout dans la tâche racine
        rec.faire(f"lecteurs #{s}")
        ok = renommer_les_occurrences() and tester_et_corriger(rec, renommer_les_occurrences)
        if env.ouvert.ecritures:
            rec.faire("essayer" if ok else "rembobiner")
        rec.faire("rendre fait" if ok else "rendre échec")
        return
    rec.faire(f"lecteurs #{s} portées")
    vus: set[int] = set()
    while (p := prochain_a_faire(env, vus)) is not None:
        vus.add(p)
        rec.faire(f"ouvrir_sous_tâche renommer_dans #{p} symbole=#{s} ancien={ancien} nouveau={nouveau}")
        rec.faire(f"lecteurs #{s} in #{p}")
        ok = renommer_les_occurrences() and tester_et_corriger(rec, renommer_les_occurrences)
        garder_et_rendre(rec, ok)
    ok = rec.faire("lancer_tests").startswith("ok")
    rec.faire("rendre fait" if ok else "rendre échec")


# ═══════════════════════════════ remplacement ═══════════════════════════════

def ops_d_enveloppe(env: Environnement, fichier: int, ancien: str, nouveau: str, f: int) -> list[str]:
    """La fonction `def nouveau(*args, **kwargs): return ancien(*args, **kwargs)` écrite en opérations, rangée en dernier dans le corps du
    fichier (le rang lu dans la vue du fichier : la ligne « rangs »)."""
    rang = 1 + max([int(r.partition("#")[2]) for r, _ in env.parties(fichier) if r.startswith("corps#")] or [0])
    d = f"#{fichier}"
    # `contexte` d'un `étoilé` : seulement si le schéma l'accepte (les règles d'attributs viennent du code analysé)
    contexte = " contexte=lecture" if "attribut:contexte" in env.grammaire.roles.get("étoilé", {}) else ""
    # de même `asynchrone` d'une fonction : depuis takalaya D114 un attribut sans règle est refusé (avant, il passait sans rien dire)
    asynchrone = " asynchrone=False" if "attribut:asynchrone" in env.grammaire.roles.get("fonction", {}) else ""
    return [f"<op> créer_calque $1 fonction dans={d} nom={nouveau}{asynchrone} </op>",
            f"<op> créer $2 nom dans={d} nom={nouveau} contexte=définition </op>",
            "<op> lier $1 nom $2 </op>",
            "<op> créer $3 nom dans=$1 nom=args contexte=paramètre </op>",
            "<op> créer $4 paramètre dans=$1 nom:$3 nom=args sorte=étoile </op>",
            "<op> créer $5 nom dans=$1 nom=kwargs contexte=paramètre </op>",
            "<op> créer $6 paramètre dans=$1 nom:$5 nom=kwargs sorte=double_étoile </op>",
            "<op> lier $1 paramètre#1 $4 </op>",
            "<op> lier $1 paramètre#2 $6 </op>",
            f"<op> créer $7 nom dans=$1 nom={ancien} contexte=lecture </op>",
            "<op> créer $8 nom dans=$1 nom=args contexte=lecture </op>",
            f"<op> créer $9 étoilé dans=$1 valeur:$8{contexte} </op>",
            "<op> créer $10 nom dans=$1 nom=kwargs contexte=lecture </op>",
            "<op> créer $11 argument_nommé dans=$1 valeur:$10 </op>",
            "<op> créer $12 appel dans=$1 fonction:$7 argument#1:$9 mot_clé#1:$11 </op>",
            "<op> créer $13 renvoi dans=$1 valeur:$12 </op>",
            "<op> lier $1 corps#1 $13 </op>",
            f"<op> lier {d} corps#{rang} $1 </op>"]


def ops_d_import(env: Environnement, importe: int, ancien_lie: int, nouveau: str, k: int) -> tuple[list[str], int]:
    """`from m import …, ancien` → `from m import …, ancien, nouveau` : un `nom`, un `nom_importé` (les attributs de celui d'`ancien`, le
    nom changé : sa copie), la copie de l'`import_depuis` avec le nom neuf en dernier, qui remplace l'ancien."""
    fichier = env.calque_de(importe)
    rang = 1 + max([int(r.partition("#")[2]) for r, _ in env.parties(importe) if r.startswith("importé#")] or [0])
    return [f"<op> créer ${k} nom dans=#{fichier} nom={nouveau} contexte=importation </op>",
            f"<op> copier ${k + 1} #{ancien_lie} nom:${k} nom={nouveau} lie={nouveau} </op>",
            f"<op> copier ${k + 2} #{importe} importé#{rang}:${k + 1} </op>",
            f"<op> remplacer #{importe} ${k + 2} </op>"], k + 3


def solveur_remplacement(rec: Enregistreur, tache: dict) -> None:
    env = rec.env
    but = tache["but"]
    f, ancien, nouveau = but["cible"], but["ancien"], but["nouveau"]
    faute = tache.get("erreur_site") if tache.get("erreur") == "faute_de_frappe" else None
    rec.faire(f"lire #{f}")
    rec.noter("valeur_retenue", f, f"ancien={ancien} nouveau={nouveau}")
    rec.faire(f"appelants #{f} fichiers")
    rec.noter("étape", f, f"enveloppe=1 fichiers={env.a_faire_restants(env.cadre)[1]}")
    fichier_def = env.calque_de(f)                      # la ligne « calque » de la vue de f (une fonction de premier niveau)
    rec.faire(f"ouvrir_sous_tâche créer_enveloppe #{f} ancien={ancien} nouveau={nouveau}")
    rec.faire(f"lire #{fichier_def}")
    ok = faire_toutes(rec, ops_d_enveloppe(env, fichier_def, ancien, nouveau, f)) and rec.faire("lancer_tests").startswith("ok")
    garder_et_rendre(rec, ok)
    k = 20
    vus_fichiers: set[int] = set()
    while (fichier := prochain_a_faire(env, vus_fichiers)) is not None:
        vus_fichiers.add(fichier)
        rec.faire(f"ouvrir_sous_tâche remplacer_dans_fichier #{fichier} ancien={ancien} nouveau={nouveau}")
        if fichier != fichier_def:                       # un fichier appelant autre que celui de f : importer l'enveloppe
            retour = rec.faire(f"chercher {ancien} in #{fichier}")
            lie = int(ID.findall(retour)[0])
            rec.faire(f"lire #{lie}")
            importe = env.parent(lie)[0]
            rec.faire(f"lire #{importe}")
            ops, k = ops_d_import(env, importe, lie, nouveau, k)
            if not faire_toutes(rec, ops):
                garder_et_rendre(rec, False)
                continue
            rec.faire("essayer")
        rec.faire(f"appelants #{f} in #{fichier}")
        vus: set[int] = set()
        while (a := prochain_a_faire(env, vus)) is not None:
            vus.add(a)
            rec.faire(f"ouvrir_sous_tâche remplacer_appel #{a} ancien={ancien} nouveau={nouveau}")
            rec.faire(f"lire #{a}")
            nom = next(x for r, x in env.parties(a) if r == "fonction")

            def juste(nom=nom) -> bool:
                nonlocal k
                k += 1
                return rec.faire(f"<op> renommer ${k} #{nom} {nouveau} </op>").startswith("ok")
            if a == faute:
                k += 1
                ok = rec.faire(f"<op> renommer ${k} #{nom} {nouveau}_ </op>").startswith("ok") and tester_et_corriger(rec, juste)
            else:
                ok = juste() and tester_et_corriger(rec, juste)
            garder_et_rendre(rec, ok)
        ok = rec.faire("lancer_tests").startswith("ok")
        rec.faire("rendre fait" if ok else "rendre échec")
    ok = rec.faire("lancer_tests").startswith("ok")
    rec.faire("rendre fait" if ok else "rendre échec")


# ═══════════════════════════════ commit ═══════════════════════════════

def presents(env: Environnement) -> set[str]:
    return {e["repère"] for e in env.observer()["éléments"]}


def aller_a(rec: Enregistreur, cible: int, rep: str | None = None) -> None:
    """Rendre un nœud visible en naviguant depuis la fenêtre : un nœud neuf par son nom (`lire $k`) ; un nœud de la base en remontant ses
    parents (l'index de structure) jusqu'au premier présent dans la fenêtre, puis en redescendant partie par partie
    (`lire #courant corps#3`, …) — jamais par un id que la fenêtre ne montre pas. Un nœud que la version a délié de son parent est
    montré par la ligne « déliés » de la vue du parent : on lit le parent, et il devient pointable."""
    env = rec.env
    if rep is not None and rep.startswith("$"):
        rec.faire(f"lire {rep}")
        return
    vus = presents(env)
    chaine = [(cible, None)]
    while f"#{chaine[-1][0]}" not in vus:
        haut = env.monde.parent(chaine[-1][0])
        if haut is None:
            rec.faire(f"lire #{cible}")                     # aucun chemin connu : la lecture directe (hors du masque, comptée)
            return
        chaine[-1] = (chaine[-1][0], haut[1])
        chaine.append((haut[0], None))
    chaine.reverse()                                        # du nœud présent vers la cible : (nœud, rôle de l'enfant suivant)
    for k in range(len(chaine) - 1):
        noeud, enfant = chaine[k][0], chaine[k + 1][0]
        role = next((r for r, x in env.parties(noeud) if x == enfant), None)
        if role is not None:
            rec.faire(f"lire #{noeud} {role}")
            continue
        if any(x == enfant for _, x in env.delies(noeud)):
            if env.courant != noeud:
                rec.faire(f"lire #{noeud}")
            if f"#{enfant}" in presents(env):
                if enfant == cible:
                    return
                rec.faire(f"lire #{enfant}")
                continue
        rec.faire(f"lire #{cible}")
        return


MARGE_DE_PAS = 25          # une sous-tâche de commit à 55 pas (borne 80) est rendue et rouverte avant l'opération suivante


def relancer_si_borne(rec: Enregistreur) -> None:
    """Une sous-tâche `modifier_portée` près de sa borne de 80 pas (la navigation vers les nœuds d'une opération peut en prendre 20) :
    l'essai est gardé, la sous-tâche rendue « fait », et une sous-tâche neuve est ouverte sur la même portée — au lieu d'atteindre la
    borne au milieu d'une opération (52 fichiers des 331 commits de Cortex le 1ᵉʳ novembre, après le retrait de la borne de la racine)."""
    env = rec.env
    cadre = env.cadre
    if cadre.profondeur == 0 or cadre.sorte != "modifier_portée" or cadre.pas < env.pas_max_par_tache - MARGE_DE_PAS:
        return
    cible, partie = cadre.cible, cadre.args.get("partie", "?")
    if env.ouvert.ecritures:
        rec.faire("essayer")
    rec.faire("rendre fait")
    if f"#{cible}" not in presents(env):
        aller_a(rec, cible, {x: k for k, x in env.neufs.items()}.get(cible))
    rec.faire(f"ouvrir_sous_tâche modifier_portée #{cible} partie={partie}")      # (la valeur telle que l'ouverture l'a lue)


def rendre_visibles(rec: Enregistreur, texte: str) -> None:
    """Chaque nœud qu'une opération désigne et que la fenêtre ne montre pas est rendu visible par navigation (`aller_a`) ; une navigation
    peut faire sortir un nœud déjà visible des VUS : on recommence, trois tours au plus (le calque en dernier, il est le plus souvent
    sorti)."""
    env = rec.env
    relancer_si_borne(rec)
    neuf = re.match(r"<op>\s+(créer|créer_calque|renommer|copier)\s+(\$\d+)", texte)
    reps = [r for r in dict.fromkeys(F.POINTEUR.findall(texte)) if not (neuf and r == neuf.group(2))]
    dans = re.search(r"\bdans=([#$]\d+)", texte)
    # les nœuds de la base d'abord (leur navigation passe par plusieurs nœuds, qui entrent dans les VUS), puis les neufs (`lire $k`, un
    # pas chacun), le calque d'un `créer` en dernier
    reps = sorted(reps, key=lambda r: (dans is not None and r == dans.group(1), r.startswith("$")))
    for _ in range(3):
        vus = presents(env)
        absents = [r for r in reps if (n := env.noeud_du_repere(r)) is not None and f"#{n}" not in vus]
        if not absents:
            return
        for r in absents:
            aller_a(rec, env.noeud_du_repere(r), r)


def texte_de_copie(env: Environnement, o: dict, ancien: int) -> str | None:
    """Voir `_texte_de_copie` ; rien aussi quand un `$k` que l'opération nomme n'existe plus (une opération d'avant refusée — par la
    borne de pas totale — ne l'a pas créé : `KeyError` dans le rejeu des commits de Cortex, 12 fichiers sur 331 le 1ᵉʳ novembre)."""
    try:
        return _texte_de_copie(env, o, ancien)
    except KeyError:
        return None


def _texte_de_copie(env: Environnement, o: dict, ancien: int) -> str | None:
    """Un `créer` de commit suivi de `remplacer #ancien $k` (même type, même calque) écrit en `copier $k #ancien` + les changements : par
    rôle de rang, la différence des deux listes (`difflib`, de la fin vers le début : un retrait ou une insertion ne décale pas ce qui est
    avant) ; un rôle simple changé, retiré, ajouté ; les attributs qui diffèrent. Rien si la copie ne redonne pas exactement les mêmes
    parties et attributs (vérifié sur l'extension que l'environnement en ferait) ou si un attribut de l'ancien disparaît."""
    import difflib
    from code_python.operations import base_du_role
    t = env.t
    noeud = env.executeur.executeur.noeud
    if env.type_de(ancien) != o["type"] or env.calque_de(ancien) != noeud(o["calque"]) or env.est_calque(ancien) or env.est_neuf(ancien):
        return None
    avant_simples, avant_rangs = {}, {}
    for r, x in env.parties(ancien):
        b, k = base_du_role(r)
        if k is None:
            avant_simples[r] = x
        else:
            avant_rangs.setdefault(b, []).append((k, x))
    apres_simples, apres_rangs = {}, {}
    for r, x in o["parties"]:
        b, k = base_du_role(r)
        if k is None:
            apres_simples[r] = x
        else:
            apres_rangs.setdefault(b, []).append((k, x))
    ref = lambda x: x if isinstance(x, str) else f"#{x}"      # noqa: E731
    changements = []
    for r in sorted(set(avant_simples) | set(apres_simples)):
        if r not in apres_simples:
            changements.append(f"-{r}")
        elif avant_simples.get(r) != apres_simples[r]:
            changements.append(f"{r}:{ref(apres_simples[r])}")
    for b in sorted(set(avant_rangs) | set(apres_rangs)):
        vieux = [x for _, x in sorted(avant_rangs.get(b, []))]
        neuf = [x for _, x in sorted(apres_rangs.get(b, []))]
        cles_v = [noeud(x) for x in vieux]
        cles_n = [x if isinstance(x, str) else x for x in neuf]
        for op, i1, i2, j1, j2 in reversed(difflib.SequenceMatcher(None, cles_v, cles_n, autojunk=False).get_opcodes()):
            if op == "equal":
                continue
            if op == "replace" and i2 - i1 == j2 - j1:
                changements += [f"{b}#{i1 + 1 + d}:{ref(neuf[j1 + d])}" for d in range(i2 - i1)]
                continue
            changements += [f"-{b}#{i}" for i in range(i2, i1, -1)]
            changements += [f"+{b}#{i1 + 1 + d}:{ref(neuf[j1 + d])}" for d in range(j2 - j1)]
    attributs_avant = {r: c for r, c in env.attributs_bruts(ancien)}
    attributs_apres = dict(t.parties_d_attributs(o.get("attributs") or {}))
    noms = {v: k for k, v in t.roles.items()}
    voulus = {noms.get(r, "?"): c for r, c in attributs_apres.items()}
    if set(attributs_avant) - set(voulus):
        return None
    texte_attributs = []
    for cle, valeur in (o.get("attributs") or {}).items():
        morceaux = t.parties_d_attributs({cle: valeur})
        if any(attributs_avant.get(noms.get(r)) != c for r, c in morceaux):
            texte_attributs.append(f"{cle}={valeur_en_texte(valeur)}")
    texte = " ".join([f"<op> copier {o['id']} #{ancien}", *changements, *texte_attributs]).rstrip()
    if o.get("texte") is not None:
        import json
        texte += f" texte⁼{json.dumps(o['texte'], ensure_ascii=False)}"
    texte += " </op>"
    # la vérification : l'extension de la copie redonne exactement les parties et les attributs du `créer`
    try:
        creation, bruts = env.etendre_copie(lire_copie(texte), ancien)
    except (ValueError, IndexError, KeyError):
        return None
    obtenu = sorted([(t.role(r), noeud(x)) for r, x in creation["parties"]] + [(t.role(r), c) for r, c in bruts]
                    + t.parties_d_attributs(creation["attributs"]))
    attendu = sorted([(t.role(r), noeud(x)) for r, x in o["parties"]] + t.parties_d_attributs(o.get("attributs") or {}))
    return texte if obtenu == attendu else None


def morceaux_bornes(morceaux: list, taille: int = 15) -> list:
    """Les suites d'opérations d'une même portée coupées en morceaux d'au plus `taille` opérations (une sous-tâche chacun : la borne de
    pas par sous-tâche tient)."""
    sortie = []
    for portee, ops in morceaux:
        for k in range(0, len(ops), taille):
            sortie.append((portee, ops[k:k + taille]))
    return sortie


def solveur_commit(rec: Enregistreur, tache: dict) -> None:
    """Les opérations du commit, une sous-tâche par portée (au plus 8 opérations : avec la navigation, la borne de 80 pas tient) ; avant chaque opération, chaque nœud qu'elle désigne
    et que la fenêtre ne montre pas est rendu visible par navigation (`aller_a`)."""
    from code_python.convention import ecrire_op
    env = rec.env
    fichier = tache["but"]["cible"]
    rec.faire(f"lire #{fichier}")
    remplaces = {o["nouveau"]: o["ancien"] for _, ops in tache["morceaux"] for o in ops
                 if o["op"] == "remplacer" and isinstance(o["nouveau"], str) and isinstance(o["ancien"], int)}
    for portee, ops in morceaux_bornes(tache["morceaux"], 8):
        cible = portee if isinstance(portee, int) else fichier
        partie = env.m.name(cible) if isinstance(portee, int) else f"calque neuf {portee[1:]}"
        if cible != fichier:
            aller_a(rec, cible)
        rec.faire(f"ouvrir_sous_tâche modifier_portée #{cible} partie={valeur_en_texte(partie or '?')}")
        ok = True
        for o in ops:
            texte = None
            if o["op"] == "créer" and o["id"] in remplaces:   # un nœud de la base réécrit : sa copie avec les changements
                texte = texte_de_copie(env, o, remplaces[o["id"]])
            texte = texte or ecrire_op(o)
            rendre_visibles(rec, texte)
            if not rec.faire(texte).startswith("ok"):
                ok = False
                break
        garder_et_rendre(rec, ok)
    ok = rec.faire("lancer_tests").startswith("ok")
    rec.faire("rendre fait" if ok else "rendre échec")


# ═══════════════════════════════ réparation (P4, PLAN-INTELLIGENCE §2.4 b) ═══════════════════════════════

def ops_de_correction(env: Environnement, mutation: dict, site: int, k: int = 1, juste: bool = True) -> list[str]:
    """Les opérations qui défont une mutation (`taches.mutations_de`) sur son site ; `$k`… numérotés à partir de k. `juste=False` : une
    correction fausse de la même forme (l'autre opérateur, la constante de l'autre côté, un autre nom…), pour un solveur bruité.

    Exemple (comparaison `n <= LIMITE` qui était `n < LIMITE`) : `<op> copier $1 #site opérateurs#1="<" </op>`, `<op> remplacer #site $1 </op>`."""
    sorte = mutation["sorte"]
    if sorte == "comparaison":
        valeur = mutation["ancien"] if juste else {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}[mutation["ancien"]]
        if not juste and valeur == mutation["ancien"]:
            valeur = mutation["nouveau"]
        return [f"<op> copier ${k} #{site} opérateurs#1={valeur_en_texte(valeur)} </op>", f"<op> remplacer #{site} ${k} </op>"]
    if sorte == "booléen":
        valeur = mutation["ancien"] if juste else mutation["nouveau"]
        return [f"<op> copier ${k} #{site} opérateur={valeur_en_texte(valeur)} </op>", f"<op> remplacer #{site} ${k} </op>"]
    if sorte == "constante":
        valeur = mutation["ancien"] if juste else str(2 * int(mutation["nouveau"]) - int(mutation["ancien"]) if mutation["ancien"].isdigit() else 0)
        return [f"<op> copier ${k} #{site} texte={valeur_en_texte(valeur)} </op>", f"<op> remplacer #{site} ${k} </op>"]
    if sorte == "renvoi":
        return [f"<op> renommer ${k} #{site} {mutation['ancien'] if juste else mutation['nouveau'] + '_'} </op>"]
    if sorte == "argument_supprimé":
        calque = env.calque_de(site)
        rang = mutation["rang"] if juste else mutation["rang"] + 1
        if not juste and rang > 1 + sum(1 for r, _ in env.parties(site) if r.startswith("argument#")):
            rang = 1
        return [f"<op> créer ${k} nom dans=#{calque} nom={valeur_en_texte(mutation['nom'])} contexte=lecture </op>",
                f"<op> copier ${k + 1} #{site} +argument#{rang}:${k} </op>", f"<op> remplacer #{site} ${k + 1} </op>"]
    if sorte == "condition_niée":
        if mutation["nouveau"] == "not":                    # une négation ajoutée : sa condition (recopiée) la remplace
            operande = dict(env.parties(site)).get("opérande")
            if not juste:
                return [f"<op> copier ${k} #{site} </op>", f"<op> remplacer #{site} ${k} </op>"]
            return [f"<op> copier ${k} #{operande} </op>", f"<op> remplacer #{site} ${k} </op>"]
        calque = env.calque_de(site)                        # une négation retirée : une négation neuve de la condition recopiée
        if not juste:
            return [f"<op> copier ${k} #{site} </op>", f"<op> remplacer #{site} ${k} </op>"]
        return [f"<op> copier ${k} #{site} </op>", f"<op> créer ${k + 1} opération_unaire dans=#{calque} opérande:${k} opérateur=not </op>",
                f"<op> remplacer #{site} ${k + 1} </op>"]
    raise ValueError(f"sorte de mutation inconnue : {sorte}")


def valeur_de_note(mutation: dict) -> str:
    """La valeur retenue d'une correction, écrite en note avant d'agir : « opérateur=< », « texte=3 », « argument#1=depart »…"""
    sorte = mutation["sorte"]
    if sorte in ("comparaison", "booléen"):
        return f"opérateur={mutation['ancien']}"
    if sorte == "constante":
        return f"texte={mutation['ancien']}"
    if sorte == "renvoi":
        return f"nom={mutation['ancien']}"
    if sorte == "argument_supprimé":
        return f"argument#{mutation['rang']}={mutation['nom']}"
    return "négation=" + ("retirer" if mutation["nouveau"] == "not" else "ajouter")


def solveur_reparation(rec: Enregistreur, tache: dict, corrections: list[bool] | None = None) -> None:
    """La réparation (voir `taches.py`, « la réparation ») : `lancer_tests` (le test rouge et sa trace deviennent des faits : section
    ERREURS) ; `lire` la première erreur ; `noter hypothèse` sur la fonction ; aller au site (navigation depuis la fonction, partie par
    partie) ; `noter valeur_retenue` ; la correction ; `lancer_tests` ; `essayer` et `rendre fait` — ou `rembobiner` et l'essai suivant.

    `corrections` : la suite des essais, juste ou faux (défaut : un seul, juste) — `[False, True]` joue une correction fausse, la voit
    échouer, rembobine, puis la juste."""
    env = rec.env
    f, site, mutation = tache["but"]["cible"], tache["vérité"]["site"], tache["mutation"]
    rec.faire("lancer_tests")
    erreurs = env.erreurs_du_cadre.get(env.cadre.calque, [])
    if erreurs:
        rec.faire(f"lire #{erreurs[0]}")                    # lire l'erreur : sa vue montre le point d'échec, les cadres, les locales
    rec.noter("hypothèse", f, f"fonction_fautive={env.nom_de(f)}")
    k, ok = 1, False
    for juste in (corrections or [True]):
        aller_a(rec, site)
        if juste:                                           # (un essai faux du solveur bruité n'écrit pas de note)
            rec.noter("valeur_retenue", site, valeur_de_note(mutation))
        ops = ops_de_correction(env, mutation, site, k, juste)
        k += 3
        if faire_toutes(rec, ops) and rec.faire("lancer_tests").startswith("ok"):
            rec.faire("essayer")
            ok = True
            break
        if env.ouvert.ecritures:
            rec.faire("rembobiner")
    rec.faire("rendre fait" if ok else "rendre échec")


def joueur_de_correction(tache: dict, juste: bool = True, avec_fenetres: bool = False):
    """Un joueur pour `environnement.essais` (le solveur bruité du test) : dans l'essai qu'on lui donne, il va au site de la mutation et
    écrit la correction juste ou une fausse (`ops_de_correction`), sans lancer les tests (`essais` les lance). Sa trajectoire est gardée
    sur l'essai (`essai.enregistreur.pas`)."""
    def jouer(essai: Environnement) -> None:
        rec = Enregistreur(essai, avec_fenetres)
        essai.enregistreur = rec
        site = tache["vérité"]["site"]
        aller_a(rec, site)
        faire_toutes(rec, ops_de_correction(essai, tache["mutation"], site, 1, juste))
    return jouer


SOLVEURS = {"paramètre": solveur_parametre, "renommage": solveur_renommage, "remplacement": solveur_remplacement, "commit": solveur_commit,
            "réparation": solveur_reparation}


def solveur(famille: str):
    """Le solveur d'une famille (celles du §10 ici, celles de la recherche dans `recherche.py`)."""
    if famille in SOLVEURS:
        return SOLVEURS[famille]
    from reflexion.recherche import SOLVEURS_DE_RECHERCHE
    return SOLVEURS_DE_RECHERCHE[famille]


def resoudre(env: Environnement, tache: dict, avec_fenetres: bool = True, avec_notes: bool = True) -> dict:
    """Joue le solveur de la famille de la tâche ; rend la trajectoire (les pas) et son bilan. `avec_notes` : le solveur écrit son plan
    en notes (P4) ; faux redonne les trajectoires du jeu v2."""
    rec = Enregistreur(env, avec_fenetres, avec_notes)
    debut = time.perf_counter()
    try:
        solveur(tache["famille"])(rec, tache)
        erreur = None
    except Exception as e:  # noqa: BLE001 — un défaut du solveur ou de l'environnement est un résultat, compté
        erreur = f"{type(e).__name__}: {str(e)[:300]}"
    return {"pas": rec.pas, "verdict": env.verdict, "fini": env.fini, "exception": erreur, "secondes": round(time.perf_counter() - debut, 2)}
