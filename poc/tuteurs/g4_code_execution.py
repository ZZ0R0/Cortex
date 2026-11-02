"""G4 — les tuteurs du code tirés de l'exécution et des tests (docs/PLAN-TUTEUR.md §2, cas 15, 16, 19, 22, 35, 39).

Un tuteur rend une liste fermée d'options (`Option`) avec un score ; il se juge sans réseau par la couverture à k et la taille de la liste
(`tuteurs.couverture`). Ce fichier porte six tuteurs, chacun avec la construction de ses exemples tenus à part et sa mesure :

- cas 15, `tuteur_valeur_execution` : un test est rouge (`assert 0.667 == 0.6667`), un littéral entier est fautif (`round(x, 3)`) ; la
  liste = les valeurs que l'exécution montre (attendu, obtenu, écart reporté sur le littéral, décimales de l'attendu, valeurs locales,
  nombres du message), puis les voisins du littéral ; la valeur actuelle n'y est jamais (elle vient d'échouer) ;
- cas 16, `tuteur_test_a_ecrire` : la forme du test d'une fonction neuve, prise sur les tests des fonctions sœurs du même fichier de test ;
- cas 19, `tuteur_branche_soeur` : la forme du corps d'une nouvelle branche `elif mode == "c":`, prise sur les corps des branches sœurs ;
- cas 22, `tuteur_cas_manquant` : la constante manquante d'une suite de comparaisons (`mode` comparé à "a", "b" ici, à "a", "b", "c"
  ailleurs dans le projet → "c") ;
- cas 35, `tuteur_style_docstring` et `tuteur_parametres_documentes` : le style de la docstring (celui du fichier, puis du projet) et la
  liste des paramètres qu'elle documente (dérivée de la signature) ;
- cas 39, `tuteur_cles_symetriques` : les clés qu'écrit `sauver_x`, prises sur celles que lit `charger_x` (et l'inverse).

Le corpus des cas 16 à 39 : les 104 paquets tiers de `data/corpus/paquets/`, la bibliothèque standard (`/usr/lib/python3.13`, tests
compris) et `poc/` (Cortex), lus par `ast` (takalaya n'a pas encore ces lectures : voir le rapport, « à takalaya »). Le partage est par
fichier : sha256(« projet/chemin ») modulo 100 < 80 → côté « compte » (sert aux comptes globaux du repli et du témoin naïf), sinon côté
« mesure » (les exemples). Les lectures « du même projet » ou « du même fichier » excluent toujours l'exemple mesuré lui-même.

Lancement : `cd poc && ../.venv/bin/python -m tuteurs.g4_code_execution extraire` (le corpus, 2 processus), puis
`… mesurer [15 16 19 22 35 39]` (écrit `data/mesures/tuteurs/code-<n>.json`).
"""

from __future__ import annotations

import ast
import builtins
import collections
import gzip
import hashlib
import json
import math
import re
import sys
import warnings
from pathlib import Path
from typing import Iterable

from tuteurs import Exemple, Option, RACINE_POC, couverture, ecrire_mesure

DOSSIER_DONNEES = RACINE_POC / "data" / "tuteurs" / "g4_code_execution"
CORPUS = DOSSIER_DONNEES / "corpus.jsonl.gz"
JEU_REFLEXION = RACINE_POC / "data" / "jeux" / "reflexion-v3"
PAQUETS = RACINE_POC / "data" / "corpus" / "paquets"
STDLIB = Path("/usr/lib/python3.13")
TAILLE_MAX_FICHIER = 1_000_000


def cote_du_partage(projet: str, chemin: str) -> str:
    """À quoi ça sert : le partage sans fuite, par fichier.
    Exemple : cote_du_partage("django", "django/apps/config.py") → "compte" (ou "mesure").
    Ce qu'elle fait : sha256 de « projet/chemin », 8 premiers chiffres hexadécimaux, modulo 100 ; < 80 → "compte", sinon "mesure"."""
    h = int(hashlib.sha256(f"{projet}/{chemin}".encode()).hexdigest()[:8], 16) % 100
    return "compte" if h < 80 else "mesure"


def _ajouter(scores: dict, valeur, score: float, source: str) -> None:
    """Garde pour chaque valeur le meilleur score et le nombre de sources qui la proposent (l'accord entre sources, PLAN §5.11)."""
    if valeur in scores:
        ancien, src, n = scores[valeur]
        scores[valeur] = (max(ancien, score), src if ancien >= score else source, n + 1)
    else:
        scores[valeur] = (score, source, 1)


def _options(scores: dict) -> list[Option]:
    """Les options triées : score + 0,01 par source supplémentaire d'accord ; à égalité, l'ordre d'insertion."""
    opts = [Option(v, round(s + 0.01 * (n - 1), 6), src) for v, (s, src, n) in scores.items()]
    return sorted(opts, key=lambda o: -o.score)


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Cas 15 — la valeur tirée de l'exécution
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

ENTIER = re.compile(r"(?<![\w.])-?\d+(?![\w.])")
NOMBRE = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])")


def _litteral(texte):
    """La valeur Python d'un texte rendu par le greffon (`repr`), ou None s'il ne se relit pas (coupé par « … », objet)."""
    if texte is None:
        return None
    try:
        return ast.literal_eval(texte)
    except Exception:
        return None


def _entier(v):
    """Un entier (pas un booléen), ou un flottant entier, ramené à int ; sinon None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e12:
        return int(v)
    return None


def _decimales(texte: str):
    """Le nombre de chiffres après la virgule d'un flottant écrit (« 0.6667 » → 4), ou None."""
    m = re.fullmatch(r"-?\d+\.(\d+)", (texte or "").strip())
    return len(m.group(1)) if m else None


def tuteur_valeur_execution(contexte: dict) -> list[Option]:
    """À quoi ça sert : à la décision « quelle valeur écrire » sur un littéral entier fautif, proposer les valeurs que l'exécution montre.
    Exemple : littéral actuel 3 dans `round(x, 3)`, test rouge `assert 0.667 == 0.6667` → [4 (décimales de l'attendu, 0.85),
    2 (voisin, 0.2), 4 aussi voisin (accord, 0.86), 1, 5…] ; jamais 3.
    Ce qu'elle fait : contexte = {"valeur_actuelle": "3", "trace": [entrées du greffon : exception, message, comparaison {op, gauche,
    droite}, locales [[nom, valeur]…]], "voisins": True}. Sources, du plus fort au plus faible : (1) l'attendu d'une comparaison `==`
    (droite) 1,0 ; (2) le littéral déplacé de l'écart attendu − obtenu, 0,9 (et dans l'autre sens, 0,8) ; (3) le nombre de décimales d'un
    attendu flottant, 0,85 ; (4) l'obtenu 0,5 ; (5) les entiers écrits dans l'attendu puis dans l'obtenu (conteneurs), 0,4 et 0,25 ; la
    longueur d'un attendu conteneur, 0,35 ; (6) les entiers des valeurs locales et du message, 0,3 ; (7) voisins ±1 (0,2) et ±2 (0,1) du
    littéral actuel (« erreur d'un cran »). La valeur actuelle est retirée : elle vient d'échouer.
    Ordre (fixé sur la part train du jeu, mesuré aussi sur dev et test) : les preuves fortes de l'exécution (1 à 3, scores 0,8 à 1,0)
    passent devant les voisins ; les voisins (0,2 à ±1, 0,1 à ±2) sont départagés par leur fréquence parmi les entiers du fichier
    (`entiers_du_fichier`, + 0,05 × part) ; les preuves faibles (4 à 6) passent derrière les voisins ±1 (score × 0,3)."""
    actuel = _entier(_litteral(str(contexte.get("valeur_actuelle"))))
    scores: dict = {}
    faible = 0.3 if contexte.get("voisins", True) else 1.0

    def proposer(v, s, src="exécution"):
        v = _entier(v)
        if v is not None and v != actuel:
            _ajouter(scores, v, s, src)

    for t in contexte.get("trace") or []:
        comp = t.get("comparaison") or {}
        if comp:
            op, gt, dt = comp.get("op"), comp.get("gauche"), comp.get("droite")
            g, d = _litteral(gt), _litteral(dt)
            if op in ("==", "!="):
                proposer(d, 1.0)
                if actuel is not None and isinstance(g, (int, float)) and isinstance(d, (int, float)) \
                        and not isinstance(g, bool) and not isinstance(d, bool):
                    ecart = d - g
                    if float(ecart).is_integer() and ecart:
                        proposer(actuel + int(ecart), 0.9)
                        proposer(actuel - int(ecart), 0.8)
                nd = _decimales(dt) if isinstance(d, float) else None
                if nd is not None:
                    proposer(nd, 0.85)
                proposer(g, 0.5 * faible)
            elif op in ("<", "<=", ">", ">="):
                proposer(d, 0.6 * faible)
                proposer(g, 0.4 * faible)
            if isinstance(d, (list, tuple, set, dict, str)) and not isinstance(d, str):
                proposer(len(d), 0.35 * faible)
            for x in ENTIER.findall(dt or ""):
                proposer(int(x), 0.4 * faible)
            for x in ENTIER.findall(gt or ""):
                proposer(int(x), 0.25 * faible)
        for _, val in t.get("locales") or []:
            v = _litteral(val)
            if _entier(v) is not None:
                proposer(v, 0.3 * faible)
        for x in ENTIER.findall(t.get("message") or ""):
            proposer(int(x), 0.3 * faible)
    if contexte.get("voisins", True) and actuel is not None:
        entiers = {int(k): n for k, n in (contexte.get("entiers_du_fichier") or {}).items()}
        voisins = ((1, 0.2), (-1, 0.2), (2, 0.1), (-2, 0.1))
        tot = sum(entiers.get(actuel + d, 0) for d, _ in voisins) or 1
        for d, s in voisins:
            proposer(actuel + d, s + 0.05 * entiers.get(actuel + d, 0) / tot, "état")
    return _options(scores)


def temoin_valeur_execution(contexte: dict) -> list[Option]:
    """Le témoin naïf du cas 15 : les entiers littéraux du fichier muté (tout ce que le type et le vocabulaire du fichier permettent),
    rangés par fréquence ; la valeur actuelle y reste (le témoin ne sait pas qu'elle vient d'échouer)."""
    return [Option(v, float(n), "comptes") for v, n in (contexte.get("entiers_du_fichier") or {}).items()]


def _entiers_du_fichier(texte: str) -> collections.Counter:
    """Les entiers littéraux d'un fichier Python (sans les booléens), comptés."""
    c: collections.Counter = collections.Counter()
    try:
        arbre = ast.parse(texte)
    except SyntaxError:
        return c
    for n in ast.walk(arbre):
        if isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
            c[n.value] += 1
    return c


def exemples_valeur_execution(instantane: str | None = None) -> list[tuple[str, Exemple]]:
    """À quoi ça sert : les exemples du cas 15, depuis les réparations de la mutation `constante` du jeu `reflexion-v3`.
    Exemple : la tâche `réparation:poc/mesures/faits_dits.py:score_ingestion.scores:139:constante:9020` → contexte {valeur_actuelle "3",
    trace [assert 0.667 == 0.6667]}, attendu 4.
    Ce qu'elle fait : lit les trois parts du jeu (train, dev, test), garde les 284 réparations `constante` (la mutation tire l'entier ± 1 :
    voir le rapport sur ce biais) ; le témoin reçoit les entiers du fichier muté lu à l'instantané du jeu (`git show <instantané>:chemin`,
    une occurrence de l'ancien remplacée par le nouveau). Rend [(part, Exemple)]."""
    import subprocess

    resume = json.loads((JEU_REFLEXION / "resume.json").read_text())
    instantane = instantane or resume["instantané"]
    racine_git = RACINE_POC.parent
    caches: dict = {}
    sortie = []
    for part in ("train", "dev", "test"):
        with gzip.open(JEU_REFLEXION / f"{part}.jsonl.gz", "rt") as f:
            for ligne in f:
                d = json.loads(ligne)
                if d.get("famille") != "réparation" or (d.get("mutation") or {}).get("sorte") != "constante":
                    continue
                m = d["mutation"]
                if d["fichier"] not in caches:
                    try:
                        texte = subprocess.run(["git", "-C", str(racine_git), "show", f"{instantane}:{d['fichier']}"],
                                               capture_output=True, text=True, check=True).stdout
                    except subprocess.CalledProcessError:
                        texte = ""
                    caches[d["fichier"]] = _entiers_du_fichier(texte)
                entiers = collections.Counter(caches[d["fichier"]])
                entiers[int(m["ancien"])] -= 1
                entiers[int(m["nouveau"])] += 1
                entiers = +entiers
                contexte = {"valeur_actuelle": m["nouveau"], "trace": d.get("trace") or [],
                            "entiers_du_fichier": dict(entiers.most_common())}
                sortie.append((part, Exemple(contexte, int(m["ancien"]), d["id"])))
    return sortie


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Le corpus : une passe `ast` par fichier pour les cas 16, 19, 22, 35, 39
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

NOMS_NATIFS = set(dir(builtins))
DRAPEAUX_AST = {"ctx", "lineno", "col_offset", "end_lineno", "end_col_offset", "type_comment", "kind"}


def _nom_appele(appel: ast.Call):
    """Le nom d'une fonction appelée : `f(…)` → "f", `m.f(…)` → "f", sinon None."""
    f = appel.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def est_fichier_de_test(chemin: str) -> bool:
    """Un fichier de test : son nom commence par `test_` ou finit par `_test.py`."""
    nom = chemin.rsplit("/", 1)[-1]
    return nom.endswith(".py") and (nom.startswith("test_") or nom.endswith("_test.py"))


# ─── cas 16 : la forme d'un test ─────────────────────────────────────────────────────────────────────────────────────────────

OPERATEURS = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Is: "is", ast.IsNot: "is not",
              ast.In: "in", ast.NotIn: "not in"}
CONTEXTES_D_EXCEPTION = {"raises", "assertRaises", "assertRaisesRegex", "assertRaisesRegexp", "warns", "assertWarns", "assertWarnsRegex"}
ALIAS_ASSERT = {"assertEquals": "assertEqual", "failUnlessEqual": "assertEqual", "assertNotEquals": "assertNotEqual",
                "assert_": "assertTrue", "failUnless": "assertTrue", "failIf": "assertFalse", "assertItemsEqual": "assertCountEqual",
                "assertRaisesRegexp": "assertRaisesRegex", "assertRegexpMatches": "assertRegex"}


def _appelle(noeud: ast.AST, nom: str) -> bool:
    """Vrai si le sous-arbre contient un appel à `nom`."""
    return any(isinstance(n, ast.Call) and _nom_appele(n) == nom for n in ast.walk(noeud))


def sorte_d_instruction(instr: ast.stmt) -> str:
    """À quoi ça sert : le mot d'une instruction dans la forme d'un test.
    Exemple : `assert f(2) == 1` → "assert==" ; `self.assertEqual(a, b)` → "assertEqual" ; `with pytest.raises(E):` → "with_raises".
    Ce qu'elle fait : affectation → "aff", assert → "assert" + l'opérateur (ou "isinstance", "not", "vrai"), appel d'une méthode
    `assert*` → son nom normalisé, autre appel → "appel", with → "with" ou "with_raises", sinon le type du nœud en minuscules."""
    if isinstance(instr, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        return "aff"
    if isinstance(instr, ast.Assert):
        t = instr.test
        if isinstance(t, ast.Compare):
            return "assert" + OPERATEURS.get(type(t.ops[0]), "?")
        if isinstance(t, ast.Call) and _nom_appele(t) == "isinstance":
            return "assert_isinstance"
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
            return "assert_not"
        return "assert_vrai"
    if isinstance(instr, ast.Expr) and isinstance(instr.value, ast.Call):
        nom = _nom_appele(instr.value) or ""
        if nom.startswith("assert") or nom.startswith("fail") or nom in ALIAS_ASSERT:
            return ALIAS_ASSERT.get(nom, nom)
        return "appel"
    if isinstance(instr, (ast.With, ast.AsyncWith)):
        noms = {(_nom_appele(i.context_expr) if isinstance(i.context_expr, ast.Call) else None) for i in instr.items}
        return "with_raises" if noms & CONTEXTES_D_EXCEPTION else "with"
    return type(instr).__name__.lower()


def forme_de_test(fonction: ast.FunctionDef, testee: str) -> tuple[str, str, str]:
    """À quoi ça sert : la forme d'un test, sans ses noms, pour la comparer à celle des tests sœurs.
    Exemple : `def test_somme(): r = somme(2, 3); assert r == 5` (testée `somme`) → ("aff[f] ; assert==", "aff[f] ; assert==", "()").
    Ce qu'elle fait : rend (forme complète, forme réduite, signature) : une sorte par instruction du corps (`sorte_d_instruction`), suivie
    de « [f] » si l'instruction appelle la fonction testée ; la forme réduite fusionne les sortes consécutives égales ; la signature = les
    paramètres du test (fixtures), `self` compris, entre parenthèses. La docstring du test est sautée."""
    corps = fonction.body
    if corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant) and isinstance(corps[0].value.value, str):
        corps = corps[1:]
    parts = [sorte_d_instruction(i) + ("[f]" if _appelle(i, testee) else "") for i in corps]
    reduite = [p for i, p in enumerate(parts) if i == 0 or p != parts[i - 1]]
    sig = "(" + ", ".join(a.arg for a in fonction.args.args) + ")"
    return " ; ".join(parts), " ; ".join(reduite), sig, noyau_de_test(parts)


def _est_verification(part: str) -> bool:
    return part.startswith(("assert", "with_raises", "fail"))


def noyau_de_test(parts: list[str]) -> str:
    """À quoi ça sert : le cœur d'un test — comment la fonction est appelée et comment son résultat est vérifié.
    Exemple : ["aff", "aff[f]", "assert==", "assert_vrai"] → "aff[f] → assert==" ; ["assertEqual[f]"] → "assertEqual[f]" ;
    ["with_raises[f]"] → "with_raises[f]".
    Ce qu'elle fait : la première instruction qui appelle la fonction testée ; si elle vérifie déjà (assert, assertX, with_raises), elle
    seule ; sinon suivie de la première vérification qui vient après (ou de « ∅ »)."""
    for i, p in enumerate(parts):
        if p.endswith("[f]"):
            if _est_verification(p):
                return p
            suite = next((q for q in parts[i + 1:] if _est_verification(q)), "∅")
            return f"{p} → {suite}"
    return "∅"


def _tests_d_un_fichier(arbre: ast.Module) -> list[ast.FunctionDef]:
    """Les fonctions `test*` d'un fichier de test : au niveau du module et dans les classes, dans l'ordre du fichier."""
    sortie = []
    for n in arbre.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
            sortie.append(n)
        elif isinstance(n, ast.ClassDef):
            sortie.extend(m for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name.startswith("test"))
    return sortie


def fonction_testee(test: ast.FunctionDef, noms_du_projet: set[str]):
    """À quoi ça sert : la fonction qu'un test exerce.
    Exemple : `def test_somme(): assert somme(2, 3) == 5` avec `somme` définie dans le projet → "somme".
    Ce qu'elle fait : compte les appels du corps dont le nom est défini dans un fichier non-test du projet (ni natif, ni `assert*`,
    ni `setUp`) ; rend le plus appelé (à égalité, le premier rencontré), ou None."""
    c: collections.Counter = collections.Counter()
    premier: dict = {}
    for i, n in enumerate(ast.walk(test)):
        if isinstance(n, ast.Call):
            nom = _nom_appele(n)
            if nom and nom in noms_du_projet and nom not in NOMS_NATIFS and not nom.startswith(("assert", "fail", "setUp", "tearDown")):
                c[nom] += 1
                premier.setdefault(nom, i)
    if not c:
        return None
    return max(c, key=lambda k: (c[k], -premier[k]))


# ─── cas 19 : la forme d'un corps de branche ──────────────────────────────────────────────────────────────────────────────────

def forme_et_feuilles(noeuds: list[ast.AST]) -> tuple[str, list[str]]:
    """À quoi ça sert : la forme d'un corps (ses nœuds et opérateurs) et ses feuilles (noms, attributs, constantes), dans l'ordre.
    Exemple : `return to_json(x)` → ("Return(Call(Name(_),[Name(_)],[]))", ["to_json", "x"]).
    Ce qu'elle fait : parcourt les champs dans l'ordre d'`ast` ; toute chaîne d'identifiant ou constante devient « _ » dans la forme et
    s'ajoute (en texte) aux feuilles ; les positions et contextes sont ignorés."""
    feuilles: list[str] = []

    def rendre(x) -> str:
        if isinstance(x, ast.AST):
            champs = [rendre(getattr(x, c, None)) for c in x._fields if c not in DRAPEAUX_AST]
            if isinstance(x, (ast.operator, ast.boolop, ast.cmpop, ast.unaryop)):
                return type(x).__name__
            return type(x).__name__ + "(" + ",".join(champs) + ")"
        if isinstance(x, list):
            return "[" + ",".join(rendre(e) for e in x) + "]"
        if x is None:
            return "∅"
        feuilles.append(repr(x) if not isinstance(x, str) else x)
        return "_"

    return rendre(list(noeuds)), feuilles


def _branches_d_une_chaine(si: ast.If):
    """Les branches d'une chaîne `if … elif … elif …` : [(test, corps)] et le `else` final (ou [])."""
    branches = []
    n = si
    while True:
        branches.append((n.test, n.body))
        if len(n.orelse) == 1 and isinstance(n.orelse[0], ast.If):
            n = n.orelse[0]
            continue
        return branches, n.orelse


def _sujet_et_constante(test: ast.expr):
    """Pour un test `V == c` (ou `V is c`, `V in c`, `isinstance(V, T)`), rend (texte de V, texte de c) ; sinon None."""
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.Eq, ast.Is, ast.In)):
        return ast.unparse(test.left), ast.unparse(test.comparators[0])
    if isinstance(test, ast.Call) and _nom_appele(test) == "isinstance" and len(test.args) == 2:
        return "isinstance:" + ast.unparse(test.args[0]), ast.unparse(test.args[1])
    return None


def chaines_soeurs(arbre: ast.Module) -> list[dict]:
    """À quoi ça sert : les chaînes de branches sœurs d'un fichier (cas 19).
    Exemple : `if mode == "a": return f_a(x) elif mode == "b": return f_b(x) elif mode == "c": return f_c(x)` → {sujet "mode",
    branches [{constante "'a'", forme "…", feuilles ["f_a", "x"]}, …]}.
    Ce qu'elle fait : garde les têtes de chaîne (un `if` qui n'est pas lui-même le `elif` d'un autre) d'au moins 3 branches dont chaque
    test compare le même sujet à une constante (`==`, `is`, `in`, ou `isinstance` sur le même sujet)."""
    elifs = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.If) and len(n.orelse) == 1 and isinstance(n.orelse[0], ast.If):
            elifs.add(id(n.orelse[0]))
    sortie = []
    for n in ast.walk(arbre):
        if not isinstance(n, ast.If) or id(n) in elifs:
            continue
        branches, _ = _branches_d_une_chaine(n)
        if len(branches) < 3:
            continue
        lus = [_sujet_et_constante(t) for t, _ in branches]
        if any(x is None for x in lus) or len({x[0] for x in lus}) != 1:
            continue
        brs = []
        for (t, corps), (_, c) in zip(branches, lus):
            forme, feuilles = forme_et_feuilles(corps)
            brs.append({"constante": c, "forme": forme, "feuilles": feuilles})
        sortie.append({"sujet": lus[0][0], "ligne": n.lineno, "branches": brs})
    return sortie


# ─── cas 22 : les constantes comparées à une variable ───────────────────────────────────────────────────────────────────────

def cle_de_variable(expr: ast.expr):
    """La clé d'une variable comparée : `mode` → "mode", `self.mode` → "mode", `d["mode"]` → "['mode']" ; sinon None."""
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return expr.attr
    if isinstance(expr, ast.Subscript) and isinstance(expr.slice, ast.Constant) and isinstance(expr.slice.value, str):
        return f"[{expr.slice.value!r}]"
    return None


def _constante(expr: ast.expr):
    """Une constante chaîne ou entière (pas un booléen) → sa valeur ; sinon None."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, (str, int)) and not isinstance(expr.value, bool):
        return expr.value
    return None


def groupes_de_cas(arbre: ast.Module) -> list[dict]:
    """À quoi ça sert : pour chaque fonction, les constantes comparées à chaque variable (cas 22).
    Exemple : `def f(mode): if mode == "a": … elif mode in ("b", "c"): …` → [{fonction "f", clé "mode", constantes ["a", "b", "c"]}].
    Ce qu'elle fait : lit `V == c`, `c == V`, `V != c`, `V in (c1, c2…)` / `not in` (tuple, liste ou ensemble littéral) et `match V: case c`
    dans chaque fonction (le module compte comme une fonction « <module> ») ; constantes chaîne ou entier, dans l'ordre du source, sans
    doublon."""
    portees: list[tuple[str, ast.AST]] = [("<module>", arbre)]
    portees += [(n.name, n) for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    sortie = []
    for nom, p in portees:
        par_cle: dict[str, list] = {}

        def noter(cle, c):
            if cle is not None and c is not None:
                lst = par_cle.setdefault(cle, [])
                if c not in lst:
                    lst.append(c)

        pile = list(ast.iter_child_nodes(p))
        noeuds = []
        while pile:   # sans descendre dans les fonctions imbriquées (elles ont leur propre portée)
            n = pile.pop()
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            noeuds.append(n)
            pile.extend(ast.iter_child_nodes(n))
        noeuds.sort(key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)))
        for n in noeuds:
            if isinstance(n, ast.Compare) and len(n.ops) == 1:
                op, g, d = n.ops[0], n.left, n.comparators[0]
                if isinstance(op, (ast.Eq, ast.NotEq)):
                    if _constante(d) is not None:
                        noter(cle_de_variable(g), _constante(d))
                    elif _constante(g) is not None:
                        noter(cle_de_variable(d), _constante(g))
                elif isinstance(op, (ast.In, ast.NotIn)) and isinstance(d, (ast.Tuple, ast.List, ast.Set)):
                    for e in d.elts:
                        noter(cle_de_variable(g), _constante(e))
            elif isinstance(n, ast.Match):
                cle = cle_de_variable(n.subject)
                for cas in n.cases:
                    for m in ast.walk(cas.pattern):
                        if isinstance(m, ast.MatchValue):
                            noter(cle, _constante(m.value))
        for cle, cs in par_cle.items():
            sortie.append({"fonction": nom, "clé": cle, "constantes": cs})
    return sortie


# ─── cas 35 : la docstring ──────────────────────────────────────────────────────────────────────────────────────────────────

ENTETE_GOOGLE = re.compile(r"^(Args|Arguments|Parameters|Params|Keyword Args|Keyword Arguments|Other Parameters):\s*$")
ENTETE_NUMPY = re.compile(r"^(Parameters|Other Parameters|Keyword Arguments)\s*\n\s*-{3,}\s*$", re.M)
SPHINX_PARAM = re.compile(r":param\s+(?:[^:\n]*?\s+)?\*{0,2}(\w+)\s*:")
EPYTEXT_PARAM = re.compile(r"@param\s+\*{0,2}(\w+)")
STYLES = ("cortex", "numpy", "google", "sphinx", "epytext", "libre")


def style_de_docstring(doc: str) -> str:
    """À quoi ça sert : le style d'une docstring.
    Exemple : "Somme.\\n\\nArgs:\\n    a: le premier." → "google" ; "À quoi ça sert : …" → "cortex" ; ":param a: …" → "sphinx".
    Ce qu'elle fait : cherche dans l'ordre « À quoi ça sert » (Cortex), un en-tête numpy souligné de tirets, un en-tête Google
    (`Args:`…), `:param`, `@param` ; sinon "libre" (de la prose sans section)."""
    if "À quoi ça sert" in doc:
        return "cortex"
    if ENTETE_NUMPY.search(doc) or re.search(r"^Returns\s*\n\s*-{3,}", doc, re.M):
        return "numpy"
    lignes = doc.splitlines()
    if any(ENTETE_GOOGLE.match(l.strip()) for l in lignes) or any(re.match(r"^(Returns|Raises|Yields):\s*$", l.strip()) for l in lignes):
        return "google"
    if re.search(r":(param|type|returns?|rtype|raises?)\b", doc):
        return "sphinx"
    if re.search(r"@(param|return|type|rtype)\b", doc):
        return "epytext"
    return "libre"


def parametres_documentes(doc: str, style: str):
    """À quoi ça sert : les paramètres qu'une docstring documente, dans l'ordre.
    Exemple : "Args:\\n    a (int): le premier.\\n    b: le second.\\nReturns:\\n    int" → ["a", "b"].
    Ce qu'elle fait : google → les lignes indentées sous `Args:` de forme `nom (type):` ou `nom:` jusqu'au prochain en-tête ; numpy → les
    lignes non indentées `nom : type` (ou `a, b : type`) sous `Parameters` souligné ; sphinx → `:param [type] nom:` ; epytext →
    `@param nom` ; les étoiles sont retirées ; sans doublon. Rend None pour les styles sans section de paramètres."""
    noms: list[str] = []
    if style == "google":
        lignes = doc.splitlines()
        dedans, base = False, None
        for l in lignes:
            s = l.strip()
            if ENTETE_GOOGLE.match(s):
                dedans, base = True, None
                continue
            if dedans:
                if not s:
                    continue
                retrait = len(l) - len(l.lstrip())
                if retrait == 0 and re.match(r"^[A-Z][\w ]*:\s*$", s):
                    dedans = False
                    continue
                if retrait == 0:
                    dedans = False
                    continue
                if base is None:
                    base = retrait
                if retrait == base:
                    m = re.match(r"^\*{0,2}(\w+)\s*(\([^)]*\))?\s*:", s)
                    if m:
                        noms.append(m.group(1))
    elif style == "numpy":
        for bloc in re.finditer(r"^(?:Parameters|Other Parameters|Keyword Arguments)\s*\n\s*-{3,}\s*\n(.*?)(?=^\w[\w ]*\n\s*-{3,}|\Z)",
                                doc, re.M | re.S):
            for l in bloc.group(1).splitlines():
                if l and not l[0].isspace():
                    m = re.match(r"^(\*{0,2}\w+(?:\s*,\s*\*{0,2}\w+)*)\s*(?::|$)", l)
                    if m:
                        noms.extend(x.strip().lstrip("*") for x in m.group(1).split(","))
    elif style == "sphinx":
        noms = SPHINX_PARAM.findall(doc)
    elif style == "epytext":
        noms = EPYTEXT_PARAM.findall(doc)
    else:
        return None
    vus: list[str] = []
    for n in noms:
        if n not in vus:
            vus.append(n)
    return vus


def parametres_declares(f: ast.FunctionDef) -> list[list[str]]:
    """Les paramètres déclarés d'une fonction, `self` et `cls` retirés : [[nom, sorte]] avec la sorte "pos", "défaut", "*", "kwonly",
    "kwonly_défaut", "**"."""
    a = f.args
    pos = a.posonlyargs + a.args
    n_def = len(a.defaults)
    sortie = []
    for i, x in enumerate(pos):
        if i == 0 and x.arg in ("self", "cls", "mcs", "klass"):
            continue
        sortie.append([x.arg, "défaut" if i >= len(pos) - n_def else "pos"])
    if a.vararg:
        sortie.append([a.vararg.arg, "*"])
    for x, d in zip(a.kwonlyargs, a.kw_defaults):
        sortie.append([x.arg, "kwonly" if d is None else "kwonly_défaut"])
    if a.kwarg:
        sortie.append([a.kwarg.arg, "**"])
    return sortie


# ─── cas 39 : la symétrie lecture / écriture ────────────────────────────────────────────────────────────────────────────────

PAIRES_LECTURE_ECRITURE = [("load", "save"), ("load", "dump"), ("load", "store"), ("loads", "dumps"), ("read", "write"),
                           ("charger", "sauver"), ("charger", "ecrire"), ("charger", "écrire"), ("lire", "ecrire"), ("lire", "écrire"),
                           ("decode", "encode"), ("deserialize", "serialize"), ("unserialize", "serialize"), ("unpack", "pack"),
                           ("from", "to"), ("import", "export"), ("restore", "save"), ("unmarshal", "marshal"), ("parse", "unparse"),
                           ("relire", "ecrire"), ("depuis", "vers"), ("setstate", "getstate")]
FORME_DE_CLE = re.compile(r"[A-Za-z_][\w\-.]*")      # une clé de dictionnaire, pas un séparateur (`"\t" in ligne` n'est pas une clé)
CODE_GENERE = ("selenium/selenium/webdriver/common/devtools/",)   # 1 183 paires from_json / to_json générées (protocole DevTools)


def _jetons(nom: str) -> list[str]:
    """`load_config` → ["load", "config"] ; `fromDict` → ["from", "dict"] ; `__setstate__` → ["setstate"]."""
    nom = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", nom)
    return [j.lower() for j in nom.split("_") if j]


def paires_symetriques(noms: Iterable[str]) -> list[tuple[str, str]]:
    """À quoi ça sert : les paires (lectrice, écrivaine) parmi les fonctions d'une même portée.
    Exemple : ["charger_base", "sauver_base", "autre"] → [("charger_base", "sauver_base")] ; ["from_dict", "to_dict"] → [("from_dict",
    "to_dict")] ; ["__setstate__", "__getstate__"] → [("__setstate__", "__getstate__")].
    Ce qu'elle fait : découpe chaque nom en jetons (souligné, casse chameau) ; une paire = deux noms dont les jetons ne diffèrent qu'à une
    place, où l'un porte un mot de lecture et l'autre le mot d'écriture correspondant (`PAIRES_LECTURE_ECRITURE`)."""
    noms = list(dict.fromkeys(noms))
    par_jetons = {tuple(_jetons(n)): n for n in noms}
    sortie = []
    for jl, lectrice in par_jetons.items():
        for i, j in enumerate(jl):
            for lire, ecrire in PAIRES_LECTURE_ECRITURE:
                if j == lire:
                    je = jl[:i] + (ecrire,) + jl[i + 1:]
                    if je in par_jetons and par_jetons[je] != lectrice:
                        sortie.append((lectrice, par_jetons[je]))
    return list(dict.fromkeys(sortie))


def cles_lues(f: ast.AST) -> list[str]:
    """Les clés chaîne qu'une fonction lit : `d["a"]` (lecture), `d.get("a")`, `d.pop("a")`, `"a" in d` ; dans l'ordre, sans doublon."""
    vus: list[tuple] = []
    for n in ast.walk(f):
        cle = None
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load) and isinstance(n.slice, ast.Constant) \
                and isinstance(n.slice.value, str):
            cle = n.slice.value
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("get", "pop") and n.args \
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            cle = n.args[0].value
        elif isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], ast.In) and isinstance(n.left, ast.Constant) \
                and isinstance(n.left.value, str) and not isinstance(n.comparators[0], (ast.Tuple, ast.List, ast.Set, ast.Constant)):
            cle = n.left.value
        if cle is not None:
            vus.append((n.lineno, n.col_offset, cle))
    return list(dict.fromkeys(c for _, _, c in sorted(vus) if FORME_DE_CLE.fullmatch(c)))


def cles_ecrites(f: ast.AST) -> list[str]:
    """Les clés chaîne qu'une fonction écrit : clés d'un dict littéral, `d["a"] = …`, `dict(a=…)`, `d.setdefault("a", …)` ; dans
    l'ordre, sans doublon."""
    vus: list[tuple] = []
    for n in ast.walk(f):
        if isinstance(n, ast.Dict):
            for k in n.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    vus.append((k.lineno, k.col_offset, k.value))
        elif isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Store) and isinstance(n.slice, ast.Constant) \
                and isinstance(n.slice.value, str):
            vus.append((n.lineno, n.col_offset, n.slice.value))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "dict":
            for kw in n.keywords:
                if kw.arg:
                    vus.append((n.lineno, n.col_offset, kw.arg))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "setdefault" and n.args \
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            vus.append((n.lineno, n.col_offset, n.args[0].value))
    return list(dict.fromkeys(c for _, _, c in sorted(vus) if FORME_DE_CLE.fullmatch(c)))


# ─── la passe par fichier ───────────────────────────────────────────────────────────────────────────────────────────────────

def extraire_fichier(projet: str, chemin: str, texte: str) -> dict | None:
    """À quoi ça sert : tout ce que les cas 16, 19, 22, 35, 39 lisent d'un fichier, en une passe `ast`.
    Exemple : extraire_fichier("cortex", "poc/tests/test_x.py", texte) → {"projet", "chemin", "côté", "test": bool, "définies": [noms],
    "tests": [...], "chaînes": [...], "groupes": [...], "docstrings": [...], "paires": [...], "clés": {clé: compte}}.
    Ce qu'elle fait : None si le fichier ne se lit pas. Les tests (cas 16) sont lus plus tard (il faut les noms définis du projet) : on
    garde ici le texte des fonctions de test (`tests_source`) seulement pour les fichiers de test."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            arbre = ast.parse(texte)
        except (SyntaxError, ValueError, RecursionError):
            return None
    test = est_fichier_de_test(chemin)
    definies = sorted({n.name for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}) if not test else []
    docs = []
    for n in ast.walk(arbre):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(n)
            if doc:
                style = style_de_docstring(doc)
                docs.append({"nom": n.name, "ligne": n.lineno, "style": style, "documentés": parametres_documentes(doc, style),
                             "déclarés": parametres_declares(n)})
    paires = []
    portees = [arbre] + [n for n in ast.walk(arbre) if isinstance(n, ast.ClassDef)]
    for p in portees:
        fonctions = {m.name: m for m in p.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for lectrice, ecrivaine in paires_symetriques(fonctions):
            lues, ecrites = cles_lues(fonctions[lectrice]), cles_ecrites(fonctions[ecrivaine])
            if lues and ecrites:
                paires.append({"lectrice": lectrice, "écrivaine": ecrivaine, "lues": lues, "écrites": ecrites})
    cles: collections.Counter = collections.Counter()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
            cles[n.slice.value] += 1
        elif isinstance(n, ast.Dict):
            for k in n.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    cles[k.value] += 1
    tests_source = []
    if test:
        for t in _tests_d_un_fichier(arbre):
            tests_source.append({"nom": t.name, "ligne": t.lineno, "source": ast.unparse(t)})
    return {"projet": projet, "chemin": chemin, "côté": cote_du_partage(projet, chemin), "test": test, "définies": definies,
            "tests_source": tests_source, "chaînes": chaines_soeurs(arbre), "groupes": groupes_de_cas(arbre), "docstrings": docs,
            "paires": paires, "clés": dict(cles)}


def fichiers_du_corpus() -> list[tuple[str, str, Path]]:
    """Les fichiers Python du corpus : (projet, chemin relatif, chemin disque) — paquets tiers, bibliothèque standard, `poc/`."""
    sortie = []
    for p in sorted(PAQUETS.iterdir()):
        if p.is_dir() and not p.name.startswith("_"):
            for f in sorted(p.rglob("*.py")):
                sortie.append((p.name, str(f.relative_to(PAQUETS)), f))
    if STDLIB.is_dir():
        for f in sorted(STDLIB.rglob("*.py")):
            rel = str(f.relative_to(STDLIB))
            if not rel.startswith(("site-packages", "dist-packages")):
                sortie.append(("stdlib", rel, f))
    for f in sorted(RACINE_POC.rglob("*.py")):
        rel = str(f.relative_to(RACINE_POC.parent))
        if not rel.startswith("poc/data/"):
            sortie.append(("cortex", rel, f))
    return sortie


def _extraire_un(args):
    projet, chemin, disque = args
    try:
        if disque.stat().st_size > TAILLE_MAX_FICHIER:
            return None
        texte = disque.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return extraire_fichier(projet, chemin, texte)


def extraire_corpus(processus: int = 2) -> dict:
    """Écrit `data/tuteurs/g4_code_execution/corpus.jsonl.gz` : une ligne par fichier lisible. Rend un petit rapport."""
    import multiprocessing
    import time

    t0 = time.time()
    fichiers = fichiers_du_corpus()
    DOSSIER_DONNEES.mkdir(parents=True, exist_ok=True)
    n_ok = 0
    sys.setrecursionlimit(10000)
    with gzip.open(CORPUS, "wt") as f, multiprocessing.Pool(processus) as pool:
        for r in pool.imap(_extraire_un, fichiers, chunksize=32):
            if r is not None:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                n_ok += 1
    return {"fichiers": len(fichiers), "lus": n_ok, "secondes": round(time.time() - t0, 1)}


def lire_corpus() -> list[dict]:
    """Les lignes du corpus extrait."""
    with gzip.open(CORPUS, "rt") as f:
        return [json.loads(l) for l in f]


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Cas 16 — le test à écrire pour une fonction
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def tuteur_test_a_ecrire(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer la forme du test d'une fonction neuve, d'après les tests des fonctions sœurs du même fichier de test.
    Exemple : sœurs `test_charger` = "aff[f] ; assert==", `test_sauver` = "aff[f] ; assert==", `test_vide` = "with_raises[f]" →
    [("aff[f] ; assert==", 0.67), ("with_raises[f]", 0.34), puis le repli global] ; instanciée pour `relire(chemin, strict)` :
    `r = relire(⟨chemin⟩, ⟨strict⟩)` puis `assert r == ⟨attendu⟩`.
    Ce qu'elle fait : contexte = {"soeurs": [forme…] dans l'ordre du fichier, "repli": {forme: compte} (tests du côté « compte »)} ; score
    d'une forme sœur = sa part parmi les sœurs + 0,001 × proximité dans le fichier (la plus récente d'abord à égalité) ; puis les 50 formes
    les plus fréquentes du repli à 0,01 × leur part."""
    soeurs = contexte.get("soeurs") or []
    scores: dict = {}
    c = collections.Counter(soeurs)
    for i, forme in enumerate(soeurs):
        _ajouter(scores, forme, c[forme] / len(soeurs) + 0.001 * (i + 1) / len(soeurs), "état")
    repli = contexte.get("repli") or {}
    total = sum(repli.values()) or 1
    for forme, n in list(repli.items())[:50]:
        if forme not in scores:
            _ajouter(scores, forme, 0.01 * n / total, "comptes")
    return sorted((Option(v, s, src) for v, (s, src, _) in scores.items()), key=lambda o: -o.score)


def temoin_formes(contexte: dict) -> list[Option]:
    """Le témoin naïf des cas 16 et 19 : les formes les plus fréquentes du corpus côté « compte », sans regarder le fichier."""
    return [Option(v, float(n), "comptes") for v, n in (contexte.get("repli") or {}).items()]


def instancier_test(forme: str, fonction: str, parametres: list[str]) -> str:
    """À quoi ça sert : le squelette de test qu'une option désigne, écrit avec le nom et les paramètres de la fonction neuve.
    Exemple : ("aff[f] ; assert==", "relire", ["chemin", "strict"]) →
    "def test_relire():\\n    r = relire(⟨chemin⟩, ⟨strict⟩)\\n    assert r == ⟨attendu⟩".
    Ce qu'elle fait : une ligne par sorte ; les trous sont entre ⟨⟩."""
    appel = f"{fonction}(" + ", ".join(f"⟨{p}⟩" for p in parametres) + ")"
    lignes = []
    for part in forme.split(" ; "):
        avec_f = part.endswith("[f]")
        s = part[:-3] if avec_f else part
        cible = appel if avec_f else "⟨…⟩"
        if s == "aff":
            lignes.append(f"r = {cible}")
        elif s.startswith("assert") and s[6:] in OPERATEURS.values():
            lignes.append(f"assert {'r' if not avec_f else cible} {s[6:]} ⟨attendu⟩")
        elif s.startswith("assert"):
            lignes.append(f"self.{s}({'r' if not avec_f else cible}, ⟨attendu⟩)" if s[6:7].isupper() else f"assert {cible}")
        elif s == "with_raises":
            lignes.append(f"with pytest.raises(⟨Exception⟩):\n        {cible}")
        else:
            lignes.append(f"{s}: {cible}")
    return f"def test_{fonction}():\n    " + "\n    ".join(lignes)


def exemples_test_a_ecrire(corpus: list[dict], niveau: str = "complète"):
    """À quoi ça sert : les exemples du cas 16.
    Exemple : dans `poc/tests/test_tableau.py` (côté mesure), le premier test de `completer_journal` ; sœurs = les tests des autres
    fonctions du fichier ; attendu = sa forme.
    Ce qu'elle fait : relit les tests (`tests_source`) avec les noms définis dans les fichiers non-test du projet ; pour chaque fichier de
    test côté « mesure » et chaque fonction testée, un exemple (son premier test) dont les sœurs sont les tests des AUTRES fonctions du
    fichier (au moins une) ; le repli = les formes de tous les tests des fichiers côté « compte ». `niveau` : "noyau", "complète", "réduite" ou
    "signature". Rend (exemples, repli)."""
    indice = {"complète": 0, "réduite": 1, "signature": 2, "noyau": 3}[niveau]
    definies: dict[str, set] = collections.defaultdict(set)
    for r in corpus:
        definies[r["projet"]].update(r["définies"])
    repli: collections.Counter = collections.Counter()
    par_fichier = []
    for r in corpus:
        if not r["tests_source"]:
            continue
        lus = []
        for t in r["tests_source"]:
            try:
                fn = ast.parse(t["source"]).body[0]
            except SyntaxError:
                continue
            f = fonction_testee(fn, definies[r["projet"]])
            if f is None:
                continue
            formes = forme_de_test(fn, f)
            lus.append((f, formes[indice], t, [a.arg for a in fn.args.args]))
        if r["côté"] == "compte":
            repli.update(x[1] for x in lus)
        else:
            par_fichier.append((r, lus))
    repli_trie = dict(repli.most_common())
    exemples = []
    for r, lus in par_fichier:
        vus = set()
        for f, forme, t, _ in lus:
            if f in vus:
                continue
            vus.add(f)
            soeurs = [x[1] for x in lus if x[0] != f]
            if not soeurs:
                continue
            exemples.append(Exemple({"soeurs": soeurs, "repli": repli_trie, "fonction": f}, forme,
                                    f"{r['projet']}:{r['chemin']}::{t['nom']}"))
    return exemples, repli_trie


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Cas 19 — l'analogie entre branches sœurs
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def tuteur_branche_soeur(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer la forme du corps d'une nouvelle branche `elif mode == "c":` d'après les corps des branches sœurs.
    Exemple : sœurs `return to_json(x)`, `return to_yaml(x)` → [("Return(Call(Name(_),[Name(_)],[]))", 1.0), puis le repli] ; les
    feuilles (`feuilles_par_analogie`) : ["⟨trou⟩", "x"].
    Ce qu'elle fait : contexte = {"soeurs": [forme…] dans l'ordre, "repli": {forme: compte}} ; même calcul que le cas 16 (part parmi les
    sœurs, la plus proche d'abord à égalité, puis le repli global)."""
    return tuteur_test_a_ecrire(contexte)


TROU = "⟨trou⟩"


def feuilles_par_analogie(feuilles_soeurs: list[list[str]], constante: str | None = None) -> list[str]:
    """À quoi ça sert : les feuilles d'une branche neuve, recopiées des sœurs de même forme ; celles qui diffèrent deviennent des trous.
    Exemple : [["to_json", "x"], ["to_yaml", "x"]] → ["⟨trou⟩", "x"] ; avec la constante "'csv'" de la nouvelle branche et des sœurs
    [["'json'"], ["'yaml'"]] dont chaque feuille égale la constante de sa branche → ["'csv'"] (la feuille suit la constante).
    Ce qu'elle fait : position par position, la valeur commune à toutes les sœurs, sinon un trou ; si la constante de la nouvelle
    branche est donnée et que, dans chaque sœur, la feuille à cette position égale la constante de la sœur (`constantes_soeurs`, passé
    par l'appelant via la dernière entrée), la constante remplit le trou."""
    if not feuilles_soeurs:
        return []
    n = len(feuilles_soeurs[0])
    sortie = []
    for i in range(n):
        vals = {f[i] for f in feuilles_soeurs if len(f) == n}
        sortie.append(next(iter(vals)) if len(vals) == 1 else TROU)
    return sortie


def exemples_branche_soeur(corpus: list[dict]):
    """À quoi ça sert : les exemples du cas 19.
    Exemple : dans un fichier côté mesure, `if fmt == "json": … elif fmt == "yaml": … elif fmt == "csv": …` → sœurs = les deux premiers
    corps, attendu = la forme du dernier.
    Ce qu'elle fait : pour chaque chaîne d'au moins 3 branches d'un fichier côté « mesure », la dernière branche (hors `else`) est tenue à
    part ; le repli = les formes de toutes les branches des chaînes côté « compte ». Rend (exemples, repli)."""
    repli: collections.Counter = collections.Counter()
    exemples = []
    for r in corpus:
        for ch in r["chaînes"]:
            if r["côté"] == "compte":
                repli.update(b["forme"] for b in ch["branches"])
    repli_trie = dict(repli.most_common())
    for r in corpus:
        if r["côté"] != "mesure":
            continue
        for ch in r["chaînes"]:
            brs = ch["branches"]
            exemples.append(Exemple({"soeurs": [b["forme"] for b in brs[:-1]], "repli": repli_trie, "branches": brs},
                                    brs[-1]["forme"], f"{r['projet']}:{r['chemin']}:{ch['ligne']} ({ch['sujet']})"))
    return exemples, repli_trie


def mesure_des_feuilles(exemples: list[Exemple]) -> dict:
    """Pour les exemples dont la forme attendue est celle d'au moins une sœur : la part des feuilles recopiées justes, la part de trous, et
    la part des trous dont la valeur attendue est la constante de la branche (ou la contient)."""
    copiees = justes = trous = trous_constante = trous_normalises = total = n = 0
    for ex in exemples:
        brs = ex.contexte["branches"]
        cible = brs[-1]
        memes = [b for b in brs[:-1] if b["forme"] == cible["forme"]]
        if not memes:
            continue
        n += 1
        pred = feuilles_par_analogie([b["feuilles"] for b in memes])
        for p, v in zip(pred, cible["feuilles"]):
            total += 1
            if p == TROU:
                trous += 1
                c = cible["constante"].strip("'\"")
                if c and (v == cible["constante"] or c in v):
                    trous_constante += 1
                if lu_dans_la_constante(v, cible["constante"]):
                    trous_normalises += 1
            else:
                copiees += 1
                justes += p == v
    return {"exemples à forme sœur": n, "feuilles": total, "recopiées": copiees,
            "recopiées justes": round(justes / copiees, 4) if copiees else None,
            "part de trous": round(trous / total, 4) if total else None,
            "trous remplis par la constante de la branche": round(trous_constante / trous, 4) if trous else None,
            "trous qui se lisent dans la constante (normalisée)": round(trous_normalises / trous, 4) if trous else None}


def _normal(texte: str) -> str:
    return re.sub(r"[^0-9a-z]", "", texte.lower())


def lu_dans_la_constante(feuille: str, constante: str) -> bool:
    """À quoi ça sert : reconnaître une feuille dérivée de la constante de sa branche (le trou que la constante remplit).
    Exemple : ("default_value", "'DefaultValue'") → vrai ; ("SHA1", "'SHA-1'") → vrai ; ("_receive_call", "'samp.client.receiveCall'")
    → vrai (dernier segment) ; ("version_10", "'1.0'") → vrai ; ("x", "'json'") → faux.
    Ce qu'elle fait : minuscules, seulement lettres et chiffres ; vrai si la constante normalisée (ou son dernier segment pointé)
    (au moins 2 caractères) est contenue dans la feuille normalisée, ou l'inverse quand la feuille a au moins 3 caractères."""
    f = _normal(feuille)
    brut = constante.strip("'\"")
    for c in {_normal(brut), _normal(brut.rsplit(".", 1)[-1])}:
        if len(c) >= 2 and f and (c in f or (len(f) >= 3 and f in c)):
            return True
    return False


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Cas 22 — l'exhaustivité des cas
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def tuteur_cas_manquant(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer la constante qui manque à une suite de comparaisons, d'après les autres comparaisons de la même variable
    dans le projet.
    Exemple : ici `mode` comparé à "r", "w" ; ailleurs dans le projet `mode` ∈ {"r", "w", "a"} (2 fonctions) et {"r", "rb"} (1) →
    [("a", 2.02), ("rb", 1.01)].
    Ce qu'elle fait : contexte = {"présentes": ["r", "w"], "ailleurs": [[constantes d'une autre fonction pour la même clé]…]} ; pour chaque
    constante c absente d'ici et de même type que les présentes : score = nombre de groupes d'ailleurs qui contiennent c ET au moins une
    constante présente (co-occurrence) + 0,01 × nombre de groupes qui contiennent c."""
    presentes = list(contexte.get("présentes") or [])
    types = {type(c) for c in presentes}
    ens = set(presentes)
    cooc: collections.Counter = collections.Counter()
    tout: collections.Counter = collections.Counter()
    for g in contexte.get("ailleurs") or []:
        sg = set(g)
        partage = bool(sg & ens)
        for c in sg - ens:
            if types and type(c) not in types:
                continue
            tout[c] += 1
            if partage:
                cooc[c] += 1
    return sorted((Option(c, cooc[c] + 0.01 * tout[c], "comptes") for c in tout), key=lambda o: (-o.score, str(o.valeur)))


def temoin_cas_manquant(contexte: dict) -> list[Option]:
    """Le témoin naïf du cas 22 : toutes les constantes de même type comparées à une variable quelconque ailleurs dans le projet, par
    fréquence, moins les présentes."""
    ens = set(contexte.get("présentes") or [])
    types = {type(c) for c in ens}
    return [Option(c, float(n), "comptes") for c, n in (contexte.get("projet_toutes") or {}).items()
            if c not in ens and (not types or type(c) in types)]


def exemples_cas_manquant(corpus: list[dict], ailleurs: str = "autres fichiers"):
    """À quoi ça sert : les exemples du cas 22.
    Exemple : dans `sqlalchemy/…/x.py` (côté mesure), `def f(): if kind == "a" … elif kind == "b" … elif kind == "c"` → présentes
    ["a", "b"], attendu "c", ailleurs = les groupes de la clé `kind` des autres fichiers du projet.
    Ce qu'elle fait : pour chaque groupe d'au moins 2 constantes d'un fichier côté « mesure », la dernière constante dans l'ordre du source
    est tenue à part ; « ailleurs » = les groupes de même clé dans les AUTRES fichiers du projet (`ailleurs="autres fichiers"`) ou dans
    les autres fonctions du projet, même fichier compris (`"autres fonctions"`). Le témoin reçoit toutes les constantes comparées dans
    les autres fichiers du projet, comptées."""
    par_projet: dict = collections.defaultdict(list)
    for r in corpus:
        par_projet[r["projet"]].append(r)
    exemples = []
    for projet, rs in par_projet.items():
        index: dict = collections.defaultdict(list)       # clé → [(chemin, fonction, constantes)]
        toutes_par_fichier: dict = collections.defaultdict(collections.Counter)
        for r in rs:
            for g in r["groupes"]:
                index[g["clé"]].append((r["chemin"], g["fonction"], g["constantes"]))
                toutes_par_fichier[r["chemin"]].update(set(g["constantes"]))
        toutes_projet: collections.Counter = collections.Counter()
        for c in toutes_par_fichier.values():
            toutes_projet.update(c)
        for r in rs:
            if r["côté"] != "mesure":
                continue
            toutes = toutes_projet - toutes_par_fichier[r["chemin"]]
            toutes_triees = None
            for g in r["groupes"]:
                cs = g["constantes"]
                if len(cs) < 2:
                    continue
                if ailleurs == "autres fichiers":
                    autres = [x[2] for x in index[g["clé"]] if x[0] != r["chemin"]]
                else:
                    autres = [x[2] for x in index[g["clé"]] if not (x[0] == r["chemin"] and x[1] == g["fonction"])]
                if toutes_triees is None:
                    toutes_triees = dict(toutes.most_common())
                exemples.append(Exemple({"présentes": cs[:-1], "ailleurs": autres, "projet_toutes": toutes_triees, "clé": g["clé"]},
                                        cs[-1], f"{projet}:{r['chemin']}:{g['fonction']} ({g['clé']})"))
    return exemples


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Cas 35 — la docstring qui suit la signature
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def tuteur_style_docstring(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer le style de la docstring d'une fonction neuve (et donc son squelette).
    Exemple : dans `poc/tuteurs/__init__.py`, les autres fonctions sont au style « cortex » (« À quoi ça sert / Exemple / Ce qu'elle
    fait ») → [("cortex", 1.0x), …] ; squelette : `squelette_docstring("cortex", …)`.
    Ce qu'elle fait : contexte = {"fichier": {style: compte} (les autres fonctions documentées du fichier), "projet": {style: compte}
    (les autres fichiers du projet), "repli": {style: compte} (côté « compte »)} ; score = part dans le fichier + 0,1 × part dans le projet
    + 0,01 × part globale ; les six styles sont toujours dans la liste."""
    scores = {}
    for nom, poids in (("fichier", 1.0), ("projet", 0.1), ("repli", 0.01)):
        c = contexte.get(nom) or {}
        tot = sum(c.values())
        for s in STYLES:
            scores[s] = scores.get(s, 0.0) + (poids * c.get(s, 0) / tot if tot else 0.0)
    return sorted((Option(s, round(v, 6), "comptes") for s, v in scores.items()), key=lambda o: -o.score)


def temoin_style_docstring(contexte: dict) -> list[Option]:
    """Le témoin naïf du cas 35 (style) : les styles par fréquence globale côté « compte »."""
    c = contexte.get("repli") or {}
    return sorted((Option(s, float(c.get(s, 0)), "comptes") for s in STYLES), key=lambda o: -o.score)


VARIANTES = ("tous", "sans_étoiles", "sans_défaut", "sans_kwonly", "positionnels")


def variante(declares: list[list[str]], nom: str) -> tuple[str, ...]:
    """À quoi ça sert : une lecture de la signature comme liste de paramètres à documenter.
    Exemple : déclarés [["x","pos"], ["n","défaut"], ["args","*"], ["kw","**"]] → "tous" ("x","n","args","kw") ; "sans_étoiles" ("x","n") ;
    "sans_défaut" ("x",) ; "positionnels" ("x", "n").
    Ce qu'elle fait : filtre les sortes de paramètres selon la variante."""
    garde = {"tous": None, "sans_étoiles": {"pos", "défaut", "kwonly", "kwonly_défaut"}, "sans_défaut": {"pos", "kwonly"},
             "sans_kwonly": {"pos", "défaut", "*", "**"}, "positionnels": {"pos", "défaut"}}[nom]
    return tuple(n for n, s in declares if garde is None or s in garde)


def tuteur_parametres_documentes(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer la liste des paramètres qu'une docstring documente, depuis la signature.
    Exemple : `def lire(chemin, strict=False, *args, **kwargs)` dans un projet qui documente d'ordinaire sans `*args`/`**kwargs` →
    [(("chemin", "strict"), 0.7), (("chemin", "strict", "args", "kwargs"), 0.2), (("chemin",), 0.1)].
    Ce qu'elle fait : contexte = {"déclarés": [[nom, sorte]…], "projet": {variante: compte} (variante retrouvée dans les autres fichiers
    du projet)} ; une option par liste distincte que donnent les variantes (`VARIANTES`), score = part de la variante dans le projet
    + un a priori décroissant (tous 0,05 > sans_étoiles 0,04 > …) qui départage un projet sans compte."""
    declares = contexte.get("déclarés") or []
    c = contexte.get("projet") or {}
    tot = sum(c.values())
    scores: dict = {}
    for i, v in enumerate(VARIANTES):
        liste = variante(declares, v)
        if not liste:
            continue
        s = (c.get(v, 0) / tot if tot else 0.0) + 0.05 - 0.01 * i
        if liste not in scores or scores[liste] < s:
            scores[liste] = s
    return sorted((Option(l, round(s, 6), "types") for l, s in scores.items()), key=lambda o: -o.score)


def squelette_docstring(style: str, parametres: list[str]) -> str:
    """À quoi ça sert : le texte du squelette que l'option de style désigne, avec les paramètres déclarés.
    Exemple : ("google", ["a", "b"]) → "⟨résumé⟩\\n\\nArgs:\\n    a: ⟨…⟩\\n    b: ⟨…⟩\\n\\nReturns:\\n    ⟨…⟩" ;
    ("cortex", …) → "À quoi ça sert : ⟨…⟩\\nExemple : ⟨…⟩\\nCe qu'elle fait : ⟨…⟩".
    Ce qu'elle fait : un gabarit par style ; les trous entre ⟨⟩."""
    if style == "cortex":
        return "À quoi ça sert : ⟨…⟩\nExemple : ⟨…⟩\nCe qu'elle fait : ⟨…⟩"
    if style == "google":
        return "⟨résumé⟩\n\nArgs:\n" + "".join(f"    {p}: ⟨…⟩\n" for p in parametres) + "\nReturns:\n    ⟨…⟩"
    if style == "numpy":
        return "⟨résumé⟩\n\nParameters\n----------\n" + "".join(f"{p} : ⟨type⟩\n    ⟨…⟩\n" for p in parametres) + \
            "\nReturns\n-------\n⟨type⟩"
    if style == "sphinx":
        return "⟨résumé⟩\n\n" + "".join(f":param {p}: ⟨…⟩\n" for p in parametres) + ":returns: ⟨…⟩"
    if style == "epytext":
        return "⟨résumé⟩\n\n" + "".join(f"@param {p}: ⟨…⟩\n" for p in parametres) + "@return: ⟨…⟩"
    return "⟨résumé⟩"


def exemples_docstring(corpus: list[dict]):
    """À quoi ça sert : les exemples du cas 35, en deux jeux (style ; paramètres documentés).
    Exemple : la fonction `f(a, b=1, **kw)` d'un fichier côté mesure, docstring google `Args: a, b` → style "google", paramètres ("a", "b").
    Ce qu'elle fait : style — chaque fonction documentée d'un fichier côté « mesure » ; contexte = les styles des AUTRES fonctions du
    fichier, des autres fichiers du projet, et le repli global côté « compte ». Paramètres — les fonctions des styles à section
    (google, numpy, sphinx, epytext) avec au moins un paramètre documenté et un déclaré ; contexte = la signature et les variantes
    retrouvées dans les autres fichiers du projet (la première variante, dans l'ordre de `VARIANTES`, qui rend exactement la liste
    documentée). Rend (exemples_style, exemples_params, repli)."""
    repli: collections.Counter = collections.Counter()
    styles_fichier: dict = {}
    var_fichier: dict = {}
    par_projet_styles: dict = collections.defaultdict(collections.Counter)
    par_projet_var: dict = collections.defaultdict(collections.Counter)
    for r in corpus:
        cs = collections.Counter(d["style"] for d in r["docstrings"])
        styles_fichier[(r["projet"], r["chemin"])] = cs
        par_projet_styles[r["projet"]].update(cs)
        if r["côté"] == "compte":
            repli.update(cs)
        cv: collections.Counter = collections.Counter()
        for d in r["docstrings"]:
            if d["documentés"]:
                for v in VARIANTES:
                    if list(variante(d["déclarés"], v)) == d["documentés"]:
                        cv[v] += 1
                        break
        var_fichier[(r["projet"], r["chemin"])] = cv
        par_projet_var[r["projet"]].update(cv)
    repli_d = dict(repli)
    ex_style, ex_params = [], []
    for r in corpus:
        if r["côté"] != "mesure" or not r["docstrings"]:
            continue
        cle = (r["projet"], r["chemin"])
        projet_s = par_projet_styles[r["projet"]] - styles_fichier[cle]
        projet_v = par_projet_var[r["projet"]] - var_fichier[cle]
        for d in r["docstrings"]:
            fichier = collections.Counter(styles_fichier[cle])
            fichier[d["style"]] -= 1
            ex_style.append(Exemple({"fichier": dict(+fichier), "projet": dict(projet_s), "repli": repli_d}, d["style"],
                                    f"{r['projet']}:{r['chemin']}:{d['nom']}"))
            if d["documentés"] and d["déclarés"] and d["style"] in ("google", "numpy", "sphinx", "epytext"):
                ex_params.append(Exemple({"déclarés": d["déclarés"], "projet": dict(projet_v)}, tuple(d["documentés"]),
                                         f"{r['projet']}:{r['chemin']}:{d['nom']} ({d['style']})"))
    return ex_style, ex_params, repli_d


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Cas 39 — la symétrie lecture / écriture
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def tuteur_cles_symetriques(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer la clé suivante qu'écrit `sauver_x`, d'après celles que lit `charger_x` (ou l'inverse).
    Exemple : `charger_etat` lit "version", "pas", "notes" ; `sauver_etat` a déjà écrit "version" → [("pas", 0.67), ("notes", 0.33)].
    Ce qu'elle fait : contexte = {"source": [clés de la fonction symétrique, dans l'ordre], "déjà": [clés déjà écrites ici]} ; options =
    les clés de la source pas encore écrites, la première de la source en tête (score décroissant avec le rang)."""
    deja = set(contexte.get("déjà") or [])
    reste = [c for c in contexte.get("source") or [] if c not in deja]
    return [Option(c, round(1.0 - i / (len(reste) + 1), 6), "état") for i, c in enumerate(reste)]


def temoin_cles_symetriques(contexte: dict) -> list[Option]:
    """Le témoin naïf du cas 39 : toutes les clés chaîne du fichier (indices et dicts littéraux), par fréquence, moins celles déjà
    écrites."""
    deja = set(contexte.get("déjà") or [])
    return [Option(c, float(n), "comptes") for c, n in (contexte.get("clés_du_fichier") or {}).items() if c not in deja]


def exemples_cles_symetriques(corpus: list[dict], sens: str = "lecture→écriture", sans_genere: bool = True):
    """À quoi ça sert : les exemples du cas 39.
    Exemple : `from_dict` lit "name", "id" ; `to_dict` écrit {"name": …, "id": …} → deux exemples : (source ["name", "id"], déjà []) →
    "name" ; (source, déjà ["name"]) → "id".
    Ce qu'elle fait : pour chaque paire (lectrice, écrivaine) de chaque fichier (les deux côtés du partage : le tuteur ne compte rien,
    il lit la fonction sœur), un exemple par clé de la fonction à écrire, dans l'ordre du source. `sens` : "lecture→écriture" (écrire
    l'écrivaine) ou "écriture→lecture". `sans_genere` : saute le code généré (`CODE_GENERE`)."""
    exemples = []
    for r in corpus:
        if sans_genere and r["chemin"].startswith(CODE_GENERE):
            continue
        cles = dict(sorted(r["clés"].items(), key=lambda kv: -kv[1]))
        for p in r["paires"]:
            source, cible = (p["lues"], p["écrites"]) if sens == "lecture→écriture" else (p["écrites"], p["lues"])
            for i, c in enumerate(cible):
                exemples.append(Exemple({"source": source, "déjà": cible[:i], "clés_du_fichier": cles}, c,
                                        f"{r['projet']}:{r['chemin']}:{p['lectrice']}/{p['écrivaine']}"))
    return exemples


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Les mesures
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def _cas_concret(tuteur, ex: Exemple, n: int = 5) -> dict:
    """Le cas concret d'un rapport : la provenance, les n premières options, l'attendu et son rang."""
    opts = sorted(tuteur(ex.contexte), key=lambda o: -o.score)
    rang = next((i + 1 for i, o in enumerate(opts) if o.valeur == ex.attendu), None)
    return {"provenance": ex.provenance, "options": [[repr(o.valeur), o.score, o.source] for o in opts[:n]],
            "attendu": repr(ex.attendu), "rang": rang, "taille": len(opts)}


COMMITPACKFT = RACINE_POC / "data" / "jeux" / "code" / "commitpackft" / "data.jsonl"


def _entiers_et_squelette(texte: str):
    """(squelette sans les entiers, liste des entiers dans l'ordre) d'un source, ou None s'il ne se lit pas."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            arbre = ast.parse(texte)
        except (SyntaxError, ValueError, RecursionError):
            return None
    entiers = []
    for n in ast.walk(arbre):
        if isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
            entiers.append(n.value)
            n.value = 0
    return ast.dump(arbre), entiers


def exemples_commits_d_un_entier(limite: int | None = None) -> list[Exemple]:
    """À quoi ça sert : un contrôle hors du générateur de mutations — les vrais commits de CommitPackFT qui ne changent qu'un entier.
    Exemple : un commit `retries = 3` → `retries = 5` (rien d'autre ne change dans le fichier) → contexte {valeur_actuelle "3", trace [],
    entiers_du_fichier}, attendu 5.
    Ce qu'elle fait : pour chaque commit, compare l'arbre d'avant et celui d'après, entiers remplacés par 0 ; s'ils sont égaux et qu'un
    seul entier diffère, c'est un exemple. Sans trace (CommitPackFT n'a pas de tests lancés) : ne mesure que la part « voisins »."""
    sortie = []
    with open(COMMITPACKFT) as f:
        for i, ligne in enumerate(f):
            if limite and i >= limite:
                break
            d = json.loads(ligne)
            a, b = _entiers_et_squelette(d["old_contents"]), _entiers_et_squelette(d["new_contents"])
            if not a or not b or a[0] != b[0] or len(a[1]) != len(b[1]):
                continue
            diffs = [(x, y) for x, y in zip(a[1], b[1]) if x != y]
            if len(diffs) != 1:
                continue
            ancien, nouveau = diffs[0]
            c = collections.Counter(a[1])
            sortie.append(Exemple({"valeur_actuelle": str(ancien), "trace": [], "entiers_du_fichier": dict(c.most_common())}, nouveau,
                                  f"CommitPackFT {d['commit'][:10]} {d['old_file']}"))
    return sortie


def _controle_commits() -> dict:
    """Le contrôle du cas 15 sur les vrais commits d'un seul entier : couverture des voisins, et l'écart |nouveau − ancien|."""
    exs = exemples_commits_d_un_entier()
    ecarts = collections.Counter(min(abs(e.attendu - int(e.contexte["valeur_actuelle"])), 11) for e in exs)
    return {"vrais commits d'un seul entier (CommitPackFT, voisins seuls, sans trace)": couverture(tuteur_valeur_execution, exs),
            "vrais commits : |nouveau − ancien| (11 = 11 ou plus)": dict(sorted(ecarts.items())),
            "vrais commits : témoin naïf": couverture(temoin_valeur_execution, exs)}


def mesurer_15() -> dict:
    """Mesure le cas 15 (toutes les parts : le tuteur ne compte rien) ; détail par part, sans voisins, témoin."""
    exs = exemples_valeur_execution()
    tous = [e for _, e in exs]
    sans_voisins = [Exemple(dict(e.contexte, voisins=False), e.attendu, e.provenance) for e in tous]
    avec_comp = [e for e in tous if any((t.get("comparaison") or {}).get("op") for t in e.contexte["trace"])]
    details = {
        "jeu": "reflexion-v3, réparations de la mutation constante (train + dev + test : le tuteur ne compte rien)",
        "par part": {p: couverture(tuteur_valeur_execution, [e for q, e in exs if q == p]) for p in ("train", "dev", "test")},
        "exécution seule (sans voisins ±1, ±2)": couverture(tuteur_valeur_execution, sans_voisins),
        "exécution seule, traces avec une comparaison": couverture(
            tuteur_valeur_execution, [Exemple(dict(e.contexte, voisins=False), e.attendu) for e in avec_comp]),
        "témoin naïf (entiers du fichier muté, par fréquence)": couverture(temoin_valeur_execution, tous),
        "voisins seuls (sans la trace), départagés par le fichier": couverture(
            tuteur_valeur_execution, [Exemple(dict(e.contexte, trace=[]), e.attendu) for e in tous]),
        "voisins seuls, dev + test": couverture(
            tuteur_valeur_execution, [Exemple(dict(e.contexte, trace=[]), e.attendu) for p, e in exs if p != "train"]),
        "tuteur, dev + test": couverture(tuteur_valeur_execution, [e for p, e in exs if p != "train"]),
        "preuve forte de l'exécution en tête : juste / en tout": [
            sum(1 for e in tous if (o := tuteur_valeur_execution(e.contexte)) and o[0].source == "exécution"
                and o[0].valeur == e.attendu),
            sum(1 for e in tous if (o := tuteur_valeur_execution(e.contexte)) and o[0].source == "exécution")],
        "valeur actuelle = attendu": sum(int(e.contexte["valeur_actuelle"]) == e.attendu for e in tous),
        **_controle_commits(),
        "biais du générateur": "la mutation tire l'ancien entier ± 1 (taches.py) : les voisins ±1 couvrent tout par construction",
        "cas concret": _cas_concret(tuteur_valeur_execution,
                                    next(e for e in tous if "faits_dits" in e.provenance)),
        "cas concret, exécution seule": _cas_concret(tuteur_valeur_execution,
                                                     next(e for e in sans_voisins if "faits_dits" in e.provenance)),
    }
    mesure = couverture(tuteur_valeur_execution, tous)
    ecrire_mesure("code", 15, "valeur tirée de l'exécution", mesure, details)
    return {"mesure": mesure, "détails": details}


def mesurer_16(corpus) -> dict:
    """Mesure le cas 16 aux quatre niveaux de forme (noyau, réduite, complète, signature) ; la mesure principale = le noyau."""
    details = {"jeu": "tests des fichiers côté mesure (paquets tiers, stdlib, poc/) ; repli et témoin côté compte"}
    principal = None
    for niveau in ("noyau", "réduite", "complète", "signature"):
        exs, _ = exemples_test_a_ecrire(corpus, niveau)
        m = couverture(tuteur_test_a_ecrire, exs)
        sans_repli = couverture(tuteur_test_a_ecrire, [Exemple(dict(e.contexte, repli={}), e.attendu) for e in exs])
        details[niveau] = {"tuteur": m, "sœurs seules (sans repli)": sans_repli, "témoin naïf": couverture(temoin_formes, exs)}
        if niveau == "noyau":
            principal = m
            cortex = [e for e in exs if e.provenance.startswith("cortex:")]
            details["noyau, Cortex seul"] = couverture(tuteur_test_a_ecrire, cortex)
            details["cas concret"] = _cas_concret(tuteur_test_a_ecrire, cortex[0] if cortex else exs[0])
    ecrire_mesure("code", 16, "test à écrire pour une fonction", principal, details)
    return {"mesure": principal, "détails": details}


def mesurer_19(corpus) -> dict:
    exs, _ = exemples_branche_soeur(corpus)
    m = couverture(tuteur_branche_soeur, exs)
    details = {"jeu": "chaînes if/elif d'au moins 3 branches sur un même sujet, fichiers côté mesure ; dernière branche tenue à part",
               "sœurs seules (sans repli)": couverture(tuteur_branche_soeur, [Exemple(dict(e.contexte, repli={}), e.attendu)
                                                                              for e in exs]),
               "témoin naïf": couverture(temoin_formes, exs), "feuilles": mesure_des_feuilles(exs)}
    cortex = [e for e in exs if e.provenance.startswith("cortex:")]
    details["cas concret"] = _cas_concret(tuteur_branche_soeur, cortex[0] if cortex else exs[0], 3)
    ecrire_mesure("code", 19, "analogie entre branches sœurs", m, details)
    return {"mesure": m, "détails": details}


def mesurer_22(corpus) -> dict:
    exs = exemples_cas_manquant(corpus, "autres fichiers")
    m = couverture(tuteur_cas_manquant, exs)
    exs2 = exemples_cas_manquant(corpus, "autres fonctions")
    plafond = sum(any(e.attendu in g for g in e.contexte["ailleurs"]) for e in exs)
    details = {"jeu": "groupes de ≥ 2 constantes comparées à une même clé dans une fonction, fichiers côté mesure ; dernière constante "
                      "tenue à part ; ailleurs = autres fichiers du projet",
               "plafond (attendu comparé à la même clé ailleurs)": round(plafond / len(exs), 4) if exs else 0,
               "ailleurs = autres fonctions (même fichier compris)": couverture(tuteur_cas_manquant, exs2),
               "témoin naïf": couverture(temoin_cas_manquant, exs)}
    cortex = [e for e in exs if e.provenance.startswith("cortex:") and tuteur_cas_manquant(e.contexte)]
    details["cas concret"] = _cas_concret(tuteur_cas_manquant, cortex[0] if cortex else exs[0])
    ecrire_mesure("code", 22, "exhaustivité des cas", m, details)
    return {"mesure": m, "détails": details}


def mesurer_35(corpus) -> dict:
    ex_style, ex_params, _ = exemples_docstring(corpus)
    m = couverture(tuteur_style_docstring, ex_style)
    egal_ensemble = lambda a, b: set(a) == set(b)
    details = {"jeu": "fonctions documentées des fichiers côté mesure ; contexte = autres fonctions du fichier, autres fichiers du "
                      "projet ; repli côté compte",
               "style, témoin naïf": couverture(temoin_style_docstring, ex_style),
               "style, Cortex seul": couverture(tuteur_style_docstring, [e for e in ex_style if e.provenance.startswith("cortex:")]),
               "paramètres documentés (liste ordonnée)": couverture(tuteur_parametres_documentes, ex_params),
               "paramètres documentés (même ensemble)": couverture(tuteur_parametres_documentes, ex_params, egal=egal_ensemble),
               "paramètres, témoin « documentés = déclarés »": couverture(
                   lambda c: [Option(variante(c["déclarés"], "tous"), 1.0, "types")], ex_params),
               "par style": {s: len([e for e in ex_style if e.attendu == s]) for s in STYLES}}
    cortex = [e for e in ex_style if e.provenance.startswith("cortex:")]
    details["cas concret, style"] = _cas_concret(tuteur_style_docstring, cortex[0] if cortex else ex_style[0])
    avec_etoiles = [e for e in ex_params if len({tuple(o.valeur) for o in tuteur_parametres_documentes(e.contexte)}) > 1]
    details["cas concret, paramètres"] = _cas_concret(tuteur_parametres_documentes, avec_etoiles[0] if avec_etoiles else ex_params[0])
    ecrire_mesure("code", 35, "docstring qui suit la signature", m, details)
    return {"mesure": m, "détails": details}


def mesurer_39(corpus) -> dict:
    exs = exemples_cles_symetriques(corpus, "lecture→écriture")
    exs_inv = exemples_cles_symetriques(corpus, "écriture→lecture")
    m = couverture(tuteur_cles_symetriques, exs + exs_inv)
    paires = [p for r in corpus if not r["chemin"].startswith(CODE_GENERE) for p in r["paires"]]
    generes = sum(len(r["paires"]) for r in corpus if r["chemin"].startswith(CODE_GENERE))
    avec_gen = exemples_cles_symetriques(corpus, "lecture→écriture", False) + exemples_cles_symetriques(corpus, "écriture→lecture", False)
    details = {"jeu": f"{len(paires)} paires (lectrice, écrivaine) de même portée hors code généré ({generes} paires générées de "
                      "selenium devtools à part) ; un exemple par clé à écrire (le tuteur ne compte rien : toutes les parts)",
               "avec le code généré": couverture(tuteur_cles_symetriques, avec_gen),
               "paires dont les clés écrites = les clés lues (même ordre)": sum(p["lues"] == p["écrites"] for p in paires),
               "paires dont les clés écrites ⊂ les clés lues": sum(set(p["écrites"]) <= set(p["lues"]) for p in paires),
               "lecture→écriture": couverture(tuteur_cles_symetriques, exs),
               "écriture→lecture": couverture(tuteur_cles_symetriques, exs_inv),
               "témoin naïf (clés du fichier)": couverture(temoin_cles_symetriques, exs + exs_inv),
               "paires par mot": collections.Counter(
                   next((f"{a}/{b}" for a, b in PAIRES_LECTURE_ECRITURE if a in _jetons(p["lectrice"])), "?")
                   for p in paires).most_common(12)}
    cortex = [e for e in exs if e.provenance.startswith("cortex:") and e.contexte["déjà"]]
    details["cas concret"] = _cas_concret(tuteur_cles_symetriques, cortex[0] if cortex else exs[1])
    ecrire_mesure("code", 39, "symétrie lecture / écriture", m, details)
    return {"mesure": m, "détails": details}


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in ("extraire", "mesurer"):
        print("usage : extraire | mesurer [15 16 19 22 35 39]")
        return
    if argv[0] == "extraire":
        print(json.dumps(extraire_corpus(), ensure_ascii=False))
        return
    cas = argv[1:] or ["15", "16", "19", "22", "35", "39"]
    corpus = lire_corpus() if set(cas) - {"15"} else None
    fonctions = {"15": lambda: mesurer_15(), "16": lambda: mesurer_16(corpus), "19": lambda: mesurer_19(corpus),
                 "22": lambda: mesurer_22(corpus), "35": lambda: mesurer_35(corpus), "39": lambda: mesurer_39(corpus)}
    for c in cas:
        r = fonctions[c]()
        print(f"── cas {c}")
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main(sys.argv[1:])
