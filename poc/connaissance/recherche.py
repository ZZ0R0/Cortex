"""Le pas 3 de P2 : la recherche dans la base de connaissance de code (les bases `code-*.rkyv` ouvertes ensemble, en mmap).

À quoi ça sert : le pilote doit trouver, pour une valeur neuve, le nœud à pointer (`logging.getLogger` → le calque `fonction getLogger` de
la bibliothèque standard) ou un sous-arbre de même forme à copier. Trois fonctions, chacune sur un cas réel :

- `resoudre_import("logging", "getLogger")` → l'id global du calque `fonction getLogger` de `logging/__init__.py` ;
  `resoudre_import("os.path", "join")` → `join` de `posixpath.py` (`os` lie `path` par `import posixpath as path`) ;
- `chercher("logging")` → les nœuds dont le nom porte le mot « logging » (le module `logging`, `logging.handlers`,
  `logging.config`, la fonction `_checkLevel`… non : seulement ceux dont un MOT du nom est « logging », par exemple `setup_logging`) ;
- `formes_proches(noeud)` → les nœuds de même forme (même type, mêmes rôles rang compris, mêmes attributs non textuels, à toute
  profondeur) qui diffèrent d'au plus 2 feuilles de texte ; `ancree=True` exige en plus au moins une feuille égale.

Un **id global** est `base << 40 | id` (la convention de `Archives.compose`, takalaya D60) : la base 0 est la première ouverte.
Chaque base est un `takalaya.Archive` (lecture sans charger la base : ouverture en moins d'une milliseconde) ; l'index des formes et
des mots (`code-<base>.index/`, écrit par `ingerer.py`) est lu par `numpy.load(mmap_mode="r")`.
"""

from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from connaissance.ingerer import cle
from connaissance.sources import BASES
from code_python.differences import DERIVES, Arbre
from code_python.differences import Noeud as NoeudArbre
from mesures.couverture_code import FEUILLES_MAX, feuilles, forme_a_un_niveau, formes

ORDRE_DES_BASES = ("stdlib", "tiers", "cortex", "commitpackft")
TYPES_MODULE = ("fichier", "dossier")
TYPES_DEFINITION = ("fichier", "dossier", "fonction", "classe")
ROLES_HORS_FORME = ("dans", "octet")


def compose(base: int, identifiant: int) -> int:
    return (base << 40) | identifiant


def decompose(gid: int) -> tuple[int, int]:
    return gid >> 40, gid & ((1 << 40) - 1)


class Base:
    """Une base de code ouverte : l'archive, son schéma (rôles et types lus par leur nom), ses projets, son index."""

    def __init__(self, numero: int, nom: str, chemin: Path):
        import takalaya as tk
        self.numero, self.nom, self.chemin = numero, nom, chemin
        self.a = tk.Archive.open(str(chemin))
        racines = {self.a.name(r): r for r in self.a.root_calques()}
        self.schema = racines.pop("schéma:python")
        self.projets = racines                                   # nom du projet → calque racine
        self.nature_role, self.nature_type = self.a.vocabulary_id("rôle"), self.a.vocabulary_id("type")
        self.stats = self.a.families()["stats"]
        self._roles: dict[str, int | None] = {}
        self._noms_de_role: dict[int, str] = {}
        self._noms_de_type: dict[int, str] = {}
        index = chemin.with_suffix(".index")
        self.index = {}
        for nom_ in ("places", "noeuds_places", "fichiers_places", "formes", "noeuds_formes", "fichiers_formes", "mots", "noeuds_mots",
                     "rangs_mots"):
            if (index / f"{nom_}.npy").exists():
                self.index[nom_] = np.load(index / f"{nom_}.npy", mmap_mode="r")
        self.types_attributs = json.loads((index / "types_attributs.json").read_text(encoding="utf-8"))
        self._fichiers = None
        self._etiquettes = None
        self.dossier_index = index

    # --- le schéma ---

    def role(self, nom: str) -> int | None:
        if nom not in self._roles:
            self._roles[nom] = self.a.resolve_name_as("vocabulaire", nom, self.schema, self.nature_role)
        return self._roles[nom]

    def nom_de_role(self, role: int) -> str:
        if role not in self._noms_de_role:
            self._noms_de_role[role] = self.a.name(role) or ""
        return self._noms_de_role[role]

    def type_de(self, n: int) -> str | None:
        """Le nom du type d'un nœud : le type d'un calque, ou la tête d'un composé ; rien pour une notion."""
        t = self.a.calque_type(n)
        if t is None and self.a.is_compound(n):
            t = self.a.head(n)
        if t is None:
            return None
        if t not in self._noms_de_type:
            self._noms_de_type[t] = self.a.name(t) or ""
        return self._noms_de_type[t]

    def est_calque(self, n: int) -> bool:
        return not self.a.is_compound(n) and self.a.calque_type(n) is not None

    def attribut(self, n: int, cle_: str) -> str | None:
        r = self.role("attribut:" + cle_)
        if r is None:
            return None
        v = self.a.part(n, r)
        return None if v is None else self.a.name(v)

    def sortants(self, n: int, role: str) -> list[int]:
        r = self.role(role)
        return [] if r is None else [c for c, _ in self.a.links_in_family(n, self.stats, r)]

    def entrants(self, n: int, role: str) -> list[int]:
        r = self.role(role)
        return [] if r is None else list(self.a.sources_in_family(n, self.stats, r))

    @property
    def fichiers(self) -> list[dict]:
        if self._fichiers is None:
            self._fichiers = json.loads((self.dossier_index / "fichiers.json").read_text(encoding="utf-8"))
        return self._fichiers

    @property
    def etiquettes(self) -> list[str]:
        if self._etiquettes is None:
            self._etiquettes = json.loads((self.dossier_index / "etiquettes.json").read_text(encoding="utf-8"))
        return self._etiquettes

    def plage_du_projet(self, projet: str) -> tuple[int, int]:
        """[premier id, premier id du projet suivant) : les ids écrits pour un projet (ingerer.py les écrit l'un après l'autre)."""
        if not hasattr(self, "_debuts"):
            self._debuts = sorted(self.projets.values())
        debut = self.projets[projet]
        i = self._debuts.index(debut)
        return debut, (self._debuts[i + 1] if i + 1 < len(self._debuts) else self.a.allocated())

    @property
    def fichier_par_calque(self) -> dict[int, int]:
        if not hasattr(self, "_fpc"):
            self._fpc = {f["calque"]: i for i, f in enumerate(self.fichiers)}
        return self._fpc


class Corpus:
    """Les bases de code ouvertes ensemble. Exemple : `c = Corpus()` (toutes les bases `code-*.rkyv` présentes, dans l'ordre stdlib,
    tiers, cortex, commitpackft) ; `c.resoudre_import("logging", "getLogger")` ; `c.decrire(gid)`."""

    def __init__(self, noms: list[str] | None = None, dossier: Path = BASES):
        self.bases: list[Base] = []
        for nom in noms or ORDRE_DES_BASES:
            # « tiers » : toutes les parties `code-tiers-<k>.rkyv` (ingerer.parties_tiers), dans l'ordre de k
            chemins = sorted(dossier.glob("code-tiers-*.rkyv"), key=lambda p: int(p.stem.rsplit("-", 1)[1])) if nom == "tiers" \
                else [dossier / f"code-{nom}.rkyv"]
            for chemin in chemins:
                if chemin.exists():
                    self.bases.append(Base(len(self.bases), chemin.stem.removeprefix("code-"), chemin))
        self.par_nom = {b.nom: b for b in self.bases}

    # ─────────────────────────── l'import ───────────────────────────

    def module(self, pointe: str, depot: str | None = None) -> int | None:
        """L'id global du calque d'un module par son nom pointé (`logging.handlers` → le fichier `logging/handlers.py`), cherché dans la
        bibliothèque standard, puis le paquet tiers de son premier nom, puis Cortex, puis le dépôt `depot` de CommitPackFT (et ses
        variantes `depot@2`…). Une lecture `resolve_name` par projet : `ingerer.py` dénote chaque module dans le calque de son projet."""
        premier = pointe.split(".")[0]
        for b in self.bases:
            if b.nom == "stdlib":
                projets = [b.projets.get("stdlib")]
            elif b.nom.startswith("tiers"):
                projets = [b.projets.get(premier)]
            elif b.nom == "cortex":
                projets = list(b.projets.values())
            elif b.nom == "commitpackft" and depot:
                projets = [p for n, p in b.projets.items() if n == depot or n.startswith(depot + "@")]
            else:
                projets = []
            for p in projets:
                if p is None:
                    continue
                x = b.a.resolve_name(pointe, p)
                if x is not None and b.est_calque(x) and b.type_de(x) in TYPES_MODULE and b.a.calque_path(x)[-1] == p:
                    return compose(b.numero, x)
        return None

    def membre(self, gid: int, nom: str, profondeur: int = 0) -> int | None:
        """Le nœud nommé `nom` défini DANS le calque `gid` (un module, une classe), imports suivis ; rien s'il n'y est pas (le nom que
        `resolve_name` trouverait en remontant vers les natifs ou le dossier ne compte pas). Un sous-module d'un paquet est essayé aussi."""
        b, c = self.bases[gid >> 40], gid & ((1 << 40) - 1)
        x = b.a.resolve_name(nom, c)
        if x is not None and self.defini_dans(b, x, c):
            return self.suivre(compose(b.numero, x), profondeur + 1)
        if b.type_de(c) == "dossier":
            for essai in (nom + ".py", nom):
                y = b.a.resolve_name(essai, c)
                if y is not None and b.a.calque_parent(y) == c:
                    if b.type_de(y) == "dossier":
                        init = b.a.resolve_name("__init__.py", y)
                        return compose(b.numero, init if init is not None and b.a.calque_parent(init) == y else y)
                    return compose(b.numero, y)
        return None

    @staticmethod
    def defini_dans(b: Base, x: int, c: int) -> bool:
        """`x`, trouvé par `resolve_name(nom, c)`, est-il un nom du calque `c` ? Oui s'il y est rangé, ou s'il vient d'un module que `c`
        importe en entier (`from django.db.models.fields import *` : `resolve_name` le trouve par `import_calque`, son parent est le
        module importé). Non s'il a été trouvé en remontant : un natif (rangé dans `python:natifs`), ou un nom d'un calque englobant
        (le dossier, le projet)."""
        parent = b.a.calque_parent(x)
        if parent == c:
            return True
        if parent is None or b.type_de(parent) == "natifs":
            return False
        return parent not in b.a.calque_path(c)

    def suivre(self, gid: int, profondeur: int = 0) -> int:
        """Un nom importé ou une variable liée par un import → ce qu'il désigne (`os.path` → le fichier `posixpath.py`) ; à travers les
        bases pour un module externe (`django.db.models` lu dans `rest_framework` → le fichier de Django). Sinon le nœud lui-même."""
        if profondeur > 8:
            return gid
        b, n = self.bases[gid >> 40], gid & ((1 << 40) - 1)
        t = b.type_de(n)
        if t == "variable":
            for occ in sorted(b.entrants(n, "référence")):
                if b.attribut(occ, "contexte") == "importation":
                    parents = b.a.matching(self._type(b, "nom_importé"), [(b.role("nom"), occ)], [], [])
                    for p in parents:
                        return self.suivre(compose(b.numero, p), profondeur + 1)
            return gid
        if t == "nom_importé":
            cibles = b.sortants(n, "importe")
            if not cibles:
                return gid
            return self.suivre(compose(b.numero, sorted(cibles)[0]), profondeur + 1)
        if t in ("module_externe", "membre_externe"):
            pointe = b.attribut(n, "nom") or ""
            if t == "module_externe":
                m = self.module(pointe)
                return m if m is not None else gid
            m = self.chemin(pointe.split("."), profondeur=profondeur + 1)
            return m if m is not None else gid
        return gid

    def _type(self, b: Base, nom: str) -> int | None:
        cle_ = ("type", nom)
        if cle_ not in b._roles:
            b._roles[cle_] = b.a.resolve_name_as("vocabulaire", nom, b.schema, b.nature_type)
        return b._roles[cle_]

    def chemin(self, morceaux: list[str], depot: str | None = None, profondeur: int = 0) -> int | None:
        """Un chemin pointé (`["os", "path", "join"]`) → le nœud : le plus long préfixe qui est un module, puis chaque nom suivant dans
        le calque courant (module, classe), imports suivis."""
        for i in range(len(morceaux), 0, -1):
            m = self.module(".".join(morceaux[:i]), depot)
            if m is None:
                continue
            courant = m
            for nom in morceaux[i:]:
                b, c = self.bases[courant >> 40], courant & ((1 << 40) - 1)
                if not b.est_calque(c):
                    return None
                courant = self.membre(courant, nom, profondeur)
                if courant is None:
                    return None
            return courant
        return None

    def resoudre_import(self, module: str, nom: str, depot: str | None = None) -> int | None:
        """À quoi ça sert : le nœud que pointe `from module import nom` ou `module.nom`, pour qu'un trou de la génération typée soit
        rempli par un pointage au lieu de lettres.

        Exemple : `resoudre_import("logging", "getLogger")` → l'id global du calque `fonction getLogger` (stdlib, logging/__init__.py,
        ligne 2129) ; `resoudre_import("os.path", "join")` → `join` de posixpath.py ; `resoudre_import("django.db.models", "CharField")`
        → la classe de `django/db/models/fields/__init__.py` (le `__init__` de `models` l'importe) ; rien pour un nom inconnu.

        Ce qu'elle fait : le chemin `module.nom` coupé aux points (`chemin`) : le plus long préfixe qui est un module (une lecture
        `resolve_name` dans le projet de la stdlib, du paquet tiers, de Cortex ou du dépôt `depot`), puis chaque nom suivant cherché DANS le
        calque courant, en suivant les imports (`importe→`) et les variables liées par un import, à travers les bases.
        """
        return self.chemin(module.split(".") + nom.split("."), depot)

    # ─────────────────────────── les mots ───────────────────────────

    def chercher(self, mot: str, portee: str | int | None = None, limite: int = 20) -> list[dict]:
        """À quoi ça sert : trouver les nœuds dont le nom porte un mot du message (« add logging » → `logging`), pour le pointer ou en
        copier l'usage.

        Exemple : `chercher("logging", "stdlib")` → d'abord le module `logging` et ses sous-modules (`logging.handlers`), puis les
        définitions (`fonction`, `classe`) dont un mot du nom est « logging », puis les noms de niveau fichier, puis les noms locaux.

        Ce qu'elle fait : le mot en minuscules, haché (la clé de l'index des mots écrit par `ingerer.py`, où chaque nom lié est coupé en
        mots : `setup_logging` → setup, logging, setup_logging) ; dans chaque base de la portée, la plage de cette clé (triée par priorité
        puis par étiquette) ; les `limite` premiers, toutes bases fusionnées par (priorité, base — la bibliothèque standard d'abord, puis les
        paquets tiers, Cortex, CommitPackFT —, longueur du nom). `portee` : rien ou « corpus »
        (toutes les bases), un nom de base (« stdlib », « tiers », « commitpackft », « cortex »), un nom de projet (« django »), ou l'id
        global d'un calque (les nœuds dont le chemin de calques le contient).
        """
        k = np.uint64(cle(mot.lower()))
        bases, projet, calque = self.bases, None, None
        if isinstance(portee, str) and portee != "corpus":
            if portee in self.par_nom:
                bases = [self.par_nom[portee]]
            elif portee == "tiers":
                bases = [b for b in self.bases if b.nom.startswith("tiers")]
            else:
                projet = portee
        elif isinstance(portee, int):
            calque = portee
            bases = [self.bases[portee >> 40]]
        trouves = []
        for b in bases:
            if "mots" not in b.index or (projet is not None and projet not in b.projets):
                continue
            mots = b.index["mots"]
            lo, hi = int(np.searchsorted(mots, k, "left")), int(np.searchsorted(mots, k, "right"))
            noeuds = np.asarray(b.index["noeuds_mots"][lo:hi])
            rangs = np.asarray(b.index["rangs_mots"][lo:hi])
            if projet is not None:
                # les ids d'un projet sont contigus : ingerer.py écrit les projets l'un après l'autre (le calque du projet en premier)
                debut, fin = b.plage_du_projet(projet)
                garde = (noeuds >= debut) & (noeuds < fin)
                noeuds, rangs = noeuds[garde], rangs[garde]
            pris = 0
            for n, rang in zip(noeuds.tolist(), rangs.tolist()):
                if calque is not None:
                    chemin = b.a.calque_path(n) if b.est_calque(n) else b.a.calque_path(b.a.calque_parent(n) or n)
                    if (calque & ((1 << 40) - 1)) not in chemin:
                        continue
                etiquette = b.etiquettes[rang & 0xFFFFFFFF]
                trouves.append((rang >> 32, b.numero, len(etiquette), etiquette, n))
                pris += 1
                if pris >= limite * 4:
                    break
        trouves.sort()
        return [{"noeud": compose(bn, n), "nom": e, "priorité": p, "base": self.bases[bn].nom} for p, bn, _, e, n in trouves[:limite]]

    def decrire(self, gid: int) -> dict:
        """Ce qu'est un nœud, pour un humain : base, type, nom, fichier, ligne."""
        b, n = self.bases[gid >> 40], gid & ((1 << 40) - 1)
        nom = b.a.name(n) if b.est_calque(n) else b.attribut(n, "nom")
        fichier = None
        for c in b.a.calque_path(n if b.est_calque(n) else (b.a.calque_parent(n) or n)):
            if c in b.fichier_par_calque:
                f = b.fichiers[b.fichier_par_calque[c]]
                fichier = f"{f['projet']}:{f['chemin']}"
                break
        return {"base": b.nom, "id": n, "type": b.type_de(n), "nom": nom, "fichier": fichier, "ligne": b.a.span_line(n)}

    # ─────────────────────────── les formes ───────────────────────────

    def arbre_du_noeud(self, gid: int) -> tuple[Arbre, bool]:
        """Le sous-arbre d'un nœud lu dans la base, sous la forme d'un `differences.Arbre` (les mêmes types, attributs non dérivés,
        rôles, empreintes que l'analyseur) : les fonctions de forme de M1 s'y appliquent telles quelles. Rend aussi `exact` : faux si le
        sous-arbre contient un calque (lambda, compréhension), dont le contenu n'est pas relu (son empreinte diffère alors de l'index)."""
        b, racine = self.bases[gid >> 40], gid & ((1 << 40) - 1)
        noeuds: dict[int, NoeudArbre] = {}
        exact = True
        a_voir = [racine]
        while a_voir:
            n = a_voir.pop()
            if n in noeuds:
                continue
            type_ = b.type_de(n) or ""
            calque = b.est_calque(n)
            attributs, listes, parties = {}, defaultdict(dict), []
            if calque and n != racine:
                exact = False
            else:
                for r, v in b.a.parts(n):
                    nom_r = b.nom_de_role(r)
                    if nom_r in ROLES_HORS_FORME:
                        continue
                    if nom_r.startswith("attribut:"):
                        cle_ = nom_r[len("attribut:"):]
                        if "#" in cle_:
                            base_, rang = cle_.rsplit("#", 1)
                            if base_ not in DERIVES:
                                listes[base_][int(rang)] = b.a.name(v)
                            continue
                        if cle_ in DERIVES:
                            continue
                        types = b.types_attributs.get(cle_, ["str"])
                        if "int" in types:
                            nombre = b.a.numeric(v)
                            attributs[cle_] = int(nombre) if nombre is not None else b.a.name(v)
                        elif "bool" in types:
                            attributs[cle_] = b.a.name(v) == "True"
                        else:
                            attributs[cle_] = b.a.name(v)
                    else:
                        parties.append((nom_r, v))
                        a_voir.append(v)
            for cle_, rangs in listes.items():
                attributs[cle_] = [rangs[k] for k in sorted(rangs)]
            # l'ordre des parties de l'analyseur est celui du texte (`cible#1` avant `valeur`) ; la base les rend dans un autre ordre :
            # rangées par l'octet de début de chaque enfant (une partie sans étendue garde sa place relative, à la fin)
            debuts = {}
            for _, e in parties:
                etendue = b.a.span(e)
                debuts[e] = etendue[1] if etendue is not None else 1 << 62
            parties.sort(key=lambda p: debuts[p[1]])
            noeuds[n] = NoeudArbre(n, type_, attributs, parties, None, None, None, calque)
        for noeud in noeuds.values():
            for _, e in noeud.parties:
                noeuds[e].parent = noeud.id
        arbre = Arbre(racine, noeuds, "")
        pile = [racine]
        while pile:
            x = pile.pop()
            arbre.prefixe.append(x)
            pile.extend(e for _, e in reversed(noeuds[x].parties))
        import hashlib
        for x in reversed(arbre.prefixe):
            noeud = noeuds[x]
            h = hashlib.blake2b(repr(arbre.etiquette(x)).encode(), digest_size=12)
            for role, e in noeud.parties:
                h.update(role.encode())
                h.update(noeuds[e].hachage.encode())
            noeud.hachage = h.hexdigest()
        return arbre, exact

    def requetes_du_noeud(self, gid: int) -> list[tuple[str, str, tuple]]:
        """Les formes d'un nœud de la base : [(sorte, forme, vecteur)], sorte « s » (sous-arbre entier, si 0 < feuilles ≤ 12) et « 1 »
        (le nœud à un niveau)."""
        arbre, _ = self.arbre_du_noeud(gid)
        n = arbre.racine
        if not arbre.noeuds[n].parties or arbre.noeuds[n].est_calque:
            return []
        sortie = []
        forme, k = formes(arbre)[n]
        if 0 < k <= FEUILLES_MAX:
            sortie.append(("s", forme, tuple(v for _, _, v in feuilles(arbre, n))))
        forme1, vecteur = forme_a_un_niveau(arbre, n)
        sortie.append(("1", forme1, vecteur))
        return sortie

    @staticmethod
    def _plage(cles, k: int) -> tuple[int, int]:
        k = np.uint64(k)
        return int(np.searchsorted(cles, k, "left")), int(np.searchsorted(cles, k, "right"))

    def egalites(self, b: Base, sorte: str, forme: str, vecteur: tuple, besoin: int, plafond: int = 200_000,
                 tous_si_zero: bool = True) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Dans une base : les nœuds de même forme qui ont au moins `besoin` places égales au vecteur ; rend (nœuds, places égales,
        fichiers). Par le principe des tiroirs, un tel nœud est égal sur au moins une des `L − besoin + 1` places les plus rares : les
        candidats viennent de ces plages-là, puis leurs égalités sont comptées sur toutes les places (recherche dichotomique dans chaque
        plage, triée par nœud). `besoin` = 0 : tous les nœuds de la forme (index des formes)."""
        places, noeuds, fichiers = b.index["places"], b.index["noeuds_places"], b.index["fichiers_places"]
        L = len(vecteur)
        plages = [self._plage(places, cle((sorte, forme, L, r, v))) for r, v in enumerate(vecteur)]
        if besoin <= 0:
            if not tous_si_zero:
                return np.empty(0, np.uint32), np.empty(0, np.int64), np.empty(0, np.uint32)
            lo, hi = self._plage(b.index["formes"], cle((sorte, forme, L)))
            hi = min(hi, lo + plafond)
            cand = np.asarray(b.index["noeuds_formes"][lo:hi])
            cand_f = np.asarray(b.index["fichiers_formes"][lo:hi])
        else:
            ordre = sorted(range(L), key=lambda r: plages[r][1] - plages[r][0])[: L - besoin + 1]
            morceaux = [np.asarray(noeuds[plages[r][0]:min(plages[r][1], plages[r][0] + plafond)]) for r in ordre]
            morceaux_f = [np.asarray(fichiers[plages[r][0]:min(plages[r][1], plages[r][0] + plafond)]) for r in ordre]
            if not morceaux or sum(len(m) for m in morceaux) == 0:
                return np.empty(0, np.uint32), np.empty(0, np.int64), np.empty(0, np.uint32)
            tout = np.concatenate(morceaux)
            tout_f = np.concatenate(morceaux_f)
            cand, ou = np.unique(tout, return_index=True)
            cand_f = tout_f[ou]
        compte = np.zeros(len(cand), np.int64)
        for lo, hi in plages:
            if hi > lo:
                plage = noeuds[lo:hi]
                pos = np.searchsorted(plage, cand)
                pos = np.minimum(pos, hi - lo - 1)
                compte += (np.asarray(plage)[pos] == cand)
        garde = compte >= besoin
        return cand[garde], compte[garde], cand_f[garde]

    def formes_proches(self, noeud: int, changements_max: int = 2, limite: int = 20, ancree: bool = False,
                       bases: list[str] | None = None) -> list[dict]:
        """À quoi ça sert : trouver un sous-arbre déjà écrit qu'on peut copier en changeant au plus `changements_max` feuilles (la voie
        « copie » de M1), plutôt que de l'écrire.

        Exemple : pour l'appel `logging.getLogger(__name__)` d'un fichier, les autres appels `X.Y(Z)` de forme identique qui partagent
        au moins une feuille (`ancree=True`) : `logging.getLogger(name)`, `logging.getLogger(__name__)` d'un autre fichier…

        Ce qu'elle fait : relit le sous-arbre du nœud dans sa base (`arbre_du_noeud`), calcule ses deux formes (sous-arbre entier si
        ≤ 12 feuilles, nœud à un niveau) et leurs vecteurs de feuilles ; dans chaque base, `egalites` rend les nœuds de même forme avec au
        moins `L − changements_max` places égales (et au moins 1 si `ancree`) ; triés par nombre de changements, le nœud lui-même exclu.
        """
        trouves = {}
        for sorte, forme, vecteur in self.requetes_du_noeud(noeud):
            L = len(vecteur)
            besoin = max(L - changements_max, 1 if ancree else 0)
            for b in self.bases:
                if bases is not None and b.nom not in bases:
                    continue
                if "places" not in b.index:
                    continue
                cand, compte, fich = self.egalites(b, sorte, forme, vecteur, besoin, plafond=max(limite * 50, 5000))
                if len(cand) > limite + 1:              # les `limite` + 1 plus proches de cette base (le nœud lui-même peut en être)
                    garde = np.argsort(-compte, kind="stable")[: limite + 1]
                    cand, compte, fich = cand[garde], compte[garde], fich[garde]
                for c, k, f in zip(cand.tolist(), compte.tolist(), fich.tolist()):
                    gid = compose(b.numero, int(c))
                    if gid == noeud:
                        continue
                    changements = L - int(k)
                    if gid not in trouves or trouves[gid]["changements"] > changements:
                        trouves[gid] = {"noeud": gid, "changements": changements, "sorte": sorte, "base": b.nom, "fichier": int(f)}
        return sorted(trouves.values(), key=lambda x: (x["changements"], x["sorte"] != "s", x["noeud"]))[:limite]


def chronometrer(fonction, *args, repetitions: int = 200, **kwargs) -> float:
    """Le temps moyen d'un appel en millisecondes (après un premier appel qui chauffe les caches)."""
    fonction(*args, **kwargs)
    debut = time.perf_counter()
    for _ in range(repetitions):
        fonction(*args, **kwargs)
    return (time.perf_counter() - debut) * 1000 / repetitions


# ═══════════════════════════════ la mesure des temps ═══════════════════════════════

IMPORTS_ESSAYES = [("logging", "getLogger"), ("os.path", "join"), ("collections", "OrderedDict"), ("json", "dumps"), ("math", "sqrt"),
                   ("django.db.models", "CharField"), ("django.conf", "settings"), ("flask", "Flask"), ("requests", "get"),
                   ("numpy", "zeros"), ("torch.nn", "Linear"), ("sqlalchemy", "Column"), ("rest_framework.serializers", "ModelSerializer"),
                   ("setuptools", "setup"), ("pytest", "fixture"), ("click", "command"), ("yaml", "safe_load"), ("pandas", "DataFrame"),
                   ("twisted.internet", "reactor"), ("mock", "patch"), ("six", "string_types"), ("bs4", "BeautifulSoup"),
                   ("logging", "pas_un_nom"), ("module_qui_n_existe_pas", "f")]
MOTS_ESSAYES = [("logging", "corpus"), ("logging", "stdlib"), ("serializer", "tiers"), ("parse", "corpus"), ("field", "django"),
                ("getlogger", "corpus"), ("config", "commitpackft")]


def mesurer_les_temps(c: Corpus, echantillon: int = 300, graine: int = 20261101) -> dict:
    """Le temps par appel des trois recherches sur les vraies bases (mmap, caches chauds après un premier appel) ; pour `formes_proches`,
    `echantillon` nœuds composés tirés au hasard dans l'index des formes de chaque base, avec la part qui trouve au moins une forme proche."""
    import random
    sortie: dict = {"bases": [b.nom for b in c.bases], "ouverture (ms)": None}
    debut = time.perf_counter()
    Corpus([b.nom if not b.nom.startswith("tiers") else "tiers" for b in c.bases[:1]])
    sortie["ouverture d'une base (ms)"] = round((time.perf_counter() - debut) * 1000, 2)
    imports = []
    for module, nom in IMPORTS_ESSAYES:
        g = c.resoudre_import(module, nom)
        imports.append({"import": f"{module}.{nom}", "trouvé": c.decrire(g) if g is not None else None,
                        "ms": round(chronometrer(c.resoudre_import, module, nom, repetitions=50), 3)})
    sortie["resoudre_import"] = {"ms moyen": round(sum(x["ms"] for x in imports) / len(imports), 3),
                                 "ms max": max(x["ms"] for x in imports), "trouvés": sum(1 for x in imports if x["trouvé"]),
                                 "essais": imports}
    mots = []
    for mot, portee in MOTS_ESSAYES:
        r = c.chercher(mot, portee)
        mots.append({"mot": mot, "portée": portee, "premiers": [x["nom"] for x in r[:5]], "trouvés": len(r),
                     "ms": round(chronometrer(c.chercher, mot, portee, repetitions=20), 3)})
    sortie["chercher"] = {"ms moyen": round(sum(x["ms"] for x in mots) / len(mots), 3), "ms max": max(x["ms"] for x in mots),
                          "essais": mots}
    hasard = random.Random(graine)
    for ancree in (False, True):
        temps, trouves = [], 0
        for b in c.bases:
            nf = b.index.get("noeuds_formes")
            if nf is None:
                continue
            for i in sorted(hasard.sample(range(len(nf)), min(echantillon // len(c.bases) + 1, len(nf)))):
                gid = compose(b.numero, int(nf[i]))
                t0 = time.perf_counter()
                r = c.formes_proches(gid, ancree=ancree)
                temps.append((time.perf_counter() - t0) * 1000)
                trouves += bool(r)
        temps.sort()
        sortie[f"formes_proches{' (ancrée)' if ancree else ''}"] = {
            "nœuds": len(temps), "avec au moins une forme proche": trouves, "ms médiane": round(temps[len(temps) // 2], 3),
            "ms 90e centile": round(temps[int(len(temps) * 0.9)], 3), "ms max": round(temps[-1], 3),
            "ms moyen": round(sum(temps) / len(temps), 3)}
    return sortie


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="les temps des trois recherches sur les bases de code")
    parser.add_argument("--echantillon", type=int, default=300)
    arguments = parser.parse_args()
    c = Corpus()
    sortie = mesurer_les_temps(c, arguments.echantillon)
    from connaissance.sources import DONNEES
    (DONNEES / "temps_recherche.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: (v if not isinstance(v, dict) else {x: y for x, y in v.items() if x != "essais"}) for k, v in sortie.items()},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
