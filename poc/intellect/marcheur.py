#!/usr/bin/env python3
"""Le marcheur appris : le cortex qui apprend à parcourir takalaya, sans chemin écrit à la main (PLAN-INTELLECT §2.4, pièce 3, décision
du 25 octobre 2026 au soir).

    cd poc && ../.venv/bin/python intellect/marcheur.py --base data/takalaya/2wiki-marcheur.rkyv --jeu data/jeux/2wiki/dev.json --borne
    cd poc && ../.venv/bin/python intellect/marcheur.py --base … --modele data/jeux/2wiki/dev.json.marcheur.pt "Who is the mother of the director of film Polish-Russian War (Film)?"

À quoi ça sert : `compose.py` répond aux questions de 2Wiki par un chemin écrit par nous (« director puis mother ») — il mesure ce que la
base contient, il ne démontre rien de la thèse. Ici, la seule partie écrite à la main est le départ (les entités de la question) et les
plongements ; tout le reste est appris : à chaque pas, le réseau regarde la question et le nœud courant, et choisit parmi **les sorties
que takalaya offre depuis ce nœud** — chaque lien de profil `courant →rôle→ cible`, chaque événement `verbe{rôle: courant, rôle': cible}`
où le nœud est partie — ou s'arrête (« répondre ici »). Les démonstrations ne viennent pas d'une règle : pour une question
d'entraînement dont la réponse est connue, une recherche en largeur sur la base donne le ou les plus courts chemins de l'entité à la
réponse, et chaque pas de ces chemins est un exemple.

Les quatre morceaux :
1. `Graphe` : les sorties d'un nœud (`sorties(n)`), les plus comptées d'abord, coupées à `K` ; le texte d'un nœud (`texte(n)` : le nom
   d'une notion, « 1904-04-08 » pour une quantité `date{valeur: 19040408}`) ; l'article principal d'un nœud (le document le plus
   fréquent dans la provenance de ses événements).
2. `Depart` : les entités de la question, déterministes : les titres du contexte de 2Wiki qui apparaissent dans le texte de la question
   (les plus longs d'abord, sans recouvrement), résolus en notions par le `Resolveur` de `mesures/couverture.py` (le même que compose).
3. `plus_courts_chemins` : la recherche en largeur de l'entité au but (≤ `H` pas) sur les mêmes sorties ; rend le graphe des plus courts
   chemins (à chaque nœud, les sorties qui mènent au but en restant au plus court) — la démonstration.
4. `Encodeur` + `ReseauMarcheur` + `Marcheur` : l'état (les mots de la question en plongements, le nœud de départ, le nœud courant,
   l'historique des rôles suivis) ; les actions (chaque sortie avec ses traits : plongement de la cible, du verbe, rôle, compte, est-ce
   une date, la provenance est-elle l'article du nœud courant ou de départ ; « répondre ici » ; et pour une question à deux entités, à
   la fin des deux marches, « répondre : l'entité 1 », « l'entité 2 », « oui », « non ») ; un réseau à pointeur qui score chaque action.

Les comparaisons (« Which film came out first, A or B? », « Are A and B from the same country? ») : le marcheur fait **une marche par
entité** (la même politique, qui sait de quelle entité elle part), chaque marche s'arrête sur un nœud (une date, un pays) ; puis un pas de
**décision** où les seules actions sont `entite_1`, `entite_2`, `oui`, `non`, avec pour traits le signe de la différence des deux valeurs
numériques et l'égalité des deux noms (« american » = « united states » : la même comparaison de pays que compose). L'ensemble d'actions
reste fermé : les sorties takalaya, « répondre ici », et ces quatre-là.

Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → départ `polish russian war` (titre du contexte) ;
sorties : `→identite→ polish film`, `→publication→ date{valeur: 20090000}`, `direct{patient: ·, agent: xawery żuławski}`… ; la recherche en
largeur trouve `direct(patient→agent) → parent(enfant→mere)` en 2 pas vers `małgorzata braunek` ; à l'entraînement le réseau apprend à
choisir ces deux sorties puis « répondre ici » ; à l'épreuve il part seul de l'entité, marche, s'arrête, et on compare son texte d'arrêt à
la réponse (`compose.meme_reponse`).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import zlib
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
from torch import nn

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from ingestion.dates import analyser_date_texte, valeur_de_date  # noqa: E402
from intellect.compose import meme_pays, meme_reponse, pays_canonique  # noqa: E402  (la reconnaissance des réponses, pas la grammaire)
from intellect.plongements import Plongements  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402

K = 64            # sorties gardées par nœud (les plus comptées)
H = 4             # pas au plus par marche
DIM = 128         # la dimension des plongements de notions
MOTS_MAX = 32     # mots de la question encodés
SEAUX_MOTS = 8192  # table apprise des mots de la question, par hachage
GENRES = ["lien", "evenement", "repondre_ici", "entite_1", "entite_2", "oui", "non"]
FINALES = ["entite_1", "entite_2", "oui", "non"]       # les actions du pas de décision (deux entités)
ACTIONS_MAX = K + 1 + len(FINALES)                     # K sorties + « répondre ici » + les finales (jamais ensemble, mais une seule table)
TRAITS_ACTION = 2 * DIM + 6 + len(GENRES) + 5
TRAITS_ETAT = 2 * DIM + 8
PARENTHESE_FINALE = re.compile(r"\s*\([^)]*\)\s*$")


# ───────────────────────────── 1. le graphe : les sorties d'un nœud ─────────────────────────────

@dataclass(frozen=True)
class Sortie:
    """Une action « aller à `cible` par `role` » offerte par takalaya depuis un nœud.

    Exemple (lien) : depuis `xawery żuławski`, `Sortie(cible=date{valeur: 19711222}, genre="lien", role=naissance, role_source=None,
    verbe=None, compte=1, evenement=None)`. Exemple (événement) : depuis `polish russian war`, l'événement `direct{agent: xawery żuławski,
    patient: polish russian war}` donne `Sortie(cible=xawery żuławski, genre="evenement", role=agent, role_source=patient, verbe=direct,
    compte=1, evenement=<id>)`.
    """
    cible: int
    genre: str                 # « lien » ou « evenement »
    role: int                  # le rôle du lien, ou le rôle de la cible dans l'événement
    role_source: int | None    # le rôle du nœud courant dans l'événement (rien pour un lien)
    verbe: int | None          # la tête de l'événement (rien pour un lien)
    compte: int
    evenement: int | None
    provenance: tuple[int, ...] = ()


class Graphe:
    """Takalaya vu comme un graphe de sorties, avec un cache par nœud.

    À quoi ça sert : le marcheur et la recherche en largeur voient le même ensemble d'actions, sans aucune règle : tout ce que la base
    offre depuis un nœud, trié par compte décroissant.
    Exemple : `Graphe(base).sorties(base.id("polish russian war"))` → 9 sorties (6 liens par rôle, les 3 autres parties des 2 événements).
    Ce qu'il fait : `links(n, r)` pour chacun des rôles de la base (la façade n'énumère pas les rôles : on les lit une fois dans
    `to_text()`, les « --rôle--> ») ; `occurrences_all(n)` puis `parts(e)` pour les événements ; deux sorties de même (genre, rôle,
    rôle source, verbe, cible) s'additionnent.
    """

    def __init__(self, base, k: int = K) -> None:
        self.base = base
        self.k = k
        self.id_date = base.id("date")
        self.role_valeur = base.vocabulary_id("valeur")
        self.noms_roles = self._noms_des_roles()
        self.roles = {nom: base.vocabulary_id(nom) for nom in self.noms_roles}
        self.ids_roles = sorted(r for r in self.roles.values() if r is not None)
        self.nom_du_role = {r: n for n, r in self.roles.items() if r is not None}
        self._sorties: dict[int, list[Sortie]] = {}
        self._texte: dict[int, str | None] = {}
        self._doc: dict[int, int | None] = {}

    def _noms_des_roles(self) -> list[str]:
        """Les noms des rôles de la base : les rôles des liens lus dans `to_text()` (« --rôle--> ») et les parties des premiers
        événements (la façade n'a pas de méthode qui énumère les rôles — à ajouter côté takalaya)."""
        noms = set(re.findall(r"--(\S+)-->", self.base.to_text()))
        for ev in range(1, min(self.base.allocated(), 20000)):
            if self.base.is_compound(ev):
                noms.update(n for n in (self.base.name(r) for r, _ in self.base.parts(ev)) if n)
        return sorted(noms)

    def oublier(self, noeud: int) -> None:
        """Vide le cache d'un nœud (après une modification de la base en mémoire : le test d'éditabilité)."""
        self._sorties.pop(noeud, None)
        self._texte.pop(noeud, None)
        self._doc.pop(noeud, None)

    def toutes_les_sorties(self, noeud: int) -> list[Sortie]:
        """Toutes les sorties d'un nœud, les plus comptées d'abord (sans coupure)."""
        s = self._sorties.get(noeud)
        if s is not None:
            return s
        b = self.base
        fusion: dict[tuple, list] = {}
        for r in self.ids_roles:
            for cible, compte in b.links(noeud, r):
                if compte <= 0 or cible == noeud:
                    continue
                d = fusion.setdefault(("lien", r, None, None, cible), [0, None, set()])
                d[0] += compte
        for ev in b.occurrences_all(noeud):
            parties = b.parts(ev)
            compte = b.compound_count(ev) or 1
            tete = b.head(ev)
            roles_du_noeud = [r for r, p in parties if p == noeud]
            if not roles_du_noeud:
                continue                                   # le nœud n'est que la tête (le verbe) : pas une partie, pas une sortie
            prov = tuple(b.provenance(ev))
            for r_source in roles_du_noeud:
                for r, p in parties:
                    if p == noeud:
                        continue
                    d = fusion.setdefault(("evenement", r, r_source, tete, p), [0, ev, set()])
                    d[0] += compte
                    d[2].update(prov)
        s = [Sortie(cible=cle[4], genre=cle[0], role=cle[1], role_source=cle[2], verbe=cle[3], compte=d[0], evenement=d[1],
                    provenance=tuple(sorted(d[2])))
             for cle, d in fusion.items()]
        s.sort(key=lambda x: (-x.compte, x.genre, x.cible))
        self._sorties[noeud] = s
        return s

    def sorties(self, noeud: int) -> list[Sortie]:
        """Les `k` sorties les plus comptées : l'ensemble d'actions du marcheur à ce nœud."""
        return self.toutes_les_sorties(noeud)[: self.k]

    def est_date(self, noeud: int) -> bool:
        return self.id_date is not None and self.base.is_compound(noeud) and self.base.head(noeud) == self.id_date

    def valeur(self, noeud: int) -> float | None:
        """La valeur AAAAMMJJ d'une quantité date, rien pour tout autre nœud."""
        if not self.est_date(noeud):
            return None
        n = self.base.part(noeud, self.role_valeur)
        return None if n is None else self.base.numeric(n)

    def texte(self, noeud: int) -> str | None:
        """Ce que le marcheur répond s'il s'arrête là : le nom d'une notion, « AAAA-MM-JJ » pour une date (« 1882-00-00 » quand seule
        l'année est connue), rien pour un autre composé."""
        if noeud in self._texte:
            return self._texte[noeud]
        if self.base.is_compound(noeud):
            v = self.valeur(noeud)
            t = None
            if v is not None:
                s = f"{int(v):08d}"
                t = f"{s[:4]}-{s[4:6]}-{s[6:]}"
        else:
            t = self.base.name(noeud)
        self._texte[noeud] = t
        return t

    def doc_principal(self, noeud: int) -> int | None:
        """L'article d'un nœud : le document le plus fréquent dans la provenance des événements où il est partie (la plupart des faits
        sur X sont dans l'article de X). La façade ne donne pas l'id d'un document par son titre : c'est l'approximation retenue."""
        if noeud in self._doc:
            return self._doc[noeud]
        c: Counter = Counter()
        for ev in self.base.occurrences_all(noeud)[:200]:
            c.update(self.base.provenance(ev))
        d = c.most_common(1)[0][0] if c else None
        self._doc[noeud] = d
        return d


# ───────────────────────────── 2. le départ : les entités de la question ─────────────────────────────

class Depart:
    """Les entités de départ d'une question de 2Wiki, déterministes.

    À quoi ça sert : c'est la seule partie non apprise du marcheur avec les plongements (§2.4). Les questions de 2Wiki sont engendrées
    sur des entités dont les articles sont le contexte : on cherche les titres du contexte dans le texte de la question.
    Exemple : « Which film came out first, Blind Shaft or The Mask Of Fu Manchu? » avec les titres « Blind Shaft », « The Mask of Fu
    Manchu », « Charles Brabin »… → `[("Blind Shaft", 639), ("The Mask of Fu Manchu", 481)]`, dans l'ordre de la question.
    Ce qu'elle fait : chaque titre (avec et sans sa parenthèse finale) est cherché en minuscules dans la question ; les plus longs
    d'abord, sans recouvrement ; chaque titre trouvé est résolu en notion par `Resolveur.resoudre` (la forme du titre, puis les lemmes).
    Sans contexte (une question posée à la main), repli : les suites de mots en casse de titre.
    """

    def __init__(self, base) -> None:
        from mesures.couverture import Resolveur
        self.resolveur = Resolveur(base, souple=False)

    @staticmethod
    def titres_dans(question: str, titres: list[str]) -> list[str]:
        ql = re.sub(r"\s+", " ", question).lower()
        trouves: list[tuple[int, int, str]] = []
        for t in titres:
            for forme in {t.lower(), PARENTHESE_FINALE.sub("", t.lower())}:
                if len(forme) < 2:
                    continue
                for m in re.finditer(re.escape(forme), ql):
                    trouves.append((m.start(), m.end(), t))
        trouves.sort(key=lambda x: -(x[1] - x[0]))
        pris: list[tuple[int, int, str]] = []
        for s, e, t in trouves:
            if all(e <= ps or s >= pe for ps, pe, _ in pris) and all(t != pt for _, _, pt in pris):
                pris.append((s, e, t))
        return [t for _, _, t in sorted(pris)]

    @staticmethod
    def casse_de_titre(question: str) -> list[str]:
        """Repli sans contexte : « Who is the mother of the director of film Polish-Russian War (Film)? » → [« Polish-Russian War (Film) »]."""
        mots = question.rstrip("?").split(" ")[1:]
        groupes, courant = [], []
        for m in mots:
            if m and (m[0].isupper() or m[0] == "(" or m[0].isdigit()) and m.lower() not in ("and", "or"):
                courant.append(m)
            else:
                if courant:
                    groupes.append(" ".join(courant).strip(" ,"))
                courant = []
        if courant:
            groupes.append(" ".join(courant).strip(" ,"))
        return [g for g in groupes if g]

    def entites(self, question: str, contexte: list | None = None) -> list[tuple[str, int | None]]:
        titres = [t for t, _ in contexte] if contexte else []
        textes = self.titres_dans(question, titres) if titres else self.casse_de_titre(question)
        out = []
        for t in textes:
            ids, _ = self.resolveur.resoudre(t.strip(" .?,"))
            out.append((t, ids[0] if ids else None))
        return out


# ───────────────────────────── 3. la recherche en largeur : la démonstration ─────────────────────────────

class But:
    """« Ce nœud est-il la réponse ? », vite : la date attendue par sa valeur (avec la tolérance de `meme_reponse` sur le jour et le mois
    inconnus), un pays par son nom canonique, le reste par le texte normalisé (« del norte colorado » vaut pour « Colorado »).

    Exemple : `But(graphe, "April 17, 1882")(date{valeur: 18820417})` → vrai ; `But(graphe, "United States")(american)` → vrai.
    """

    def __init__(self, graphe: Graphe, attendu: str) -> None:
        self.g = graphe
        self.attendu = attendu
        d = analyser_date_texte(attendu)
        self.date = valeur_de_date(d) if d else None       # « 18820417 », « 18820000 »
        self.pays = pays_canonique(attendu)
        self.norme = normaliser(attendu)
        self.cache: dict[int, bool] = {}

    def __call__(self, noeud: int) -> bool:
        r = self.cache.get(noeud)
        if r is None:
            r = self._juste(noeud)
            self.cache[noeud] = r
        return r

    def _juste(self, noeud: int) -> bool:
        if self.g.base.is_compound(noeud):
            v = self.g.valeur(noeud)
            if v is None or self.date is None:
                return False
            s = f"{int(v):08d}"
            return s[:4] == self.date[:4] and (s == self.date or "00" in self.date[4:] or "00" in s[4:])
        if self.date is not None:
            return False
        nom = self.g.base.name(noeud)
        if not nom:
            return False
        if self.pays is not None:
            p = pays_canonique(nom)
            if p is not None:
                return p == self.pays
        n = normaliser(nom)
        return n == self.norme or (len(self.norme) >= 4 and n.endswith(" " + self.norme))


@dataclass
class Demonstration:
    """Le graphe des plus courts chemins d'un départ à un but.

    `longueur` : le nombre de pas ; `bons` : pour chaque nœud traversé, les indices (dans `sorties(n)`) des sorties qui restent sur un
    plus court chemin ; `buts` : les nœuds d'arrivée ; `chemins` : quelques chemins complets, chacun une liste de (nœud, indice de
    sortie), pour lire et pour construire les historiques ; `developpes` : le nombre de nœuds développés.
    """
    depart: int
    longueur: int
    bons: dict[int, list[int]]
    buts: set[int]
    chemins: list[list[tuple[int, int]]]
    developpes: int = 0

    def roles(self, graphe: Graphe, toutes: bool = False) -> str:
        """Le premier chemin en noms de rôles : « patient→agent(direct) · enfant→mere(parent) »."""
        sorties = graphe.toutes_les_sorties if toutes else graphe.sorties
        return " · ".join(nom_de_sortie(graphe, sorties(n)[i]) for n, i in self.chemins[0]) if self.chemins else ""


def nom_de_sortie(graphe: Graphe, s: Sortie) -> str:
    nr = graphe.nom_du_role
    if s.genre == "lien":
        return f"→{nr.get(s.role, s.role)}→"
    return f"{nr.get(s.role_source, s.role_source)}→{nr.get(s.role, s.role)}({graphe.base.name(s.verbe)})"


def plus_courts_chemins(graphe: Graphe, depart: int, but, h: int = H, budget: int = 400000, toutes: bool = False,
                        chemins_max: int = 6) -> Demonstration | None:
    """La recherche en largeur de `depart` vers un nœud où `but(n)` est vrai, en au plus `h` pas, sur les sorties du graphe.

    À quoi ça sert : la démonstration du marcheur vient de la base, pas d'une règle : pour une question dont la réponse est connue, les
    plus courts chemins de l'entité à la réponse disent quelles sorties il fallait prendre.
    Exemple : départ `polish russian war`, but « Małgorzata Braunek » → `Demonstration(longueur=2, bons={271: [6], 57: [0]}, …)` : à
    `polish russian war` la sortie n° 6 (`patient→agent(direct)`), à `xawery żuławski` la sortie n° 0 (`enfant→mere(parent)`).
    Ce qu'elle fait : couche par couche, en gardant pour chaque nœud ses prédécesseurs (nœud, indice de sortie) de la couche
    précédente ; dès qu'une couche contient un but, on remonte depuis tous les buts de cette couche pour marquer les bonnes sorties ;
    `budget` borne le nombre d'arcs parcourus (un hub comme « film » a des milliers de sorties). `toutes` : toutes les sorties au
    lieu des K premières (pour mesurer ce que la coupure à K fait perdre). Rend rien si aucun but n'est à portée.
    """
    sorties = graphe.toutes_les_sorties if toutes else graphe.sorties
    if but(depart):
        return Demonstration(depart, 0, {}, {depart}, [[]], 1)
    preds: dict[int, list[tuple[int, int]]] = {depart: []}
    cible_de: dict[tuple[int, int], int] = {}
    couche = [depart]
    developpes = 0
    for profondeur in range(1, h + 1):
        suivante: list[int] = []
        nouveaux: set[int] = set()
        trouves: set[int] = set()
        for n in couche:
            developpes += 1 + len(sorties(n))             # le budget compte les arcs parcourus (un hub en a des milliers)
            if developpes > budget:
                return None
            for i, s in enumerate(sorties(n)):
                c = s.cible
                if c in preds and c not in nouveaux:
                    continue                                   # déjà atteint à une couche plus courte
                if c not in nouveaux:
                    nouveaux.add(c)
                    preds[c] = []
                    suivante.append(c)
                preds[c].append((n, i))
                cible_de[(n, i)] = c
                if but(c):
                    trouves.add(c)
        if trouves:
            bons: dict[int, set[int]] = {}
            a_remonter = deque(trouves)
            vus = set(trouves)
            while a_remonter:
                c = a_remonter.popleft()
                for n, i in preds[c]:
                    bons.setdefault(n, set()).add(i)
                    if n not in vus:
                        vus.add(n)
                        a_remonter.append(n)
            chemins = _chemins(depart, bons, trouves, cible_de, profondeur, chemins_max)
            return Demonstration(depart, profondeur, {n: sorted(v) for n, v in bons.items()}, trouves, chemins, developpes)
        couche = suivante
        if not couche:
            break
    return None


def _chemins(depart: int, bons: dict[int, set[int]], buts: set[int], cible_de: dict[tuple[int, int], int], longueur: int,
             maximum: int) -> list[list[tuple[int, int]]]:
    """Quelques chemins complets (nœud, indice de sortie)… dans le graphe des bonnes sorties, par parcours en profondeur."""
    out: list[list[tuple[int, int]]] = []
    chemin: list[tuple[int, int]] = []

    def avancer(n: int) -> None:
        if len(out) >= maximum:
            return
        if len(chemin) == longueur:
            if n in buts:
                out.append(list(chemin))
            return
        for i in sorted(bons.get(n, ())):
            chemin.append((n, i))
            avancer(cible_de[(n, i)])
            chemin.pop()

    avancer(depart)
    return out


# ───────────────────────────── 4. l'encodage, le réseau, la marche ─────────────────────────────

@dataclass
class Etat:
    """Où en est une marche : la question, le nœud de départ, le nœud courant, les pas faits ; ou le pas de décision (deux entités).

    `k` : 0 pour une question à une entité, 1 ou 2 pour la marche depuis l'entité 1 ou 2 ; `decision` : vrai au pas final d'une question
    à deux entités, `fins` sont alors les deux nœuds d'arrêt (ou rien).
    """
    question: str
    depart: int
    courant: int
    pas: list[Sortie] = field(default_factory=list)
    k: int = 0
    n_entites: int = 1
    decision: bool = False
    fins: tuple[int | None, int | None] = (None, None)


@dataclass
class Exemple:
    """Un état encodé en tableaux, ses actions, et les cases justes (pour l'imitation : les sorties qui restent sur un plus court chemin,
    ou « répondre ici » au but, ou la bonne action finale)."""
    mots: np.ndarray            # [MOTS_MAX, DIM]
    mots_ids: np.ndarray        # [MOTS_MAX] hachés dans SEAUX_MOTS (0 = vide)
    etat: np.ndarray            # [TRAITS_ETAT]
    hist_roles: np.ndarray      # [H] indices de rôle (0 = vide)
    hist_verbes: np.ndarray     # [H, DIM]
    actions: np.ndarray         # [ACTIONS_MAX, TRAITS_ACTION]
    actions_roles: np.ndarray   # [ACTIONS_MAX, 2] indices (rôle, rôle source)
    masque: np.ndarray          # [ACTIONS_MAX]
    justes: np.ndarray          # [ACTIONS_MAX]
    sorties: list[Sortie]       # les sorties réelles derrière les cases 0..len-1


class Encodeur:
    """De l'état aux tableaux : les plongements de la base pour les notions, des indices pour les rôles, les traits des actions.

    Exemple : à `polish russian war` (pas 0), 9 sorties + « répondre ici » → `actions[0:10]` remplies, `masque[0:10] = 1` ; la sortie
    `patient→agent(direct)` a pour traits le vecteur de `xawery żuławski`, le vecteur de `direct`, log(1+1), est_date 0, provenance = l'article
    de départ 1.
    """

    def __init__(self, graphe: Graphe, plongements: Plongements, noms_roles: list[str] | None = None) -> None:
        self.g = graphe
        self.pl = plongements
        self.noms_roles = noms_roles or graphe.noms_roles
        self.indice_role = {graphe.roles[n]: i + 1 for i, n in enumerate(self.noms_roles) if graphe.roles.get(n) is not None}
        self._mots: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    @property
    def n_roles(self) -> int:
        return len(self.noms_roles) + 2

    def vecteur(self, noeud: int | None) -> np.ndarray:
        v = None if noeud is None else self.pl.vecteur(noeud)
        return np.zeros(DIM, np.float32) if v is None else v.astype(np.float32)

    def mots(self, question: str) -> tuple[np.ndarray, np.ndarray]:
        """Les mots de la question : le plongement de la notion de même nom (zéro si la base ne l'a pas) et un indice haché pour la
        table apprise (les mots interrogatifs et de comparaison — « who », « first », « older » — ne sont pas tous des notions)."""
        if question in self._mots:
            return self._mots[question]
        jetons = re.findall(r"[\w']+", question.lower())[:MOTS_MAX]
        vec = np.zeros((MOTS_MAX, DIM), np.float32)
        ids = np.zeros(MOTS_MAX, np.int64)
        for i, j in enumerate(jetons):
            n = self.g.base.id(j)
            vec[i] = self.vecteur(n)
            ids[i] = 1 + zlib.crc32(j.encode()) % (SEAUX_MOTS - 1)
        self._mots[question] = (vec, ids)
        return vec, ids

    def encoder(self, etat: Etat, justes: set[int] | None = None, bons_finaux: set[str] | None = None) -> Exemple:
        vec, ids = self.mots(etat.question)
        g = self.g
        e = np.zeros(TRAITS_ETAT, np.float32)
        e[:DIM] = self.vecteur(etat.depart)
        e[DIM:2 * DIM] = self.vecteur(etat.courant)
        e[2 * DIM:] = [float(g.est_date(etat.courant)), len(etat.pas) / H, etat.k == 0, etat.k == 1, etat.k == 2, etat.decision,
                       etat.n_entites / 2, float(etat.courant == etat.depart)]
        hist_roles = np.zeros(H, np.int64)
        hist_verbes = np.zeros((H, DIM), np.float32)
        for i, s in enumerate(etat.pas[-H:]):
            hist_roles[i] = self.indice_role.get(s.role, 0)
            hist_verbes[i] = self.vecteur(s.verbe)
        actions = np.zeros((ACTIONS_MAX, TRAITS_ACTION), np.float32)
        roles = np.zeros((ACTIONS_MAX, 2), np.int64)
        masque = np.zeros(ACTIONS_MAX, np.float32)
        j = np.zeros(ACTIONS_MAX, np.float32)
        sorties: list[Sortie] = []
        if etat.decision:
            a, b = etat.fins
            va, vb = (g.valeur(a) if a is not None else None), (g.valeur(b) if b is not None else None)
            ta, tb = (g.texte(a) if a is not None else None), (g.texte(b) if b is not None else None)
            deux = va is not None and vb is not None
            signe = 0.0 if not deux or va == vb else (1.0 if va > vb else -1.0)
            egal = float(bool(ta and tb and (meme_pays(ta, tb) or normaliser(ta) == normaliser(tb))))
            for i, nom in enumerate(FINALES):
                case = K + 1 + i
                actions[case, 2 * DIM + 6 + GENRES.index(nom)] = 1.0
                actions[case, -5:] = [float(deux), signe, egal, float(a is None), float(b is None)]
                masque[case] = 1.0
                if bons_finaux and nom in bons_finaux:
                    j[case] = 1.0
            return Exemple(vec, ids, e, hist_roles, hist_verbes, actions, roles, masque, j, sorties)
        doc_depart, doc_courant = g.doc_principal(etat.depart), g.doc_principal(etat.courant)
        sorties = g.sorties(etat.courant)
        for i, s in enumerate(sorties):
            actions[i, :DIM] = self.vecteur(s.cible)
            actions[i, DIM:2 * DIM] = self.vecteur(s.verbe)
            actions[i, 2 * DIM:2 * DIM + 6] = [math.log1p(s.compte), float(g.est_date(s.cible)), float(g.base.is_compound(s.cible)),
                                               float(doc_courant is not None and doc_courant in s.provenance),
                                               float(doc_depart is not None and doc_depart in s.provenance), i / K]
            actions[i, 2 * DIM + 6 + GENRES.index(s.genre)] = 1.0
            roles[i] = [self.indice_role.get(s.role, 0), self.indice_role.get(s.role_source, 0) if s.role_source is not None else 0]
            masque[i] = 1.0
            if justes and i in justes:
                j[i] = 1.0
        actions[K, 2 * DIM + 6 + GENRES.index("repondre_ici")] = 1.0
        actions[K, 2 * DIM + 1] = float(g.est_date(etat.courant))
        masque[K] = 1.0
        if justes and K in justes:
            j[K] = 1.0
        return Exemple(vec, ids, e, hist_roles, hist_verbes, actions, roles, masque, j, list(sorties))


def lots(exemples: list[Exemple], taille: int, appareil: str):
    """Les exemples par lots de tenseurs : (mots, mots_ids, etat, hist_roles, hist_verbes, actions, actions_roles, masque, justes)."""
    for i in range(0, len(exemples), taille):
        lot = exemples[i:i + taille]
        yield tuple(torch.tensor(np.stack([getattr(e, champ) for e in lot])).to(appareil)
                    for champ in ("mots", "mots_ids", "etat", "hist_roles", "hist_verbes", "actions", "actions_roles", "masque", "justes"))


class ReseauMarcheur(nn.Module):
    """Le réseau à pointeur du marcheur.

    À quoi ça sert : scorer chaque action offerte au nœud courant à la lumière de la question et du chemin déjà fait ; il ne génère rien,
    il désigne une case.
    Ce qu'il fait : une mémoire = [l'état, les mots de la question (plongement + table hachée + position), l'historique (rôle + verbe +
    position)] passée dans un encodeur à attention ; chaque action encodée (traits + rôles) et augmentée de l'encodage de l'état ; un
    décodeur à attention où les actions se regardent entre elles et regardent la mémoire ; un score par action. ~6 M de paramètres pour
    d = 256.
    """

    def __init__(self, n_roles: int, d: int = 256, couches: int = 2, tetes: int = 4) -> None:
        super().__init__()
        self.d = d
        self.mots_vec = nn.Linear(DIM, d)
        self.mots_tab = nn.Embedding(SEAUX_MOTS, d, padding_idx=0)
        self.pos_mots = nn.Parameter(torch.zeros(1, MOTS_MAX, d))
        self.etat = nn.Sequential(nn.Linear(TRAITS_ETAT, d), nn.GELU(), nn.Linear(d, d))
        self.hist_roles = nn.Embedding(n_roles, d, padding_idx=0)
        self.hist_verbes = nn.Linear(DIM, d)
        self.pos_hist = nn.Parameter(torch.zeros(1, H, d))
        self.roles_action = nn.Embedding(n_roles, 32, padding_idx=0)
        self.action = nn.Sequential(nn.Linear(TRAITS_ACTION + 64, d), nn.GELU(), nn.Linear(d, d))
        enc = nn.TransformerEncoderLayer(d, tetes, 4 * d, dropout=0.1, batch_first=True)
        self.encodeur = nn.TransformerEncoder(enc, couches)
        dec = nn.TransformerDecoderLayer(d, tetes, 4 * d, dropout=0.1, batch_first=True)
        self.decodeur = nn.TransformerDecoder(dec, couches)
        self.score = nn.Linear(d, 1)
        nn.init.normal_(self.pos_mots, std=0.02)
        nn.init.normal_(self.pos_hist, std=0.02)

    def forward(self, mots, mots_ids, etat, hist_roles, hist_verbes, actions, actions_roles, masque, justes=None):
        b = mots.shape[0]
        e = self.etat(etat).unsqueeze(1)                                                        # [B, 1, d]
        m = self.mots_vec(mots) + self.mots_tab(mots_ids) + self.pos_mots                        # [B, T, d]
        h = self.hist_roles(hist_roles) + self.hist_verbes(hist_verbes) + self.pos_hist          # [B, H, d]
        memoire = torch.cat([e, m, h], dim=1)
        vide = torch.cat([torch.zeros(b, 1, dtype=torch.bool, device=mots.device), mots_ids == 0, hist_roles == 0], dim=1)
        memoire = self.encodeur(memoire, src_key_padding_mask=vide)
        r = self.roles_action(actions_roles).flatten(2)                                           # [B, A, 64]
        a = self.action(torch.cat([actions, r], dim=2)) + memoire[:, :1, :]                      # [B, A, d]
        pad = masque == 0
        x = self.decodeur(a, memoire, tgt_key_padding_mask=pad, memory_key_padding_mask=vide)
        scores = self.score(x).squeeze(-1)
        return scores.masked_fill(pad, -1e9)


def perte_cases_justes(scores: torch.Tensor, justes: torch.Tensor) -> torch.Tensor:
    """Moins le log de la probabilité totale des cases justes (la perte « récompense » de `politique.py`) : avec une seule case juste,
    c'est l'entropie croisée ; avec plusieurs plus courts chemins, toutes les bonnes sorties comptent."""
    log_total = torch.logsumexp(scores, dim=1)
    log_justes = torch.logsumexp(scores.masked_fill(justes == 0, -1e9), dim=1)
    return (log_total - log_justes).mean()


@dataclass
class Marche:
    """Le déroulé d'une marche : les nœuds visités, les sorties prises, le nœud d'arrêt, et les log-probabilités des choix (renforcement)."""
    depart: int
    noeuds: list[int]
    sorties: list[Sortie]
    arret: int | None = None             # rien si la marche a été coupée à H pas sans « répondre ici »
    log_probs: list[torch.Tensor] = field(default_factory=list)
    coupee: bool = False


@dataclass
class Reponse:
    """Ce que le marcheur rend pour une question : les marches (une par entité), l'action finale (deux entités), le texte, et la raison
    s'il ne répond pas."""
    question: str
    entites: list[tuple[str, int | None]]
    marches: list[Marche]
    finale: str | None = None
    texte: str | None = None
    raison: str = ""
    log_probs: list[torch.Tensor] = field(default_factory=list)


class Marcheur:
    """Le marcheur : départ, marche par le réseau, arrêt, décision ; en lot pour la vitesse.

    Exemple : `m.repondre_lot([(question, contexte)])` → `[Reponse(texte="małgorzata braunek", …)]`.
    Ce qu'il fait : toutes les marches d'un lot avancent ensemble : à chaque pas, les états actifs sont encodés, passés au réseau en un
    lot, et chacun prend l'action choisie (la plus probable, ou tirée au sort avec `echantillonner`, dont on garde la log-probabilité
    pour REINFORCE) ; une marche s'arrête sur « répondre ici » ou au bout de H pas ; pour deux entités, le pas de décision suit.
    """

    def __init__(self, graphe: Graphe, encodeur: Encodeur, reseau: ReseauMarcheur, appareil: str = "cpu") -> None:
        self.g = graphe
        self.enc = encodeur
        self.reseau = reseau
        self.appareil = appareil

    def _choisir(self, exemples: list[Exemple], echantillonner: bool) -> tuple[list[int], list[torch.Tensor]]:
        choix: list[int] = []
        lps: list[torch.Tensor] = []
        for lot in lots(exemples, 256, self.appareil):
            scores = self.reseau(*lot[:8])
            logp = torch.log_softmax(scores, dim=1)
            if echantillonner:
                idx = torch.multinomial(logp.exp(), 1).squeeze(1)
            else:
                idx = logp.argmax(dim=1)
            choix += idx.tolist()
            lps += list(logp.gather(1, idx.unsqueeze(1)).squeeze(1))
        return choix, lps

    def repondre_lot(self, questions: list[tuple[str, list | None, list[tuple[str, int | None]]]], echantillonner: bool = False,
                     h: int = H) -> list[Reponse]:
        """`questions` : (question, contexte, entités déjà résolues) ; rend une `Reponse` par question, dans l'ordre."""
        reponses: list[Reponse] = []
        actifs: list[tuple[int, Etat, Marche]] = []
        for qi, (q, _, entites) in enumerate(questions):
            ids = [e for _, e in entites if e is not None][:2]
            r = Reponse(q, entites, [])
            reponses.append(r)
            if not ids or len(ids) != len(entites[:2]) or not entites:
                r.raison = "entité absente"
                continue
            n = len(ids)
            for k, e in enumerate(ids):
                marche = Marche(e, [e], [])
                r.marches.append(marche)
                actifs.append((qi, Etat(q, e, e, [], k=(k + 1) if n == 2 else 0, n_entites=n), marche))
        for pas in range(h + 1):
            if not actifs:
                break
            exemples = [self.enc.encoder(etat) for _, etat, _ in actifs]
            if pas == h:
                for ex in exemples:                       # au dernier pas, seule « répondre ici » reste ouverte
                    ex.masque[:K] = 0.0
            choix, lps = self._choisir(exemples, echantillonner)
            suivants = []
            for (qi, etat, marche), ex, c, lp in zip(actifs, exemples, choix, lps):
                marche.log_probs.append(lp)
                if c == K:
                    marche.arret = etat.courant
                    continue
                s = ex.sorties[c]
                marche.sorties.append(s)
                marche.noeuds.append(s.cible)
                etat.courant = s.cible
                etat.pas.append(s)
                suivants.append((qi, etat, marche))
            actifs = suivants
        # la décision pour les questions à deux entités
        decisions = []
        for qi, r in enumerate(reponses):
            if r.raison or not r.marches:
                continue
            for m in r.marches:
                r.log_probs += m.log_probs
            if len(r.marches) == 1:
                r.texte = self.g.texte(r.marches[0].arret) if r.marches[0].arret is not None else None
                if r.texte is None:
                    r.raison = "arrêt sans texte"
            else:
                fins = (r.marches[0].arret, r.marches[1].arret)
                decisions.append((qi, Etat(r.question, r.marches[0].depart, r.marches[0].depart, [], k=0, n_entites=2, decision=True, fins=fins)))
        if decisions:
            exemples = [self.enc.encoder(etat) for _, etat in decisions]
            choix, lps = self._choisir(exemples, echantillonner)
            for (qi, _), c, lp in zip(decisions, choix, lps):
                r = reponses[qi]
                r.log_probs.append(lp)
                r.finale = FINALES[c - K - 1]
                if r.finale in ("oui", "non"):
                    r.texte = "yes" if r.finale == "oui" else "no"
                else:
                    r.texte = PARENTHESE_FINALE.sub("", r.entites[int(r.finale[-1]) - 1][0])
        return reponses

    def lire(self, r: Reponse) -> str:
        """Une réponse en clair : « polish russian war —patient→agent(direct)→ xawery żuławski —enfant→mere(parent)→ małgorzata braunek ▪ »."""
        bouts = []
        for m in r.marches:
            s = self.g.texte(m.depart) or str(m.depart)
            for sortie, n in zip(m.sorties, m.noeuds[1:]):
                s += f" —{nom_de_sortie(self.g, sortie)}→ {self.g.texte(n) or self.g.base.render(n)}"
            s += " ▪" if m.arret is not None else " ✂"
            bouts.append(s)
        return " ‖ ".join(bouts) + (f" ⇒ {r.finale}" if r.finale else "") + f" ⇒ « {r.texte} »" + (f" ({r.raison})" if r.raison else "")


# ───────────────────────────── les questions de 2Wiki : buts, sous-buts, découpe ─────────────────────────────

def au_test(question: str) -> bool:
    """La coupe apprentissage / test, la même à chaque lancement : 20 % des questions par le crc32 de leur texte."""
    return zlib.crc32(question.encode()) % 5 == 0


def sous_buts(q: dict, entites: list[tuple[str, int | None]]) -> list[str | None]:
    """Pour une question à deux entités, ce que chaque marche doit atteindre, lu dans les preuves de 2Wiki (`evidences`, les triplets
    (sujet, relation, objet)) : on part du titre de l'entité et on suit les triplets de sujet en objet jusqu'au bout.
    Exemple : El Tonto → director → Charlie Day → date of birth → « February 9, 1976 » : le sous-but de l'entité 1 est cette date."""
    out: list[str | None] = []
    for texte, _ in entites[:2]:
        sujet = normaliser(PARENTHESE_FINALE.sub("", texte))
        but = None
        for _ in range(4):
            suivant = next((o for s, _, o in q.get("evidences", []) if normaliser(PARENTHESE_FINALE.sub("", s)) == sujet), None)
            if suivant is None:
                break
            but = suivant
            sujet = normaliser(PARENTHESE_FINALE.sub("", suivant))
        out.append(but)
    return out


def finale_attendue(q: dict, entites: list[tuple[str, int | None]]) -> str | None:
    """L'action finale juste d'une question à deux entités : « oui » / « non », ou l'entité dont le titre est la réponse."""
    a = q["answer"].strip().lower()
    if a in ("yes", "no"):
        return "oui" if a == "yes" else "non"
    for k, (texte, _) in enumerate(entites[:2]):
        t = PARENTHESE_FINALE.sub("", texte)
        if meme_reponse(t, q["answer"]) or meme_reponse(q["answer"], t):
            return f"entite_{k + 1}"
    return None


def exemples_de_demonstration(enc: Encodeur, question: str, demo: Demonstration, k: int, n_entites: int) -> list[Exemple]:
    """Les exemples d'imitation d'une démonstration : pour chaque état le long des chemins (jusqu'à 6), les bonnes sorties ; au but,
    « répondre ici »."""
    g = enc.g
    out: list[Exemple] = []
    vus: set[tuple[int, tuple[int, ...]]] = set()
    for chemin in demo.chemins:
        pas: list[Sortie] = []
        courant = demo.depart
        for n, i in chemin:
            cle = (n, tuple(id(s) for s in pas))
            if cle not in vus:
                vus.add(cle)
                out.append(enc.encoder(Etat(question, demo.depart, n, list(pas), k=k, n_entites=n_entites), justes=set(demo.bons[n])))
            s = g.sorties(n)[i]
            pas.append(s)
            courant = s.cible
        cle = (courant, tuple(id(s) for s in pas))
        if cle not in vus:
            vus.add(cle)
            out.append(enc.encoder(Etat(question, demo.depart, courant, list(pas), k=k, n_entites=n_entites), justes={K}))
    return out


def charger(chemin_base: Path, chemin_modele: Path | None = None, k: int = K):
    """La base, le graphe, les plongements (`<base>.plongements.npz`, calculés avant par `plongements.py`), l'encodeur, le réseau."""
    import takalaya
    base = takalaya.Takalaya.load(str(chemin_base))
    graphe = Graphe(base, k=k)
    pl = Plongements.charger(chemin_base.with_suffix(".plongements.npz"))
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    if chemin_modele is not None:
        sauve = torch.load(chemin_modele, map_location=appareil, weights_only=False)
        enc = Encodeur(graphe, pl, sauve["roles"])
        reseau = ReseauMarcheur(enc.n_roles, **sauve.get("forme", {})).to(appareil)
        reseau.load_state_dict(sauve["etat"])
    else:
        enc = Encodeur(graphe, pl)
        reseau = ReseauMarcheur(enc.n_roles).to(appareil)
    reseau.eval()
    return base, graphe, enc, Marcheur(graphe, enc, reseau, appareil)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--modele", type=Path, default=None)
    p.add_argument("--jeu", type=Path, default=None, help="dev.json : avec --borne, mesure la part des questions où un chemin existe")
    p.add_argument("--borne", action="store_true")
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    base, graphe, enc, marcheur = charger(args.base, args.modele)
    depart = Depart(base)
    if args.question:
        entites = depart.entites(args.question)
        print("entités :", entites)
        r = marcheur.repondre_lot([(args.question, None, entites)])[0]
        print(marcheur.lire(r))
        return
    if args.borne and args.jeu:
        from intellect.entrainer_marcheur import mesurer_borne, preparer
        questions = json.load(open(args.jeu, encoding="utf-8"))
        if args.limite:
            questions = questions[: args.limite]
        prepares = preparer(args.base, questions, Path(f"{args.jeu}.marcheur.demos.jsonl"))
        print(json.dumps(mesurer_borne(prepares), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
