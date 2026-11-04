"""C4c, pas 1 : le juge par propriétés (« juge strict »), qui remplace le juge par différence de `juge.py` pour dire si un programme
vert est juste.

À quoi ça sert : le juge par différence ne compare la référence et le programme que sur une trentaine d'entrées voisines de celles des
tests (un entier k → k − 1, k + 1, 2k…) ; il laisse passer des programmes faux. Cas réel, MBPP 12 (« sort a given matrix in ascending
order according to the sum of its rows ») : `return sorted(M, key=sorted)` rend le même ordre que `sorted(M, key=sum)` sur les trois
matrices des tests et leurs voisines (lignes retournées, tronquées, doublées) ; sur `[[0, 5], [1, 1]]` (sommes 5 et 2) il garde l'ordre
au lieu de le retourner. Il faut des entrées nouvelles, pas seulement voisines.

Ce qu'il fait, en trois temps :
1. **Le type de chaque argument** est lu dans les appels de la fonction écrits dans les tests (visibles et « challenge ») : MBPP 12 a
   trois appels `sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]])`… ; l'argument est une liste (longueur 3) de listes (longueur 3, toutes
   de même longueur dans une même matrice) d'entiers (de −5 à 9). C'est le **schéma** de l'argument (`schema_de`, `fusionner`). Deux
   relations entre arguments sont gardées quand tous les appels les vérifient : un entier égal à la longueur d'une liste
   (`max_chain_length(arr, n)` avec n = len(arr)), un entier compris entre 0 et cette longueur (un indice, « k-ième »).
2. **Les entrées** : au moins 200 appels par tâche (250 visés), tirés avec une graine fixée par la tâche — moitié **proches** (dans le
   domaine des tests : mêmes signes, longueurs et valeurs du même ordre, même alphabet, listes triées si toutes celles des tests le sont),
   moitié **larges** (négatifs, zéro, grands entiers, listes vides ou longues, espaces, chiffres et majuscules dans les chaînes) ; la
   moitié de chaque part est faite en **mutant** une valeur des tests (un élément remplacé, ajouté, retiré, la liste mélangée…), l'autre
   tirée du schéma. S'y ajoutent les appels des tests eux-mêmes et les entrées voisines de `juge.py` (le juge strict rejette tout ce que
   l'ancien rejette). Un argument qui n'est pas un littéral (`Pair(5, 24)`) reste écrit tel qu'un test l'écrit.
3. **La table de l'oracle** (`table_oracle`) : la référence est exécutée deux fois dans le bac (la seconde dans l'ordre inverse, dans un
   processus neuf) ; une entrée est gardée quand la référence y rend deux fois la même valeur littérale ; une entrée où elle lève une
   exception ou dépasse le délai est hors du domaine et retirée. Si une valeur diffère entre les deux exécutions, la référence est **non
   déterministe** et la tâche est écartée (comptée). **Juger** (`juger_strict`) : le programme est exécuté sur les entrées gardées ; il est
   **juste** quand il passe les assertions « challenge » (s'il y en a) et rend une valeur égale à celle de la référence sur toutes les
   entrées, l'égalité étant celle de Python (`==`, comme les assertions de MBPP : `1 == True`), avec une tolérance relative de 10⁻⁶ sur
   les flottants (et les complexes), récursivement dans les listes, n-uplets, ensembles et dictionnaires. Une exception ou un délai du
   programme là où la référence rend une valeur est une différence.

Exemple (MBPP 12) : 262 entrées tirées, toutes gardées ; `sorted(M, key=sorted)` diffère de la référence sur 115 d'entre elles (53
proches), dont `sort_matrix([[6, 17, -5], [14, -17, 20, -8, -14], [-12]])` : la référence rend `[[-12], [14, -17, …], [6, 17, -5]]`
(sommes −12, −5, 18), le programme `[[14, -17, …], [-12], [6, 17, -5]]` : verdict « faux ».

Fichiers : les tables dans `data/connaissance/c4c/oracle-<jeu>.jsonl` (une ligne par tâche) ; les rejugements dans
`data/mesures/marcheur-code-c4c/`. Commandes (depuis `poc/`) :
    ./lancer.sh ../.venv/bin/python -m code_sachable.juge_strict oracle --jeu mbpp-full --ouvriers 3
    ./lancer.sh ../.venv/bin/python -m code_sachable.juge_strict rejuger <fichier de résultats> --jeu mbpp-full
"""

from __future__ import annotations

import argparse
import ast
import cmath
import hashlib
import json
import math
import random
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "connaissance" / "c4c"
MESURES = RACINE_POC / "data" / "mesures" / "marcheur-code-c4c"
ENTREES_VISEES = 250          # appels tirés par tâche (proches + larges), avant les tests et leurs voisins
MORCEAU = 50                  # appels par requête au bac (un appel qui bloque le fils ne fait perdre que son morceau)
DELAI_ORACLE = 0.5            # secondes par appel pour la référence
DELAI_PROGRAMME = 1.0         # secondes par appel pour le programme jugé (plus large : un programme juste mais lent n'est pas puni)
LONGUEUR_MAX_APPEL = 2000
ALPHABET_LARGE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ,.-_!?()[]"


# ═══════════════════════════════ 1. le schéma d'un argument ═══════════════════════════════

def schema_de(v) -> dict:
    """Le schéma d'une valeur littérale : sa sorte et ce qu'il faut pour en tirer d'autres du même genre.

    Exemple : `[[1, 2], [3, -4]]` → {"sorte": "list", "longueurs": [2], "element": {"sorte": "list", "longueurs": [2, 2], "element":
    {"sorte": "int", "valeurs": [1, 2, 3, -4]}, …}, "rectangulaire": [True], …}."""
    if v is None:
        return {"sorte": "none"}
    if isinstance(v, bool):
        return {"sorte": "bool"}
    if isinstance(v, int):
        return {"sorte": "int", "valeurs": [v]}
    if isinstance(v, float):
        return {"sorte": "float", "valeurs": [v]}
    if isinstance(v, complex):
        return {"sorte": "complex", "valeurs": [v]}
    if isinstance(v, str):
        return {"sorte": "str", "longueurs": [len(v)], "alphabet": sorted(set(v)), "valeurs": [v]}
    if isinstance(v, bytes):
        return {"sorte": "bytes", "valeurs": [v]}
    if isinstance(v, (list, tuple, set, frozenset)):
        sorte = {list: "list", tuple: "tuple", set: "set", frozenset: "frozenset"}[type(v)]
        elements = list(v)
        s = {"sorte": sorte, "longueurs": [len(elements)], "valeurs": [v]}
        if sorte == "tuple":
            s["formes"] = [[schema_de(x) for x in elements]]          # un n-uplet est souvent un enregistrement (positions typées)
        el = None
        for x in elements:
            el = schema_de(x) if el is None else fusionner(el, schema_de(x))
        s["element"] = el
        if sorte in ("list", "tuple") and len(elements) >= 2:
            try:
                s["triee"] = [all(elements[i] <= elements[i + 1] for i in range(len(elements) - 1))]
            except TypeError:
                s["triee"] = [False]
            s["distincte"] = [len({repr(x) for x in elements}) == len(elements)]
        lg = [len(x) for x in elements if isinstance(x, (list, tuple, str))]
        s["rectangulaire"] = [len(lg) == len(elements) and len(set(lg)) <= 1]
        return s
    if isinstance(v, dict):
        cles, vals = None, None
        for k, x in v.items():
            cles = schema_de(k) if cles is None else fusionner(cles, schema_de(k))
            vals = schema_de(x) if vals is None else fusionner(vals, schema_de(x))
        return {"sorte": "dict", "longueurs": [len(v)], "cle": cles, "valeur": vals, "valeurs": [v]}
    return {"sorte": "autre"}


def fusionner(a: dict | None, b: dict | None) -> dict | None:
    """Deux schémas d'une même place réunis : même sorte → statistiques jointes ; sortes différentes → une union (`{"sorte": "union",
    "membres": […]}`), dont chaque tirage prend un membre au hasard. Exemple : `int` (1, 2) et `int` (−4) → `int` (1, 2, −4) ;
    `int` et `float` → union."""
    if a is None:
        return b
    if b is None:
        return a
    if a["sorte"] == "union" or b["sorte"] == "union":
        membres = list(a["membres"] if a["sorte"] == "union" else [a])
        for m in (b["membres"] if b["sorte"] == "union" else [b]):
            for i, x in enumerate(membres):
                if x["sorte"] == m["sorte"]:
                    membres[i] = fusionner(x, m)
                    break
            else:
                membres.append(m)
        return {"sorte": "union", "membres": membres}
    if a["sorte"] != b["sorte"]:
        return {"sorte": "union", "membres": [a, b]}
    s = dict(a)
    for cle in ("valeurs", "longueurs", "triee", "distincte", "rectangulaire", "formes"):
        if cle in a or cle in b:
            s[cle] = (a.get(cle) or []) + (b.get(cle) or [])
    if "valeurs" in s:
        s["valeurs"] = s["valeurs"][:64]
    if "alphabet" in a or "alphabet" in b:
        s["alphabet"] = sorted(set(a.get("alphabet") or []) | set(b.get("alphabet") or []))
    for cle in ("element", "cle", "valeur"):
        if cle in a or cle in b:
            s[cle] = fusionner(a.get(cle), b.get(cle))
    return s


# ═══════════════════════════════ 2. tirer des valeurs ═══════════════════════════════

def _entier(s: dict, rng: random.Random, proche: bool) -> int:
    vals = s.get("valeurs") or [0]
    lo, hi = min(vals), max(vals)
    m = max(abs(lo), abs(hi), 1)
    if proche:
        if lo >= 0:
            haut = max(2 * hi, 10) if m < 10 ** 6 else 2 * hi
            r = rng.random()
            return rng.randint(0, min(haut, 12)) if r < 0.4 else rng.randint(max(0, lo // 2), haut)
        return rng.randint(-2 * m - 3, 2 * m + 3)
    r = rng.random()
    if r < 0.4:
        return rng.randint(-20, 20)
    if r < 0.8:
        return rng.randint(-1000, 1000)
    return rng.choice([-1, 1]) * rng.randint(10 ** 3, 10 ** 7)


def _flottant(s: dict, rng: random.Random, proche: bool) -> float:
    vals = s.get("valeurs") or [1.0]
    lo, hi = min(vals), max(vals)
    m = max(abs(lo), abs(hi), 1.0)
    if proche:
        if lo >= 0:
            return round(rng.uniform(0, 2 * m), rng.choice([0, 1, 2, 3]))
        return round(rng.uniform(-2 * m, 2 * m), rng.choice([1, 2, 3]))
    return round(rng.choice([-1, 1]) * rng.uniform(0, 10 ** rng.randint(0, 4)), rng.choice([0, 2, 5]))


def _chaine(s: dict, rng: random.Random, proche: bool) -> str:
    lg = s.get("longueurs") or [5]
    alphabet = list(s.get("alphabet") or "abc")
    if proche:
        n = rng.randint(0, max(lg) + 3) if rng.random() < 0.5 else rng.randint(min(lg), max(lg))
        # même genre de caractères que les tests : des lettres si les tests n'ont que des lettres, mais pas seulement celles vues
        genre = alphabet[:]
        if all(c.islower() for c in alphabet if c.isalpha()):
            genre += [c for c in "abcdefghijklmnopqrstuvwxyz" if rng.random() < 0.3]
        if all(c.isdigit() for c in alphabet):
            genre = list("0123456789")
        return "".join(rng.choice(genre) for _ in range(n))
    n = rng.randint(0, max(lg) * 2 + 6)
    genre = alphabet + list(ALPHABET_LARGE)
    return "".join(rng.choice(genre) for _ in range(n))


def tirer(s: dict | None, rng: random.Random, proche: bool, profondeur: int = 0):
    """Une valeur nouvelle du schéma `s` (voir le docstring du module : proche = dans le domaine des tests, sinon large)."""
    if s is None:
        return 0
    sorte = s["sorte"]
    if sorte == "union":
        return tirer(rng.choice(s["membres"]), rng, proche, profondeur)
    if sorte == "none":
        return None
    if sorte == "bool":
        return rng.random() < 0.5
    if sorte == "int":
        return _entier(s, rng, proche)
    if sorte == "float":
        return _flottant(s, rng, proche)
    if sorte == "complex":
        return complex(round(rng.uniform(-5, 5), 2), round(rng.uniform(-5, 5), 2))
    if sorte == "str":
        return _chaine(s, rng, proche)
    if sorte == "bytes":
        return bytes(rng.randint(0, 255) for _ in range(rng.randint(0, 8)))
    if sorte in ("list", "tuple", "set", "frozenset"):
        lg = s.get("longueurs") or [3]
        haut = max(lg) + (3 if proche else 8)
        if profondeur >= 1:
            haut = min(haut, 8)
        if sorte == "tuple" and s.get("formes") and len({len(f) for f in s["formes"]}) == 1 and rng.random() < (0.9 if proche else 0.6):
            # un n-uplet de longueur fixe dans tous les tests : un enregistrement, chaque position tirée de son propre schéma
            formes = s["formes"]
            positions = []
            for i in range(len(formes[0])):
                p = None
                for f in formes:
                    p = fusionner(p, f[i])
                positions.append(p)
            return tuple(tirer(p, rng, proche, profondeur + 1) for p in positions)
        n = rng.randint(min(lg), max(lg)) if proche and rng.random() < 0.5 else rng.randint(0 if not proche or rng.random() < 0.2 else 1, haut)
        el = s.get("element")
        rect = all(s.get("rectangulaire") or [False]) and el is not None and el["sorte"] in ("list", "tuple", "str")
        if rect and n and rng.random() < 0.8:
            # une matrice : toutes les lignes de la même longueur
            sous = dict(el, longueurs=[rng.randint(min(el.get("longueurs") or [1]), max(el.get("longueurs") or [3]) + (1 if proche else 3))])
            elements = [tirer(sous, rng, proche, profondeur + 1) for _ in range(n)]
        else:
            elements = [tirer(el, rng, proche, profondeur + 1) for _ in range(n)]
        if proche and all(s.get("distincte") or [False]):
            vus, garde = set(), []
            for x in elements:
                if repr(x) not in vus:
                    vus.add(repr(x))
                    garde.append(x)
            elements = garde
        if proche and all(s.get("triee") or [False]) and rng.random() < 0.85:
            try:
                elements = sorted(elements)
            except TypeError:
                pass
        if sorte == "list":
            return elements
        if sorte == "tuple":
            return tuple(elements)
        try:
            return set(elements) if sorte == "set" else frozenset(elements)
        except TypeError:
            return set() if sorte == "set" else frozenset()
    if sorte == "dict":
        lg = s.get("longueurs") or [2]
        n = rng.randint(0, max(lg) + (2 if proche else 5))
        d = {}
        for _ in range(n):
            k = tirer(s.get("cle"), rng, proche, profondeur + 1)
            try:
                d[k] = tirer(s.get("valeur"), rng, proche, profondeur + 1)
            except TypeError:
                pass
        return d
    return None


def muter(v, s: dict | None, rng: random.Random, proche: bool):
    """Une valeur d'un test légèrement changée (garde son format : une date reste une date, une matrice reste carrée…).

    Exemple : `[[1, 2, 3], [2, 4, 5], [1, 1, 1]]` → `[[1, 2, 3], [1, 1, 1], [2, 4, 5]]` (mélangée) ou `[[1, 2, 3], [2, 9, 5], [1, 1, 1]]`
    (un élément d'une ligne retiré)."""
    if isinstance(v, bool):
        return not v
    if isinstance(v, int):
        r = rng.random()
        if r < 0.3:
            return v + rng.randint(-3, 3)
        if r < 0.5:
            return v * rng.choice([2, 3]) + rng.randint(0, 1)
        if r < 0.6 and not proche:
            return -v
        return tirer(s, rng, proche) if s and s["sorte"] in ("int", "union") else v + 1
    if isinstance(v, float):
        return round(v * rng.uniform(0.3, 3.0) + (rng.uniform(-2, 2) if not proche else 0), 3)
    if isinstance(v, str):
        if not v:
            return rng.choice("abcxyz ")
        cars = list(v)
        r = rng.random()
        if r < 0.25:
            rng.shuffle(cars)
        elif r < 0.45:
            del cars[rng.randrange(len(cars))]
        elif r < 0.65:
            cars.insert(rng.randrange(len(cars) + 1), rng.choice(cars if proche else list(ALPHABET_LARGE)))
        elif r < 0.85:
            cars[rng.randrange(len(cars))] = rng.choice(cars if proche else list(ALPHABET_LARGE))
        else:
            mots = v.split(" ")
            rng.shuffle(mots)
            return " ".join(mots)
        return "".join(cars)
    if isinstance(v, (list, tuple)):
        el = (s or {}).get("element") if s and s["sorte"] != "union" else None
        elements = list(v)
        r = rng.random()
        if not elements:
            elements = [tirer(el, rng, proche, 1)] if el else elements
        elif r < 0.2:
            rng.shuffle(elements)
        elif r < 0.4:
            del elements[rng.randrange(len(elements))]
        elif r < 0.6:
            i = rng.randrange(len(elements))
            elements.insert(rng.randrange(len(elements) + 1), muter(elements[i], el, rng, proche))
        elif r < 0.85:
            i = rng.randrange(len(elements))
            elements[i] = muter(elements[i], el, rng, proche)
        else:
            elements = elements + [muter(x, el, rng, proche) for x in elements[: rng.randint(1, len(elements))]]
        if s and s["sorte"] == "list" and proche and all(s.get("triee") or [False]):
            try:
                elements = sorted(elements)
            except TypeError:
                pass
        return type(v)(elements) if isinstance(v, tuple) and type(v) is tuple else elements
    if isinstance(v, (set, frozenset)):
        elements = list(v)
        if elements and rng.random() < 0.5:
            elements.pop(rng.randrange(len(elements)))
        else:
            el = (s or {}).get("element")
            elements.append(tirer(el, rng, proche, 1))
        try:
            return type(v)(elements)
        except TypeError:
            return v
    if isinstance(v, dict):
        d = dict(v)
        if d and rng.random() < 0.4:
            d.pop(rng.choice(list(d)))
        elif d and rng.random() < 0.7:
            k = rng.choice(list(d))
            d[k] = muter(d[k], (s or {}).get("valeur"), rng, proche)
        else:
            try:
                d[tirer((s or {}).get("cle"), rng, proche, 1)] = tirer((s or {}).get("valeur"), rng, proche, 1)
            except TypeError:
                pass
        return d
    return v


# ═══════════════════════════════ 3. les appels des tests et les entrées tirées ═══════════════════════════════

def appels_des_tests(tache: dict) -> list[list[tuple]]:
    """Les appels de la fonction d'entrée écrits dans les tests (visibles et cachés) : une liste d'arguments par appel, chacun
    (« lit », valeur) ou (« texte », source) quand ce n'est pas un littéral. HumanEval : les appels `candidate(…)` de `check`."""
    textes = list(tache.get("tests") or []) + list(tache.get("tests_caches") or []) + list(tache.get("exemples_docstring") or [])
    noms = {tache["entree"], "candidate"}
    sortie, vus = [], set()
    for t in textes:
        try:
            arbre = ast.parse(t)
        except SyntaxError:
            continue
        for n in ast.walk(arbre):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in noms) or n.keywords:
                continue
            if any(isinstance(a, ast.Starred) for a in n.args):
                continue
            args = []
            for a in n.args:
                try:
                    args.append(("lit", ast.literal_eval(a)))
                except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                    args.append(("texte", ast.unparse(a)))
            cle = repr(args)
            if cle not in vus:
                vus.add(cle)
                sortie.append(args)
    return sortie


def _texte_appel(entree: str, args: list[tuple]) -> str:
    return f"{entree}({', '.join(repr(v) if s == 'lit' else v for s, v in args)})"


def _relations(appels: list[list[tuple]]) -> list[tuple]:
    """Les relations entre arguments vraies dans tous les appels : (« longueur », i, j) quand l'argument i (un entier) vaut len(argument j)
    partout ; (« indice », i, j) quand 0 ≤ argument i ≤ len(argument j) partout (et i n'est pas toujours égal à la longueur) ;
    (« même longueur », i, j) quand les séquences i et j ont partout la même longueur (au moins une fois ≥ 2)."""
    if not appels:
        return []
    n = min(len(a) for a in appels)
    rel = []
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            paires = [(a[i], a[j]) for a in appels]
            if not all(si == "lit" and sj == "lit" for (si, _), (sj, _) in paires):
                continue
            vi = [p[0][1] for p in paires]
            vj = [p[1][1] for p in paires]
            if all(isinstance(x, int) and not isinstance(x, bool) for x in vi) and all(isinstance(y, (list, tuple, str)) for y in vj):
                if all(x == len(y) for x, y in zip(vi, vj)):
                    rel.append(("longueur", i, j))
                elif all(0 <= x <= len(y) for x, y in zip(vi, vj)):
                    rel.append(("indice", i, j))
            if i < j and all(isinstance(x, (list, tuple, str)) for x in vi) and all(isinstance(y, (list, tuple, str)) for y in vj) \
                    and all(len(x) == len(y) for x, y in zip(vi, vj)) and any(len(x) >= 2 for x in vi):
                rel.append(("même longueur", i, j))
    return rel


def _appliquer_relations(valeurs: list, relations: list[tuple], rng: random.Random, sortes: list[str]) -> list:
    v = list(valeurs)
    for genre, i, j in relations:
        if genre == "même longueur" and sortes[i] == sortes[j] == "lit" and isinstance(v[i], (list, tuple, str)) \
                and isinstance(v[j], (list, tuple, str)):
            m = min(len(v[i]), len(v[j]))
            v[i], v[j] = v[i][:m], v[j][:m]
    for genre, i, j in relations:
        if sortes[i] != "lit" or sortes[j] != "lit" or not isinstance(v[j], (list, tuple, str)):
            continue
        if genre == "longueur":
            v[i] = len(v[j])
        elif genre == "indice":
            v[i] = rng.randint(0, len(v[j]))
    return v


def entrees_generees(tache: dict, visees: int = ENTREES_VISEES) -> list[tuple[str, str]]:
    """Les appels à juger : [(texte de l'appel, niveau)], niveau ∈ {« test », « voisin », « proche », « large »} ; graine = la tâche.

    Exemple (MBPP 45, `get_gcd([2, 4, 6, 8, 16])`…) : `get_gcd([2, 4, 6, 8])` (test), `get_gcd([16, 8, 6, 4, 2])` (voisin, liste
    retournée), `get_gcd([2, 12, 6, 8])` (proche, muté), `get_gcd([-311, 0, 847])` (large, tiré)."""
    from code_sachable.juge import entrees_voisines
    entree = tache["entree"]
    appels = appels_des_tests(tache)
    sortie, vus = [], set()

    def ajouter(texte: str, niveau: str) -> None:
        if texte not in vus and len(texte) <= LONGUEUR_MAX_APPEL:
            vus.add(texte)
            sortie.append((texte, niveau))

    for a in appels:
        ajouter(_texte_appel(entree, a), "test")
    for texte in entrees_voisines(list(tache.get("tests") or []) + list(tache.get("tests_caches") or []), entree, maximum=60):
        ajouter(texte, "voisin")
    if not appels:
        return sortie
    arite = Counter(len(a) for a in appels).most_common(1)[0][0]
    appels = [a for a in appels if len(a) == arite]
    schemas = []
    for i in range(arite):
        s = None
        for a in appels:
            if a[i][0] == "lit":
                s = fusionner(s, schema_de(a[i][1]))
        schemas.append(s)
    if all(s is None for s in schemas):
        return sortie                                   # aucun argument littéral : rien à tirer
    relations = _relations(appels)
    graine = int(hashlib.blake2b(tache["id"].encode(), digest_size=8).hexdigest(), 16)
    rng = random.Random(graine)
    essais = 0
    cible = len(sortie) + visees
    while len(sortie) < cible and essais < visees * 6:
        essais += 1
        proche = essais % 2 == 1
        base = rng.choice(appels)
        sortes = [s for s, _ in base]
        mutation = rng.random() < 0.5
        valeurs = []
        for i, (s, v) in enumerate(base):
            if s != "lit":
                valeurs.append(v)
            elif mutation:
                # une valeur mutée ; les autres arguments gardés tels que le test les écrit, sauf une fois sur trois
                valeurs.append(muter(v, schemas[i], rng, proche) if (rng.random() < 0.6 or i == 0) else v)
            else:
                valeurs.append(tirer(schemas[i], rng, proche))
        try:
            valeurs = _appliquer_relations(valeurs, relations, rng, sortes)
            texte = _texte_appel(entree, list(zip(sortes, valeurs)))
        except (RecursionError, TypeError, ValueError):
            continue
        ajouter(texte, "proche" if proche else "large")
    return sortie


# ═══════════════════════════════ 4. la table de l'oracle et le jugement ═══════════════════════════════

# Une valeur rendue qui n'est pas un littéral mais se compare comme un dictionnaire (`Counter`, `defaultdict`, `OrderedDict` : MBPP 40,
# 88, 653, 902 rendent un `Counter` ou un `defaultdict`, et leurs tests le comparent à un dictionnaire) est ramenée à un `dict`, de même
# dans les listes et n-uplets ; le reste est laissé tel quel (une valeur non littérale est hors de la comparaison).
NORMALISEUR = """
def __normaliser__(v, _p=0):
    if _p > 20:
        return v
    if isinstance(v, dict) and type(v) is not dict:
        return {k: __normaliser__(x, _p + 1) for k, x in v.items()}
    if type(v) is list:
        return [__normaliser__(x, _p + 1) for x in v]
    if type(v) is tuple:
        return tuple(__normaliser__(x, _p + 1) for x in v)
    if type(v) is dict:
        return {k: __normaliser__(x, _p + 1) for k, x in v.items()}
    return v
"""


def _executer(bac, programme: str, appels: list[str], delai: float) -> list[tuple[str, str]]:
    """Les résultats d'un programme sur des appels, par morceaux de `MORCEAU` (un morceau dont le fils meurt ou bloque rend « délai »
    pour chacun de ses appels) ; chaque valeur passe par `__normaliser__`."""
    ancien = bac.delai
    bac.delai = delai
    programme = programme + "\n" + NORMALISEUR
    try:
        sortie = []
        for k in range(0, len(appels), MORCEAU):
            morceau = [f"__normaliser__({a})" for a in appels[k:k + MORCEAU]]
            r = bac.appels(programme, morceau, delai_programme=5.0)
            if isinstance(r, str):
                sortie.extend([("programme", r)] * len(morceau))
            else:
                sortie.extend(r)
        return sortie
    finally:
        bac.delai = ancien


def _relire(texte: str):
    try:
        return ast.literal_eval(texte)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return texte


def egal(a, b, tolerance: float = 1e-6) -> bool:
    """L'égalité du juge : celle de Python (`1 == True`, `2 == 2.0`, `{1, 2} == {2, 1}`), avec une tolérance relative sur les flottants
    et les complexes, récursivement. Exemple : `egal((1.0, 0.1 + 0.2), (1, 0.3))` → True ; `egal([1, 2], (1, 2))` → False (comme `==`)."""
    if isinstance(a, (float, complex)) or isinstance(b, (float, complex)):
        if isinstance(a, (int, float, complex)) and isinstance(b, (int, float, complex)):
            try:
                if isinstance(a, complex) or isinstance(b, complex):
                    return cmath.isclose(complex(a), complex(b), rel_tol=tolerance, abs_tol=1e-9)
                if math.isinf(a) or math.isinf(b):
                    return a == b
                return math.isclose(a, b, rel_tol=tolerance, abs_tol=1e-9)
            except OverflowError:
                # un entier trop grand pour un flottant (MBPP 55 : `a * r * r ** (a + 2)` contre la référence en `math.pow`) :
                # l'égalité exacte de Python, qui compare un entier et un flottant sans conversion (lot 2, 4 novembre 2026)
                return a == b
        return False
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if type(a) is not type(b) or len(a) != len(b):
            return False
        return all(egal(x, y, tolerance) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(egal(a[k], b[k], tolerance) for k in a)
    try:
        return bool(a == b)
    except Exception:  # noqa: BLE001
        return False


def table_oracle(tache: dict, bac) -> dict:
    """La table de l'oracle d'une tâche : les appels où la référence rend deux fois la même valeur littérale, avec cette valeur.

    {"id", "appels": [texte], "niveaux": [niveau], "valeurs": [repr], "tirees": n, "hors_domaine": n, "non_deterministe": bool,
     "differences_entre_executions": [appel…], "secondes": s}."""
    t0 = time.perf_counter()
    entrees = entrees_generees(tache)
    appels = [a for a, _ in entrees]
    code = (tache.get("setup") or "") + "\n" + tache["code"]
    r1 = _executer(bac, code, appels, DELAI_ORACLE)
    garder = [i for i, (e, _) in enumerate(r1) if e == "valeur"]
    inverse = list(reversed(garder))
    r2 = _executer(bac, code, [appels[i] for i in inverse], DELAI_ORACLE)
    seconde = {i: r for i, r in zip(inverse, r2)}
    sortie_appels, niveaux, valeurs, instables = [], [], [], []
    for i in garder:
        e2, v2 = seconde[i]
        if e2 != "valeur":
            continue                  # délai à la seconde exécution (un appel au bord de la borne de temps) : hors du domaine
        if not egal(_relire(r1[i][1]), _relire(v2), 0.0):
            instables.append(appels[i])
            continue
        sortie_appels.append(appels[i])
        niveaux.append(entrees[i][1])
        valeurs.append(r1[i][1])
    return {"id": tache["id"], "appels": sortie_appels, "niveaux": niveaux, "valeurs": valeurs, "tirees": len(appels),
            "hors_domaine": len(appels) - len(sortie_appels) - len(instables), "non_deterministe": bool(instables),
            "differences_entre_executions": instables[:5], "secondes": round(time.perf_counter() - t0, 2)}


def juger_strict(tache: dict, programme: str, bac, table: dict) -> dict:
    """Le verdict du juge strict : {"verdict": « juste » | « faux » | « écartée » | « indécidable », "comparées": n, "différences": n,
    "différences proches": n, "exemples": [(appel, attendu, rendu)…], "vert_aux_caches": bool | None, "juste_strict": bool}.

    « écartée » : la référence est non déterministe ; « indécidable » : moins de 3 entrées gardées dans la table."""
    caches = tache.get("tests_caches") or []
    vert_caches = None
    if caches:
        (etat, _), = bac.tester([programme], caches, tache.get("setup", ""))
        vert_caches = etat == "vert"
    if table.get("non_deterministe"):
        return {"verdict": "écartée", "comparées": 0, "différences": 0, "différences proches": 0, "exemples": [],
                "vert_aux_caches": vert_caches, "juste_strict": False}
    appels = table["appels"]
    if len(appels) < 3:
        return {"verdict": "indécidable", "comparées": len(appels), "différences": 0, "différences proches": 0, "exemples": [],
                "vert_aux_caches": vert_caches, "juste_strict": False}
    res = _executer(bac, (tache.get("setup") or "") + "\n" + programme, appels, DELAI_PROGRAMME)
    diff, diff_proches, exemples = 0, 0, []
    for appel, niveau, attendu, (e, v) in zip(appels, table["niveaux"], table["valeurs"], res):
        ok = e == "valeur" and egal(_relire(attendu), _relire(v))
        if not ok:
            diff += 1
            diff_proches += niveau in ("test", "voisin", "proche")
            if len(exemples) < 3:
                exemples.append((appel, attendu, v if e == "valeur" else f"{e}:{v}"))
    verdict = "faux" if diff or vert_caches is False else "juste"
    return {"verdict": verdict, "comparées": len(appels), "différences": diff, "différences proches": diff_proches,
            "exemples": exemples, "vert_aux_caches": vert_caches, "juste_strict": verdict == "juste"}


# ═══════════════════════════════ 5. les commandes ═══════════════════════════════

def chemin_oracle(jeu: str) -> Path:
    return DONNEES / f"oracle-{jeu}.jsonl"


def lire_oracle(jeu: str) -> dict[str, dict]:
    return {t["id"]: t for t in (json.loads(l) for l in chemin_oracle(jeu).open(encoding="utf-8"))}


def _taches_du_jeu(jeu: str) -> list[dict]:
    from code_sachable.recherche import tache_du_protocole
    from code_sachable.taches import lire
    return [tache_du_protocole(t) for t in lire(jeu) if t.get("reference_verte", True)]


def _ouvrier_oracle(rang: int, ouvriers: int, jeu: str, chemin: str) -> None:
    from code_sachable.bac import Bac
    taches = _taches_du_jeu(jeu)
    with Bac(delai=DELAI_ORACLE) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % ouvriers != rang:
                continue
            table = table_oracle(t, bac)
            # la référence se juge elle-même (troisième exécution, processus neuf si le fils a été relancé) : doit être « juste »
            table["auto"] = juger_strict(t, t["code"], bac, table)["verdict"]
            f.write(json.dumps(table, ensure_ascii=False) + "\n")
            f.flush()


def construire_oracle(jeu: str, ouvriers: int) -> dict:
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")
    chemins = [str(DONNEES / f"oracle-{jeu}.part{r}.jsonl") for r in range(ouvriers)]
    procs = [ctx.Process(target=_ouvrier_oracle, args=(r, ouvriers, jeu, c)) for r, c in enumerate(chemins)]
    t0 = time.perf_counter()
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda x: x["id"])
    with chemin_oracle(jeu).open("w", encoding="utf-8") as f:
        for x in lignes:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    gardees = sorted(len(x["appels"]) for x in lignes)
    b = {"tâches": len(lignes), "non déterministes": sorted(x["id"] for x in lignes if x["non_deterministe"]),
         "auto-jugement": dict(Counter(x["auto"] for x in lignes)),
         "auto-jugement non juste": sorted(x["id"] for x in lignes if x["auto"] not in ("juste", "écartée")),
         "entrées gardées (médiane)": gardees[len(gardees) // 2] if gardees else 0,
         "tâches à moins de 200 entrées gardées": sum(1 for g in gardees if g < 200),
         "tâches à moins de 50 entrées gardées": sum(1 for g in gardees if g < 50),
         "tâches à moins de 3 entrées gardées": sum(1 for g in gardees if g < 3),
         "entrées gardées par niveau": dict(Counter(n for x in lignes for n in x["niveaux"])),
         "secondes au mur": round(time.perf_counter() - t0)}
    (DONNEES / f"oracle-{jeu}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(b, ensure_ascii=False), flush=True)
    return b


def _vert(r: dict) -> bool:
    return bool(r.get("resolu") or r.get("vert"))


def rejuger(chemin: Path, jeu: str, sortie: str | None = None) -> dict:
    """Rejuge les programmes verts d'un fichier de résultats (solveur, recherche, faisceau, témoin) avec le juge strict ; écrit
    `<sortie>.strict.jsonl` (chaque ligne : id, largeur, essayes, juste ancien, verdict strict) et `<sortie>.strict.bilan.json` (les deux
    colonnes, par budget pour la recherche, par largeur pour le faisceau)."""
    from code_sachable.bac import Bac
    taches = {t["id"]: t for t in _taches_du_jeu(jeu)}
    oracle = lire_oracle(jeu)
    lignes = [json.loads(l) for l in chemin.open(encoding="utf-8")]
    MESURES.mkdir(parents=True, exist_ok=True)
    nom = sortie or chemin.stem
    sortie_chemin = MESURES / f"{nom}.strict.jsonl"
    jugees = []
    with Bac(delai=DELAI_PROGRAMME) as bac, sortie_chemin.open("w", encoding="utf-8") as f:
        for r in lignes:
            x = {"id": r["id"], "largeur": r.get("largeur"), "vert": _vert(r), "essayes": r.get("essayes"),
                 "juste_ancien": bool(r.get("juste")), "programme": r.get("programme")}
            if x["vert"] and "juste" not in r and r["id"] in taches:
                # un fichier de C3 dont le juge ne demandait que la différence : le juge ancien (challenge ET différence) refait ici
                from code_sachable.entrainer import juger_reponse
                x["juste_ancien"] = bool(juger_reponse(taches[r["id"]], r["programme"], bac)["juste"])
            if x["vert"] and r["id"] in taches:
                x.update(juger_strict(taches[r["id"]], r["programme"], bac, oracle[r["id"]]))
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
            f.flush()
            jugees.append(x)
    b = bilan_strict(jugees)
    b["fichier"] = str(chemin)
    (MESURES / f"{nom}.strict.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(nom, json.dumps({k: v for k, v in b.items() if k not in ("passés au strict", "rejetés par le strict")}, ensure_ascii=False),
          flush=True)
    return b


def bilan_strict(jugees: list[dict]) -> dict:
    """Juge ancien / juge strict, par budget (programmes essayés ≤ b) et par largeur de faisceau."""
    from code_sachable.recherche import BUDGETS
    groupes: dict = {}
    for x in jugees:
        groupes.setdefault(x.get("largeur"), []).append(x)
    sortie = {}
    for largeur, xs in sorted(groupes.items(), key=lambda kv: (kv[0] is None, kv[0] or 0)):
        verts = [x for x in xs if x["vert"]]
        cle = "tous" if largeur is None else f"B = {largeur}"
        sortie[cle] = {
            "tâches": len(xs), "verts": len(verts),
            "justes, juge ancien": sum(x["juste_ancien"] for x in verts),
            "justes, juge strict": sum(bool(x.get("juste_strict")) for x in verts),
            "justes ancien rejetés par le strict": sum(1 for x in verts if x["juste_ancien"] and not x.get("juste_strict")),
            "justes strict rejetés par l'ancien": sum(1 for x in verts if x.get("juste_strict") and not x["juste_ancien"]),
            "écartées (référence non déterministe)": sum(1 for x in verts if x.get("verdict") == "écartée"),
            "par budget, ancien": {b: sum(1 for x in verts if x["juste_ancien"] and (x.get("essayes") or 0) <= b) for b in BUDGETS},
            "par budget, strict": {b: sum(1 for x in verts if x.get("juste_strict") and (x.get("essayes") or 0) <= b) for b in BUDGETS},
        }
    sortie["rejetés par le strict"] = sorted(x["id"] for x in jugees if x["vert"] and x["juste_ancien"] and not x.get("juste_strict"))
    sortie["passés au strict"] = sorted(x["id"] for x in jugees if x.get("juste_strict"))
    return sortie


# Les programmes que le juge strict rejette et que la lecture déclare justes (rapport C4c §1.3) : la référence trie mal hors des tests
# (MBPP 54, 71), ou fait autre chose que l'énoncé sur des entrées hors du domaine visé (HumanEval 60 : n < 0 ; MBPP 79 : chaînes à
# espace ; MBPP 118 : espaces doublés ; MBPP 104 : tri sur la première lettre ; MBPP 357 : n-uplet vide, pour `max(max(v1) for v1 …)`).
JUSTES_A_LA_LECTURE = {"mbpp/54", "mbpp/71", "HumanEval/60", "mbpp/79", "mbpp/118", "mbpp/104"}


def juste_a_la_lecture(x: dict) -> bool:
    """Le verdict « strict corrigé par la lecture » d'une ligne de `<nom>.strict.jsonl`."""
    if x.get("juste_strict"):
        return True
    if not x.get("vert"):
        return False
    return x["id"] in JUSTES_A_LA_LECTURE or (x["id"] == "mbpp/357" and "max(v1) for v1" in (x.get("programme") or ""))


def tableau() -> list[dict]:
    """Les quatre colonnes (ancien, strict, strict sur les entrées proches, strict corrigé par la lecture) de chaque fichier rejugé, par
    largeur de faisceau et par budget ; écrit `rejugement.tableau.json`."""
    from code_sachable.recherche import BUDGETS
    sortie = []
    for f in sorted(MESURES.glob("*.strict.jsonl")):
        groupes: dict = {}
        for x in (json.loads(l) for l in f.open(encoding="utf-8")):
            groupes.setdefault(x.get("largeur"), []).append(x)
        for lg, xs in sorted(groupes.items(), key=lambda kv: kv[0] or 0):
            verts = [x for x in xs if x["vert"]]
            juges = {"ancien": lambda x: x["juste_ancien"], "strict": lambda x: bool(x.get("juste_strict")),
                     "strict, entrées proches": lambda x: x.get("verdict") in ("juste", "faux") and x.get("différences proches", 0) == 0
                     and x.get("vert_aux_caches") is not False,
                     "strict corrigé par la lecture": juste_a_la_lecture}
            ligne = {"fichier": f.name.replace(".strict.jsonl", ""), "largeur": lg, "verts": len(verts)}
            for nom, j in juges.items():
                ligne[nom] = {b: sum(1 for x in verts if j(x) and (x.get("essayes") or 0) <= b) for b in BUDGETS}
            sortie.append(ligne)
    (MESURES / "rejugement.tableau.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    return sortie


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("oracle")
    x.add_argument("--jeu", default="mbpp-full")
    x.add_argument("--ouvriers", type=int, default=3)
    x = sous.add_parser("rejuger")
    x.add_argument("fichiers", nargs="+")
    x.add_argument("--jeu", default="mbpp-full")
    sous.add_parser("tableau")
    a = p.parse_args()
    if a.commande == "oracle":
        construire_oracle(a.jeu, a.ouvriers)
    elif a.commande == "tableau":
        for ligne in tableau():
            print(json.dumps(ligne, ensure_ascii=False))
    else:
        for f in a.fichiers:
            rejuger(Path(f), a.jeu)


if __name__ == "__main__":
    main()
