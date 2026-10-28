"""L'index des dépendants d'une phrase analysée : pour chaque position, les positions des mots qu'elle gouverne, calculé une fois par liste.

À quoi ça sert : les règles (`regles/lieux._dependants`, `regles/oeuvres._enfants`, `regles/parente._enfants`, et par elles `carriere`,
`deces`) cherchaient les dépendants d'un mot en parcourant TOUT le document à chaque appel : sur un article de Wikipédia, n appels × n mots.
Mesuré le 28 octobre 2026 sur 600 articles de la part 1 de Wikipédia (2 350 788 mots, sous profileur) : `lieux._dependants` 160 s,
`oeuvres._enfants` 39 s, `parente._enfants` 14 s sur 910 s.

Exemple : [the(det→1), cat(nsubj→2), eat(ROOT, −1), fish(dobj→2)] → {1: [0], 2: [1, 3], −1: [2]} ; `dependants(mots, 2)` → [1, 3].

Ce qu'il fait : garde l'index de la DERNIÈRE liste vue (une référence forte : son id ne peut pas être réutilisé par une autre liste tant
qu'elle est gardée), recalculé quand la liste ou sa longueur change. Les règles ne modifient pas leurs listes de mots sur place (vérifié :
aucune affectation `mots[i] = …` dans `regles/lieux.py`, `oeuvres.py`, `parente.py`, `carriere.py`, `deces.py` ; les listes corrigées sont
des copies, `list(mots)`) — une liste modifiée sur place sans changer de longueur rendrait un index périmé. Les positions sont dans l'ordre
de la phrase, comme le parcours d'avant : les règles reçoivent les mêmes listes.
"""

from __future__ import annotations

_DERNIER: list = [None, None, -1]   # [la liste de mots, {gouverneur: [positions]}, sa longueur]


def index_des_dependants(mots: list) -> dict[int, list[int]]:
    """{position du gouverneur: [positions de ses dépendants, dans l'ordre]} pour cette liste (en cache tant que c'est la même)."""
    d = _DERNIER
    if d[0] is mots and d[2] == len(mots):
        return d[1]
    index: dict[int, list[int]] = {}
    for k, m in enumerate(mots):
        g = m.gouverneur
        liste = index.get(g)
        if liste is None:
            index[g] = [k]
        else:
            liste.append(k)
    d[0], d[1], d[2] = mots, index, len(mots)
    return index


def dependants(mots: list, position: int, relations=None) -> list[int]:
    """Les positions des mots gouvernés par `position`, dans l'ordre de la phrase, restreintes à `relations` (un ensemble ou un tuple) si
    données. Une liste neuve à chaque appel (l'appelant peut l'allonger)."""
    positions = index_des_dependants(mots).get(position)
    if not positions:
        return []
    if relations is None:
        return list(positions)
    return [k for k in positions if mots[k].relation in relations]
