"""Les tâches de la réflexion récursive (PLAN-REFLEXION §6.4, §10.6) : fabriquées sur le code réel de `poc/` (l'instantané), et tirées des
commits rejoués en opérations.

À quoi ça sert : chaque tâche est un but (un fait du calque `tâche:N`) avec ce qu'il faut pour le vérifier (le contrôle, les fichiers de
test à lancer) ; un solveur écrit à la main la résout et sa trajectoire devient une démonstration. Les quatre familles, avec un cas réel :

- **paramètre** : « ajouter le paramètre `strict` (mot-clé seul, sans défaut) à `ordinal_d_appel` et passer `strict=False` à chacun de
  ses N appelants » ; N de 1 à 30, pris tel qu'il est sur les fonctions de `poc/` ; une sous-tâche par appelant. Une fonction entre si
  chaque mention de son nom dans tout `poc/` est sa définition, un de ses N appels, ou un import (aucune référence sans appel qu'un
  paramètre sans défaut casserait), si elle n'a pas de décorateur, et si le nom du paramètre n'apparaît dans aucun fichier touché ;
- **renommage** : « renommer `n` en `n_r` partout où il est lu ou écrit » — une variable locale d'une fonction (une seule portée), ou une
  variable du module lue dans plusieurs fonctions du même fichier (une sous-tâche par portée) ;
- **remplacement** : « remplacer chaque appel de `f` par un appel de son enveloppe `f_enveloppe` » — une sous-tâche crée l'enveloppe à la
  fin du fichier de `f`, une par fichier appelant (qui importe `f_enveloppe` à côté de `f` s'il le faut), et dans chacune une par appel
  (profondeur 2) ;
- **commit** : « appliquer à `poc/cortex/extraction.py` le commit « Phase 3 : … » » : les opérations que `differences.rejouer` a
  calculées, découpées en sous-tâches par portée (la fonction ou la classe de premier niveau que l'opération touche, suite contiguë).

Et les **erreurs injectées** (une variante de la même tâche ; le solveur fait l'erreur exprès, lit l'échec, corrige) : `faute_de_frappe`
(le mot-clé `stirct` au lieu de `strict` dans une sous-tâche, ou un nom d'occurrence mal écrit, ou l'enveloppe mal nommée : le contrôle
de la sous-tâche échoue, le solveur rembobine et refait) ; `appelant_oublié` (une sous-tâche sautée : le contrôle de la racine nomme
l'appel oublié, le solveur ouvre la sous-tâche manquante).

Le partage train / dev / test se fait par FICHIER (le fichier de la fonction visée, ou du fichier du commit) : un fichier et toutes ses
fonctions sont d'un seul côté. Le hachage est stable (sha256 du chemin).
"""

from __future__ import annotations

import ast
import hashlib
import json
from collections import Counter, defaultdict

from reflexion.controles import appels_nommes, identifiants, ordinal_d_appel
from reflexion.monde import Monde

NOMS_DE_PARAMETRE = ("strict", "verbeux", "mode_strict", "drapeau_reflexion")
N_MAX = 30
DUREE_MAX_D_UN_TEST = 15.0          # un fichier de test plus lent n'est pas lancé par `lancer_tests` (secondes, seul sur l'instantané)
# les fichiers qui entraînent un réseau : jamais lancés, quelle que soit la durée mesurée (elle dépend de la charge de la machine et du
# module takalaya : 98 s pour `test_marcheur.py` + `test_politique.py` sous charge, moins de 15 s mesurés machine plus libre)
FICHIERS_LENTS = ("tests/test_interaction_modele.py", "tests/test_lecteur.py", "tests/test_marcheur.py", "tests/test_pilote_modele.py",
                  "tests/test_politique.py")


def partage(chemin: str) -> str:
    """Le côté d'un fichier : test (1/10), dev (1/10), train (8/10), par le sha256 de son chemin."""
    k = int(hashlib.sha256(chemin.encode("utf-8")).hexdigest()[:8], 16) % 10
    return "test" if k == 0 else "dev" if k == 1 else "train"


def tirage(cle: str, modulo: int) -> int:
    """Un entier stable tiré d'une clé (sha256) : les variantes à erreur et les échantillons ne dépendent d'aucun hasard."""
    return int(hashlib.sha256(cle.encode("utf-8")).hexdigest()[:8], 16) % modulo


def module_du_chemin(chemin: str) -> str:
    """« poc/ingestion/dates.py » → « ingestion.dates » (la racine des modules est `poc`)."""
    return chemin.removeprefix("poc/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")


class Index:
    """Ce que la fabrication lit plusieurs fois sur le monde : les textes d'origine, les identifiants de chaque fichier et leurs comptes,
    les nœuds par type, les fichiers de test qui importent chaque module."""

    def __init__(self, monde: Monde):
        self.monde = monde
        t, m = monde.t, monde.m
        self.textes = {chemin: m.source(f) for chemin, f in monde.fichiers.items()}
        self.jetons = {chemin: identifiants(texte) for chemin, texte in self.textes.items()}
        self.compte_par_fichier = {chemin: Counter(n for _, n in j) for chemin, j in self.jetons.items()}
        self.compte = Counter()
        for c in self.compte_par_fichier.values():
            self.compte.update(c)
        self.par_type: dict[str, list[int]] = defaultdict(list)
        for chemin, f in sorted(monde.fichiers.items()):
            for n in sorted(t.noeuds_du_fichier[f]):
                self.par_type[t.type_de(n)].append(n)
        self.imports_par_nom = Counter(t.attribut(n, "nom") for n in self.par_type["nom_importé"])
        symboles = set()                    # les symboles n'ont pas d'étendue : on les trouve par les renvois de leurs occurrences
        for n in self.par_type["nom"]:
            for symbole, compte in m.links_in_family(n, t.stats, t.role("référence")):
                if compte > 0:
                    symboles.add(symbole)
        for symbole in sorted(symboles):
            type_ = t.type_de(symbole)
            if type_ in ("variable",):
                self.par_type[type_].append(symbole)
        self.tests = sorted(c for c in self.textes if c.startswith("poc/tests/") and c.endswith(".py"))
        self.durees: dict[str, float] | None = None     # fichier de test (« tests/test_x.py ») → secondes, seul (`durees_des_tests`)

    def tests_qui_importent(self, chemin: str) -> list[str]:
        module = module_du_chemin(chemin)
        paquet, _, feuille = module.rpartition(".")
        motifs = [f"import {module}", f"from {module} import"] + ([f"from {paquet} import {feuille}"] if paquet else [])
        return [c for c in self.tests if any(m in self.textes[c] for m in motifs)]

    def cibles_pytest(self, touches: list[str], maximum: int = 3) -> list[str]:
        """Les fichiers de test à lancer : ceux que la tâche touche, puis ceux qui importent un module touché (les plus petits d'abord),
        au plus `maximum` ; chemins relatifs à `poc/` (« tests/test_dates.py »)."""
        rapide = lambda c: self.durees is None or self.durees.get(c.removeprefix("poc/"), 10 ** 9) <= DUREE_MAX_D_UN_TEST  # noqa: E731
        cibles = [c for c in touches if c in self.tests and rapide(c)]
        autres = sorted({c for chemin in touches for c in self.tests_qui_importent(chemin) if rapide(c)} - set(cibles),
                        key=lambda c: (self.durees.get(c.removeprefix("poc/"), 0) if self.durees else len(self.textes[c]), c))
        cibles = (cibles + autres)[:max(maximum, len(cibles))]
        return [c.removeprefix("poc/") for c in sorted(cibles)]


def chemin_de_fichier(monde: Monde, noeud: int) -> str:
    return monde.chemin_du_fichier(monde.t.calque_fichier(noeud))


def sites_d_appel(index: Index, sites: list[int], noms: set[str]) -> tuple[dict, dict] | None:
    """Pour chaque site : (chemin, rang parmi les appels nommés ainsi dans son fichier d'origine) ; et le nombre de ces appels par fichier.
    Rien si un site ne se retrouve pas dans le texte (un appel que l'analyseur situe autrement que `ast`)."""
    monde = index.monde
    rangs, par_fichier = {}, {}
    for a in sites:
        chemin = chemin_de_fichier(monde, a)
        texte = index.textes[chemin]
        e = monde.m.span(a)
        if e is None:
            return None
        k = ordinal_d_appel(texte, e[1], noms)
        if k is None:
            return None
        rangs[str(a)] = [chemin, k]
        if chemin not in par_fichier:
            par_fichier[chemin] = len(appels_nommes(ast.parse(texte), noms))
    return rangs, par_fichier


def rang_de_definition(index: Index, f: int) -> tuple[str, int] | None:
    """(chemin, rang de `def nom` parmi les définitions de ce nom dans le fichier), par la ligne de l'occurrence du nom."""
    monde = index.monde
    m, t = monde.m, monde.t
    nom = m.name(f)
    chemin = chemin_de_fichier(monde, f)
    nom_noeud = next((c for role, c in index_parties(monde, f) if role == "nom"), None)
    if nom_noeud is None:
        return None
    ligne = m.span_line(nom_noeud)
    defs = sorted([n for n in ast.walk(ast.parse(index.textes[chemin])) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and n.name == nom], key=lambda n: (n.lineno, n.col_offset))
    for k, d in enumerate(defs):
        if d.lineno == ligne:
            return chemin, k
    return None


def fonctions_eligibles(index: Index, n_min: int = 1, n_max: int = N_MAX, appel_par_nom_seulement: bool = False) -> list[tuple[int, list[int]]]:
    """Les fonctions de `poc/` dont chaque mention du nom est sa définition, un appel résolu vers elle, ou un import ; sans décorateur ;
    avec n_min à n_max appelants. Rend [(fonction, ses sites)] dans l'ordre des ids."""
    monde = index.monde
    t, m = monde.t, monde.m
    sortie = []
    for f in index.par_type["fonction"]:
        if m.is_compound(f):
            continue
        nom = m.name(f)
        if not nom or nom.startswith(("_", "test", "<")) or "@" in nom:
            continue
        if any(role.startswith("décorateur") for role, _ in index_parties(monde, f)):
            continue
        sites = sorted(m.sources_in_family(f, t.stats, t.role("appelle")))
        if not (n_min <= len(sites) <= n_max):
            continue
        if any(t.type_de(a) != "appel" for a in sites):
            continue
        if index.compte[nom] != 1 + len(sites) + index.imports_par_nom[nom]:
            continue
        if appel_par_nom_seulement:
            if any(t.type_de(m.part(a, t.role("fonction"))) != "nom" for a in sites):
                continue
        sortie.append((f, sites))
    return sortie


def index_parties(monde: Monde, n: int):
    from code_python.convention import parties_de
    return parties_de(monde.t, n)


def taches_parametre(index: Index) -> list[dict]:
    """La famille « paramètre » (voir l'en-tête), avec ses deux variantes à erreur sur un tiers des tâches chacune."""
    monde = index.monde
    m = monde.m
    taches = []
    for f, sites in fonctions_eligibles(index):
        nom = m.name(f)
        rangs = sites_d_appel(index, sites, {nom})
        definition = rang_de_definition(index, f)
        if rangs is None or definition is None:
            continue
        rangs, par_fichier = rangs
        touches = sorted({definition[0], *par_fichier})
        parametre = next((p for p in NOMS_DE_PARAMETRE if all(index.compte_par_fichier[c][p] == 0 for c in touches)), None)
        if parametre is None:
            continue
        chemin = definition[0]
        base = {"famille": "paramètre", "N": len(sites), "fichier": chemin, "fonction": nom, "split": partage(chemin),
                "but": {"sorte": "ajouter_paramètre", "cible": f, "nom": parametre, "valeur": "False"},
                "contrôle": {"fonction": nom, "fichier_def": chemin, "rang_def": definition[1], "nom": parametre, "valeur": "False",
                             "sites": rangs, "noms_d_appel": [nom], "appels_par_fichier": par_fichier},
                "touchés": touches, "cibles_pytest": index.cibles_pytest(touches)}
        cle = f"paramètre:{chemin}:{nom}"
        taches.append({**base, "id": cle, "erreur": None})
        k = tirage(cle, 3)
        if k == 1:
            taches.append({**base, "id": cle + ":faute", "erreur": "faute_de_frappe", "erreur_site": sites[tirage(cle + "s", len(sites))]})
        elif k == 2:
            taches.append({**base, "id": cle + ":oubli", "erreur": "appelant_oublié", "erreur_site": sites[tirage(cle + "s", len(sites))]})
    return taches


def taches_renommage(index: Index, locales_max: int = 400) -> list[dict]:
    """La famille « renommage » : variables locales d'une fonction (au plus `locales_max`, tirées par hachage) et variables de module lues
    dans plusieurs portées du même fichier ; un tiers avec une faute de frappe injectée."""
    from reflexion.environnement import portee_de
    monde = index.monde
    t, m = monde.t, monde.m

    class Faux:                        # `portee_de` ne lit que t et m
        pass
    faux = Faux()
    faux.t, faux.m = t, m
    candidates = []
    for s in index.par_type["variable"]:
        nom = t.attribut(s, "nom")
        if not nom or len(nom) > 30:
            continue
        calque = m.calque_parent(s)
        type_calque = t.type_de(calque)
        if type_calque not in ("fonction", "fichier"):
            continue
        occurrences = sorted(m.sources_in_family(s, t.stats, t.role("référence")), key=lambda o: (m.span(o) or (0, 0, 0))[1])
        if not (2 <= len(occurrences) <= 40) or any(m.span(o) is None for o in occurrences):
            continue
        chemin = monde.chemin_du_fichier(t.calque_fichier(s) if type_calque != "fichier" else calque)
        if chemin not in index.textes or any(chemin_de_fichier(monde, o) != chemin for o in occurrences):
            continue
        portees = {o: portee_de(faux, o) for o in occurrences}
        if type_calque == "fichier":
            if len(set(portees.values())) < 2 or index.compte[nom] != index.compte_par_fichier[chemin][nom] or index.imports_par_nom[nom]:
                continue
        nouveau = f"{nom}_r"
        if index.compte_par_fichier[chemin][nouveau]:
            continue
        jetons = index.jetons[chemin]
        debuts = {octet: k for k, (octet, _) in enumerate(jetons)}
        rangs = {}
        for o in occurrences:
            k = debuts.get(m.span(o)[1])
            if k is None or jetons[k][1] != nom:
                break
            rangs[str(o)] = k
        if len(rangs) != len(occurrences):
            continue
        candidates.append((type_calque, s, nom, nouveau, chemin, occurrences, portees, rangs))
    locales = [c for c in candidates if c[0] == "fonction"]
    locales = sorted(locales, key=lambda c: tirage(f"renommage:{c[4]}:{c[1]}", 10 ** 9))[:locales_max]
    module = [c for c in candidates if c[0] == "fichier"]
    taches = []
    for type_calque, s, nom, nouveau, chemin, occurrences, portees, rangs in sorted(locales + module, key=lambda c: c[1]):
        base = {"famille": "renommage", "N": len(set(portees.values())), "occurrences": len(occurrences), "fichier": chemin,
                "fonction": monde.m.name(m.calque_parent(s)), "split": partage(chemin), "portée": "module" if type_calque == "fichier" else "locale",
                "but": {"sorte": "renommer_symbole", "cible": s, "symbole": s, "ancien": nom, "nouveau": nouveau},
                "contrôle": {"fichier": chemin, "ancien": nom, "nouveau": nouveau, "identifiants": [n for _, n in index.jetons[chemin]],
                             "rangs": rangs, "portées": {str(o): p for o, p in portees.items()}},
                "touchés": [chemin], "cibles_pytest": index.cibles_pytest([chemin])}
        cle = f"renommage:{chemin}:{monde.m.name(m.calque_parent(s))}:{nom}"
        taches.append({**base, "id": cle, "erreur": None})
        if tirage(cle, 3) == 1:
            taches.append({**base, "id": cle + ":faute", "erreur": "faute_de_frappe", "erreur_site": occurrences[tirage(cle + "s", len(occurrences))]})
    return taches


def taches_remplacement(index: Index, n_max: int = 12) -> list[dict]:
    """La famille « remplacement » : les fonctions appelées par leur nom seul (`f(…)`), de 1 à `n_max` appels, dont chaque fichier appelant
    autre que le sien importe `f` par un `from … import f` au niveau du module ; un tiers avec une faute de frappe injectée."""
    monde = index.monde
    t, m = monde.t, monde.m
    taches = []
    for f, sites in fonctions_eligibles(index, 1, n_max, appel_par_nom_seulement=True):
        nom = m.name(f)
        if t.type_de(m.calque_parent(f)) != "fichier":      # l'enveloppe, au niveau du module, doit voir f : une fonction de premier niveau
            continue
        nouveau = f"{nom}_enveloppe"
        if index.compte[nouveau]:
            continue
        rangs = sites_d_appel(index, sites, {nom, nouveau})
        definition = rang_de_definition(index, f)
        if rangs is None or definition is None:
            continue
        rangs, par_fichier = rangs
        imports, valide = {}, True
        for chemin in par_fichier:
            if chemin == definition[0]:
                imports[chemin] = False
                continue
            fichier = monde.fichiers[chemin]
            lie = m.resolve_name(nom, fichier)
            if lie is None or t.type_de(lie) != "nom_importé" or t.attribut(lie, "alias") is not None:
                valide = False
                break
            parent = monde.parent(lie)
            if parent is None or t.type_de(parent[0]) != "import_depuis" or m.calque_parent(parent[0]) != fichier:
                valide = False
                break
            imports[chemin] = True
        if not valide:
            continue
        chemin = definition[0]
        touches = sorted({chemin, *par_fichier})
        base = {"famille": "remplacement", "N": len(sites), "fichiers_appelants": len(par_fichier), "fichier": chemin, "fonction": nom,
                "split": partage(chemin), "but": {"sorte": "remplacer_appels", "cible": f, "ancien": nom, "nouveau": nouveau},
                "contrôle": {"fichier_def": chemin, "ancien": nom, "nouveau": nouveau, "sites": rangs, "noms_d_appel": [nom, nouveau],
                             "appels_par_fichier": par_fichier, "imports": imports},
                "touchés": touches, "cibles_pytest": index.cibles_pytest(touches)}
        cle = f"remplacement:{chemin}:{nom}"
        taches.append({**base, "id": cle, "erreur": None})
        if tirage(cle, 3) == 1:
            taches.append({**base, "id": cle + ":faute", "erreur": "faute_de_frappe", "erreur_site": sites[tirage(cle + "s", len(sites))]})
    return taches


# ═══════════════════════════════ les commits ═══════════════════════════════

# le nœud qui situe chaque opération ; `renommer_calque` (takalaya D123, `code_python/differences.py`) : le calque renommé — une fonction
# renommée par un commit est dans la sous-tâche de sa propre portée, avec ce que le commit réécrit dedans
# `déplacer` (takalaya D108, ajouté le 1ᵉʳ novembre 2026 : son absence levait `KeyError: 'déplacer'` et excluait 7 fichiers de Cortex et
# 10 de CommitPackFT du protocole des commits) : le calque déplacé, dans la portée où il était
CLES_DE_PORTEE = {"créer": "calque", "créer_calque": "parent", "lier": "de", "délier": "de", "remplacer": "ancien", "renommer": "nœud",
                  "attribut": "de", "texte": "nœud", "renommer_calque": "calque", "déplacer": "calque"}


def portees_des_operations(monde: Monde, fichier: int, ops: list[dict]) -> list[object]:
    """La portée de chaque opération : la fonction ou la classe de premier niveau (sous le fichier) qui contient le nœud qu'elle touche, le
    fichier pour une opération au niveau du module, le `$k` d'un calque de premier niveau créé par le commit."""
    m = monde.m
    neuves: dict[str, object] = {}
    sortie = []
    for o in ops:
        x = o[CLES_DE_PORTEE[o["op"]]]
        if isinstance(x, str):
            portee = neuves.get(x, fichier)
        else:
            portee = fichier
            chemin = m.calque_path(x)
            if fichier in chemin:
                k = chemin.index(fichier)
                if k >= 1:
                    dessous = chemin[k - 1]
                    portee = dessous if (dessous != x or not m.is_compound(x)) and monde.t.type_de(dessous) in ("fonction", "classe") else fichier
        if o["op"] == "créer_calque" and portee == fichier:
            portee = o["id"]
        if o["op"] in ("créer", "créer_calque", "renommer"):
            neuves[o["id"]] = portee
        sortie.append(portee)
    return sortie


def decouper(ops: list[dict], portees: list[object]) -> list[tuple[object, list[dict]]]:
    """Les suites contiguës d'opérations de même portée : une sous-tâche chacune (l'ordre des opérations n'est jamais changé : un `$k` est
    toujours créé avant d'être lu)."""
    morceaux: list[tuple[object, list[dict]]] = []
    for o, p in zip(ops, portees):
        if morceaux and morceaux[-1][0] == p:
            morceaux[-1][1].append(o)
        else:
            morceaux.append((p, [o]))
    return morceaux


def paquets_de_commits(chemin_jeu, ops_max: int = 150) -> list[dict]:
    """Les fichiers modifiés (statut M) des commits du jeu git qui ont des tests, avec leurs deux textes, leur message et la commande de
    leurs tests ; ceux dont le rejeu tient en `ops_max` opérations (le jeu `operations_git.jsonl` donne leur nombre)."""
    from code_python.jeu_operations import JEUX, paquets_git
    tailles = {}
    for ligne in (JEUX / "operations_git.jsonl").open(encoding="utf-8"):
        d = json.loads(ligne)
        tailles[(d["sha"], d["chemin"])] = len(d.get("operations", []))
    tests = {}
    for ligne in open(chemin_jeu, encoding="utf-8"):
        c = json.loads(ligne)
        if c.get("tests"):
            tests[c["sha"]] = [x for test in c["tests"] for x in test["commande"].split("pytest -q ", 1)[1].split()]
    paquets = []
    for p in paquets_git(chemin_jeu):
        if p["sha"] not in tests or not (0 < tailles.get((p["sha"], p["chemin"]), 10 ** 9) <= ops_max):
            continue
        paquets.append({**p, "cibles_pytest": tests[p["sha"]]})
    return paquets


def tache_de_commit(tk, paquet: dict) -> tuple[Monde, dict] | None:
    """Un fichier modifié d'un commit qui a des tests → (son monde, sa tâche) : la base du fichier d'avant, les opérations rejouées
    (`differences.rejouer`), découpées par portée ; le contrôle (le texte d'après) ; les tests du commit. Rien si le rejeu n'atteint pas
    le texte d'après."""
    from reflexion.monde import monde_d_un_fichier_de_commit
    monde, modification = monde_d_un_fichier_de_commit(tk, paquet)
    if modification.niveau not in ("règles", "textes des nœuds neufs", "mise en forme"):
        return None
    fichier = monde.attache
    ops = [{k: v for k, v in o.items() if not k.startswith("_")} for o in modification.ops]
    morceaux = decouper(ops, portees_des_operations(monde, fichier, ops))
    chemin = paquet["chemin"]
    tache = {"id": f"commit:{paquet['sha'][:7]}:{chemin}", "famille": "commit", "N": len(morceaux), "operations": len(ops),
             "fichier": chemin, "split": partage(chemin), "sha": paquet["sha"], "niveau": modification.niveau, "erreur": None,
             "but": {"sorte": "appliquer_commit", "cible": fichier, "message": paquet["message"]},
             "contrôle": {"chemin": chemin, "après": paquet["apres"]}, "morceaux": morceaux, "textes_permis": True,
             "touchés": [chemin], "cibles_pytest": paquet["cibles_pytest"]}
    return monde, tache


# ═══════════════════════════════ la réparation (PLAN-INTELLIGENCE §2.4 b, P4) ═══════════════════════════════
#
# À quoi ça sert : des démonstrations « un test rouge → lire l'erreur → noter une hypothèse → corriger → le test repasse », en nombre, et
# vérifiées. On prend une fonction de `poc/` qu'un test rapide atteint, on y applique UNE mutation d'une liste fermée, on garde la mutation
# si au moins un test qui passait devient rouge, et on enregistre sa trace (le greffon de `controles.tracer`). La tâche : « après une
# modification de `decale`, le test « tests/test_calc.py::test_somme » échoue : lire l'erreur et corriger la fonction ». Le solveur connaît
# la mutation inverse ; ses pas montrent la lecture de l'erreur, la note, la correction, les tests.
#
# Les six sortes de mutation, sur des cas réels (chacune prouvée : `ast.parse` du texte muté = l'arbre d'origine avec ce seul changement) :
# - `comparaison` : `if n < LIMITE:` → `if n <= LIMITE:` (aussi `>`/`>=`, `==`/`!=`) ; correction : copier la comparaison avec
#   l'opérateur d'origine (`opérateurs#1="<"`) ;
# - `booléen` : `a and b` → `a or b` ; correction : copier avec `opérateur=and` ;
# - `argument_supprimé` : `decale(depart, k * pas)` → `decale(k * pas)` quand l'argument retiré est un nom (`depart`) ; correction : créer le
#   nom, copier l'appel avec `+argument#1:$1` ;
# - `constante` : `range(3)` → `range(4)` (un entier ± 1) ; correction : copier le littéral avec `texte="3"` ;
# - `renvoi` : `return total` → `return x` (une autre variable locale ou un paramètre de la fonction) ; correction : `renommer` le nom ;
# - `condition_niée` : `if ok:` → `if not ok:` (ou `if not ok:` → `if ok:`) ; correction : la condition recopiée remplace la négation (ou
#   une négation neuve de sa copie remplace la condition).

SORTES_DE_MUTATION = ("comparaison", "booléen", "argument_supprimé", "constante", "renvoi", "condition_niée")
MUTATIONS_PAR_FONCTION = 6          # au plus 6 mutations candidates par fonction (tirées par hachage, une sorte après l'autre)
COMPARAISONS = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
TEXTE_DE_COMPARAISON = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!="}
PRIMAIRES = (ast.Name, ast.Attribute, ast.Call, ast.Subscript, ast.Compare)   # une condition que « not » nie sans parenthèses


def _octet(debuts: list[int], ligne: int, colonne: int) -> int:
    return debuts[ligne - 1] + colonne


def _noeuds_de_la_fonction(definition: ast.AST):
    """Les nœuds du corps d'une définition, sans descendre dans une fonction, une lambda ou une classe emboîtées (ce sont d'autres
    calques : la fonction modifiée que nomme le but doit être celle qui contient le site)."""
    pile = list(ast.iter_child_nodes(definition))
    while pile:
        n = pile.pop(0)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        yield n
        pile.extend(ast.iter_child_nodes(n))


def _locales(definition: ast.FunctionDef) -> list[str]:
    """Les paramètres et les noms qu'une fonction écrit (affectation simple, boucle, `with … as`), dans l'ordre, sans doublon."""
    noms = [a.arg for a in definition.args.posonlyargs + definition.args.args + definition.args.kwonlyargs]
    for n in _noeuds_de_la_fonction(definition):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            noms.append(n.id)
    return list(dict.fromkeys(noms))


def mutations_de(texte: str, definition: ast.FunctionDef, cle: str) -> list[dict]:
    """Les mutations possibles d'une fonction (voir l'en-tête) : {sorte, ligne, début (octet du site dans le texte muté), type (du site
    dans takalaya), ce que la correction doit savoir (ancien, nouveau, rang, nom…), et `preuve` : une fonction qui rend le texte muté s'il
    est prouvé, rien sinon}. La preuve relit tout le fichier deux fois : elle n'est faite que pour les mutations choisies."""
    octets = texte.encode("utf-8")
    debuts = [0] + [k + 1 for k, c in enumerate(octets) if c == 10]
    garde: dict = {}

    def original() -> str:
        if "dump" not in garde:
            garde["dump"] = ast.dump(ast.parse(texte))
        return garde["dump"]
    locales = _locales(definition)
    sortie = []

    def essayer(sorte, noeud, a, b, nouveau_texte, transformer, **plus):
        """Remplacer les octets [a, b) par `nouveau_texte` ; la preuve : l'arbre muté = l'arbre d'origine où `transformer` a fait le seul
        changement voulu."""
        def preuve() -> str | None:
            mute = (octets[:a] + nouveau_texte.encode("utf-8") + octets[b:]).decode("utf-8")
            attendu = ast.parse(texte)
            cible = next((x for x in ast.walk(attendu) if type(x) is type(noeud) and (getattr(x, "lineno", None), getattr(x, "col_offset", None),
                          getattr(x, "end_lineno", None), getattr(x, "end_col_offset", None)) == (noeud.lineno, noeud.col_offset,
                          noeud.end_lineno, noeud.end_col_offset)), None)
            if cible is None:
                return None
            try:
                arbre = ast.dump(ast.parse(mute))
                if not transformer(cible, attendu) or arbre != ast.dump(attendu) or arbre == original():
                    return None
            except (SyntaxError, ValueError):
                return None
            return mute
        sortie.append({"sorte": sorte, "ligne": noeud.lineno, "preuve": preuve, **plus})

    for n in _noeuds_de_la_fonction(definition):
        debut = _octet(debuts, n.lineno, n.col_offset) if hasattr(n, "lineno") else None
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in COMPARAISONS:
            a = _octet(debuts, n.left.end_lineno, n.left.end_col_offset)
            b = _octet(debuts, n.comparators[0].lineno, n.comparators[0].col_offset)
            trou = octets[a:b].decode("utf-8")
            ancien, nouveau = TEXTE_DE_COMPARAISON[type(n.ops[0])], TEXTE_DE_COMPARAISON[COMPARAISONS[type(n.ops[0])]]
            if trou.count(ancien) == 1 and (ancien not in ("<", ">") or trou.count(ancien + "=") == 0):
                essayer("comparaison", n, a, b, trou.replace(ancien, nouveau), lambda x, _: x.ops.__setitem__(0, COMPARAISONS[type(x.ops[0])]()) or True,
                        type="comparaison", début=debut, ancien=ancien, nouveau=nouveau)
        elif isinstance(n, ast.BoolOp) and len(n.values) == 2:
            a = _octet(debuts, n.values[0].end_lineno, n.values[0].end_col_offset)
            b = _octet(debuts, n.values[1].lineno, n.values[1].col_offset)
            trou = octets[a:b].decode("utf-8")
            ancien = "and" if isinstance(n.op, ast.And) else "or"
            nouveau = "or" if ancien == "and" else "and"
            if trou.split() == [ancien]:
                essayer("booléen", n, a, b, trou.replace(ancien, nouveau),
                        lambda x, _: setattr(x, "op", ast.Or() if isinstance(x.op, ast.And) else ast.And()) or True,
                        type="opération_booléenne", début=debut, ancien=ancien, nouveau=nouveau)
        elif isinstance(n, ast.Call) and n.args and not any(isinstance(x, ast.Starred) for x in n.args) and not any(k.arg is None for k in n.keywords):
            articles = sorted(n.args + n.keywords, key=lambda x: (x.lineno, x.col_offset))
            noms = [i for i, x in enumerate(n.args) if isinstance(x, ast.Name)]
            if noms:
                i = noms[tirage(f"{cle}:argument:{n.lineno}:{n.col_offset}", len(noms))]
                j = articles.index(n.args[i])
                x = n.args[i]
                if j < len(articles) - 1:
                    a, b = _octet(debuts, x.lineno, x.col_offset), _octet(debuts, articles[j + 1].lineno, articles[j + 1].col_offset)
                elif j > 0:
                    a, b = _octet(debuts, articles[j - 1].end_lineno, articles[j - 1].end_col_offset), _octet(debuts, x.end_lineno, x.end_col_offset)
                else:
                    a, b = _octet(debuts, x.lineno, x.col_offset), _octet(debuts, x.end_lineno, x.end_col_offset)
                essayer("argument_supprimé", n, a, b, "", lambda c, _, i=i: c.args.pop(i) is not None,
                        type="appel", début=debut, rang=i + 1, nom=x.id)
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            nouveau = n.value + 1 if n.value == 0 or tirage(f"{cle}:constante:{n.lineno}:{n.col_offset}", 2) == 0 else n.value - 1
            a, b = debut, _octet(debuts, n.end_lineno, n.end_col_offset)
            essayer("constante", n, a, b, str(nouveau), lambda c, _, v=nouveau: setattr(c, "value", v) or True,
                    type="littéral", début=debut, ancien=octets[a:b].decode("utf-8"), nouveau=str(nouveau))
        elif isinstance(n, ast.Return) and isinstance(n.value, ast.Name):
            autres = [x for x in locales if x != n.value.id]
            if autres:
                y = autres[tirage(f"{cle}:renvoi:{n.lineno}", len(autres))]
                v = n.value
                a, b = _octet(debuts, v.lineno, v.col_offset), _octet(debuts, v.end_lineno, v.end_col_offset)
                essayer("renvoi", v, a, b, y, lambda c, _, y=y: setattr(c, "id", y) or True,
                        type="nom", début=a, ancien=v.id, nouveau=y)
        if isinstance(n, (ast.If, ast.While)):
            c = n.test
            a = _octet(debuts, c.lineno, c.col_offset)
            if isinstance(c, ast.UnaryOp) and isinstance(c.op, ast.Not) and isinstance(c.operand, PRIMAIRES):
                b = _octet(debuts, c.operand.lineno, c.operand.col_offset)
                if octets[a:b].decode("utf-8").split() == ["not"]:
                    essayer("condition_niée", n, a, b, "", lambda x, _: setattr(x, "test", x.test.operand) or True,
                            type=TYPES_PYTHON.get(type(c.operand).__name__, "?"), début=a, ancien="not", nouveau="")
            elif isinstance(c, PRIMAIRES):
                essayer("condition_niée", n, a, a, "not ", lambda x, _: setattr(x, "test", ast.UnaryOp(op=ast.Not(), operand=x.test)) or True,
                        type="opération_unaire", début=a, ancien="", nouveau="not")
    return sortie


# les types de takalaya des nœuds `ast` qu'une condition peut être (le site d'une négation retirée)
TYPES_PYTHON = {"Name": "nom", "Attribute": "attribut", "Call": "appel", "Subscript": "accès_indicé", "Compare": "comparaison"}


def definition_de(texte: str, ligne: int, nom: str) -> ast.FunctionDef | None:
    """La définition `def nom` qui commence à cette ligne (celle de la fonction dans takalaya : la ligne de son nom)."""
    for n in ast.walk(ast.parse(texte)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom and n.lineno <= ligne <= (n.body[0].lineno if n.body else n.lineno):
            return n
    return None


def candidats_reparation(index: Index, graphe, par_fonction: int = MUTATIONS_PAR_FONCTION, nombre: int | None = None) -> list[dict]:
    """Les mutations candidates : pour chaque fonction hors de `tests/` qu'un test rapide atteint (le graphe d'appels de `recherche.Graphe`,
    trois crans), au plus `par_fonction` mutations, une sorte après l'autre dans l'ordre d'un hachage ; les fonctions dans l'ordre d'un
    hachage. Chacune avec son texte muté (prouvé) et les fichiers de test qui atteignent la fonction (3 au plus, les plus rapides)."""
    monde = index.monde
    m = monde.m
    sortie = []
    for f in sorted(graphe.par_fonction, key=lambda f: tirage(f"réparation:{chemin_de_fichier(monde, f)}:{m.name(f)}:{f}", 10 ** 9)):
        if nombre is not None and len(sortie) >= nombre:
            break
        chemin = chemin_de_fichier(monde, f)
        nom = m.name(f)
        nom_noeud = next((c for role, c in index_parties(monde, f) if role == "nom"), None)
        if not nom or nom_noeud is None or m.is_compound(f):
            continue
        texte = index.textes[chemin]
        definition = definition_de(texte, m.span_line(nom_noeud), nom)
        if definition is None:
            continue
        qualifie = monde.repondeur.qualifie(f)
        cle = f"réparation:{chemin}:{qualifie}"
        par_sorte: dict[str, list[dict]] = {}
        for x in mutations_de(texte, definition, cle):
            par_sorte.setdefault(x["sorte"], []).append(x)
        for liste in par_sorte.values():
            liste.sort(key=lambda x: tirage(f"{cle}:{x['sorte']}:{x['ligne']}:{x['début']}", 10 ** 9))
        choisies = []
        while len(choisies) < par_fonction and any(par_sorte.values()):
            for sorte in SORTES_DE_MUTATION:
                while par_sorte.get(sorte) and len(choisies) < par_fonction:
                    x = par_sorte[sorte].pop(0)
                    x["texte"] = x.pop("preuve")()
                    if x["texte"] is not None:              # prouvée : gardée ; sinon la suivante de la même sorte
                        choisies.append(x)
                        break
        tests = graphe.par_fonction[f]
        fichiers = sorted({graphe.fichier_de_test[x] for x in tests}, key=lambda c: (index.durees.get(c.removeprefix("poc/"), 0), c))[:3]
        for x in choisies:
            texte_mute = x.pop("texte")
            sortie.append({
                "id": f"réparation:{chemin}:{qualifie}:{x['ligne']}:{x['sorte']}:{x['début']}", "famille": "réparation", "fichier": chemin,
                "fonction": qualifie, "split": partage(chemin), "erreur": None, "mutation": x, "textes_modifiés": {chemin: texte_mute},
                "cibles_pytest": [c.removeprefix("poc/") for c in fichiers], "touchés": [chemin],
                "atteignants": {monde.repondeur.qualifie(t) + "@" + graphe.fichier_de_test[t]: cran for t, cran in tests.items()}})
    return sortie


def tache_de_reparation(candidat: dict, tuee: dict, fichiers: dict) -> dict:
    """La tâche d'une mutation que les tests voient : le but nomme le premier test cassé (le plus proche de la fonction par le graphe
    d'appels, à défaut le premier par le nom) ; le contrôle : les tests cassés repassent, aucun autre ne casse."""
    from reflexion.controles import identifiant_pytest
    nommes = []
    for nom in tuee["cassés"]:
        identifiant = identifiant_pytest(nom, fichiers)
        chemin = "poc/" + identifiant.split("::")[0]
        qualifie = ".".join(identifiant.split("::")[1:]).split("[", 1)[0]
        nommes.append((candidat["atteignants"].get(f"{qualifie}@{chemin}", 9), nom, identifiant))
    cran, _, identifiant = min(nommes)
    tache = {k: v for k, v in candidat.items() if k != "atteignants"}
    return {**tache, "N": cran, "but": {"sorte": "réparer", "nom": identifiant},
            "contrôle": {"cassés": tuee["cassés"], "identifiants": [identifiant_pytest(n, fichiers) for n in tuee["cassés"]]},
            "trace": tuee.get("trace", []), "ligne fautive dans la trace": tuee.get("ligne fautive dans la trace")}


def preparer_reparation(monde: Monde, tache: dict) -> dict:
    """La tâche dans son monde muté : la cible du but (la fonction modifiée), la vérité (le nœud muté) en ids de ce monde."""
    t, m = monde.t, monde.m
    fichier = monde.fichiers[tache["fichier"]]
    x = tache["mutation"]
    site = next((n for n in sorted(t.noeuds_du_fichier[fichier]) if t.type_de(n) == x["type"] and (m.span(n) or (0, -1, 0))[1] == x["début"]),
                None)
    if site is None:
        raise ValueError(f"site muté introuvable : {x['type']} à l'octet {x['début']}")
    fonction = monde.repondeur.calque(tache["fichier"], tache["fonction"])
    return {**tache, "but": {**tache["but"], "cible": fonction}, "vérité": {"fonction": fonction, "site": site}}
