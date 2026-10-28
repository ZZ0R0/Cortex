"""La résolution des noms : à quel symbole renvoie chaque occurrence d'un nom (la portée LEGB de Python, règles lues dans le schéma).

À quoi ça sert : dans takalaya V3, un nom ne dénote pas la même chose partout ; il est dénoté dans un calque (F2). Ce module décide, pour
chaque nom lié dans une portée, quel nœud est son symbole, et pour chaque occurrence d'un nom, vers quel symbole elle renvoie.

Exemple (V3.md F2) : dans
    def calcul(a):            def double(a):
        b = a * 2                 b = a * 2
        return b                  return b
il y a deux symboles `b` (un variable du calque `calcul`, un du calque `double`) ; `b` lu dans `calcul` renvoie au premier seulement.

Ce qu'elle fait, dans l'ordre de la règle `ordre_de_resolution` du schéma :
1. une liaison du nom dans la portée courante, ou une déclaration `global x` / `nonlocal x` de cette portée ;
2. les portées englobantes, en sautant celles de type `invisible_depuis_l_interieur` (la classe : ses noms ne se voient pas depuis ses
   méthodes) ;
3. le fichier ; 4. les fichiers importés par `import *` ; 5. les natifs (`len`, `print`…). Sinon : non résolu.
"""

from __future__ import annotations

import builtins
from dataclasses import dataclass, field

from code_python.schema import Schema

NATIFS = set(dir(builtins))


@dataclass
class Liaison:
    """Une construction qui lie un nom dans une portée.

    Exemple : `b = a * 2` dans `calcul` → Liaison(sorte="affectation", noeud=<id de l'occurrence `b`>).
    Les sortes : paramètre, définition (def, class), import, affectation, suppression, capture (except … as, motif de match).
    """

    sorte: str
    noeud: int


@dataclass
class Portee:
    """Une portée : un calque de type `portee` dans le schéma (fichier, classe, fonction, lambda, compréhension).

    Exemple : la portée de `est_date` (calque fonction) a pour parent la portée de `dates.py` et pour liaisons {« base »: [paramètre]}.
    """

    calque: int
    sorte: str
    nom: str
    parent: "Portee | None"
    liaisons: dict[str, list[Liaison]] = field(default_factory=dict)
    globales: set[str] = field(default_factory=set)
    nonlocales: set[str] = field(default_factory=set)
    symboles: dict[str, int] = field(default_factory=dict)
    imports_etoile: list[int] = field(default_factory=list)      # les nœuds `nom_importé` de `from m import *`
    premier_parametre: str | None = None                          # pour une fonction : le nom de son premier paramètre
    decorateurs: list[str] = field(default_factory=list)          # les décorateurs écrits comme un nom (staticmethod, property…)

    def lier(self, nom: str, sorte: str, noeud: int) -> None:
        """Ajoute une liaison de `nom` dans cette portée."""
        self.liaisons.setdefault(nom, []).append(Liaison(sorte, noeud))

    def fichier(self) -> "Portee":
        """La portée du fichier qui contient celle-ci."""
        p = self
        while p.parent is not None:
            p = p.parent
        return p


@dataclass
class Resolu:
    """Ce qu'une occurrence désigne.

    `sorte` : « symbole » (un nœud du dépôt : `noeud`), « natif » (`nom` est un natif de Python), « implicite » (un nom qu'une portée a
    sans le lier : `__name__`, `__class__`), « non_resolu ». `portee` = la portée où le symbole est dénoté (pour un symbole).
    """

    sorte: str
    noeud: int | None = None
    portee: Portee | None = None
    nom: str = ""


def portee_englobante_non_comprehension(portee: Portee, schema: Schema) -> Portee:
    """La première portée qui n'est pas une compréhension, en partant de `portee` (règle `lie_dans_l_englobant`, PEP 572).

    Exemple : `[y := f(x) for x in xs]` écrit dans `g` : `y` est lié dans `g`, pas dans la compréhension.
    """
    depuis = schema.lie_dans_l_englobant.get("affectation_expression", "compréhension")
    p = portee
    while p.sorte == depuis and p.parent is not None:
        p = p.parent
    return p


def deplacer_les_globales(portees: list[Portee]) -> None:
    """Les liaisons d'un nom déclaré `global` dans une portée vont à la portée du fichier (règle `declaration` du schéma).

    Exemple : `def init(): global CACHE; CACHE = {}` → la liaison de CACHE est rangée dans le fichier, pas dans `init`.
    """
    for p in portees:
        for nom in [n for n in p.liaisons if n in p.globales]:     # l'ordre du texte, pas celui de l'ensemble (PYTHONHASHSEED)
            p.fichier().liaisons.setdefault(nom, []).extend(p.liaisons.pop(nom))
        for nom in p.nonlocales:
            p.liaisons.pop(nom, None)       # rangées plus bas : la liaison est celle du symbole de la portée englobante


def resoudre_nonlocal(nom: str, portee: Portee, schema: Schema) -> Resolu:
    """`nonlocal x` dans `portee` : le symbole x de la portée fonctionnelle englobante la plus proche qui lie x.

    Exemple : `def f(): n = 0; def g(): nonlocal n; n += 1` → le `n` de `g` est le symbole `n` de `f`.
    """
    q = portee.parent
    while q is not None and q.sorte != schema.arret:
        if q.sorte in schema.fonctionnelles:
            if nom in q.nonlocales:
                return resoudre_nonlocal(nom, q, schema)
            if nom in q.symboles and nom not in q.globales:
                return Resolu("symbole", q.symboles[nom], q, nom)
        q = q.parent
    return Resolu("non_resolu", nom=nom)


def resoudre(nom: str, portee: Portee, schema: Schema, etoiles: "callable | None" = None) -> Resolu:
    """Le symbole que désigne `nom` lu depuis `portee`, dans l'ordre de la règle `ordre_de_resolution` du schéma.

    Exemple : `resoudre("FORME_DATE", <portée de est_date>, schema)` → le symbole FORME_DATE du fichier dates.py ;
    `resoudre("len", …)` → natif ; un nom lu dans une méthode et lié seulement dans le corps de sa classe → le fichier, puis les natifs
    (la classe est sautée). `etoiles(portee_fichier, nom)` cherche dans les fichiers importés par `import *` (fourni par l'analyseur).
    """
    # 1. la portée courante : déclaration global / nonlocal, ou liaison locale
    if nom in portee.globales:
        return resoudre_dans_le_fichier(nom, portee.fichier(), schema, etoiles)
    if nom in portee.nonlocales:
        return resoudre_nonlocal(nom, portee, schema)
    if nom in portee.symboles:
        return Resolu("symbole", portee.symboles[nom], portee, nom)
    if nom in schema.implicites.get(portee.sorte, set()) and portee.sorte != schema.arret:
        return Resolu("implicite", portee.calque, portee, nom)
    # 2. les portées englobantes, en sautant les classes
    q = portee.parent
    while q is not None and q.sorte != schema.arret:
        if q.sorte in schema.invisibles:
            if nom == "__class__" and "__class__" in schema.implicites.get(q.sorte, set()):
                return Resolu("implicite", q.calque, q, nom)    # super() et __class__ voient la classe englobante
            q = q.parent
            continue
        if nom in q.globales:
            return resoudre_dans_le_fichier(nom, q.fichier(), schema, etoiles)
        if nom in q.nonlocales:
            return resoudre_nonlocal(nom, q, schema)
        if nom in q.symboles:
            return Resolu("symbole", q.symboles[nom], q, nom)
        q = q.parent
    # 3, 4, 5. le fichier, les import *, les natifs
    return resoudre_dans_le_fichier(nom, portee.fichier(), schema, etoiles)


def resoudre_dans_le_fichier(nom: str, fichier: Portee, schema: Schema, etoiles=None) -> Resolu:
    """Les étapes 3 à 5 : le fichier, les fichiers importés par `import *`, les natifs ; sinon non résolu.

    Exemple : « re » dans dates.py → le symbole de `import re` ; « print » → natif ; « inconnu » → non résolu.
    """
    if nom in fichier.symboles:
        return Resolu("symbole", fichier.symboles[nom], fichier, nom)
    if nom in schema.implicites.get(fichier.sorte, set()):
        return Resolu("implicite", fichier.calque, fichier, nom)
    if etoiles is not None:
        trouve = etoiles(fichier, nom)
        if trouve is not None:
            return trouve
    if nom in NATIFS:
        return Resolu("natif", nom=nom)
    return Resolu("non_resolu", nom=nom)
