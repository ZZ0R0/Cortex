"""Les talons : un fichier `.py` écrit par introspection pour un module qui n'a pas de source Python lisible par l'analyseur.

À quoi ça sert : `math`, `_socket`, `itertools`, `time` sont écrits en C ; `typing.py` emploie une syntaxe que l'analyseur ne modélise pas
encore (les paramètres de type de PEP 695). Sans fichier, `math.sqrt` ne serait le nœud de rien. Le talon déclare chaque nom du module
avec sa signature quand Python la donne, pour que l'analyseur en fasse des nœuds `fonction`, `classe` et des variables comme pour un
module écrit en Python.

Exemple : `talon("math")` commence par
    '''Talon écrit par introspection de math (Python 3.13.5) : signatures seules, corps vides.'''
    def acos(x, /): ...
    …
    pi = 3.141592653589793

Ce qu'il fait : importe le module (dans le processus qui écrit le talon ; un module qui ne s'importe pas n'a pas de talon), parcourt
`dir(module)` trié (sans les noms en `__x__` sauf `__version__`), écrit `def nom<signature>: ...` pour un appelable (la signature de
`inspect.signature`, les défauts illisibles remplacés par `...` ; sans signature : `(*args, **kwargs)`), `class Nom:` avec ses méthodes et
ses attributs pour une classe, `nom = <littéral>` pour une constante simple, `nom = ...` sinon. Le texte est vérifié par `ast.parse` ;
une ligne qui ne passe pas est remplacée par sa forme sans signature. Déterministe pour un même interpréteur (ordre trié, adresses
mémoire retirées : `<… at 0x7f…>` dans une signature, un entier ≥ 2⁴⁰ comme `_ctypes._memmove_addr`).
"""

from __future__ import annotations

import ast
import contextlib
import importlib
import inspect
import io
import keyword
import re
import sys
import warnings

ADRESSE = re.compile(r"<[^<>]* at 0x[0-9a-fA-F]+>")
IDENTIFIANT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _passe(ligne: str) -> bool:
    try:
        ast.parse(ligne.strip() if not ligne.startswith(" ") else "class _:\n" + ligne)
        return True
    except SyntaxError:
        return False


def signature(objet, methode: bool = False) -> str:
    """La signature d'un appelable en texte, ou `(*args, **kwargs)` (`(self, *args, **kwargs)` pour une méthode) si Python ne la donne
    pas ou si elle ne se relit pas. Exemple : `signature(math.isclose)` → « (a, b, *, rel_tol=1e-09, abs_tol=0.0) »."""
    defaut = "(self, *args, **kwargs)" if methode else "(*args, **kwargs)"
    try:
        texte = str(inspect.signature(objet))
    except Exception:  # noqa: BLE001 — une signature de module C dont un défaut ne se relit pas (`_curses.ACS_VLINE` absent)
        return defaut
    texte = ADRESSE.sub("...", texte)
    texte = re.sub(r" -> .*$", "", texte)
    return texte if _passe(f"def f{texte}: ...") else defaut


def litteral(valeur) -> str:
    """Le texte d'une constante si c'est un littéral simple et court qui se relit (`3.14`, `'utf-8'`, `True`), sinon `...`."""
    if isinstance(valeur, int) and not isinstance(valeur, bool) and abs(valeur) >= 1 << 40:
        return "..."                 # une adresse mémoire (`_ctypes._memmove_addr`) : change à chaque processus
    if isinstance(valeur, (bool, int, float, str, bytes, type(None))):
        texte = repr(valeur)
        if len(texte) <= 120:
            try:
                if ast.literal_eval(texte) == valeur or valeur != valeur:
                    return texte
            except (ValueError, SyntaxError):
                pass
    return "..."


def noms_publics(objet) -> list[str]:
    return sorted(n for n in dir(objet) if IDENTIFIANT.match(n) and not keyword.iskeyword(n) and (not (n.startswith("__") and n.endswith("__")) or n == "__version__"))


def talon(module: str) -> str | None:
    """Le texte du talon d'un module, ou rien s'il ne s'importe pas ici."""
    try:
        with warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            warnings.simplefilter("ignore")
            m = importlib.import_module(module)
    except BaseException:  # noqa: BLE001 — un module de la plateforme absent ici, une dépendance manquante
        return None
    version = ".".join(map(str, sys.version_info[:3]))
    lignes = [f"'''Talon écrit par introspection de {module} (Python {version}) : signatures seules, corps vides.'''"]
    for nom in noms_publics(m):
        try:
            valeur = getattr(m, nom)
        except Exception:  # noqa: BLE001
            continue
        if inspect.ismodule(valeur):
            continue
        if inspect.isclass(valeur):
            lignes.append(f"class {nom}:")
            corps = []
            for membre in noms_publics(valeur):
                try:
                    v = inspect.getattr_static(valeur, membre)
                    reel = getattr(valeur, membre, v)
                except Exception:  # noqa: BLE001
                    continue
                if membre not in vars(valeur):
                    continue                           # hérité : écrit dans sa propre classe
                if callable(v) or isinstance(v, (staticmethod, classmethod)):
                    ligne = f"    def {membre}{signature(reel, methode=not isinstance(v, staticmethod))}: ..."
                    corps.append(ligne if _passe(ligne) else f"    def {membre}(self, *args, **kwargs): ...")
                else:
                    corps.append(f"    {membre} = {litteral(v) if not inspect.isdatadescriptor(v) else '...'}")
            lignes.extend(corps or ["    pass"])
        elif callable(valeur):
            ligne = f"def {nom}{signature(valeur)}: ..."
            lignes.append(ligne if _passe(ligne) else f"def {nom}(*args, **kwargs): ...")
        else:
            lignes.append(f"{nom} = {litteral(valeur)}")
    texte = "\n".join(lignes) + "\n"
    ast.parse(texte)
    return texte
