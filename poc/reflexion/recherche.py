"""Les tâches de recherche de la réflexion récursive (PLAN-REFLEXION §11) : le but ne dit ni où agir ni quoi écrire ; le solveur de
démonstration CHERCHE — il lit, essaie, rembobine — et ses impasses font partie de la trajectoire.

À quoi ça sert : les familles du §10 (paramètre, renommage, remplacement, commit) ont des solveurs qui connaissent la réponse d'avance (le
site à changer, les opérations du commit) ; le pilote qui les imite n'apprend pas à chercher. Ici, trois familles, chacune avec un cas réel :

- **faute** (but `corriger_test`) : une faute est injectée dans une fonction de `poc/` tirée par hachage — un opérateur inversé par le
  tableau `INVERSES` (`<` ↔ `<=`, `+` ↔ `-`, `and` ↔ `or`, `True` ↔ `False`…) — et la tâche ne garde que les fautes qu'un test rapide voit.
  Le but : « le test « tests/test_dates.py::test_est_date » échoue : trouver la fonction fautive (hors de tests/) et la corriger ». Le
  solveur lance les tests (lire l'échec, la trace), parcourt en largeur les fonctions que le test appelle (`appelés`, profondeur 3, au plus
  `EXAMENS_MAX` fonctions examinées), et dans chacune essaie d'inverser chaque opérateur, l'un après l'autre (une sous-sous-tâche par
  essai : copier, remplacer, lancer le test, garder ou rembobiner) ;
- **nom mort** (but `retirer_si_mort`) : « « tirer_cas » ne serait lu nulle part : vérifier ses lecteurs ; s'il est mort, le retirer avec
  ses imports ». La vérité est connue de la fabrique (mort, lu, écrit ailleurs, appelé) mais pas du solveur : il lit chaque lecteur (une
  sous-tâche `vérifier_lecteur` par site, rendue `lu` ou `non_lu` ; un import se vérifie par ses propres lecteurs, un cran plus bas),
  retire le nom (et ses imports inutilisés) s'il n'a aucun lecteur, lance les tests, et rembobine si un test ou le contrôle (le nom est
  encore écrit ailleurs : `module.nom`) le contredit ;
- **ordre** (but `corriger_ordre`) : dans une fonction dont chaque appelant nomme ses arguments comme les paramètres (`f(texte, chemin)`
  pour `def f(texte, chemin)`), deux appelants tirés par hachage reçoivent les deux arguments échangés. Le solveur lit la définition (la
  place des deux paramètres), puis chaque appelant (une sous-tâche `vérifier_appel` par appel), et n'échange que ceux dont les noms disent
  l'inversion.

La faute et l'ordre modifient le texte de la base (`monde.monde_modifie`) : comme dans un dépôt réel, la vue, le texte court et le rendu
montrent le code fautif, et la version du code part de là. Tout est déterministe : les tirages par sha256, les parcours dans l'ordre du
texte ou des ids, pytest gardé par empreinte des textes.
"""

from __future__ import annotations

import ast
import re

from code_python.convention import valeur_en_texte
from reflexion.controles import appels_nommes, identifiant_pytest, identifiants, ordinal_d_appel
from reflexion.environnement import graphe_du_fichier
from reflexion.taches import Index, chemin_de_fichier, index_parties, partage, tirage

# une faute = l'inverse d'un opérateur (une involution : l'inverse de l'inverse est l'opérateur) ; la correction essaie l'inverse
INVERSES = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "==", "is": "is not", "is not": "is", "in": "not in",
            "not in": "in", "+": "-", "-": "+", "and": "or", "or": "and", "True": "False", "False": "True"}
CLE_D_INVERSE = {"comparaison": "opérateurs#1", "opération_binaire": "opérateur", "opération_booléenne": "opérateur", "littéral": "texte"}
CLASSE_AST = {"comparaison": ast.Compare, "opération_binaire": ast.BinOp, "opération_booléenne": ast.BoolOp, "littéral": ast.Constant}
OPERATEURS_AST = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.Is: "is", ast.IsNot: "is not",
                  ast.In: "in", ast.NotIn: "not in", ast.Add: "+", ast.Sub: "-", ast.And: "and", ast.Or: "or"}
AST_DE_L_OPERATEUR = {v: k for k, v in OPERATEURS_AST.items()}
# les membres d'une fonction qu'une correction peut inverser, demandés à `membres` dans cet ordre
GENRES = (("comparaison", ""), ("opération_binaire", "opérateur=+"), ("opération_binaire", "opérateur=-"), ("opération_booléenne", ""),
          ("littéral", "sorte=bool"))
PROFONDEUR_DE_RECHERCHE = 3       # la largeur d'abord, jusqu'aux fonctions appelées à trois crans du test
EXAMENS_MAX = 8                   # au plus 8 fonctions examinées par tâche
ESSAIS_PAR_FONCTION = 25          # au plus 25 inversions essayées dans une fonction
CANDIDATS_FAUTE = 900             # les fautes candidates soumises aux tests (une par fonction)
FAUTES = 300                      # les fautes vues par un test, gardées


# ═══════════════════════════════ le graphe d'appels ═══════════════════════════════

def graphe_d_appels(monde) -> dict[int, list[int]]:
    """Pour chaque fonction, les fonctions que ses appels désignent (la règle de `Environnement.action_appelés`, la même table)."""
    graphe = {}
    for fichier in sorted(monde.fichiers.values()):
        for f, (cibles, _) in graphe_du_fichier(monde.t, monde.m, fichier).items():
            graphe[f] = cibles
    return graphe


def atteintes(graphe: dict[int, list[int]], depart: int, profondeur: int = PROFONDEUR_DE_RECHERCHE) -> dict[int, int]:
    """Les fonctions atteintes depuis `depart` en au plus `profondeur` crans d'appel, avec leur cran (la largeur d'abord)."""
    crans, front = {depart: 0}, [depart]
    for cran in range(1, profondeur + 1):
        suivant = []
        for f in front:
            for c in graphe.get(f, []):
                if c not in crans:
                    crans[c] = cran
                    suivant.append(c)
        front = suivant
    return crans


# ═══════════════════════════════ la faute ═══════════════════════════════

def inversables(monde, f: int) -> list[int]:
    """Les membres de f qu'une faute peut viser : une comparaison à un seul opérateur, une addition ou une soustraction, un `and` / `or` à
    deux opérandes, un booléen ; dans l'ordre du texte."""
    t, m = monde.t, monde.m
    sortie = []
    for n in t.noeuds_du_fichier.get(t.calque_fichier(f), ()):
        type_ = t.type_de(n)
        if type_ in CLE_D_INVERSE and m.calque_parent(n) == f:
            valeur = t.attribut(n, CLE_D_INVERSE[type_])
            if valeur not in INVERSES or m.span(n) is None:
                continue
            if type_ == "comparaison" and t.attribut(n, "opérateurs#2") is not None:
                continue
            if type_ == "opération_booléenne" and sum(1 for r, _ in index_parties(monde, n) if r.startswith("opérande#")) != 2:
                continue
            if type_ == "littéral" and t.attribut(n, "sorte") != "bool":
                continue
            sortie.append(n)
    return sorted(sortie, key=lambda n: (m.span(n)[1], n))


def octet_en_position(octets: bytes, octet: int) -> tuple[int, int]:
    ligne = octets.count(b"\n", 0, octet) + 1
    return ligne, octet - (octets.rfind(b"\n", 0, octet) + 1)


def position_en_octet(debuts: list[int], ligne: int, colonne: int) -> int:
    return debuts[ligne - 1] + colonne


def muter(texte: str, type_: str, debut: int, fin: int) -> tuple[str, str, str] | None:
    """Le texte où le nœud `type_` d'étendue [debut, fin) (octets) a son opérateur inversé : (texte muté, ancien, nouveau). Rien si le nœud
    ne se retrouve pas dans `ast`, ou si le texte muté ne redonne pas exactement l'arbre d'origine à l'opérateur près (la preuve)."""
    octets = texte.encode("utf-8")
    debuts = [0] + [k + 1 for k, c in enumerate(octets) if c == 10]
    arbre = ast.parse(texte)
    ligne, colonne = octet_en_position(octets, debut)
    ligne_fin, colonne_fin = octet_en_position(octets, fin)
    classe = CLASSE_AST[type_]
    noeud = next((n for n in ast.walk(arbre) if isinstance(n, classe) and (n.lineno, n.col_offset, n.end_lineno, n.end_col_offset)
                  == (ligne, colonne, ligne_fin, colonne_fin)), None)
    if noeud is None:
        return None
    if isinstance(noeud, ast.Constant):
        if not isinstance(noeud.value, bool):
            return None
        ancien = str(noeud.value)
        a, b = debut, fin
        noeud.value = not noeud.value
    else:
        if isinstance(noeud, ast.Compare):
            if len(noeud.ops) != 1:
                return None
            gauche, droite, op = noeud.left, noeud.comparators[0], type(noeud.ops[0])
        elif isinstance(noeud, ast.BinOp):
            gauche, droite, op = noeud.left, noeud.right, type(noeud.op)
        else:
            if len(noeud.values) != 2:
                return None
            gauche, droite, op = noeud.values[0], noeud.values[1], type(noeud.op)
        ancien = OPERATEURS_AST.get(op)
        if ancien not in INVERSES:
            return None
        a = position_en_octet(debuts, gauche.end_lineno, gauche.end_col_offset)
        b = position_en_octet(debuts, droite.lineno, droite.col_offset)
        nouveau_ast = AST_DE_L_OPERATEUR[INVERSES[ancien]]()
        if isinstance(noeud, ast.Compare):
            noeud.ops = [nouveau_ast]
        else:
            noeud.op = nouveau_ast
    nouveau = INVERSES[ancien]
    trou = octets[a:b].decode("utf-8")
    motif = {"<": r"(?<![<>=!])<(?![<>=])", "<=": r"<=", ">": r"(?<![<>=!-])>(?![<>=])", ">=": r">=", "==": r"==", "!=": r"!=",
             "is": r"\bis\b(?!\s+not\b)", "is not": r"\bis\s+not\b", "in": r"(?<!not )\bin\b", "not in": r"\bnot\s+in\b",
             "+": r"\+", "-": r"-", "and": r"\band\b", "or": r"\bor\b", "True": r"True", "False": r"False"}[ancien]
    trouves = list(re.finditer(motif, trou))
    if len(trouves) != 1:
        return None
    trou = trou[:trouves[0].start()] + nouveau + trou[trouves[0].end():]
    mute = (octets[:a] + trou.encode("utf-8") + octets[b:]).decode("utf-8")
    try:
        if ast.dump(ast.parse(mute)) != ast.dump(arbre):
            return None
    except SyntaxError:
        return None
    return mute, ancien, nouveau


class Graphe:
    """Ce que la fabrique des fautes lit une fois : le graphe d'appels, et pour chaque fonction hors de `tests/`, les fonctions de test qui
    l'atteignent (avec leur cran), parmi les fichiers de test rapides."""

    def __init__(self, index: Index):
        self.index = index
        monde = index.monde
        self.graphe = graphe_d_appels(monde)
        self.par_fonction: dict[int, dict[int, int]] = {}
        self.fichier_de_test: dict[int, str] = {}
        rapides = {f"poc/{c}" for c, d in (index.durees or {}).items() if d <= 15}
        for f in index.par_type["fonction"]:
            if monde.m.is_compound(f):
                continue
            chemin = chemin_de_fichier(monde, f)
            nom = monde.m.name(f) or ""
            if not (chemin.startswith("poc/tests/") and nom.startswith("test") and chemin in rapides):
                continue
            self.fichier_de_test[f] = chemin
            for g, cran in atteintes(self.graphe, f).items():
                if cran > 0 and not chemin_de_fichier(monde, g).startswith("poc/tests/"):
                    self.par_fonction.setdefault(g, {})[f] = cran


def candidats_faute(index: Index, graphe: Graphe, nombre: int = CANDIDATS_FAUTE) -> list[dict]:
    """Les fautes candidates (voir l'en-tête) : une par fonction atteinte par un test rapide, le site tiré par hachage parmi ses membres
    inversables ; les fonctions dans l'ordre d'un hachage, les `nombre` premières. Chacune avec son texte muté (prouvé) et les fichiers de
    test qui l'atteignent (3 au plus, les plus rapides)."""
    monde = index.monde
    t, m = monde.t, monde.m
    sortie = []
    for f in sorted(graphe.par_fonction, key=lambda f: tirage(f"faute:{chemin_de_fichier(monde, f)}:{m.name(f)}:{f}", 10 ** 9)):
        if len(sortie) >= nombre:
            break
        chemin = chemin_de_fichier(monde, f)
        sites = inversables(monde, f)
        if not sites:
            continue
        qualifie = monde.repondeur.qualifie(f)
        site = sites[tirage(f"faute:{chemin}:{qualifie}", len(sites))]
        e = m.span(site)
        mutation = muter(index.textes[chemin], t.type_de(site), e[1], e[2])
        if mutation is None:
            continue
        texte, ancien, nouveau = mutation
        tests = graphe.par_fonction[f]
        fichiers = sorted({graphe.fichier_de_test[x] for x in tests},
                          key=lambda c: (index.durees.get(c.removeprefix("poc/"), 0), c))[:3]
        sortie.append({
            "id": f"faute:{chemin}:{qualifie}:{m.span_line(site)}", "famille": "faute", "fichier": chemin, "fonction": qualifie,
            "split": partage(chemin), "erreur": None,
            "site": {"type": t.type_de(site), "début": e[1], "ligne": m.span_line(site), "ancien": ancien, "nouveau": nouveau},
            "textes_modifiés": {chemin: texte}, "cibles_pytest": [c.removeprefix("poc/") for c in fichiers],
            "atteignants": {monde.repondeur.qualifie(x) + "@" + graphe.fichier_de_test[x]: cran for x, cran in tests.items()},
            "touchés": [chemin]})
    return sortie


def tuer(candidat: dict, copie, textes_d_origine: dict[str, str]) -> dict:
    """La faute candidate soumise aux tests : pytest sur ses fichiers de test, avec le texte d'origine (la ligne de base) puis le texte
    muté ; rend les tests cassés (ceux qui réussissent sur l'original et plus sur la faute), avec leurs messages."""
    from reflexion.controles import DELAI_DE_RECHERCHE, lancer_pytest
    base = lancer_pytest(copie, {c: textes_d_origine[c] for c in candidat["textes_modifiés"]}, candidat["cibles_pytest"])
    r = lancer_pytest(copie, candidat["textes_modifiés"], candidat["cibles_pytest"], delai=DELAI_DE_RECHERCHE)
    reussis = {n for n, v in base["verdicts"].items() if v == "réussi"}
    casses = sorted(n for n, v in r["verdicts"].items() if v != "réussi" and n in reussis)
    return {"id": candidat["id"], "cassés": casses, "base": len(base["verdicts"]), "secondes": r["secondes"]}


def tache_de_faute(candidat: dict, tuee: dict, fichiers: dict) -> dict | None:
    """La tâche d'une faute que les tests voient : le test nommé par le but est le premier cassé qui atteint la fonction fautive par le
    graphe d'appels (le plus proche, puis l'ordre des noms) ; rien si aucun ne l'atteint (la faute n'est vue que par un chemin que le
    graphe ignore : une méthode sur une valeur de type inconnu)."""
    nommes = []
    for nom in tuee["cassés"]:
        identifiant = identifiant_pytest(nom, fichiers)
        chemin = "poc/" + identifiant.split("::")[0]
        qualifie = ".".join(identifiant.split("::")[1:]).split("[", 1)[0]
        cran = candidat["atteignants"].get(f"{qualifie}@{chemin}")
        if cran is not None:
            nommes.append((cran, nom, identifiant, chemin, qualifie))
    if not nommes:
        return None
    cran, nom, identifiant, chemin, qualifie = min(nommes)
    return {**candidat, "N": cran, "test": {"junit": nom, "identifiant": identifiant, "chemin": chemin, "qualifié": qualifie},
            "contrôle": {"cassés": tuee["cassés"], "identifiants": [identifiant_pytest(n, fichiers) for n in tuee["cassés"]]},
            "but": {"sorte": "corriger_test", "nom": identifiant}}


def preparer_faute(monde, tache: dict) -> dict:
    """La tâche dans son monde modifié : la cible du but (la fonction de test), la vérité (la fonction fautive, le site) en ids de ce
    monde."""
    t, m = monde.t, monde.m
    test = monde.repondeur.calque(tache["test"]["chemin"], tache["test"]["qualifié"])
    fichier = monde.fichiers[tache["fichier"]]
    site = next(n for n in sorted(t.noeuds_du_fichier[fichier]) if t.type_de(n) == tache["site"]["type"]
                and (m.span(n) or (0, -1, 0))[1] == tache["site"]["début"])
    fonction = monde.repondeur.calque(tache["fichier"], tache["fonction"])
    return {**tache, "but": {**tache["but"], "cible": test}, "vérité": {"fonction": fonction, "site": site}}


# ═══════════════════════════════ le nom mort ═══════════════════════════════

def lecteurs_d(monde, s: int) -> tuple[list[int], list[int]]:
    """(les occurrences de s autres que sa définition et ses écritures, ses imports)."""
    t, m = monde.t, monde.m
    occurrences = [o for o in m.sources_in_family(s, t.stats, t.role("référence"))
                   if t.attribut(o, "contexte") not in ("définition", "écriture")]
    return occurrences, list(m.sources_in_family(s, t.stats, t.role("importe")))


def candidats_nom_mort(index: Index, lus: int = 60, appeles_max: int = 30) -> list[dict]:
    """Les noms de module (fonctions, classes, variables) hors de `tests/`, sans homonyme dans `poc/`, que la tâche peut retirer : une
    fonction ou une classe sans décorateur ; une variable dont chaque écriture est une instruction du module à une seule cible. La vérité :
    « appelé » (des appels résolus), « lu » (un lecteur, ou un import qui a un lecteur), « mort » (le nom n'est écrit nulle part ailleurs
    que dans sa définition et ses imports), « écrit ailleurs » (aucun lecteur résolu, mais le nom est écrit ailleurs : `module.nom`).
    Gardés : tous les morts et écrits ailleurs, `lus` lus et `appeles_max` appelés tirés par hachage."""
    monde = index.monde
    t, m = monde.t, monde.m
    noms_de_symboles: dict[str, int] = {}
    for type_ in ("fonction", "classe", "variable", "paramètre"):
        for s in index.par_type[type_]:
            nom = m.name(s) if type_ in ("fonction", "classe") and not m.is_compound(s) else t.attribut(s, "nom")
            if nom:
                noms_de_symboles[nom] = noms_de_symboles.get(nom, 0) + 1
    par_verite: dict[str, list[dict]] = {}
    for type_ in ("fonction", "classe", "variable"):
        for s in index.par_type[type_]:
            if type_ != "variable" and m.is_compound(s):
                continue
            calque = m.calque_parent(s)
            if t.type_de(calque) != "fichier":
                continue
            chemin = monde.chemin_du_fichier(calque)
            if chemin.startswith("poc/tests/") or chemin not in index.textes:
                continue
            nom = m.name(s) if type_ != "variable" else t.attribut(s, "nom")
            if not nom or nom.startswith("__") or nom == "main" or noms_de_symboles.get(nom, 0) != 1:
                continue
            if type_ != "variable" and any(r.startswith("décorateur") for r, _ in index_parties(monde, s)):
                continue
            if type_ == "variable":
                ecritures = [o for o in m.sources_in_family(s, t.stats, t.role("référence")) if t.attribut(o, "contexte") == "écriture"]
                instructions = [monde.parent(monde.parent(o)[0]) if monde.parent(o) else None for o in ecritures]
                if not ecritures or any(p is None or p[0] != calque or t.type_de(monde.parent(o)[0]) not in ("affectation", "affectation_annotée")
                                        for o, p in zip(ecritures, instructions)):
                    continue
                if any(sum(1 for r, _ in index_parties(monde, monde.parent(o)[0]) if r.startswith("cible")) != 1 for o in ecritures):
                    continue
            occurrences, imports = lecteurs_d(monde, s)
            if any(monde.parent(i) is None or t.type_de(monde.parent(i)[0]) != "import_depuis"
                   or m.calque_parent(monde.parent(i)[0]) != m.calque_parent(i) for i in imports):
                continue
            imports_lus = [i for i in imports if [o for o in m.sources_in_family(i, t.stats, t.role("référence"))
                                                  if t.attribut(o, "contexte") != "importation"]]
            appels = m.sources_in_family(s, t.stats, t.role("appelle")) if type_ != "variable" else []
            propres = [o for o in occurrences if s in m.calque_path(o)]          # une fonction qui se lit elle-même (récursion)
            ecrits = (1 if type_ != "variable" else len(m.sources_in_family(s, t.stats, t.role("référence"))) - len(occurrences)) \
                + len(imports)
            if appels:
                verite = "appelé"
            elif [o for o in occurrences if o not in propres] or imports_lus:
                verite = "lu"
            elif index.compte[nom] == ecrits + len(propres):
                verite = "mort"
            else:
                verite = "écrit ailleurs"
            touches = sorted({chemin, *(chemin_de_fichier(monde, i) for i in imports)})
            occurrences_ecrites = {c: [index.textes[c].encode("utf-8").count(b"\n", 0, o) + 1 for o, n in index.jetons[c] if n == nom]
                                   for c in index.textes if index.compte_par_fichier[c][nom]}
            par_verite.setdefault(verite, []).append({
                "id": f"nom_mort:{chemin}:{nom}", "famille": "nom_mort", "fichier": chemin, "fonction": nom, "split": partage(chemin),
                "erreur": None, "N": len(occurrences) + len(imports), "sorte_de_symbole": type_, "vérité": verite,
                "but": {"sorte": "retirer_si_mort", "cible": s, "symbole": s, "nom": nom},
                "contrôle": {"nom": nom, "fichier": chemin, "occurrences": occurrences_ecrites},
                "touchés": touches, "cibles_pytest": index.cibles_pytest(touches)})
    sortie = []
    for verite, liste in sorted(par_verite.items()):
        liste = sorted(liste, key=lambda x: tirage(x["id"], 10 ** 9))
        sortie += liste[:{"lu": lus, "appelé": appeles_max}.get(verite, len(liste))]
    return sorted(sortie, key=lambda x: x["id"])


# ═══════════════════════════════ l'ordre des arguments ═══════════════════════════════

def nom_d_argument(a: ast.AST) -> str | None:
    """Le nom qu'un argument porte : `texte` → texte ; `self.texte` → texte ; rien pour une autre expression."""
    return a.id if isinstance(a, ast.Name) else a.attr if isinstance(a, ast.Attribute) else None


def va_avec(nom: str | None, parametre: str) -> bool:
    """Un argument nommé ainsi va-t-il au paramètre ? Le même nom, ou le nom du paramètre en tête ou en fin (`texte_source` → `texte`)."""
    return nom is not None and (nom == parametre or nom.endswith("_" + parametre) or nom.startswith(parametre + "_"))


def candidats_ordre(index: Index) -> list[dict]:
    """Les fonctions d'au moins 3 appelants dont, pour une paire de paramètres positionnels (la première qui convient), CHAQUE appel passe
    aux deux places des arguments qui portent les noms des deux paramètres, et pas l'inverse : l'inversion se lit. Deux appels tirés par
    hachage reçoivent les deux arguments échangés (le texte des deux arguments, prouvé par `ast`)."""
    monde = index.monde
    t, m = monde.t, monde.m
    sortie = []
    for f in index.par_type["fonction"]:
        if m.is_compound(f):
            continue
        nom = m.name(f)
        sites = sorted(m.sources_in_family(f, t.stats, t.role("appelle")))
        if len(sites) < 3 or not nom or nom.startswith("<"):
            continue
        parametres = [(t.attribut(x, "nom"), t.attribut(x, "sorte")) for r, x in index_parties(monde, f) if r.startswith("paramètre#")]
        lus = []
        for a in sites:
            e = m.span(a)
            chemin = chemin_de_fichier(monde, a)
            if e is None or chemin not in index.textes:
                break
            texte = index.textes[chemin]
            k = ordinal_d_appel(texte, e[1], {nom})
            if k is None:
                break
            appel = appels_nommes(ast.parse(texte), {nom})[k]
            if any(isinstance(x, ast.Starred) for x in appel.args):
                break
            decalage = 1 if parametres and parametres[0][0] in ("self", "cls") and isinstance(appel.func, ast.Attribute) else 0
            lus.append((a, chemin, k, appel, decalage))
        else:
            paire = None
            for i in range(len(parametres)):
                for j in range(i + 1, len(parametres)):
                    p, q = parametres[i][0], parametres[j][0]
                    if p in ("self", "cls") or parametres[i][1] not in (None, "positionnel") or parametres[j][1] not in (None, "positionnel"):
                        continue
                    if all(j - d < len(c.args) and va_avec(nom_d_argument(c.args[i - d]), p) and va_avec(nom_d_argument(c.args[j - d]), q)
                           and not va_avec(nom_d_argument(c.args[i - d]), q) and not va_avec(nom_d_argument(c.args[j - d]), p)
                           for _, _, _, c, d in lus):
                        paire = (i, j)
                        break
                if paire:
                    break
            if paire is None:
                continue
            i, j = paire
            chemin_def = chemin_de_fichier(monde, f)
            qualifie = monde.repondeur.qualifie(f)
            cle = f"ordre:{chemin_def}:{qualifie}"
            premier = tirage(cle, len(lus))
            second = (premier + 1 + tirage(cle + ":2", len(lus) - 1)) % len(lus)
            inverses = sorted({premier, second})
            textes, par_rang, appels_par_fichier = {}, {}, {}
            for x, (a, chemin, k, c, d) in enumerate(lus):
                appels_par_fichier[chemin] = len(appels_nommes(ast.parse(index.textes[chemin]), {nom}))
                par_rang[f"{chemin}:{k}"] = {"positions": [i - d, j - d], "attendus": [ast.unparse(c.args[i - d]), ast.unparse(c.args[j - d])]}
            # les deux échanges, de la fin du fichier vers le début (un échange ne décale pas ce qui est avant)
            echanges = sorted([lus[x] for x in inverses], key=lambda l: (l[1], -m.span(l[0])[1]))
            for a, chemin, k, c, d in echanges:
                texte = textes.get(chemin, index.textes[chemin])
                octets = texte.encode("utf-8")
                debuts = [0] + [n + 1 for n, o in enumerate(octets) if o == 10]
                gauche, droite = c.args[i - d], c.args[j - d]
                ga, gb = position_en_octet(debuts, gauche.lineno, gauche.col_offset), position_en_octet(debuts, gauche.end_lineno, gauche.end_col_offset)
                da, db = position_en_octet(debuts, droite.lineno, droite.col_offset), position_en_octet(debuts, droite.end_lineno, droite.end_col_offset)
                textes[chemin] = (octets[:ga] + octets[da:db] + octets[gb:da] + octets[ga:gb] + octets[db:]).decode("utf-8")
            valide = True
            for chemin, texte in textes.items():
                try:
                    appels = appels_nommes(ast.parse(texte), {nom})
                except SyntaxError:
                    valide = False
                    break
                for a, chemin_a, k, c, d in lus:
                    if chemin_a != chemin:
                        continue
                    attendus = par_rang[f"{chemin}:{k}"]["attendus"]
                    vus = [ast.unparse(appels[k].args[x]) for x in par_rang[f"{chemin}:{k}"]["positions"]]
                    if vus != (attendus[::-1] if lus.index((a, chemin_a, k, c, d)) in inverses else attendus):
                        valide = False
            if not valide:
                continue
            touches = sorted({chemin_def, *textes, *(l[1] for l in lus)})
            sortie.append({
                "id": cle, "famille": "ordre", "fichier": chemin_def, "fonction": qualifie, "split": partage(chemin_def), "erreur": None,
                "N": len(lus), "but": {"sorte": "corriger_ordre", "nom": nom, "premier": parametres[i][0], "second": parametres[j][0]},
                "textes_modifiés": textes, "inversés": [f"{lus[x][1]}:{lus[x][2]}" for x in inverses],
                "contrôle": {"noms_d_appel": [nom], "appels_par_fichier": appels_par_fichier, "par_rang": par_rang},
                "touchés": touches, "cibles_pytest": index.cibles_pytest(touches)})
    return sorted(sortie, key=lambda x: x["id"])


def preparer_ordre(monde, tache: dict) -> dict:
    """La tâche dans son monde modifié : la fonction, ses appels (leurs ids dans ce monde, rangés par (fichier, rang d'appel)), le
    contrôle en ids de ce monde, la vérité (les deux appels échangés)."""
    t, m = monde.t, monde.m
    f = monde.repondeur.calque(tache["fichier"], tache["fonction"])
    nom = tache["but"]["nom"]
    info = dict(tache["contrôle"])
    sites, positions, attendus, verite = {}, {}, {}, []
    for a in sorted(m.sources_in_family(f, t.stats, t.role("appelle"))):
        chemin = chemin_de_fichier(monde, a)
        texte = tache["textes_modifiés"].get(chemin) or m.source(monde.fichiers[chemin])
        k = ordinal_d_appel(texte, m.span(a)[1], {nom})
        cle = f"{chemin}:{k}"
        sites[str(a)] = [chemin, k]
        positions[str(a)] = info["par_rang"][cle]["positions"]
        attendus[str(a)] = info["par_rang"][cle]["attendus"]
        if cle in tache["inversés"]:
            verite.append(a)
    info.update(sites=sites, positions=positions, attendus=attendus)
    return {**tache, "but": {**tache["but"], "cible": f}, "contrôle": info, "vérité": {"inversés": verite}}


# ═══════════════════════════════ les solveurs ═══════════════════════════════

def solveur_faute(rec, tache: dict) -> None:
    """La recherche de la faute (voir l'en-tête) : lancer les tests (l'échec et sa trace : les fonctions qu'elle nomme deviennent des
    faits à faire), `appelés` depuis le test, puis la largeur d'abord — chaque fonction examinée dans une sous-tâche ; une fonction de
    `tests/` est rendue en échec sans essai (la faute est hors de tests/) ; après un examen sans correction, ses fonctions appelées
    s'ajoutent à la file, tant que le cran est sous `PROFONDEUR_DE_RECHERCHE`."""
    from reflexion.solveurs import prochain_a_faire
    env = rec.env
    test = tache["but"]["cible"]
    rec.faire("lancer_tests")
    crans = {f: 1 for f in prochain_a_faire_tous(env)}              # la trace : au premier cran
    rec.faire(f"appelés #{test}")
    for f in prochain_a_faire_tous(env):
        crans.setdefault(f, 1)
    examinees, trouve, vus = 0, False, set()
    etat = {"k": 0}
    while not trouve and examinees < EXAMENS_MAX:
        f = prochain_a_faire(env, vus)
        if f is None:
            break
        vus.add(f)
        examinees += 1
        trouve = examiner(rec, f, etat)
        if not trouve and crans.get(f, 1) < PROFONDEUR_DE_RECHERCHE:
            avant = set(prochain_a_faire_tous(env))
            rec.faire(f"appelés #{f}")
            for g in prochain_a_faire_tous(env):
                if g not in avant:
                    crans.setdefault(g, crans.get(f, 1) + 1)
    ok = trouve and rec.faire("lancer_tests").startswith("ok")
    rec.faire("rendre fait" if ok else "rendre échec")


def prochain_a_faire_tous(env) -> list[int]:
    restants, _ = env.a_faire_restants(env.cadre)
    return [env.journal.partie(f, "site") for f in restants]


def dans_les_tests(env, f: int) -> bool | None:
    """La fonction est-elle dans `tests/` (son chemin de calque commence par poc › tests) ? Ce que la vue montre (le chemin entre
    crochets)."""
    chemin = env.chemin(f)
    return len(chemin) > 1 and chemin[0] == "poc" and chemin[1] == "tests"


def examiner(rec, f: int, etat: dict) -> bool:
    """Une fonction examinée : ses membres inversables demandés à `membres`, chacun essayé dans une sous-sous-tâche ; la première inversion
    qui fait passer les tests est gardée."""
    from reflexion.solveurs import prochain_a_faire
    env = rec.env
    rec.noter("hypothèse", f, f"fonction_fautive={env.nom_de(f)}")       # le plan, écrit avant d'agir (P4)
    rec.faire(f"ouvrir_sous_tâche examiner_fonction #{f}")
    if dans_les_tests(env, f):
        rec.faire("rendre échec")
        return False
    for type_, filtre in GENRES:
        rec.faire(f"membres #{f} {type_} {filtre}".strip())
    vus, essais = set(), 0
    while essais < ESSAIS_PAR_FONCTION and (s := prochain_a_faire(env, vus)) is not None:
        vus.add(s)
        essais += 1
        if essayer_l_inverse(rec, s, etat):
            rec.faire("rendre fait")
            return True
    rec.faire("rendre échec")
    return False


def essayer_l_inverse(rec, s: int, etat: dict) -> bool:
    """Un essai : la copie du nœud avec l'opérateur inversé (lu dans la ligne « attributs » de sa vue), qui le remplace ; les tests ; garder
    si ok, rembobiner sinon."""
    env = rec.env
    rec.faire(f"ouvrir_sous_tâche essayer_correction #{s}")
    type_ = env.type_de(s)
    cle = CLE_D_INVERSE.get(type_)
    valeur = dict(env.attributs(s)).get(cle) if cle else None
    if valeur not in INVERSES:
        rec.faire("rendre échec")
        return False
    etat["k"] += 1
    k = etat["k"]
    ok = (rec.faire(f"<op> copier ${k} #{s} {cle}={valeur_en_texte(INVERSES[valeur])} </op>").startswith("ok")
          and rec.faire(f"<op> remplacer #{s} ${k} </op>").startswith("ok")
          and rec.faire("lancer_tests").startswith("ok"))
    if ok:
        rec.faire("essayer")
        rec.faire("rendre fait")
        return True
    if env.ouvert.ecritures:
        rec.faire("rembobiner")
    rec.faire("rendre échec")
    return False


def solveur_nom_mort(rec, tache: dict) -> None:
    """Le nom mort (voir l'en-tête) : `lecteurs`, une vérification par site ; aucun lecteur → retirer (les imports inutilisés, puis la
    définition), lancer les tests, garder ou rembobiner ; un lecteur → laisser."""
    from reflexion.solveurs import prochain_a_faire
    env = rec.env
    s, nom = tache["but"]["symbole"], tache["but"]["nom"]
    rec.faire(f"lecteurs #{s}")
    vus, lus, imports = set(), False, []
    while (o := prochain_a_faire(env, vus)) is not None:
        vus.add(o)
        if verifier_lecteur(rec, o, s, nom):
            lus = True
        elif env.type_de(o) == "nom_importé":
            imports.append(o)
    rec.noter("valeur_retenue", s, f"décision={'lu' if lus else 'mort'}")
    if lus:
        rec.faire("rendre fait")                           # un lecteur : le nom vit, rien à écrire
        return
    ok = retirer(rec, s, imports, tache.get("sorte_de_symbole", "fonction"))
    ok = ok and rec.faire("lancer_tests").startswith("ok")
    if env.ouvert.ecritures:
        rec.faire("essayer" if ok else "rembobiner")
    rec.faire("rendre fait")


def verifier_lecteur(rec, o: int, s: int, nom: str) -> bool:
    """Ce site fait-il vivre le nom ? Une définition, une écriture, une lecture dans le corps du nom lui-même : non ; une autre lecture :
    oui ; un import : oui si l'un de ses propres lecteurs (sous-tâches, un cran plus bas) le lit. Rendu `lu` ou `non_lu`."""
    from reflexion.solveurs import prochain_a_faire
    env = rec.env
    rec.faire(f"ouvrir_sous_tâche vérifier_lecteur #{o} nom={valeur_en_texte(nom)}")
    lu = False
    if env.type_de(o) == "nom_importé":
        rec.faire(f"lecteurs #{o}")
        vus = set()
        while (r := prochain_a_faire(env, vus)) is not None:
            vus.add(r)
            lu = verifier_lecteur(rec, r, o, nom) or lu
    else:
        contexte = dict(env.attributs(o)).get("contexte")
        lu = contexte not in ("définition", "écriture", "importation") and s not in env.m.calque_path(o)
    rec.faire("rendre lu" if lu else "rendre non_lu")
    return lu


def retirer(rec, s: int, imports: list[int], sorte: str) -> bool:
    """Le retrait : chaque import (le nom retiré de son `import_depuis` par une copie, ou l'instruction déliée du fichier si elle n'importe
    que lui), puis la définition (la fonction ou la classe déliée de son fichier ; pour une variable, chaque instruction qui l'écrit)."""
    env = rec.env
    k = 0
    for i in imports:
        rec.faire(f"lire #{i}")
        parent = env.parent(i)
        if parent is None:
            return False
        importe, role = parent
        rec.faire(f"lire #{importe}")
        noms = [r for r, _ in env.parties(importe) if r.startswith("importé#")]
        if len(noms) == 1:
            if not delier_du_fichier(rec, importe):
                return False
        else:
            k += 1
            if not (rec.faire(f"<op> copier ${k} #{importe} -{role} </op>").startswith("ok")
                    and rec.faire(f"<op> remplacer #{importe} ${k} </op>").startswith("ok")):
                return False
    rec.faire(f"lire #{s}")
    if sorte != "variable":
        return delier_du_fichier(rec, s)
    ecritures = [o for o in env.m.sources_in_family(s, env.t.stats, env.t.role("référence")) if env.t.attribut(o, "contexte") == "écriture"]
    for o in sorted(ecritures):
        rec.faire(f"lire #{o}")
        instruction = env.parent(o)[0]
        rec.faire(f"lire #{instruction}")
        if not delier_du_fichier(rec, instruction):
            return False
    return True


def delier_du_fichier(rec, n: int) -> bool:
    """`délier #fichier corps#k #n` : le rang lu dans les parties du fichier (la ligne « calque » de la vue de n le montre ; le masque
    donne la paire rôle, élément)."""
    env = rec.env
    fichier = env.calque_de(n)
    role = next((r for r, x in env.parties(fichier) if x == n), None)
    if role is None:
        return False
    return rec.faire(f"<op> délier #{fichier} {role} #{n} </op>").startswith("ok")


def solveur_ordre(rec, tache: dict) -> None:
    """L'ordre des arguments (voir l'en-tête) : lire la définition (le rang des deux paramètres), `appelants`, puis chaque appel vérifié
    dans une sous-tâche : échangé si son argument au rang du premier porte le nom du second et réciproquement."""
    from reflexion.solveurs import prochain_a_faire
    env = rec.env
    f, premier, second = tache["but"]["cible"], tache["but"]["premier"], tache["but"]["second"]
    parametres = [env.nom_de(x) for r, x in env.parties(f) if r.startswith("paramètre#")]
    i, j = parametres.index(premier), parametres.index(second)
    rec.noter("valeur_retenue", f, f"premier={premier} rang={i + 1} second={second} rang={j + 1}")
    rec.faire(f"appelants #{f}")
    vus, k = set(), 0
    while (a := prochain_a_faire(env, vus)) is not None:
        vus.add(a)
        rec.faire(f"ouvrir_sous_tâche vérifier_appel #{a} premier={premier} second={second}")
        parties = dict(env.parties(a))
        decalage = 1 if parametres and parametres[0] in ("self", "cls") and env.type_de(parties.get("fonction")) == "attribut" else 0
        x, y = parties.get(f"argument#{i + 1 - decalage}"), parties.get(f"argument#{j + 1 - decalage}")
        nx, ny = env.nom_de(x) if x else None, env.nom_de(y) if y else None
        if va_avec(nx, second) and va_avec(ny, premier) and not va_avec(nx, premier):
            k += 1
            ok = (rec.faire(f"<op> copier ${k} #{a} argument#{i + 1 - decalage}:#{y} argument#{j + 1 - decalage}:#{x} </op>").startswith("ok")
                  and rec.faire(f"<op> remplacer #{a} ${k} </op>").startswith("ok")
                  and rec.faire("lancer_tests").startswith("ok"))
            if env.ouvert.ecritures:
                rec.faire("essayer" if ok else "rembobiner")
            rec.faire("rendre fait" if ok else "rendre échec")
        else:
            rec.faire("rendre fait")
    ok = rec.faire("lancer_tests").startswith("ok") if env.non_teste else True
    rec.faire("rendre fait" if ok else "rendre échec")


SOLVEURS_DE_RECHERCHE = {"faute": solveur_faute, "nom_mort": solveur_nom_mort, "ordre": solveur_ordre}
