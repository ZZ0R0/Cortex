"""L'arbre de syntaxe d'une base de code entière, relu dans takalaya par `node_lines` (D150), en colonnes numpy.

À quoi ça sert : C0 (`successions.py`) et C1 (`types.py`) comptent ce qui suit quoi dans tout le corpus déjà ingéré (`code-*.rkyv`,
22 M d'ids) ; relire nœud par nœud (`parts_ordered`, `name`, `calque_type` : six appels par nœud) prendrait des heures. `node_lines`
rend en un appel, pour 200 000 ids, le type, le parent, le rôle (général), le rang, le calque, le fichier et l'étendue de chaque nœud,
et ses attributs choisis (`attribut:nom`, `attribut:contexte`, `attribut:sorte`) : 1 M d'ids en 0,9 s. Rien n'est réanalysé.

Exemple réel (`code-stdlib.rkyv`, fichier `stdlib/__phello__/__init__.py`, calque #9432) : l'appel `main()` est le nœud #9456, type
`appel`, parent #9457 (l'`instruction_expression`) par le rôle `valeur` ; #9457 a pour parent le `si` #9459 par `corps`, rang 1 ;
`a.type_nom[#9455]` = « nom », `a.nom_texte(#9455)` = « main ».

Un seul défaut de `node_lines` corrigé ici : le parent d'un calque (une `fonction`, une `classe`, une `lambda`, une `compréhension`) est
son calque par `dans`, rang 0, pas sa place dans le corps (la fonction `main` du fichier ci-dessus est `corps#2` du fichier). La place
vient de l'arête comptée entrante de structure (`fichier #9432 →corps#2→ fonction #9439`), lue par `neighbors_packed` pour les seuls
calques.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from connaissance.sources import BASES

LOT = 200_000
RENVOIS = ("référence", "appelle", "attribut_de", "importe", "hérite")
ATTRIBUTS_LUS = ("attribut:nom", "attribut:contexte", "attribut:sorte", "attribut:texte", "attribut:module", "attribut:alias",
                 "attribut:résolution", "attribut:niveau")
TYPES_DE_PORTEE = ("fichier", "classe", "fonction")                  # un nom lu dans une lambda ou une compréhension vient d'ici
TYPES_CALQUE_EN_PLACE = ("fonction", "classe", "lambda", "compréhension")


class ArbreDeBase:
    """Les colonnes d'une base de code (un tableau par colonne, indexé par l'id du nœud dans la base).

    Colonnes : `type` (indice dans `types`, -1 pour une notion), `parent`, `role` (indice dans `roles`, rôle général), `rang`, `calque`,
    `fichier` (id du calque fichier), `debut`, `fin`, `nom` / `contexte` / `sorte` / `texte` (id de la notion valeur de l'attribut, 0 si
    absent). Les textes des notions se lisent par `texte_de(id)` (mis en cache).
    """

    def __init__(self, base: str, chemin: Path | None = None, journal=lambda s: None):
        import takalaya as tk
        self.base = base
        self.chemin = chemin or BASES / f"code-{base}.rkyv"
        self.a = a = tk.Archive.open(str(self.chemin))
        self.fichiers = json.loads(self.chemin.with_suffix(".index").joinpath("fichiers.json").read_text(encoding="utf-8")) \
            if self.chemin.with_suffix(".index").joinpath("fichiers.json").exists() else None
        racines = {a.name(r): r for r in a.root_calques()}
        self.schema = racines["schéma:python"]
        nature_role, nature_type = set(a.members(a.vocabulary_id("rôle"))), set(a.members(a.vocabulary_id("type")))
        membres = a.calque_members(self.schema, None)
        noms = {m: a.name(m) for m in membres}
        roles_id = [m for m in membres if m in nature_role]
        types_id = [m for m in membres if m in nature_type]
        self.id_de_role = {noms[r]: r for r in roles_id}
        structure = [r for r in roles_id if not noms[r].startswith("attribut:") and noms[r] not in RENVOIS and "#" not in noms[r]]
        attributs = [self.id_de_role[n] for n in ATTRIBUTS_LUS if n in self.id_de_role]
        noms_roles = [self.id_de_role[n] for n in ("attribut:nom", "attribut:texte") if n in self.id_de_role]
        fichier_t = next(t for t in types_id if noms[t] == "fichier")
        self.stats = a.families()["stats"]
        self.structure = a.families()["structure"]

        # les noms de types et de rôles, indicés
        self.types = sorted({noms[t] for t in types_id})
        self.roles = sorted({noms[r].split("#")[0] for r in roles_id if not noms[r].startswith("attribut:")} | {"dans"})
        indice_type = {t: self.types.index(noms[t]) for t in types_id}
        indice_role = {}
        rang_de_role = {}
        for r in roles_id:
            if not noms[r].startswith("attribut:"):
                g, _, k = noms[r].partition("#")
                indice_role[r] = self.roles.index(g)
                rang_de_role[r] = int(k) if k else 0
        dans = a.vocabulary_id("dans") if hasattr(a, "vocabulary_id") else None
        if dans is not None:
            indice_role[dans] = self.roles.index("dans")

        n = a.allocated()
        self.n = n
        self.type = np.full(n, -1, np.int16)
        self.parent = np.zeros(n, np.uint32)
        self.role = np.full(n, -1, np.int16)
        self.rang = np.zeros(n, np.uint16)
        self.calque = np.zeros(n, np.uint32)
        self.fichier = np.zeros(n, np.uint32)
        self.debut = np.zeros(n, np.uint32)
        self.fin = np.zeros(n, np.uint32)
        self.est_calque = np.zeros(n, bool)
        self.attr = {nom: np.zeros(n, np.uint32) for nom in ATTRIBUTS_LUS}
        role_attr = {self.id_de_role[nom]: nom for nom in ATTRIBUTS_LUS if nom in self.id_de_role}

        # tables de passage id de schéma → indice (les ids de schéma sont petits : une table dense)
        maxi = max(max(types_id), max(roles_id), dans or 0) + 1
        t_type = np.full(maxi, -1, np.int16)
        for t, i in indice_type.items():
            t_type[t] = i
        t_role = np.full(maxi, -1, np.int16)
        t_rang = np.zeros(maxi, np.uint16)
        for r, i in indice_role.items():
            t_role[r] = i
            t_rang[r] = rang_de_role.get(r, 0)

        for s in range(0, n, LOT):
            ids = list(range(s, min(n, s + LOT)))
            L, A, O = a.node_lines(ids, structure_roles=structure, attribute_roles=attributs, name_roles=noms_roles,
                                   depth_type=fichier_t)
            L = np.frombuffer(L, np.uint32).reshape(-1, 14)
            A = np.frombuffer(A, np.uint32).reshape(-1, 2)
            O = np.frombuffer(O, np.uint32)
            sl = slice(s, s + len(ids))
            ty = L[:, 1]
            self.type[sl] = np.where(ty < maxi, t_type[np.minimum(ty, maxi - 1)], -1)
            self.parent[sl] = L[:, 3]
            ro = L[:, 4]
            self.role[sl] = np.where(ro < maxi, t_role[np.minimum(ro, maxi - 1)], -1)
            self.rang[sl] = L[:, 5]
            self.calque[sl] = L[:, 7]
            self.fichier[sl] = L[:, 11]
            self.debut[sl] = L[:, 12]
            self.fin[sl] = L[:, 13]
            self.est_calque[sl] = (L[:, 2] & 2) != 0
            if len(A):
                proprietaire = np.repeat(np.arange(len(ids)), np.diff(O)) + s
                for rid, nom in role_attr.items():
                    m = A[:, 0] == rid
                    self.attr[nom][proprietaire[m]] = A[m, 1]
            journal(f"{self.base} : node_lines {min(n, s + LOT)} / {n}")

        # la place d'un calque dans le corps : l'arête comptée entrante de structure (rôle de rang compris)
        calques = np.flatnonzero(self.est_calque & np.isin(self.type, [self.types.index(t) for t in TYPES_CALQUE_EN_PLACE
                                                                         if t in self.types]))
        roles_de_place = np.zeros(maxi, bool)
        for r in indice_role:
            if r != dans and noms.get(r) not in RENVOIS:
                roles_de_place[r] = True
        for s in range(0, len(calques), 20_000):
            lot = [int(x) for x in calques[s:s + 20_000]]
            E = np.frombuffer(a.neighbors_packed(lot, [self.structure, self.stats], None, True), np.uint32).reshape(-1, 4)
            E = E[(E[:, 2] != E[:, 0])]
            cible = E[:, 2]
            entrante = np.isin(cible, lot)
            E = E[entrante & (E[:, 1] < maxi)]
            E = E[roles_de_place[E[:, 1]]]
            # une seule arête de place par calque : la première
            _, premiere = np.unique(E[:, 2], return_index=True)
            E = E[premiere]
            self.parent[E[:, 2]] = E[:, 0]
            self.role[E[:, 2]] = t_role[E[:, 1]]
            self.rang[E[:, 2]] = t_rang[E[:, 1]]
        self._textes: dict[int, str | None] = {}
        self._enfants = None

    # --- lectures ---

    def i_type(self, nom: str) -> int:
        return self.types.index(nom) if nom in self.types else -999

    def i_role(self, nom: str) -> int:
        return self.roles.index(nom) if nom in self.roles else -999

    def texte_de(self, notion: int) -> str | None:
        if notion == 0:
            return None
        if notion not in self._textes:
            self._textes[notion] = self.a.name(int(notion))
        return self._textes[notion]

    def textes(self, notions) -> None:
        """Remplit le cache des textes pour une liste de notions, en un appel `names`."""
        neuves = sorted({int(x) for x in notions if x and int(x) not in self._textes})
        for s in range(0, len(neuves), 100_000):
            lot = neuves[s:s + 100_000]
            for k, t in zip(lot, self.a.names(lot)):
                self._textes[k] = t

    def nom(self, n: int) -> str | None:
        return self.texte_de(int(self.attr["attribut:nom"][n]))

    def nom_type(self, n: int) -> str | None:
        t = int(self.type[n])
        return self.types[t] if t >= 0 else None

    def enfants(self):
        """(ordre, débuts) : les ids triés par (parent, début, rang) et, pour chaque id, le début de sa plage d'enfants (CSR)."""
        if self._enfants is None:
            ids = np.flatnonzero((self.type >= 0) & (self.parent > 0))
            ordre = ids[np.lexsort((self.rang[ids], self.debut[ids], self.parent[ids]))]
            parents = self.parent[ordre]
            debuts = np.searchsorted(parents, np.arange(self.n + 1, dtype=np.uint32))
            self._enfants = (ordre, debuts)
        return self._enfants

    def enfants_de(self, n: int) -> np.ndarray:
        ordre, debuts = self.enfants()
        return ordre[debuts[n]:debuts[n + 1]]
