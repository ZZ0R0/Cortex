"""C0 de PLAN-CODE-CONTRAINTES : le calque des successions — ce qui suit quoi dans du vrai code, compté.

À quoi ça sert : écrire du code = choisir à chaque pas l'élément suivant dans une liste que takalaya donne. La grammaire (règles-nœuds)
dit ce qui est permis ; ce module dit ce qui est ATTESTÉ, avec son compte, pour que la liste offerte au réseau soit ordonnée.
Exemple réel (corpus d'entraînement : stdlib, paquets tiers, CommitPackFT train) : après `m = re.match(...)`, le premier usage de `m` est
`m.group` dans la majorité des cas ; la liste `successeurs` pour le contexte « re.match » commence donc par `.group`.

Trois sortes de successions, chacune avec trois contextes du plus précis au plus général (le repli d'un modèle n-gramme) :

- (a) **méthode enchaînée après méthode** : dans `x.strip().split(",")`, l'élément `split` suit `strip`. Contextes : ordre 2 = (ce qui
  précède `strip` : la méthode d'avant, le nom de l'objet, ou la sorte du littéral ; `strip`), ordre 1 = `strip`, ordre 0 = tout.
- (b) **usage d'une variable après l'instruction qui l'a produite** : `v = re.match(p, s)` puis, plus loin dans la même portée, le
  premier usage lu de `v` : `.group` s'il est `v.group`, sinon la place de l'usage (`⟨appel.argument⟩` : `v` passé en argument ;
  `⟨si.condition⟩` : `if v:`). Le producteur fait office de type, même sans type déclaré. Contextes : ordre 2 = le producteur écrit en
  entier (`re.match`, `self.session.get`), ordre 1 = son dernier nom (`match`, `get`), ordre 0 = tout.
- (c) **instruction après instruction dans un corps** : l'élément est la FORME COURTE de l'instruction — son type et le type de chacun de
  ses enfants directs hors blocs (`affectation{cible:nom,valeur:appel}`, `si{condition:comparaison}`, `renvoi{valeur:nom}`) ; `⟨fin⟩`
  ferme le corps. La PLACE est le type du parent et le rôle du bloc (`fonction.corps`, `classe.corps`, `si.sinon`). Contextes : ordre 2 =
  (forme d'avant-avant, forme d'avant, place), ordre 1 = (forme d'avant, place), ordre 0 = la place seule ; `⟨début⟩` avant la première.

Les arbres sont relus dans les bases `code-*.rkyv` (`arbres.ArbreDeBase`, `node_lines`) ; rien n'est réanalysé.
"""

from __future__ import annotations

import hashlib
import json
import pickle
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from connaissance.arbres import TYPES_DE_PORTEE, ArbreDeBase
from connaissance.sources import BASES, DONNEES

SORTES = ("a", "b", "b.", "c")
NOMS_DES_SORTES = {"a": "méthode après méthode", "b": "usage après producteur", "b.": "attribut après producteur",
                   "c": "instruction après instruction"}
SORTIE = DONNEES / "successions"
PREPARATION_P3 = Path(__file__).resolve().parent.parent / "data" / "jeux" / "trous" / "preparation.npz"
BASES_DU_CORPUS = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft", "cortex")
DEBUT, FIN = "⟨début⟩", "⟨fin⟩"
ROLES_DE_BLOC = ("corps", "sinon", "finalement")
MISE_EN_FORME = ("ligne_vide", "commentaire", "commentaire_de_fin")
ROLES_HORS_FORME = ("corps", "sinon", "finalement", "gestionnaire", "cas", "nom", "paramètre", "commentaire", "retour", "défaut",
                    "dans")


def h64(texte: str) -> int:
    """Le hachage de P3 (`trous.generer.h64`) : l'empreinte du texte d'un fichier, pour retirer de l'évaluation un fichier déjà vu."""
    return int.from_bytes(hashlib.blake2b(texte.encode("utf-8"), digest_size=8).digest(), "little")


# ═══════════════════════════════ les côtés : ce qui est compté, ce qui est tenu à part ═══════════════════════════════

def cotes_des_fichiers(base: str, A: ArbreDeBase, preparation: dict | None) -> dict[int, str]:
    """Le côté de chaque fichier de la base (id du calque fichier → côté). Côtés : `train` (compté) ; tenus à part : `cpft-dev`,
    `cpft-test` (CommitPackFT dev / test, le partage du témoin), `p3-dev`, `p3-test` (le partage 98 / 1 / 1 de P3 par le texte du
    fichier : retirés du compte pour que les trous de dev / test de P3 restent propres), `cortex` ; `exclu` : les talons (écrits par
    introspection, corps vides) et un fichier de train de CommitPackFT qui est une autre version d'un fichier de dev ou de test.
    Le partage de P3 (`data/jeux/trous/preparation.npz`) donne `autorise` et `cote` par fichier, dans l'ordre de `fichiers.json`."""
    sortie = {}
    if base == "cortex":
        return {f["calque"]: "cortex" for f in A.fichiers}
    p = preparation[base]
    for i, f in enumerate(A.fichiers):
        if base == "commitpackft" and f.get("côté") in ("dev", "test"):
            sortie[f["calque"]] = "cpft-" + f["côté"]
        elif not p["autorise"][i]:
            sortie[f["calque"]] = "exclu"
        else:
            sortie[f["calque"]] = ("train", "p3-dev", "p3-test")[int(p["cote"][i])]
    return sortie


def charger_preparation() -> dict:
    d = np.load(PREPARATION_P3)
    sortie: dict = defaultdict(dict)
    for k in d.files:
        b, _, champ = k.partition("|")
        sortie[b][champ] = d[k]
    return dict(sortie)


# ═══════════════════════════════ l'extraction ═══════════════════════════════

class Extracteur:
    """Les successions d'une base : `evenements()` rend, pour chaque fichier gardé, des tuples
    `(sorte, ctx2, ctx1, ctx0, successeur, fichier, nœud, producteur)` — `nœud` est l'id dans la base de l'élément qui suit (l'appel
    `split`, l'usage de `v`, l'instruction ; 0 pour `⟨fin⟩`), `producteur` l'appel dont la valeur reçoit la méthode ou la variable
    (a : `x.strip()` dans `x.strip().split()` ; b : `re.match(…)` dans `m = re.match(…)` ; c : 0) — C1 en lit le type ; un fichier
    tenu à part reçoit en plus l'empreinte de son texte."""

    def __init__(self, A: ArbreDeBase):
        self.A = A
        T, R = A.i_type, A.i_role
        self.t_appel, self.t_attribut, self.t_nom, self.t_litteral = T("appel"), T("attribut"), T("nom"), T("littéral")
        self.t_affectation = T("affectation")
        self.r_fonction, self.r_objet, self.r_cible, self.r_valeur = R("fonction"), R("objet"), R("cible"), R("valeur")
        n = A.n
        # l'enfant `fonction` d'un appel, l'enfant `objet` d'un attribut, l'enfant `valeur` et la cible unique d'une affectation
        self.fonction_de = np.zeros(n, np.uint32)
        self.objet_de = np.zeros(n, np.uint32)
        self.valeur_de = np.zeros(n, np.uint32)
        self.cible_de = np.zeros(n, np.uint32)
        self.cibles = np.zeros(n, np.uint16)
        typ_parent = np.full(n, -1, np.int16)
        avec_parent = np.flatnonzero((A.type >= 0) & (A.parent > 0) & (A.parent < n))
        typ_parent[avec_parent] = A.type[A.parent[avec_parent]]
        self.type_parent = typ_parent
        for role, typ, table in ((self.r_fonction, self.t_appel, self.fonction_de), (self.r_objet, self.t_attribut, self.objet_de),
                                 (self.r_valeur, self.t_affectation, self.valeur_de)):
            m = avec_parent[(A.role[avec_parent] == role) & (typ_parent[avec_parent] == typ)]
            table[A.parent[m]] = m
        m = avec_parent[(A.role[avec_parent] == self.r_cible) & (typ_parent[avec_parent] == self.t_affectation)]
        np.add.at(self.cibles, A.parent[m], 1)
        self.cible_de[A.parent[m]] = m
        # la portée de chaque calque : le calque de type fichier / classe / fonction le plus proche (une lambda, une compréhension
        # n'en sont pas : un nom lu dedans vient de la fonction qui les contient)
        types_portee = [A.i_type(t) for t in TYPES_DE_PORTEE]
        calques = np.flatnonzero(A.est_calque)
        self.portee = np.zeros(n, np.uint32)
        x = calques.astype(np.uint32)                     # la colonne `calque` d'un calque est son calque parent (node_lines)
        reste = np.ones(len(x), bool)
        for _ in range(50):
            ok = np.isin(A.type[x], types_portee)
            reste &= ~ok
            if not reste.any():
                break
            x = np.where(reste, A.calque[x], x)
        self.portee[calques] = np.where(reste, 0, x)
        self._formes: dict[int, str] = {}
        lecture = A.a.id("lecture")
        self.lecture = lecture if lecture is not None else -1
        A.textes(np.unique(A.attr["attribut:nom"]))
        A.textes(np.unique(A.attr["attribut:sorte"]))

    # --- (a) et (b) : écrire un appelé ---

    def ecrit(self, n: int, profondeur: int = 0) -> str:
        """L'appelé écrit comme dans le texte quand c'est une chaîne de noms (`re.match`, `self.session.get`) ; `?` pour une expression
        qui n'en est pas une (`f(x)[0].get` → `?.get`)."""
        A, t = self.A, int(self.A.type[n])
        if t == self.t_nom:
            return A.nom(n) or "?"
        if t == self.t_attribut and profondeur < 4:
            o = int(self.objet_de[n])
            return (self.ecrit(o, profondeur + 1) if o else "?") + "." + (A.nom(n) or "?")
        if t == self.t_appel and profondeur < 4:
            f = int(self.fonction_de[n])
            return (self.ecrit(f, profondeur + 1) if f else "?") + "()"
        return "?"

    def avant_methode(self, r: int) -> str:
        """Ce qui précède `m1` dans `r.m1()` : la méthode d'avant (`x.a().m1()` → `.a`), l'appelé (`f().m1()` → `f()`), le nom
        (`s.m1()` → `s`), la sorte d'un littéral (`", ".join` → `littéral:str`), sinon le type (`[...].m1` → `liste`)."""
        A, t = self.A, int(self.A.type[r])
        if t == self.t_appel:
            g = int(self.fonction_de[r])
            if g and A.type[g] == self.t_attribut:
                return "." + (A.nom(g) or "?")
            if g and A.type[g] == self.t_nom:
                return (A.nom(g) or "?") + "()"
            return "appel"
        if t == self.t_nom:
            return A.nom(r) or "?"
        if t == self.t_litteral:
            return "littéral:" + (A.texte_de(int(A.attr["attribut:sorte"][r])) or "?")
        return A.types[t] if t >= 0 else "?"

    def chaines(self, garder: np.ndarray) -> list[tuple]:
        """(a) : `x.m1(...).m2(...)`."""
        A = self.A
        appels = np.flatnonzero((A.type == self.t_appel) & garder[A.fichier_index])
        f2 = self.fonction_de[appels]
        m = A.type[f2] == self.t_attribut
        appels, f2 = appels[m], f2[m]
        o2 = self.objet_de[f2]
        m = (o2 > 0) & (A.type[o2] == self.t_appel)
        appels, f2, o2 = appels[m], f2[m], o2[m]
        f1 = self.fonction_de[o2]
        m = (f1 > 0) & (A.type[f1] == self.t_attribut)
        appels, f2, o2, f1 = appels[m], f2[m], o2[m], f1[m]
        sortie = []
        for a2, g2, g1 in zip(appels.tolist(), f2.tolist(), f1.tolist()):
            m2, m1 = A.nom(g2) or "?", A.nom(g1) or "?"
            r = int(self.objet_de[g1])
            avant = self.avant_methode(r) if r else "?"
            sortie.append(("a", f"{avant}|{m1}", m1, "*", m2, int(A.fichier[a2]), a2, int(self.objet_de[g2])))
        return sortie

    def usages(self, garder: np.ndarray) -> list[tuple]:
        """(b) : `v = f(...)` puis le premier usage lu de `v` dans la même portée, après l'affectation."""
        A = self.A
        aff = np.flatnonzero((A.type == self.t_affectation) & (self.cibles == 1) & garder[A.fichier_index])
        c, v = self.cible_de[aff], self.valeur_de[aff]
        m = (A.type[c] == self.t_nom) & (v > 0) & (A.type[v] == self.t_appel)
        aff, c, v = aff[m], c[m], v[m]
        # les occurrences lues, triées par (portée, nom, début)
        occ = np.flatnonzero((A.type == self.t_nom) & (A.attr["attribut:contexte"] == self.lecture) & garder[A.fichier_index])
        cle_occ = (self.portee[A.calque[occ]].astype(np.uint64) << np.uint64(32)) | A.attr["attribut:nom"][occ].astype(np.uint64)
        ordre = np.lexsort((A.debut[occ], cle_occ))
        occ, cle_occ = occ[ordre], cle_occ[ordre]
        debuts = A.debut[occ]
        cle_aff = (self.portee[A.calque[aff]].astype(np.uint64) << np.uint64(32)) | A.attr["attribut:nom"][c].astype(np.uint64)
        lo = np.searchsorted(cle_occ, cle_aff, "left")
        hi = np.searchsorted(cle_occ, cle_aff, "right")
        sortie = []
        for k in range(len(aff)):
            if lo[k] == hi[k]:
                continue
            j = lo[k] + int(np.searchsorted(debuts[lo[k]:hi[k]], A.fin[aff[k]], "left"))
            if j >= hi[k]:
                continue
            o = int(occ[j])
            p = int(A.parent[o])
            if p and A.type[p] == self.t_attribut and A.role[o] == self.r_objet:
                suivant = "." + (A.nom(p) or "?")
            else:
                tp = A.types[A.type[p]] if p and A.type[p] >= 0 else "?"
                suivant = f"⟨{tp}.{A.roles[A.role[o]] if A.role[o] >= 0 else '?'}⟩"
            f = int(self.fonction_de[v[k]])
            producteur = self.ecrit(f) if f else "?"
            dernier = producteur.rsplit(".", 1)[-1]
            sortie.append(("b", producteur, dernier, "*", suivant, int(A.fichier[aff[k]]), o, int(v[k])))
            # (b.) : le premier usage PAR ATTRIBUT (`if m: m.group(1)` → `.group`), ce que le type permet de comparer
            for jj in range(j, min(hi[k], j + 50)):
                o = int(occ[jj])
                p = int(A.parent[o])
                if p and A.type[p] == self.t_attribut and A.role[o] == self.r_objet:
                    sortie.append(("b.", producteur, dernier, "*", "." + (A.nom(p) or "?"), int(A.fichier[aff[k]]), o, int(v[k])))
                    break
        return sortie

    # --- (c) : les corps ---

    def forme(self, n: int) -> str:
        """La forme courte d'une instruction : son type, et `rôle:type` de chaque enfant direct hors blocs et hors noms de définition,
        dans l'ordre du texte ; deux enfants de suite de même `rôle:type` s'écrivent une fois suivis de `+`.
        Exemples : `x = f(y)` → `affectation{cible:nom,valeur:appel}` ; `import os, sys` → `import{importé:nom_importé+}` ;
        `@property def f(self): …` → `fonction{décorateur:nom}` ; `return` → `renvoi`."""
        if n in self._formes:
            return self._formes[n]
        A = self.A
        morceaux: list[str] = []
        for e in A.enfants_de(n).tolist():
            r = A.role[e]
            if r < 0 or A.roles[r] in ROLES_HORS_FORME or A.type[e] < 0 or A.types[A.type[e]] in MISE_EN_FORME:
                continue
            m = f"{A.roles[r]}:{A.types[A.type[e]]}"
            if morceaux and morceaux[-1].rstrip("+") == m:
                morceaux[-1] = m + "+"
            else:
                morceaux.append(m)
        f = A.types[A.type[n]] + ("{" + ",".join(morceaux) + "}" if morceaux else "")
        self._formes[n] = f
        return f

    def corps(self, garder: np.ndarray) -> list[tuple]:
        """(c) : chaque bloc (corps, sinon, finalement) dans l'ordre de ses rangs, mise en forme retirée, fermé par `⟨fin⟩`."""
        A = self.A
        blocs = [A.i_role(r) for r in ROLES_DE_BLOC]
        hors = [A.i_type(t) for t in MISE_EN_FORME]
        inst = np.flatnonzero(np.isin(A.role, blocs) & (A.type >= 0) & ~np.isin(A.type, hors) & (A.parent > 0)
                              & garder[A.fichier_index])
        ordre = np.lexsort((A.debut[inst], A.rang[inst], A.role[inst], A.parent[inst]))
        inst = inst[ordre]
        par, rol = A.parent[inst], A.role[inst]
        coupe = np.flatnonzero((par[1:] != par[:-1]) | (rol[1:] != rol[:-1])) + 1
        sortie = []
        for groupe in np.split(inst, coupe):
            if not len(groupe):
                continue
            p = int(A.parent[groupe[0]])
            place = f"{A.types[A.type[p]] if A.type[p] >= 0 else '?'}.{A.roles[A.role[groupe[0]]]}"
            f2 = f1 = DEBUT
            fichier = int(A.fichier[groupe[0]])
            for s in groupe.tolist():
                f = self.forme(s)
                sortie.append(("c", f"{f2}|{f1}|{place}", f"{f1}|{place}", place, f, fichier, s, 0))
                f2, f1 = f1, f
            sortie.append(("c", f"{f2}|{f1}|{place}", f"{f1}|{place}", place, FIN, fichier, 0, 0))
        return sortie

    def evenements(self, garder: np.ndarray) -> list[tuple]:
        return self.chaines(garder) + self.usages(garder) + self.corps(garder)


def preparer_fichiers(A: ArbreDeBase, cotes: dict[int, str]) -> dict[str, np.ndarray]:
    """Pour chaque côté, un masque sur les FICHIERS (indice dense) ; `A.fichier_index[n]` est l'indice du fichier du nœud n
    (0 = hors fichier)."""
    calques = sorted(cotes)
    index = {c: i + 1 for i, c in enumerate(calques)}
    table = np.zeros(A.n, np.uint32)
    for c, i in index.items():
        table[c] = i
    A.fichier_index = table[A.fichier]
    masques = {}
    for cote in sorted(set(cotes.values())):
        m = np.zeros(len(calques) + 1, bool)
        for c, x in cotes.items():
            if x == cote:
                m[index[c]] = True
        masques[cote] = m
    return masques


# ═══════════════════════════════ le comptage, base par base ═══════════════════════════════

def traiter_base(base: str, dossier: Path = SORTIE, journal=print, chemin: Path | None = None,
                 cotes: dict[int, str] | str | None = None) -> dict:
    """Lit une base, compte les successions de ses fichiers de train, garde les événements des fichiers tenus à part.
    Écrit `dossier/comptes-<base>.pkl` ({(sorte, ordre, contexte): Counter(successeur)}) et `dossier/evenements-<base>.pkl`
    ({côté: [événements]}). Rend un bilan."""
    t0 = time.perf_counter()
    A = ArbreDeBase(base, chemin)
    t_lu = time.perf_counter() - t0
    if isinstance(cotes, str):                       # un seul côté pour tous les fichiers (les tests)
        cotes = {f["calque"]: cotes for f in A.fichiers}
    elif cotes is None:
        cotes = cotes_des_fichiers(base, A, charger_preparation() if base != "cortex" else None)
    masques = preparer_fichiers(A, cotes)
    ex = Extracteur(A)
    comptes: dict[tuple, Counter] = defaultdict(Counter)
    evenements: dict[str, list] = {}
    bilan = {"base": base, "ids": A.n, "lecture_s": round(t_lu, 2), "fichiers": Counter(cotes.values())}
    for cote, masque in masques.items():
        if cote == "exclu":
            continue
        evs = ex.evenements(masque)
        bilan[f"événements {cote}"] = dict(Counter(e[0] for e in evs))
        if cote == "train":
            for s_, c2, c1, c0, succ, *_ in evs:
                comptes[(s_, 2, c2)][succ] += 1
                comptes[(s_, 1, c1)][succ] += 1
                comptes[(s_, 0, c0)][succ] += 1
        else:
            if cote in ("cpft-dev", "cpft-test", "cortex"):
                empreintes = {}
                for c, x in cotes.items():
                    if x == cote:
                        empreintes[c] = h64(A.a.source(c) or "")
                evs = [e + (empreintes[e[5]],) for e in evs]
            evenements[cote] = evs
    bilan["durée_s"] = round(time.perf_counter() - t0, 1)
    dossier.mkdir(parents=True, exist_ok=True)
    with open(dossier / f"comptes-{base}.pkl", "wb") as f:
        pickle.dump(dict(comptes), f, protocol=pickle.HIGHEST_PROTOCOL)
    with open(dossier / f"evenements-{base}.pkl", "wb") as f:
        pickle.dump(evenements, f, protocol=pickle.HIGHEST_PROTOCOL)
    bilan["fichiers"] = dict(bilan["fichiers"])
    journal(json.dumps(bilan, ensure_ascii=False))
    return bilan


# ═══════════════════════════════ le calque `successions` dans takalaya ═══════════════════════════════
#
# Une base neuve (`data/connaissance/successions/successions.rkyv`) : le schéma `schéma:successions` déclare le type `contexte` et les
# rôles ; le calque `successions` range un composé `contexte` par contexte compté, et chaque succession est un LIEN COMPTÉ
# `contexte →suivi_de→ élément` (famille stats), l'élément étant la notion de son texte (`split`, `.group`,
# `affectation{cible:nom,valeur:appel}`, `⟨fin⟩`). Exemple : le contexte (a) d'ordre 1 « après `.strip()` » est le composé
# `contexte{sorte: a, méthode: strip}` ; ses liens `suivi_de` vont vers `split`, `lower`… avec leur compte.

ROLES_DU_CONTEXTE = {
    ("a", 2): ("avant", "méthode"), ("a", 1): ("méthode",), ("a", 0): (),
    ("b", 2): ("producteur",), ("b", 1): ("dernier_nom",), ("b", 0): (),
    ("b.", 2): ("producteur",), ("b.", 1): ("dernier_nom",), ("b.", 0): (),
    ("c", 2): ("avant_précédent", "précédent", "place"), ("c", 1): ("précédent", "place"), ("c", 0): ("place",),
}
ROLES = ("sorte", "avant", "méthode", "producteur", "dernier_nom", "avant_précédent", "précédent", "place", "suivi_de")
FAMILLE_STATS = 1


def morceaux(sorte: str, ordre: int, contexte: str) -> list[str]:
    """Le texte d'un contexte coupé en ses parties (`.strip|split` → [`.strip`, `split`]) ; `*` (ordre 0 de a et b) → []."""
    roles = ROLES_DU_CONTEXTE[(sorte, ordre)]
    if not roles:
        return []
    m = contexte.split("|")
    if len(m) != len(roles):           # un producteur qui contiendrait « | » : gardé entier
        m = [contexte] if len(roles) == 1 else (m[:len(roles) - 1] + ["|".join(m[len(roles) - 1:])])
    return m


def fusionner(dossier: Path = SORTIE, bases=BASES_DU_CORPUS, journal=print) -> dict[tuple, Counter]:
    """Les comptes de toutes les bases réunis : {(sorte, ordre, contexte): Counter(élément)}."""
    comptes: dict[tuple, Counter] = defaultdict(Counter)
    for b in bases:
        chemin = dossier / f"comptes-{b}.pkl"
        if not chemin.exists():
            continue
        with open(chemin, "rb") as f:
            for cle_, c in pickle.load(f).items():
                comptes[cle_].update(c)
    journal(f"fusion : {len(comptes)} contextes, {sum(len(c) for c in comptes.values())} successions distinctes, "
            f"{sum(sum(c.values()) for k, c in comptes.items() if k[1] == 0)} événements comptés")
    return dict(comptes)


def ecrire_calque(comptes: dict[tuple, Counter], sortie: Path, journal=print) -> dict:
    """Écrit la base `successions.rkyv` : un composé par contexte, un lien compté par (contexte, élément). Ordre d'écriture trié
    (déterministe : deux écritures des mêmes comptes donnent les mêmes octets)."""
    import takalaya as tk
    t0 = time.perf_counter()
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:successions")
    t_cal = m.declare_type(schema, "successions")
    t_ctx = m.declare_type(schema, "contexte")
    r = {nom: m.declare_role(schema, nom) for nom in ROLES}
    calque = m.create_calque(None, t_cal, "successions")
    notions: dict[str, int] = {}

    def notion(texte: str) -> int:
        if texte not in notions:
            notions[texte] = m.intern(texte)
        return notions[texte]

    liens = 0
    for (sorte, ordre, contexte) in sorted(comptes):
        parties = [(r["sorte"], notion(sorte))] + [(r[role], notion(t)) for role, t in
                                                   zip(ROLES_DU_CONTEXTE[(sorte, ordre)], morceaux(sorte, ordre, contexte))]
        c = comptes[(sorte, ordre, contexte)]
        noeud, _ = m.compound_in(calque, t_ctx, parties, sum(c.values()))
        lot = [(noeud, r["suivi_de"], notion(e), n) for e, n in sorted(c.items())]
        refus = [x for x in m.accumulate_batch(lot) if x is not None]
        if refus:
            raise RuntimeError(f"liens refusés pour {(sorte, ordre, contexte)} : {refus[:3]}")
        liens += len(lot)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(sortie))
    bilan = {"contextes": len(comptes), "liens": liens, "notions": len(notions), "octets": sortie.stat().st_size,
             "écriture_s": round(time.perf_counter() - t0, 1)}
    journal(f"calque écrit : {json.dumps(bilan, ensure_ascii=False)}")
    return bilan


class Successions:
    """La lecture du calque : `successeurs(sorte, contextes, k)` → [(élément, compte, ordre)] ordonnée par compte, avec repli.

    `contextes` = (ordre 2, ordre 1, ordre 0), les textes de l'événement (`("strip|split", "split", "*")`) ; la liste prend d'abord les
    éléments attestés au contexte d'ordre 2, par compte décroissant (à compte égal, par texte), puis ceux du contexte d'ordre 1 qui n'y
    sont pas, puis ceux d'ordre 0 ; `k` la coupe (rien : toute la liste). Exemple : `successeurs("b.", ("re.compile", "compile", "*"), 3)`
    → `[(".match", n1, 2), (".search", n2, 2), (".sub", n3, 2)]`. Lu dans l'archive (mmap) : `find` du composé, puis `links_in_family`.
    """

    def __init__(self, chemin: Path = SORTIE / "successions.rkyv"):
        import takalaya as tk
        self.a = a = tk.Archive.open(str(chemin))
        racines = {a.name(x): x for x in a.root_calques()}
        schema = racines["schéma:successions"]
        self.calque = racines["successions"]
        self.t_ctx = a.resolve_name_as("vocabulaire", "contexte", schema, a.vocabulary_id("type"))
        nature_role = a.vocabulary_id("rôle")
        self.r = {nom: a.resolve_name_as("vocabulaire", nom, schema, nature_role) for nom in ROLES}
        self.dans = a.vocabulary_id("dans")
        self._cache: dict[tuple, list] = {}
        self._noms: dict[int, str] = {}

    def contexte(self, sorte: str, ordre: int, texte: str) -> int | None:
        """L'id du composé `contexte` (rien si ce contexte n'a jamais été vu dans le corpus d'entraînement)."""
        ids = [self.a.id(sorte)] + [self.a.id(t) for t in morceaux(sorte, ordre, texte)]
        if any(x is None for x in ids):
            return None
        roles = ["sorte", *ROLES_DU_CONTEXTE[(sorte, ordre)]]
        return self.a.find(self.t_ctx, [(self.dans, self.calque)] + [(self.r[ro], x) for ro, x in zip(roles, ids)])

    def attestes(self, sorte: str, ordre: int, texte: str) -> list[tuple[str, int]]:
        """Les éléments attestés à UN contexte, par compte décroissant puis texte."""
        cle_ = (sorte, ordre, texte)
        if cle_ not in self._cache:
            c = self.contexte(sorte, ordre, texte)
            liens = self.a.links_in_family(c, FAMILLE_STATS, self.r["suivi_de"]) if c is not None else []
            neufs = [x for x, _ in liens if x not in self._noms]
            if neufs:
                for x, t in zip(neufs, self.a.names(neufs)):
                    self._noms[x] = t
            self._cache[cle_] = sorted(((self._noms[x], n) for x, n in liens), key=lambda p: (-p[1], p[0]))
        return self._cache[cle_]

    def successeurs(self, sorte: str, contextes: tuple, k: int | None = None, ordre_max: int = 2) -> list[tuple[str, int, int]]:
        sortie, vus = [], set()
        for ordre, texte in zip((2, 1, 0), contextes):
            if ordre > ordre_max:
                continue
            for e, n in self.attestes(sorte, ordre, texte):
                if e not in vus:
                    vus.add(e)
                    sortie.append((e, n, ordre))
                    if k is not None and len(sortie) >= k:
                        return sortie
        return sortie


# ═══════════════════════════════ la mesure : la couverture du code tenu à part ═══════════════════════════════

KS = (1, 5, 20)
ENSEMBLES = {"cpft-dev": ("cpft-dev",), "cpft-test": ("cpft-test",), "cortex": ("cortex",), "p3-dev-test": ("p3-dev", "p3-test")}


def type_de_forme(forme: str) -> str:
    """`affectation{cible:nom,valeur:appel}` → `affectation` ; `⟨fin⟩` → `⟨fin⟩`."""
    return forme.split("{", 1)[0]


def empreintes_de_train() -> set[int]:
    p = charger_preparation()
    return {int(e) for b in p for e, ok, c in zip(p[b]["empreinte"], p[b]["autorise"], p[b]["cote"]) if ok and c == 0}


def charger_evenements(dossier: Path = SORTIE, bases=BASES_DU_CORPUS, journal=print) -> dict[str, list]:
    """Les événements tenus à part, par ensemble ; un fichier de CommitPackFT ou de Cortex dont le texte est celui d'un fichier compté
    est retiré (il serait vu deux fois)."""
    train = empreintes_de_train() if PREPARATION_P3.exists() else set()
    sortie: dict[str, list] = defaultdict(list)
    retires: Counter = Counter()
    for b in bases:
        chemin = dossier / f"evenements-{b}.pkl"
        if not chemin.exists():
            continue
        with open(chemin, "rb") as f:
            par_cote = pickle.load(f)
        for nom, cotes in ENSEMBLES.items():
            for cote in cotes:
                for e in par_cote.get(cote, []):
                    if len(e) > 8 and e[8] in train:
                        retires[nom] += 1
                        continue
                    sortie[nom].append(e)
    journal(f"événements tenus à part : { {k: len(v) for k, v in sortie.items()} } ; retirés (texte déjà compté) : {dict(retires)}")
    return dict(sortie)


def mesurer(lecteur: Successions, evenements: dict[str, list], n_types_grammaire: int, journal=print) -> dict:
    """Pour chaque ensemble et chaque sorte : la part des éléments suivants réels dans les k premiers de `successeurs` (k = 1, 5, 20),
    avec repli (ordre 2 → 1 → 0) et sans l'ordre 2 ; la part des contextes d'ordre 2 attestés ; la taille moyenne de la liste attestée
    au contexte le plus précis trouvé ; et pour (c) les mêmes parts au niveau du TYPE d'instruction, comparées à la liste de la
    grammaire (les `n_types_grammaire` types d'instruction qu'un corps accepte, plus `⟨fin⟩`, dans un ordre quelconque : k / N)."""
    sortie = {}
    rangs_cache: dict[tuple, dict] = {}

    def rangs(sorte, ctx, ordre_max):
        cle_ = (sorte, ctx, ordre_max)
        if cle_ not in rangs_cache:
            liste = lecteur.successeurs(sorte, ctx, None, ordre_max)
            rangs_cache[cle_] = {"rang": {e: i for i, (e, _, _) in enumerate(liste)}, "taille": len(liste),
                                 "types": _rangs_types(liste) if sorte == "c" else None}
        return rangs_cache[cle_]

    for nom, evs in evenements.items():
        par_sorte: dict[str, dict] = {}
        for sorte in SORTES:
            sel = [e for e in evs if e[0] == sorte]
            if not sel:
                continue
            d = {"n": len(sel)}
            for etiquette, ordre_max in (("repli 2→1→0", 2), ("ordre 1→0", 1)):
                touches = Counter()
                for e in sel:
                    r = rangs(sorte, e[1:4], ordre_max)["rang"].get(e[4])
                    for k in KS:
                        if r is not None and r < k:
                            touches[k] += 1
                    if r is None:
                        touches["jamais"] += 1
                d[etiquette] = {f"top{k}": round(100 * touches[k] / len(sel), 1) for k in KS}
                d[etiquette]["jamais attesté (%)"] = round(100 * touches["jamais"] / len(sel), 1)
            ctx2 = [len(lecteur.attestes(sorte, 2, e[1])) for e in sel]
            ctx1 = [len(lecteur.attestes(sorte, 1, e[2])) for e in sel]
            d["contexte d'ordre 2 attesté (%)"] = round(100 * sum(1 for x in ctx2 if x) / len(sel), 1)
            d["contexte d'ordre 1 attesté (%)"] = round(100 * sum(1 for x in ctx1 if x) / len(sel), 1)
            plus_precis = [x2 if x2 else (x1 if x1 else len(lecteur.attestes(sorte, 0, e[3]))) for x2, x1, e in zip(ctx2, ctx1, sel)]
            d["taille moyenne de la liste au contexte le plus précis"] = round(float(np.mean(plus_precis)), 1)
            d["taille médiane"] = float(np.median(plus_precis))
            precis = [x2 if x2 else x1 for x2, x1 in zip(ctx2, ctx1) if x2 or x1]
            d["repli jusqu'à l'ordre 0 (%)"] = round(100 * (len(sel) - len(precis)) / len(sel), 1)
            d["taille moyenne au contexte d'ordre 2 ou 1 trouvé"] = round(float(np.mean(precis)), 1) if precis else None
            d["taille médiane au contexte d'ordre 2 ou 1 trouvé"] = float(np.median(precis)) if precis else None
            d["taille moyenne de la liste avec repli (tout)"] = round(float(np.mean([rangs(sorte, e[1:4], 2)["taille"] for e in sel])), 1)
            if sorte == "c":
                touches = Counter()
                for e in sel:
                    r = rangs(sorte, e[1:4], 2)["types"].get(type_de_forme(e[4]))
                    for k in KS:
                        if r is not None and r < k:
                            touches[k] += 1
                d["niveau du type : attestés"] = {f"top{k}": round(100 * touches[k] / len(sel), 1) for k in KS}
                n = n_types_grammaire + 1
                d["niveau du type : grammaire (k / N, N = %d)" % n] = {f"top{k}": round(100 * min(k, n) / n, 1) for k in KS}
                # la grammaire au niveau de la forme : toutes les formes attestées à cette place, sans ordre
                attendu = []
                for e in sel:
                    place = lecteur.attestes(sorte, 0, e[3])
                    noms = {x for x, _ in place}
                    attendu.append([min(k, len(noms)) / len(noms) if (noms and e[4] in noms) else 0.0 for k in KS])
                a_ = np.mean(np.array(attendu), axis=0) if attendu else [0, 0, 0]
                d["niveau de la forme : formes de la place sans ordre"] = {f"top{k}": round(100 * float(x), 1) for k, x in zip(KS, a_)}
            par_sorte[sorte] = d
        sortie[nom] = par_sorte
        journal(f"{nom} : " + json.dumps(par_sorte, ensure_ascii=False))
    return sortie


def _rangs_types(liste: list) -> dict[str, int]:
    """La liste des formes projetée sur les types d'instruction : un type prend le rang de sa première forme."""
    rangs_, i = {}, 0
    for e, _, _ in liste:
        t = type_de_forme(e)
        if t not in rangs_:
            rangs_[t] = i
            i += 1
    return rangs_


def types_d_instruction() -> list[str]:
    """Les types d'instruction qu'un corps accepte (`schema.TABLE_AST`, famille « instruction » : `affectation`, `si`, `renvoi`…)."""
    from code_python.schema import TABLE_AST
    return sorted({t for t, famille, _ in TABLE_AST.values() if famille == "instruction"})


def _traiter(base: str) -> dict:
    return traiter_base(base)


def main() -> None:
    import argparse
    from multiprocessing import get_context
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--bases", nargs="*", default=list(BASES_DU_CORPUS))
    p.add_argument("--ouvriers", type=int, default=4)
    p.add_argument("--etapes", default="extraire,ecrire,mesurer")
    args = p.parse_args()
    etapes = args.etapes.split(",")
    SORTIE.mkdir(parents=True, exist_ok=True)
    journal_f = open(SORTIE / "journal.txt", "a", encoding="utf-8")

    def journal(s: str) -> None:
        ligne = f"{time.strftime('%H:%M:%S')} {s}"
        print(ligne, flush=True)
        journal_f.write(ligne + "\n")
        journal_f.flush()

    bilan = json.loads((SORTIE / "bilan.json").read_text()) if (SORTIE / "bilan.json").exists() else {}
    if "extraire" in etapes:
        t0 = time.perf_counter()
        ordre = sorted(args.bases, key=lambda b: -(BASES / f"code-{b}.rkyv").stat().st_size)
        with get_context("spawn").Pool(min(args.ouvriers, len(ordre))) as pool:
            for b in pool.imap_unordered(_traiter, ordre):
                journal(json.dumps(b, ensure_ascii=False))
                bilan.setdefault("extraction", {})[b["base"]] = b
        journal(f"extraction : {time.perf_counter() - t0:.0f} s")
    if "ecrire" in etapes:
        comptes = fusionner(journal=journal)
        bilan["calque"] = ecrire_calque(comptes, SORTIE / "successions.rkyv", journal=journal)
        bilan["calque"]["par sorte et ordre"] = {f"{s}{o}": n for (s, o), n in Counter(k[:2] for k in comptes).most_common()}
    if "mesurer" in etapes:
        t0 = time.perf_counter()
        lecteur = Successions()
        evs = charger_evenements(journal=journal)
        types = types_d_instruction()
        bilan["mesure"] = mesurer(lecteur, evs, len(types), journal=journal)
        bilan["mesure_s"] = round(time.perf_counter() - t0, 1)
    (SORTIE / "bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
