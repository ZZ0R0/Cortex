#!/usr/bin/env python3
"""Le marcheur appris : le cortex qui apprend à parcourir takalaya, sans chemin écrit à la main (PLAN-INTELLECT §2.4, pièce 3, décision
du 25 octobre 2026 au soir ; le « monde 1 » complété le même soir : le réseau pointe une action parmi celles que takalaya offre, aucune
génération de requête).

    cd poc && ../.venv/bin/python intellect/marcheur.py --base data/takalaya/2wiki-marcheur.rkyv --modele data/jeux/2wiki/dev.json.marcheur.tout.pt "Who is the mother of the director of film Polish-Russian War (Film)?"

À quoi ça sert : `compose.py` répond aux questions de 2Wiki par un chemin écrit par nous (« director puis mother ») — il mesure ce que la
base contient, il ne démontre rien de la thèse. Ici, la seule partie écrite à la main est le départ (les entités de la question) et les
plongements ; tout le reste est appris : à chaque pas, le réseau regarde la question et le nœud courant, et choisit parmi **les sorties
que takalaya offre depuis ce nœud** — chaque lien de profil `courant →rôle→ cible`, chaque événement `verbe{rôle: courant, rôle': cible}`
où le nœud est partie — ou s'arrête (« répondre ici »). Les démonstrations ne viennent pas d'une règle : pour une question
d'entraînement dont la réponse est connue, une recherche en largeur sur la base donne le ou les plus courts chemins de l'entité à la
réponse, et chaque pas de ces chemins est un exemple.

Les morceaux :
1. `Graphe` : les sorties d'un nœud, le texte d'un nœud (`texte(n)` : le nom d'une notion, « 1904-04-08 » pour une quantité
   `date{valeur: 19040408}`), l'article principal d'un nœud. Deux façons d'offrir les sorties (`mode`) :
   - `plat` : les K = 64 sorties les plus comptées, toutes relations confondues (la première version) ;
   - `relations` : **le `matching` à deux niveaux** — le premier choix est une RELATION, un couple (verbe, rôle du nœud → rôle visé) pour
     les événements (`direct : patient → agent`, c'est `direct{patient: courant, agent: ?}`) ou un rôle pour les liens (`→ nationalite`),
     avec pour traits le plongement du verbe, le nombre de cibles, la somme des comptes ; le second choix est la CIBLE parmi celles de
     cette relation (K dans la relation). La coupure à K ne porte plus sur le nœud entier.
   Et, en option (`sauts`), deux actions de saut depuis le nœud courant : `closest` (les 8 notions au profil le plus semblable,
   `base.closests`) et `step` (les 8 nœuds les plus atteints par la propagation `step(Frontier.start(n), "diffuse")`, le §2.3), chacune avec
   son score en trait.
2. `Depart` : les entités de la question, déterministes : les titres du contexte de 2Wiki présents dans la question, résolus par le
   `Resolveur` de `mesures/couverture.py` ; ou, sans cette béquille, `intellect/depart.py` (`entites_de_la_question`) quand il existe.
3. `plus_courts_chemins` : la recherche en largeur de l'entité au but (≤ `H` pas) sur les mêmes sorties ; rend le graphe des plus courts
   chemins (à chaque nœud, les sorties qui mènent au but en restant au plus court) — la démonstration.
4. `Encodeur` + `ReseauMarcheur` + `Marcheur` : l'état (les mots de la question en plongements, le nœud de départ, le nœud courant,
   l'historique des rôles suivis, la relation en cours de choix) ; les actions avec leurs traits ; un réseau à pointeur qui score chaque
   action. Pour une question à deux entités, une marche par entité puis un pas de **décision** à quatre actions (`entite_1`, `entite_2`,
   `oui`, `non`) : ses traits sont, en mode `compose`, l'égalité des noms par `compose.meme_pays` (la première version) ; en mode
   `apprise`, rien de compose — le même id, un lien `alias` entre les deux nœuds d'arrêt (ou vers une même notion), les deux sont des
   quantités, le signe de la différence des valeurs, un côté vide, et les plongements des deux nœuds d'arrêt.

Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → départ `polish russian war` ; en mode `relations`, les
relations offertes : `→publication→` (1 cible), `→pays→` (2), `direct : patient → agent` (1)… ; la recherche en largeur trouve
`direct(patient→agent) → parent(enfant→mere)` en 2 pas vers `małgorzata braunek` ; le réseau apprend à choisir la relation, puis la cible,
deux fois, puis « répondre ici ».
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import time
import zlib
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
from torch import nn

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex.transition_v3 import premiers_proches  # noqa: E402
from ingestion.dates import analyser_date_texte, valeur_de_date  # noqa: E402
from intellect.compose import (TITRES_DE_PERSONNE, meme_lieu, meme_pays, meme_personne, meme_reponse, normaliser_nom,  # noqa: E402
                               pays_canonique)  # (la reconnaissance des réponses et la décision « compose »)
from intellect.plongements import Plongements  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402

K = 64            # cibles gardées : par nœud (mode plat), par relation (mode relations)
R_MAX = 64        # relations gardées par nœud (mode relations)
SAUTS_MAX = 8     # cibles par action de saut (closest, step)
OCCURRENCES_MAX = 4000   # événements lus par nœud au plus (un hub comme « film » en a 40 000 : ses événements ne sont jamais le bon chemin)
NOEUDS_MAX = 2000        # nœuds développés au plus par recherche en largeur (le coût est dans la construction des sorties, pas dans les arcs)
H = 4             # pas au plus par marche
DIM = 128         # la dimension des plongements de notions
MOTS_MAX = 32     # mots de la question encodés
SEAUX_MOTS = 8192  # table apprise des mots de la question, par hachage
GENRES = ["lien", "evenement", "closest", "step", "relation", "repondre_ici", "entite_1", "entite_2", "oui", "non"]
SAUTS = ("closest", "step")
FINALES = ["entite_1", "entite_2", "oui", "non"]       # les actions du pas de décision (deux entités)
CASES_SORTIES = max(K + 2 * SAUTS_MAX, R_MAX + 2)      # les cases des sorties (ou des relations, sauts compris)
CASE_REPONDRE = CASES_SORTIES                          # la case « répondre ici »
ACTIONS_MAX = CASES_SORTIES + 1 + len(FINALES)
VOISINAGE_DIM = 160       # les traits de voisinage d'une cible : les rôles de ses liens sortants (80 cases) et ses rôles dans ses événements (80)
# les rôles qui portent un fait écrit par une règle (dates, lieux, parenté, alias) ; un lien de profil d'un autre rôle (`→agent→ age`,
# `→possession→ father`, `→patient→ direct` : la grammaire de l'extracteur, vers un verbe ou un nom commun) est « générique » — il est
# offert au marcheur mais marqué, pour qu'il apprenne à s'en méfier (c'est par ces liens qu'il répondait « film school » ou « paris »)
ROLES_FAITS = {"naissance", "mort", "publication", "lieu_naissance", "lieu_mort", "nationalite", "pays", "alias", "dans", "enfant", "pere",
               "mere", "parent", "epoux", "membre", "valeur", "moment"}
TRAITS_ACTION = 2 * DIM + 6 + len(GENRES) + VOISINAGE_DIM + 2 + 7      # … + voisinage + générique + via un alias + les 7 traits de fin (décision, rang, score)
TRAITS_ETAT = 2 * DIM + 8
TRAITS_CANDIDAT = 10      # les traits d'un chemin complet pour le vérificateur : logp, pas, génériques, alias, provenance, date, composé, rang, longueur du faisceau, logp relatif
HIST = H + 1                                          # l'historique, plus une case : la relation en cours de choix
PARENTHESE_FINALE = re.compile(r"\s*\([^)]*\)\s*$")

# le profil : où passe le temps — dans les appels à takalaya (les sorties d'un nœud, hors cache), dans l'encodage Python des états (y compris
# ces appels), dans le calcul sur la carte (le réseau, avec la synchronisation du choix) ; `questions` : le nombre de questions parcourues
PROFIL: dict[str, float] = {"takalaya_s": 0.0, "encodage_s": 0.0, "carte_s": 0.0, "questions": 0}


def profil_remettre() -> None:
    for k in PROFIL:
        PROFIL[k] = 0 if k == "questions" else 0.0


def profil_par_question() -> dict[str, float]:
    """Le temps par question, en millisecondes : takalaya (dans l'encodage), encodage Python hors takalaya, carte."""
    n = max(1, PROFIL["questions"])
    return {"takalaya_ms": round(1000 * PROFIL["takalaya_s"] / n, 2), "encodage_python_ms": round(1000 * (PROFIL["encodage_s"] - PROFIL["takalaya_s"]) / n, 2),
            "carte_ms": round(1000 * PROFIL["carte_s"] / n, 2), "questions": PROFIL["questions"]}


# ───────────────────────────── 1. le graphe : les sorties d'un nœud ─────────────────────────────

@dataclass(frozen=True)
class Sortie:
    """Une action « aller à `cible` par `role` » offerte par takalaya depuis un nœud.

    Exemple (lien) : depuis `xawery żuławski`, `Sortie(cible=date{valeur: 19711222}, genre="lien", role=naissance, role_source=None,
    verbe=None, compte=1, evenement=None)`. Exemple (événement) : depuis `polish russian war`, l'événement `direct{agent: xawery żuławski,
    patient: polish russian war}` donne `Sortie(cible=xawery żuławski, genre="evenement", role=agent, role_source=patient, verbe=direct,
    compte=1, evenement=<id>)`. Exemple (saut) : `Sortie(cible=henry, genre="closest", role=0, …, score=4.9)`.
    """
    cible: int
    genre: str                 # « lien », « evenement », « closest », « step »
    role: int                  # le rôle du lien, ou le rôle de la cible dans l'événement (0 pour un saut)
    role_source: int | None    # le rôle du nœud courant dans l'événement (rien pour un lien ou un saut)
    verbe: int | None          # la tête de l'événement (rien pour un lien ou un saut)
    compte: int
    evenement: int | None
    provenance: tuple[int, ...] = ()
    score: float = 0.0         # le score d'un saut (closests, step)
    generique: bool = False    # un lien de profil d'un rôle grammatical (hors ROLES_FAITS) : offert, mais marqué
    via_alias: int | None = None   # la sortie part d'un alias du nœud courant (une autre graphie de la même entité), pas du nœud lui-même

    @property
    def cle_relation(self) -> tuple:
        return (self.genre, self.verbe, self.role_source, self.role)


@dataclass
class Relation:
    """Un `matching` à trou : `direct{patient: courant, agent: ?}` → (genre « evenement », verbe `direct`, rôle source `patient`, rôle `agent`)
    et ses cibles (les `?`), les plus comptées d'abord ; pour un lien, (« lien », rien, rien, rôle) ; pour un saut, (« closest », …)."""
    genre: str
    verbe: int | None
    role_source: int | None
    role: int
    cibles: list[Sortie]
    total: int


class Graphe:
    """Takalaya vu comme un graphe de sorties, avec un cache par nœud.

    À quoi ça sert : le marcheur et la recherche en largeur voient le même ensemble d'actions, sans aucune règle : tout ce que la base
    offre depuis un nœud.
    Exemple : `Graphe(base).sorties(base.id("polish russian war"))` → 8 sorties (7 liens par rôle, l'autre partie de l'événement `direct`) ;
    `Graphe(base, mode="relations").relations(n)` → 6 relations (`→publication→`, `→pays→` à 2 cibles, …, `direct : patient → agent`).
    Ce qu'il fait : `links_typed(n)` donne les liens avec leur rôle (un lien à compte 0 — `replace` à 0 — n'est pas une sortie : la façade
    garde les comptes nuls visibles, D15) ; `occurrences_all(n)` puis `parts(e)` pour les événements (un événement à `compound_count` 0 n'est
    pas une sortie) ; deux sorties de même (genre, rôle, rôle source, verbe, cible) s'additionnent. Les rôles : `roles()`.
    """

    def __init__(self, base, k: int = K, mode: str = "plat", sauts: bool = False, r_max: int = R_MAX, alias_gratuit: bool = True) -> None:
        self.base = base
        self.k = k
        self.mode = mode
        self.sauts = sauts
        self.r_max = r_max
        self.alias_gratuit = alias_gratuit   # les sorties des alias d'un nœud offertes avec les siennes : changer de graphie ne coûte pas un pas
        self.id_date = base.id("date")
        self.role_valeur = base.vocabulary_id("valeur")
        self.role_alias = base.vocabulary_id("alias")
        self.ids_roles = sorted(base.roles())
        self.nom_du_role = {r: base.name(r) or str(r) for r in self.ids_roles}
        self.noms_roles = sorted(self.nom_du_role.values())
        self.roles = {n: r for r, n in self.nom_du_role.items()}
        self._directes: dict[int, list[Sortie]] = {}
        self._sauts: dict[int, list[Sortie]] = {}
        self._relations: dict[int, list[Relation]] = {}
        self._sorties: dict[int, list[Sortie]] = {}
        self._position: dict[int, list[tuple[int, int]]] = {}
        self._texte: dict[int, str | None] = {}
        self._doc: dict[int, int | None] = {}
        self._alias: dict[int, set[int]] = {}

    def oublier(self, noeud: int) -> None:
        """Vide le cache d'un nœud (après une modification de la base en mémoire : le test d'éditabilité), et celui de ses alias (leurs
        sorties reprennent les siennes)."""
        voisins = [noeud] + (sorted(self._alias.get(noeud, ())) if self.alias_gratuit else [])
        for n in voisins:
            for cache in (self._directes, self._sauts, self._relations, self._sorties, self._position, self._texte, self._doc, self._alias):
                cache.pop(n, None)

    def toutes_les_sorties(self, noeud: int) -> list[Sortie]:
        """Toutes les sorties directes d'un nœud (liens et événements), les plus comptées d'abord, sans coupure ni saut."""
        s = self._directes.get(noeud)
        if s is not None:
            return s
        t0 = time.perf_counter()
        b = self.base
        fusion: dict[tuple, list] = {}
        for r, cible, compte in b.links_typed(noeud):
            if compte <= 0 or cible == noeud:
                continue
            d = fusion.setdefault(("lien", r, None, None, cible), [0, None, set()])
            d[0] += compte
        for ev in b.occurrences_all(noeud)[:OCCURRENCES_MAX]:
            compte = b.compound_count(ev) or 0
            if compte <= 0:
                continue                                       # un événement mis à 0 (`set_compound_count`) ne pèse plus rien
            parties = b.parts(ev)
            tete = b.head(ev)
            roles_du_noeud = [r for r, p in parties if p == noeud]
            if not roles_du_noeud:
                continue                                       # le nœud n'est que la tête (le verbe) : pas une partie, pas une sortie
            prov = tuple(b.provenance(ev))
            for r_source in roles_du_noeud:
                for r, p in parties:
                    if p == noeud:
                        continue
                    d = fusion.setdefault(("evenement", r, r_source, tete, p), [0, ev, set()])
                    d[0] += compte
                    d[2].update(prov)
        s = [Sortie(cible=cle[4], genre=cle[0], role=cle[1], role_source=cle[2], verbe=cle[3], compte=d[0], evenement=d[1],
                    provenance=tuple(sorted(d[2])), generique=(cle[0] == "lien" and self.nom_du_role.get(cle[1], "") not in ROLES_FAITS))
             for cle, d in fusion.items()]
        if self.alias_gratuit:
            # « king edward iv of england » et « edward iv » sont la même entité : ce que l'une offre, l'autre l'offre aussi, marqué `via_alias`
            # (le lien `alias` lui-même n'est pas repris : il ne mène qu'à une autre graphie). Une sortie déjà offerte par le nœud ne se double pas.
            deja = {(x.genre, x.role, x.role_source, x.verbe, x.cible) for x in s}
            for a in sorted(self.alias(noeud)):
                for x in self._sorties_propres(a):
                    cle_x = (x.genre, x.role, x.role_source, x.verbe, x.cible)
                    if x.cible == noeud or cle_x in deja or (x.genre == "lien" and x.role == self.role_alias):
                        continue
                    deja.add(cle_x)
                    s.append(Sortie(x.cible, x.genre, x.role, x.role_source, x.verbe, x.compte, x.evenement, x.provenance, x.score, x.generique, a))
        s.sort(key=lambda x: (-x.compte, x.genre, x.cible))
        self._directes[noeud] = s
        PROFIL["takalaya_s"] += time.perf_counter() - t0
        return s

    def _sorties_propres(self, noeud: int) -> list[Sortie]:
        """Les sorties d'un nœud sans celles de ses alias (ce qui part de lui seul) : le calcul de `toutes_les_sorties` sans l'étape alias."""
        garde = self.alias_gratuit
        cache = self._directes.pop(noeud, None)
        self.alias_gratuit = False
        try:
            s = self.toutes_les_sorties(noeud)
        finally:
            self.alias_gratuit = garde
            self._directes.pop(noeud, None)
            if cache is not None:
                self._directes[noeud] = cache
        return s

    def sorties_de_saut(self, noeud: int) -> list[Sortie]:
        """Les actions « sauter à » : `closests(n)` (≤ 8, le score de similarité des profils) et la propagation `step(…, "diffuse")`
        (≤ 8 nœuds, leur score), hors du nœud lui-même et des composés."""
        s = self._sauts.get(noeud)
        if s is not None:
            return s
        import takalaya
        t0 = time.perf_counter()
        b = self.base
        s = []
        if not b.is_compound(noeud):
            for cible, score in premiers_proches(b, noeud, SAUTS_MAX * 2):
                if cible != noeud and not b.is_compound(cible):
                    s.append(Sortie(cible, "closest", 0, None, None, 1, None, (), float(score)))
                if sum(1 for x in s if x.genre == "closest") >= SAUTS_MAX:
                    break
            try:
                frontiere = b.step(takalaya.Frontier.start(noeud), "diffuse", width=SAUTS_MAX, max_depth=2, threshold=0.0)
                partiels = sorted(frontiere.partials(), key=lambda p: -p[2])
            except Exception:
                partiels = []
            for cible, _, score, _ in partiels[:SAUTS_MAX]:
                if cible != noeud:
                    s.append(Sortie(cible, "step", 0, None, None, 1, None, (), float(score)))
        self._sauts[noeud] = s
        PROFIL["takalaya_s"] += time.perf_counter() - t0
        return s

    def relations(self, noeud: int) -> list[Relation]:
        """Les relations offertes à un nœud (mode `relations`) : les sorties directes groupées par (genre, verbe, rôle source, rôle), les
        cibles de chacune coupées à K, les relations triées par somme des comptes et coupées à `r_max` ; puis les sauts, s'ils sont
        activés, comme deux relations de plus."""
        r = self._relations.get(noeud)
        if r is not None:
            return r
        groupes: dict[tuple, list[Sortie]] = {}
        for s in self.toutes_les_sorties(noeud):
            groupes.setdefault(s.cle_relation, []).append(s)
        rels = [Relation(c[0], c[1], c[2], c[3], cibles[: self.k], sum(x.compte for x in cibles)) for c, cibles in groupes.items()]
        rels.sort(key=lambda x: (-x.total, -len(x.cibles), x.genre, x.role))
        if len(rels) > self.r_max:
            # la coupure à `r_max` garde d'abord les liens de fait (rôles de ROLES_FAITS), puis les événements, puis les liens génériques ;
            # l'ordre des relations gardées reste celui des comptes. Sans cette priorité, `david lynch` (68 relations) perdait
            # `→lieu_naissance→ missoula montana` (compte 1) derrière 64 relations plus comptées, presque toutes `→agent→ verbe`.
            def priorite(r: Relation) -> int:
                if r.genre == "lien":
                    return 0 if self.nom_du_role.get(r.role, "") in ROLES_FAITS else 2
                return 1
            gardees = set(sorted(range(len(rels)), key=lambda i: (priorite(rels[i]), i))[: self.r_max])
            rels = [r for i, r in enumerate(rels) if i in gardees]
        if self.sauts:
            for genre in SAUTS:
                cibles = [s for s in self.sorties_de_saut(noeud) if s.genre == genre]
                if cibles:
                    rels.append(Relation(genre, None, None, 0, cibles, len(cibles)))
        self._relations[noeud] = rels
        return rels

    def sorties_directes(self, noeud: int) -> list[Sortie]:
        """Les sorties directes offertes dans le mode courant, à plat : mode `plat` → les K plus comptées ; mode `relations` → les cibles
        de chaque relation gardée, relation par relation (c'est l'ensemble que la recherche en largeur parcourt)."""
        if self.mode == "plat":
            return self.toutes_les_sorties(noeud)[: self.k]
        return [s for r in self.relations(noeud) if r.genre not in SAUTS for s in r.cibles]

    def sorties(self, noeud: int) -> list[Sortie]:
        """Toutes les actions « aller à » du nœud dans le mode courant : les directes, puis les sauts (si activés). Les indices dans cette
        liste sont ceux des démonstrations ; `position(n, i)` les traduit en (relation, cible)."""
        s = self._sorties.get(noeud)
        if s is None:
            s = list(self.sorties_directes(noeud)) + (list(self.sorties_de_saut(noeud)) if self.sauts else [])
            self._sorties[noeud] = s
        return s

    def position(self, noeud: int, indice: int) -> tuple[int, int]:
        """L'indice d'une sortie dans `sorties(n)` → (indice de sa relation dans `relations(n)`, indice de la cible dans la relation)."""
        p = self._position.get(noeud)
        if p is None:
            p = []
            for ri, r in enumerate(self.relations(noeud)):
                p += [(ri, ci) for ci in range(len(r.cibles))]
            self._position[noeud] = p
        return p[indice]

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
        t0 = time.perf_counter()
        c: Counter = Counter()
        for ev in self.base.occurrences_all(noeud)[:200]:
            c.update(self.base.provenance(ev))
        d = c.most_common(1)[0][0] if c else None
        self._doc[noeud] = d
        PROFIL["takalaya_s"] += time.perf_counter() - t0
        return d

    def alias(self, noeud: int) -> set[int]:
        """Les notions reliées à `noeud` par un lien `alias`, dans un sens ou dans l'autre (« ireland →alias→ irish » : les deux sont la
        même entité ; un alias ne coûte pas un pas). En cache : `sources_all` d'un hub a des milliers d'entrées."""
        a = self._alias.get(noeud)
        if a is not None:
            return a
        t0 = time.perf_counter()
        a = set()
        if self.role_alias is not None and not self.base.is_compound(noeud):
            a = {c for r, c, k in self.base.links_typed(noeud) if r == self.role_alias and k > 0}
            a.update(s for s, k in self.base.sources_all(noeud) if k > 0 and self.base.weight(s, self.role_alias, noeud))
            a.discard(noeud)
        self._alias[noeud] = a
        PROFIL["takalaya_s"] += time.perf_counter() - t0
        return a

    def textes(self, noeud: int) -> list[str]:
        """Le texte du nœud et ceux de ses alias : ce que le marcheur « dit » en s'arrêtant là (« ireland », « irish »)."""
        out = [t for t in [self.texte(noeud)] if t]
        out += [t for t in (self.texte(a) for a in sorted(self.alias(noeud))) if t]
        return out


# ───────────────────────────── 2. le départ : les entités de la question ─────────────────────────────

class Depart:
    """Les entités de départ d'une question de 2Wiki, déterministes.

    À quoi ça sert : c'est la seule partie non apprise du marcheur avec les plongements (§2.4). Deux façons (`mode`) : `titres` — les
    questions de 2Wiki sont engendrées sur des entités dont les articles sont le contexte, on cherche les titres du contexte dans le
    texte de la question (la béquille, pour la comparaison) ; `question` — `intellect/depart.py::entites_de_la_question(question, base,
    resolveur)` trouve les entités dans la question seule (la mesure honnête).
    Exemple : « Which film came out first, Blind Shaft or The Mask Of Fu Manchu? » avec les titres « Blind Shaft », « The Mask of Fu
    Manchu », « Charles Brabin »… → `[("Blind Shaft", 639), ("The Mask of Fu Manchu", 481)]`, dans l'ordre de la question.
    Ce qu'elle fait (`titres`) : chaque titre (avec et sans sa parenthèse finale) est cherché en minuscules dans la question, entre deux
    frontières de mot (sinon le titre « LE » se trouvait dans « released » et « Movie (disambiguation) » dans « movies ») ; les plus
    longs d'abord, sans recouvrement ; chaque titre trouvé est résolu en notion par `Resolveur.resoudre`. Sans contexte (une question posée
    à la main), repli : les suites de mots en casse de titre.
    """

    def __init__(self, base, mode: str = "titres") -> None:
        from mesures.couverture import Resolveur
        self.base = base
        self.mode = mode
        self.resolveur = Resolveur(base, souple=False)
        self.module = None
        if mode == "question":
            import importlib
            self.module = importlib.import_module("intellect.depart")

    @staticmethod
    def titres_dans(question: str, titres: list[str]) -> list[str]:
        ql = re.sub(r"\s+", " ", question).lower()
        trouves: list[tuple[int, int, str]] = []
        for t in titres:
            for forme in {t.lower(), PARENTHESE_FINALE.sub("", t.lower())}:
                if len(forme) < 2:
                    continue
                # entre deux frontières de mot : le titre « LE » n'est pas dans « released », ni « Movie » dans « movies »
                for m in re.finditer(r"(?<!\w)" + re.escape(forme) + r"(?!\w)", ql):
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
        if self.module is not None:
            return [(t, e) for t, e in self.module.entites_de_la_question(question, self.base, self.resolveur)]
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
    inconnus), un pays par son nom canonique, le reste par le texte normalisé (« del norte colorado » vaut pour « Colorado »). C'est le côté
    des étiquettes (la réponse connue), pas la politique.

    Exemple : `But(graphe, "April 17, 1882")(date{valeur: 18820417})` → vrai ; `But(graphe, "United States")(american)` → vrai ;
    `But(graphe, "Alain Robbe-Grillet")(alain robbe grillet)` → vrai (le tiret vaut une espace : la base écrit les noms sans tiret).
    Trois niveaux (`niveau`), du plus sûr au plus large :
    - `exact` : le nom normalisé égal (avec ou sans tiret), la date par sa valeur, le pays par son nom canonique ;
    - `defaut` : `exact`, plus un nom qui finit par l'attendu (« del norte colorado » pour « Colorado ») — le comportement d'avant ;
    - `large` : `defaut`, plus un lieu sans ses englobants (`compose.meme_lieu` : « béziers hérault » pour « Béziers »), une personne sans
      ses titres (`compose.meme_personne`), et un nom qui COMMENCE par l'attendu (« davao city » pour « Davao », « tisch school arts » pour
      « Tisch », « forest lawn memorial park cemetery » pour « Forest Lawn Memorial Park » : 2Wiki abrège l'objet que l'article écrit en
      entier). Le large ramasse aussi des coïncidences (« ricky davao ») : `demo_guidee` ne s'en sert que si l'exact ne trouve rien d'aussi court.
    Les alias d'un nœud comptent comme lui (sauf pour une date).
    """

    def __init__(self, graphe: Graphe, attendu: str, niveau: str = "defaut") -> None:
        self.g = graphe
        self.attendu = attendu
        self.niveau = niveau
        d = analyser_date_texte(attendu)
        self.date = valeur_de_date(d) if d else None       # « 18820417 », « 18820000 »
        self.pays = pays_canonique(attendu)
        self.norme = normaliser(attendu)
        self.norme_nom = normaliser_nom(attendu)           # « alain robbe grillet » (le tiret en espace), `normaliser` donne « alain robbegrillet »
        self.cache: dict[int, bool] = {}
        self.cache_direct: dict[int, bool] = {}

    def __call__(self, noeud: int) -> bool:
        r = self.cache.get(noeud)
        if r is None:
            r = self.direct(noeud) or (self.date is None and any(self.direct(a) for a in self.g.alias(noeud)))
            self.cache[noeud] = r
        return r

    def direct(self, noeud: int) -> bool:
        """Le nœud lui-même est l'attendu (sans passer par ses alias) : c'est ce qui départage deux nœuds d'arrivée d'un bond."""
        r = self.cache_direct.get(noeud)
        if r is None:
            r = self._juste(noeud)
            self.cache_direct[noeud] = r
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
        n, nn = normaliser(nom), normaliser_nom(nom)
        if n == self.norme or (nn == self.norme_nom and nn):
            return True
        if self.niveau == "exact":
            return False
        if len(self.norme) >= 4 and n.endswith(" " + self.norme):
            return True
        if self.niveau != "large":
            return False
        return (meme_lieu(nom, self.attendu) or meme_personne(nom, self.attendu)
                or (len(self.norme_nom) >= 4 and nn.startswith(self.norme_nom + " ")))


@dataclass
class Demonstration:
    """Le graphe des plus courts chemins d'un départ à un but.

    `longueur` : le nombre de pas ; `bons` : pour chaque nœud traversé, les indices (dans `sorties(n)`) des sorties qui restent sur un
    plus court chemin ; `buts` : les nœuds d'arrivée ; `chemins` : quelques chemins complets, chacun une liste de (nœud, indice de
    sortie) ; `developpes` : le nombre d'arcs parcourus ; `par_saut` : vrai si le chemin emploie une action de saut.
    """
    depart: int
    longueur: int
    bons: dict[int, list[int]]
    buts: set[int]
    chemins: list[list[tuple[int, int]]]
    developpes: int = 0
    par_saut: bool = False

    def roles(self, graphe: Graphe, toutes: bool = False) -> str:
        """Le premier chemin en noms de rôles : « patient→agent(direct) · enfant→mere(parent) »."""
        sorties = graphe.toutes_les_sorties if toutes else graphe.sorties
        return " · ".join(nom_de_sortie(graphe, sorties(n)[i]) for n, i in self.chemins[0]) if self.chemins else ""


def nom_de_sortie(graphe: Graphe, s: Sortie) -> str:
    nr = graphe.nom_du_role
    if s.genre in SAUTS:
        return f"~{s.genre}~"
    prefixe = "≈" if s.via_alias is not None else ""          # ≈ : la sortie vient d'un alias du nœud (une autre graphie)
    if s.genre == "lien":
        return f"{prefixe}→{nr.get(s.role, s.role)}→"
    return f"{prefixe}{nr.get(s.role_source, s.role_source)}→{nr.get(s.role, s.role)}({graphe.base.name(s.verbe)})"


def nom_de_relation(graphe: Graphe, r: Relation) -> str:
    nr = graphe.nom_du_role
    if r.genre in SAUTS:
        return f"~{r.genre}~"
    if r.genre == "lien":
        return f"→{nr.get(r.role, r.role)}→"
    return f"{graphe.base.name(r.verbe)} : {nr.get(r.role_source, r.role_source)} → {nr.get(r.role, r.role)}"


def plus_courts_chemins(graphe: Graphe, depart: int, but, h: int = H, budget: int = 400000, toutes: bool = False,
                        chemins_max: int = 6, sorties_fn=None) -> Demonstration | None:
    """La recherche en largeur de `depart` vers un nœud où `but(n)` est vrai, en au plus `h` pas, sur les sorties du graphe.

    À quoi ça sert : la démonstration du marcheur vient de la base, pas d'une règle : pour une question dont la réponse est connue, les
    plus courts chemins de l'entité à la réponse disent quelles sorties il fallait prendre.
    Exemple : départ `polish russian war`, but « Małgorzata Braunek » → `Demonstration(longueur=2, bons={271: [6], 57: [0]}, …)` : à
    `polish russian war` la sortie n° 6 (`patient→agent(direct)`), à `xawery żuławski` la sortie n° 0 (`enfant→mere(parent)`).
    Ce qu'elle fait : couche par couche, en gardant pour chaque nœud ses prédécesseurs (nœud, indice de sortie) de la couche
    précédente ; dès qu'une couche contient un but, on remonte depuis tous les buts de cette couche pour marquer les bonnes sorties ;
    `budget` borne le nombre d'arcs parcourus (un hub comme « film » a des milliers de sorties). `toutes` : toutes les sorties directes au
    lieu des K premières (pour mesurer ce que la coupure à K fait perdre) ; `sorties_fn` : une autre liste de sorties (les directes seules,
    ou avec les sauts). Rend rien si aucun but n'est à portée.
    """
    sorties = sorties_fn or (graphe.toutes_les_sorties if toutes else graphe.sorties)
    if but(depart):
        return Demonstration(depart, 0, {}, {depart}, [[]], 1)
    preds: dict[int, list[tuple[int, int]]] = {depart: []}
    cible_de: dict[tuple[int, int], int] = {}
    couche = [depart]
    developpes = 0
    noeuds_developpes = 0
    for profondeur in range(1, h + 1):
        suivante: list[int] = []
        nouveaux: set[int] = set()
        trouves: set[int] = set()
        for n in couche:
            noeuds_developpes += 1
            if noeuds_developpes > NOEUDS_MAX:
                return None                                 # trop de nœuds à construire (sur la grande base, chacun coûte des appels takalaya)
            s_n = sorties(n)
            developpes += 1 + len(s_n)                     # le budget compte les arcs parcourus (un hub en a des milliers)
            if developpes > budget:
                return None
            for i, s in enumerate(s_n):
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
            par_saut = any(sorties(n)[i].genre in SAUTS for n, v in bons.items() for i in v)
            return Demonstration(depart, profondeur, {n: sorted(v) for n, v in bons.items()}, trouves, chemins, developpes, par_saut)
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
    """Où en est une marche : la question, le nœud de départ, le nœud courant, les pas faits ; la relation en cours de choix (mode
    `relations`, second niveau) ; ou le pas de décision (deux entités).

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
    relation: Relation | None = None


@dataclass
class Exemple:
    """Un état encodé en tableaux, ses actions, et les cases justes (pour l'imitation : les sorties qui restent sur un plus court chemin,
    ou « répondre ici » au but, ou la bonne action finale)."""
    mots: np.ndarray            # [MOTS_MAX, DIM]
    mots_ids: np.ndarray        # [MOTS_MAX] hachés dans SEAUX_MOTS (0 = vide)
    etat: np.ndarray            # [TRAITS_ETAT]
    hist_roles: np.ndarray      # [HIST] indices de rôle (0 = vide) ; la dernière case : la relation en cours
    hist_verbes: np.ndarray     # [HIST, DIM] (float16 : la mémoire — 80 000 exemples × 95 Ko en float32 feraient 8 Go)
    actions: np.ndarray         # [ACTIONS_MAX, TRAITS_ACTION] (float16)
    actions_roles: np.ndarray   # [ACTIONS_MAX, 2] indices (rôle, rôle source)
    masque: np.ndarray          # [ACTIONS_MAX]
    justes: np.ndarray          # [ACTIONS_MAX]
    sorties: list               # les sorties (ou les relations) réelles derrière les cases 0..len-1


class Encodeur:
    """De l'état aux tableaux : les plongements de la base pour les notions, des indices pour les rôles, les traits des actions.

    Exemple (mode plat) : à `polish russian war` (pas 0), 8 sorties + « répondre ici » → `actions[0:8]` et `actions[CASE_REPONDRE]`
    remplies ; la sortie `patient→agent(direct)` a pour traits le vecteur de `xawery żuławski`, le vecteur de `direct`, log(1+1), est_date 0,
    provenance = l'article de départ 1. Mode relations, premier niveau : une case par relation, traits = moyenne des vecteurs des cibles,
    vecteur du verbe, log(1+somme des comptes), log(1+nombre de cibles) ; second niveau : les cibles de la relation choisie.
    """

    def __init__(self, graphe: Graphe, plongements: Plongements, noms_roles: list[str] | None = None, decision: str = "compose") -> None:
        self.g = graphe
        self.pl = plongements
        self.decision = decision                       # « compose » (meme_pays) ou « apprise » (alias, même id, plongements)
        self.noms_roles = noms_roles or graphe.noms_roles
        self.indice_role = {graphe.roles[n]: i + 1 for i, n in enumerate(self.noms_roles) if graphe.roles.get(n) is not None}
        self._mots: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self._voisinage: dict[int, np.ndarray] = {}
        self._blocs: dict[tuple, tuple[np.ndarray, np.ndarray, list]] = {}   # (genre, nœud[, relation]) → (actions compactes, rôles, provenances)

    def oublier(self, noeud: int) -> None:
        """Vide ce que le cache sait d'un nœud (après une modification de la base : l'éditabilité) : ses blocs d'actions et son voisinage,
        et les blocs de ses alias (leurs sorties reprennent les siennes)."""
        voisins = {noeud} | (set(self.g._alias.get(noeud, ())) if self.g.alias_gratuit else set())
        for n in voisins:
            self._voisinage.pop(n, None)
        for cle in [c for c in self._blocs if c[1] in voisins]:
            del self._blocs[cle]

    def _bloc_sorties(self, cle: tuple, sorties: list[Sortie], doc_courant) -> tuple[np.ndarray, np.ndarray, list]:
        """Le bloc d'actions d'une liste de sorties, calculé une fois par nœud et gardé en cache : les traits de chaque sortie sauf la
        colonne « la provenance est l'article de départ » (elle dépend du départ : remplie à chaque état). Construit par empilement numpy,
        pas action par action.

        À quoi ça sert : l'encodage Python prenait 158 ms par question avec le faisceau — le même nœud ré-encodé à chaque chemin, chaque
        question, chaque époque de validation. Exemple : `_bloc_sorties(("cib", n, 3), relation.cibles, doc(n))` → (A[len, TRAITS_ACTION],
        R[len, 2], [provenances]).
        """
        bloc = self._blocs.get(cle)
        if bloc is not None and len(bloc[0]) == len(sorties):      # un bloc périmé (la base a changé sous le cache) est refait
            return bloc
        g = self.g
        n = len(sorties)
        A = np.zeros((n, TRAITS_ACTION), np.float32)
        R = np.zeros((n, 2), np.int64)
        if n:
            A[:, :DIM] = np.stack([self.vecteur(s.cible) for s in sorties])
            A[:, DIM:2 * DIM] = np.stack([self.vecteur(s.verbe) for s in sorties])
            A[:, 2 * DIM] = np.log1p([s.compte for s in sorties])
            A[:, 2 * DIM + 1] = [float(g.est_date(s.cible)) for s in sorties]
            A[:, 2 * DIM + 2] = [float(g.base.is_compound(s.cible)) for s in sorties]
            A[:, 2 * DIM + 3] = [float(doc_courant is not None and doc_courant in s.provenance) for s in sorties]
            A[:, 2 * DIM + 5] = np.arange(n) / K
            A[np.arange(n), 2 * DIM + 6 + np.array([GENRES.index(s.genre) for s in sorties])] = 1.0
            debut = 2 * DIM + 6 + len(GENRES)
            A[:, debut:debut + VOISINAGE_DIM] = np.stack([self.voisinage(s.cible) for s in sorties])
            A[:, debut + VOISINAGE_DIM] = [float(s.generique) for s in sorties]
            A[:, debut + VOISINAGE_DIM + 1] = [float(s.via_alias is not None) for s in sorties]
            A[:, -1] = [s.score / 10.0 for s in sorties]
            R[:, 0] = [self.indice_role.get(s.role, 0) for s in sorties]
            R[:, 1] = [self.indice_role.get(s.role_source, 0) if s.role_source is not None else 0 for s in sorties]
        bloc = (A, R, [s.provenance for s in sorties])
        self._blocs[cle] = bloc
        return bloc

    def _bloc_relations(self, noeud: int, rels: list[Relation]) -> tuple[np.ndarray, np.ndarray, list]:
        """Le bloc du premier niveau (une ligne par relation), en cache par nœud : rien n'y dépend de l'état."""
        cle = ("rel", noeud)
        bloc = self._blocs.get(cle)
        if bloc is not None and len(bloc[0]) == len(rels):
            return bloc
        g = self.g
        n = len(rels)
        A = np.zeros((n, TRAITS_ACTION), np.float32)
        R = np.zeros((n, 2), np.int64)
        debut = 2 * DIM + 6 + len(GENRES)
        for i, r in enumerate(rels):
            tetes = r.cibles[:8]
            A[i, :DIM] = np.mean([self.vecteur(s.cible) for s in tetes], axis=0)
            A[i, DIM:2 * DIM] = self.vecteur(r.verbe)
            A[i, 2 * DIM:2 * DIM + 6] = [math.log1p(r.total), float(any(g.est_date(s.cible) for s in tetes)),
                                         float(any(g.base.is_compound(s.cible) for s in tetes)), 0.0, 0.0, i / R_MAX]
            A[i, 2 * DIM + 6 + GENRES.index("relation" if r.genre not in SAUTS else r.genre)] = 1.0
            A[i, debut:debut + VOISINAGE_DIM] = np.max([self.voisinage(s.cible) for s in tetes], axis=0)   # ce qu'au moins une cible offre
            A[i, debut + VOISINAGE_DIM] = float(tetes[0].generique)
            A[i, debut + VOISINAGE_DIM + 1] = float(all(x.via_alias is not None for x in tetes))
            A[i, -2] = math.log1p(len(r.cibles))
            A[i, -1] = (r.cibles[0].score / 10.0) if r.genre in SAUTS else 0.0
            R[i] = [self.indice_role.get(r.role, 0), self.indice_role.get(r.role_source, 0) if r.role_source is not None else 0]
        bloc = (A, R, [])
        self._blocs[cle] = bloc
        return bloc

    def _poser(self, actions, roles, masque, bloc, doc_depart) -> int:
        """Copie un bloc en tête des actions, remplit la colonne « provenance = article de départ », ouvre le masque ; rend le nombre de lignes."""
        A, R, provenances = bloc
        n = len(A)
        actions[:n] = A
        roles[:n] = R
        if provenances and doc_depart is not None:
            actions[:n, 2 * DIM + 4] = [float(doc_depart in pr) for pr in provenances]
        masque[:n] = 1.0
        return n

    def voisinage(self, noeud: int) -> np.ndarray:
        """Ce qu'une cible offre comme sorties, vu avant d'y aller : une case par rôle de ses liens sortants (première moitié) et par rôle
        qu'elle tient dans ses événements (seconde moitié), à 1 si présent. Pour une quantité (une date), rien.

        À quoi ça sert : au pas 1, le réseau choisit un réalisateur sans savoir s'il a une sortie `lieu_naissance` ; avec ce trait il le
        sait. Exemple : `voisinage(xawery żuławski)` a 1 aux cases de `naissance`, `lieu_naissance`, `alias`… et, dans la seconde moitié, à
        `agent` (direct) et `enfant` (parent). Ce qu'elle fait : `links_typed` (comptes > 0) et `occurrences_all` (≤ 200, comptes > 0) ;
        en cache par nœud.
        """
        v = self._voisinage.get(noeud)
        if v is not None:
            return v
        g = self.g
        v = np.zeros(VOISINAGE_DIM, np.float32)
        moitie = VOISINAGE_DIM // 2
        if not g.base.is_compound(noeud):
            t0 = time.perf_counter()
            for r, _, k in g.base.links_typed(noeud):
                if k > 0:
                    i = self.indice_role.get(r, 0)
                    if 0 < i < moitie:
                        v[i] = 1.0
            for ev in g.base.occurrences_all(noeud)[:200]:
                if (g.base.compound_count(ev) or 0) <= 0:
                    continue
                for r, part in g.base.parts(ev):
                    if part == noeud:
                        i = self.indice_role.get(r, 0)
                        if 0 < i < moitie:
                            v[moitie + i] = 1.0
            PROFIL["takalaya_s"] += time.perf_counter() - t0
        self._voisinage[noeud] = v
        return v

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

    def _vide(self, etat: Etat):
        vec, ids = self.mots(etat.question)
        g = self.g
        e = np.zeros(TRAITS_ETAT, np.float32)
        e[:DIM] = self.vecteur(etat.depart)
        e[DIM:2 * DIM] = self.vecteur(etat.courant)
        e[2 * DIM:] = [float(g.est_date(etat.courant)), len(etat.pas) / H, etat.k == 0, etat.k == 1, etat.k == 2, etat.decision,
                       etat.n_entites / 2, float(etat.courant == etat.depart)]
        hist_roles = np.zeros(HIST, np.int64)
        hist_verbes = np.zeros((HIST, DIM), np.float32)
        for i, s in enumerate(etat.pas[-H:]):
            hist_roles[i] = self.indice_role.get(s.role, 0)
            hist_verbes[i] = self.vecteur(s.verbe)
        if etat.relation is not None:                   # la relation en cours de choix (second niveau)
            hist_roles[H] = self.indice_role.get(etat.relation.role, 0)
            hist_verbes[H] = self.vecteur(etat.relation.verbe)
        actions = np.zeros((ACTIONS_MAX, TRAITS_ACTION), np.float32)
        roles = np.zeros((ACTIONS_MAX, 2), np.int64)
        masque = np.zeros(ACTIONS_MAX, np.float32)
        j = np.zeros(ACTIONS_MAX, np.float32)
        return vec, ids, e, hist_roles, hist_verbes, actions, roles, masque, j

    def _traits_sortie(self, actions, roles, i: int, s: Sortie, rang: float, doc_courant, doc_depart) -> None:
        g = self.g
        actions[i, :DIM] = self.vecteur(s.cible)
        actions[i, DIM:2 * DIM] = self.vecteur(s.verbe)
        actions[i, 2 * DIM:2 * DIM + 6] = [math.log1p(s.compte), float(g.est_date(s.cible)), float(g.base.is_compound(s.cible)),
                                           float(doc_courant is not None and doc_courant in s.provenance),
                                           float(doc_depart is not None and doc_depart in s.provenance), rang]
        actions[i, 2 * DIM + 6 + GENRES.index(s.genre)] = 1.0
        debut = 2 * DIM + 6 + len(GENRES)
        actions[i, debut:debut + VOISINAGE_DIM] = self.voisinage(s.cible)
        actions[i, debut + VOISINAGE_DIM] = float(s.generique)
        actions[i, -1] = s.score / 10.0
        roles[i] = [self.indice_role.get(s.role, 0), self.indice_role.get(s.role_source, 0) if s.role_source is not None else 0]

    def _repondre_ici(self, actions, masque, j, etat: Etat, justes) -> None:
        actions[CASE_REPONDRE, 2 * DIM + 6 + GENRES.index("repondre_ici")] = 1.0
        actions[CASE_REPONDRE, 2 * DIM + 1] = float(self.g.est_date(etat.courant))
        masque[CASE_REPONDRE] = 1.0
        if justes and CASE_REPONDRE in justes:
            j[CASE_REPONDRE] = 1.0

    def encoder(self, etat: Etat, justes: set[int] | None = None, bons_finaux: set[str] | None = None) -> Exemple:
        """Un état → un `Exemple`. Mode plat : les cases 0.. sont les sorties (`justes` = indices dans `sorties(n)`, `CASE_REPONDRE` pour
        « répondre ici »). Décision : les quatre finales (`bons_finaux` = noms des bonnes)."""
        vec, ids, e, hist_roles, hist_verbes, actions, roles, masque, j = self._vide(etat)
        g = self.g
        if etat.decision:
            a, b = etat.fins
            self._traits_decision(actions, a, b)
            for i, nom in enumerate(FINALES):
                case = CASE_REPONDRE + 1 + i
                actions[case, 2 * DIM + 6 + GENRES.index(nom)] = 1.0
                if i:
                    actions[case, -7:-1] = actions[CASE_REPONDRE + 1, -7:-1]     # les mêmes traits pour les quatre finales
                masque[case] = 1.0
                if bons_finaux and nom in bons_finaux:
                    j[case] = 1.0
            return Exemple(vec, ids, e, hist_roles, hist_verbes.astype(np.float16), actions.astype(np.float16), roles, masque, j, [])
        doc_depart, doc_courant = g.doc_principal(etat.depart), g.doc_principal(etat.courant)
        sorties = g.sorties(etat.courant)[:CASES_SORTIES]
        n = self._poser(actions, roles, masque, self._bloc_sorties(("plat", etat.courant), sorties, doc_courant), doc_depart)
        for i in (justes or ()):
            if i < n:
                j[i] = 1.0
        self._repondre_ici(actions, masque, j, etat, justes)
        return Exemple(vec, ids, e, hist_roles, hist_verbes.astype(np.float16), actions.astype(np.float16), roles, masque, j, list(sorties))

    def _traits_decision(self, actions, a: int | None, b: int | None) -> None:
        """Les traits du pas de décision, écrits dans la case de la première finale puis recopiés : mode `compose` → l'égalité des noms par
        `meme_pays` / le texte normalisé ; mode `apprise` → le même id, un lien `alias` entre les deux (ou vers une même notion), et les
        plongements des deux nœuds d'arrêt dans les cases vecteurs. Dans les deux modes : les deux sont des quantités, le signe de la
        différence, un côté vide."""
        g = self.g
        va, vb = (g.valeur(a) if a is not None else None), (g.valeur(b) if b is not None else None)
        deux = va is not None and vb is not None
        signe = 0.0 if not deux or va == vb else (1.0 if va > vb else -1.0)
        if self.decision == "compose":
            ta, tb = (g.texte(a) if a is not None else None), (g.texte(b) if b is not None else None)
            egal = float(bool(ta and tb and (meme_pays(ta, tb) or normaliser(ta) == normaliser(tb))))
            alias = 0.0
        else:
            egal = float(a is not None and a == b)
            alias = 0.0
            if a is not None and b is not None and a != b:
                aa, ab = g.alias(a), g.alias(b)
                alias = float(b in aa or a in ab or bool(aa & ab))
            for case in range(CASE_REPONDRE + 1, ACTIONS_MAX):
                actions[case, :DIM] = self.vecteur(a)
                actions[case, DIM:2 * DIM] = self.vecteur(b)
        case = CASE_REPONDRE + 1
        actions[case, -7:-1] = [float(deux), signe, egal, float(a is None), float(b is None), alias]

    def encoder_relations(self, etat: Etat, justes: set[int] | None = None) -> Exemple:
        """Premier niveau du mode `relations` : une case par relation (+ « répondre ici ») ; `justes` = indices (dans `sorties(n)`) des bonnes
        sorties, traduits en relations."""
        vec, ids, e, hist_roles, hist_verbes, actions, roles, masque, j = self._vide(etat)
        g = self.g
        rels = g.relations(etat.courant)[:CASES_SORTIES]
        bonnes = {g.position(etat.courant, i)[0] for i in (justes or ()) if i != CASE_REPONDRE}
        n = self._poser(actions, roles, masque, self._bloc_relations(etat.courant, rels), None)
        for i in bonnes:
            if i < n:
                j[i] = 1.0
        self._repondre_ici(actions, masque, j, etat, justes)
        return Exemple(vec, ids, e, hist_roles, hist_verbes.astype(np.float16), actions.astype(np.float16), roles, masque, j, list(rels))

    def encoder_cibles(self, etat: Etat, relation: Relation, justes: set[int] | None = None) -> Exemple:
        """Second niveau du mode `relations` : les cibles de la relation choisie ; `justes` = indices (dans `sorties(n)`) des bonnes sorties."""
        etat.relation = relation
        vec, ids, e, hist_roles, hist_verbes, actions, roles, masque, j = self._vide(etat)
        g = self.g
        doc_depart, doc_courant = g.doc_principal(etat.depart), g.doc_principal(etat.courant)
        cibles = relation.cibles[:CASES_SORTIES]
        ri = next((k for k, r in enumerate(g.relations(etat.courant)) if r is relation), -1)
        cle = ("cib", etat.courant, ri) if ri >= 0 else ("cib", etat.courant, relation.cle_relation if hasattr(relation, "cle_relation") else id(relation))
        self._poser(actions, roles, masque, self._bloc_sorties(cle, cibles, doc_courant), doc_depart)
        if justes:
            bonnes = {id(s) for i in justes if i != CASE_REPONDRE for s in [g.sorties(etat.courant)[i]]}
            for i, s in enumerate(cibles):
                if id(s) in bonnes:
                    j[i] = 1.0
        return Exemple(vec, ids, e, hist_roles, hist_verbes.astype(np.float16), actions.astype(np.float16), roles, masque, j, list(cibles))


def lots(exemples: list[Exemple], taille: int, appareil: str):
    """Les exemples par lots de tenseurs : (mots, mots_ids, etat, hist_roles, hist_verbes, actions, actions_roles, masque, justes)."""
    for i in range(0, len(exemples), taille):
        lot = exemples[i:i + taille]
        tenseurs = []
        for champ in ("mots", "mots_ids", "etat", "hist_roles", "hist_verbes", "actions", "actions_roles", "masque", "justes"):
            t = torch.tensor(np.stack([getattr(e, champ) for e in lot])).to(appareil)
            tenseurs.append(t.float() if t.dtype == torch.float16 else t)      # les exemples sont rangés en float16 (mémoire), calculés en float32
        yield tuple(tenseurs)


class Tenseurs:
    """Tous les exemples empilés une fois en tenseurs résidents sur la carte (float16 pour les gros : 72 000 pas ≈ 4,5 Go), les lots tirés par
    indexation sur la carte.

    À quoi ça sert : `lots()` ré-empile les tableaux numpy et les transfère à chaque lot, à chaque époque — l'entraînement était borné par
    Python (carte à 14 %). Ici l'empilement se fait une fois ; un lot = une permutation d'indices et une conversion float16 → float32 sur la
    carte.
    Exemple : `t = Tenseurs(exemples, "cuda")` ; `for lot in t.lots(512): scores = reseau(*lot[:8])`.
    """

    CHAMPS = ("mots", "mots_ids", "etat", "hist_roles", "hist_verbes", "actions", "actions_roles", "masque", "justes")

    def __init__(self, exemples: list[Exemple], appareil: str) -> None:
        self.n = len(exemples)
        self.appareil = appareil
        self.t: dict[str, torch.Tensor] = {}
        for champ in self.CHAMPS:
            morceaux = []
            for i in range(0, self.n, 4096):                      # par morceaux : l'empilement numpy de 72 000 × 85 × 281 d'un coup prend 4 Go de plus
                a = np.stack([getattr(e, champ) for e in exemples[i:i + 4096]])
                if a.dtype == np.float32 and champ in ("mots", "hist_verbes", "actions"):
                    a = a.astype(np.float16)
                morceaux.append(torch.from_numpy(a).to(appareil))
            self.t[champ] = torch.cat(morceaux)

    def lots(self, taille: int, melanger: bool = True):
        ordre = torch.randperm(self.n, device=self.appareil) if melanger else torch.arange(self.n, device=self.appareil)
        for i in range(0, self.n, taille):
            idx = ordre[i:i + taille]
            yield tuple(self.t[c][idx].float() if self.t[c].dtype == torch.float16 else self.t[c][idx] for c in self.CHAMPS)

    def lot_aleatoire(self, taille: int):
        idx = torch.randint(0, self.n, (min(taille, self.n),), device=self.appareil)
        return tuple(self.t[c][idx].float() if self.t[c].dtype == torch.float16 else self.t[c][idx] for c in self.CHAMPS)


class ReseauMarcheur(nn.Module):
    """Le réseau à pointeur du marcheur.

    À quoi ça sert : scorer chaque action offerte au nœud courant à la lumière de la question et du chemin déjà fait ; il ne génère rien,
    il désigne une case.
    Ce qu'il fait : une mémoire = [l'état, les mots de la question (plongement + table hachée + position), l'historique (rôle + verbe +
    position, la dernière case étant la relation en cours)] passée dans un encodeur à attention ; chaque action encodée (traits + rôles) et
    augmentée de l'encodage de l'état ; un décodeur à attention où les actions se regardent entre elles et regardent la mémoire ; un score
    par action. ~6 M de paramètres pour d = 256.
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
        self.pos_hist = nn.Parameter(torch.zeros(1, HIST, d))
        self.roles_action = nn.Embedding(n_roles, 32, padding_idx=0)
        self.action = nn.Sequential(nn.Linear(TRAITS_ACTION + 64, d), nn.GELU(), nn.Linear(d, d))
        enc = nn.TransformerEncoderLayer(d, tetes, 4 * d, dropout=0.1, batch_first=True)
        self.encodeur = nn.TransformerEncoder(enc, couches)
        dec = nn.TransformerDecoderLayer(d, tetes, 4 * d, dropout=0.1, batch_first=True)
        self.decodeur = nn.TransformerDecoder(dec, couches)
        self.score = nn.Linear(d, 1)
        # le vérificateur : lit la case « répondre ici » du nœud d'arrêt ET les traits du chemin entier (TRAITS_CANDIDAT) ; un logit par
        # candidat, comparé dans un softmax par marche avec « aucun » (un logit appris) : c'est un classement, pas un oui/non isolé
        self.verif = nn.Sequential(nn.Linear(d + TRAITS_CANDIDAT, d), nn.GELU(), nn.Linear(d, 1))
        self.verif_aucun = nn.Parameter(torch.zeros(1))
        self.verif_entraine = False                                                 # tant qu'il n'est pas entraîné, le faisceau choisit par logp
        nn.init.normal_(self.pos_mots, std=0.02)
        nn.init.normal_(self.pos_hist, std=0.02)

    def forward(self, mots, mots_ids, etat, hist_roles, hist_verbes, actions, actions_roles, masque, justes=None):
        b = mots.shape[0]
        e = self.etat(etat).unsqueeze(1)                                                        # [B, 1, d]
        m = self.mots_vec(mots) + self.mots_tab(mots_ids) + self.pos_mots                        # [B, T, d]
        h = self.hist_roles(hist_roles) + self.hist_verbes(hist_verbes) + self.pos_hist          # [B, HIST, d]
        memoire = torch.cat([e, m, h], dim=1)
        vide_hist = (hist_roles == 0) & (hist_verbes.abs().sum(dim=2) == 0)
        vide = torch.cat([torch.zeros(b, 1, dtype=torch.bool, device=mots.device), mots_ids == 0, vide_hist], dim=1)
        memoire = self.encodeur(memoire, src_key_padding_mask=vide)
        r = self.roles_action(actions_roles).flatten(2)                                           # [B, A, 64]
        a = self.action(torch.cat([actions, r], dim=2)) + memoire[:, :1, :]                      # [B, A, d]
        pad = masque == 0
        x = self.decodeur(a, memoire, tgt_key_padding_mask=pad, memory_key_padding_mask=vide)
        scores = self.score(x).squeeze(-1)
        return scores.masked_fill(pad, -1e9)

    def juger(self, mots, mots_ids, etat, hist_roles, hist_verbes, actions, actions_roles, masque, traits_candidat) -> torch.Tensor:
        """Le vérificateur : un logit par candidat (un arrêt proposé par le faisceau), lu sur la représentation de la case « répondre ici »
        après le décodeur, concaténée aux traits du chemin (`traits_candidat` [B, TRAITS_CANDIDAT]). Rend [B] (logits ; la probabilité
        vient du softmax par marche avec `verif_aucun`)."""
        b = mots.shape[0]
        e = self.etat(etat).unsqueeze(1)
        m = self.mots_vec(mots) + self.mots_tab(mots_ids) + self.pos_mots
        h = self.hist_roles(hist_roles) + self.hist_verbes(hist_verbes) + self.pos_hist
        memoire = torch.cat([e, m, h], dim=1)
        vide_hist = (hist_roles == 0) & (hist_verbes.abs().sum(dim=2) == 0)
        vide = torch.cat([torch.zeros(b, 1, dtype=torch.bool, device=mots.device), mots_ids == 0, vide_hist], dim=1)
        memoire = self.encodeur(memoire, src_key_padding_mask=vide)
        r = self.roles_action(actions_roles).flatten(2)
        a = self.action(torch.cat([actions, r], dim=2)) + memoire[:, :1, :]
        pad = masque == 0
        x = self.decodeur(a, memoire, tgt_key_padding_mask=pad, memory_key_padding_mask=vide)
        return self.verif(torch.cat([x[:, CASE_REPONDRE, :], traits_candidat], dim=1)).squeeze(-1)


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
    relations_vues: int = 0              # le nombre de relations offertes, cumulé sur les pas (mode relations)
    cibles_vues: int = 0                 # le nombre de cibles offertes aux seconds niveaux


@dataclass
class Candidat:
    """Un chemin complet proposé par le faisceau : son nœud d'arrêt, ses pas, sa log-probabilité cumulée (le réseau qui propose) et le
    score du vérificateur (le réseau qui juge, étape 3 ; 0 tant qu'il n'existe pas)."""
    depart: int
    noeuds: list[int]
    sorties: list[Sortie]
    arret: int
    logp: float
    score: float = 0.0

    def marche(self) -> "Marche":
        return Marche(self.depart, list(self.noeuds), list(self.sorties), self.arret)


@dataclass
class Reponse:
    """Ce que le marcheur rend pour une question : les marches (une par entité), l'action finale (deux entités), le texte, et la raison
    s'il ne répond pas ; avec un faisceau, les candidats de chaque marche (`candidats[k]`, les meilleurs d'abord) et la confiance."""
    question: str
    entites: list[tuple[str, int | None]]
    marches: list[Marche]
    finale: str | None = None
    texte: str | None = None
    raison: str = ""
    log_probs: list[torch.Tensor] = field(default_factory=list)
    candidats: list[list[Candidat]] = field(default_factory=list)
    confiance: float = 1.0


class Marcheur:
    """Le marcheur : départ, marche par le réseau, arrêt, décision ; en lot pour la vitesse.

    Exemple : `m.repondre_lot([(question, contexte, entites)])` → `[Reponse(texte="małgorzata braunek", …)]`.
    Ce qu'il fait : toutes les marches d'un lot avancent ensemble : à chaque pas, les états actifs sont encodés, passés au réseau en un
    lot, et chacun prend l'action choisie (la plus probable, ou tirée au sort avec `echantillonner`, dont on garde la log-probabilité
    pour REINFORCE) ; en mode `relations`, un pas = le choix d'une relation puis, si elle a plus d'une cible, le choix de la cible ; une
    marche s'arrête sur « répondre ici » ou au bout de H pas ; pour deux entités, le pas de décision suit.
    """

    def __init__(self, graphe: Graphe, encodeur: Encodeur, reseau: ReseauMarcheur, appareil: str = "cpu", faisceau: int = 1,
                 seuil: float = 0.0) -> None:
        self.g = graphe
        self.enc = encodeur
        self.reseau = reseau
        self.appareil = appareil
        self.faisceau = faisceau          # B chemins gardés par marche ; 1 = la marche gloutonne d'avant
        self.seuil = seuil                # la confiance (vérificateur) sous laquelle le marcheur refuse de répondre (0 : jamais)

    def _log_probs(self, exemples: list[Exemple]) -> list[torch.Tensor]:
        """Les log-probabilités de toutes les actions de chaque exemple (une ligne par exemple), en lots."""
        t0 = time.perf_counter()
        out: list[torch.Tensor] = []
        for lot in lots(exemples, 256, self.appareil):
            out += list(torch.log_softmax(self.reseau(*lot[:8]), dim=1))
        PROFIL["carte_s"] += time.perf_counter() - t0
        return out

    def marcher_faisceau(self, departs: list[tuple[int, Etat]], h: int = H) -> dict[int, list[Candidat]]:
        """La recherche en faisceau : pour chaque marche (clé = indice), B chemins partiels avancent ensemble ; à chaque pas, chaque chemin
        propose ses B meilleures actions, les enfants sont coupés à B par marche (log-probabilité cumulée) ; un chemin qui choisit
        « répondre ici » devient un candidat. Rend les candidats de chaque marche, les plus probables d'abord (au plus B).

        À quoi ça sert : un mauvais premier pas n'est plus fatal — il suffit que la bonne action soit parmi les B meilleures ; et la
        décision finale revient à un juge (le vérificateur, étape 3) qui voit les chemins entiers.
        Exemple (B = 8) : « What is the place of birth of the director of film Letter To The King? » → candidats « film school » (par
        `agent→origine(graduate)`), « norway » (`→pays→`), « hisham zaman » (arrêt sur le réalisateur)… ; sans vérificateur, le plus probable gagne.
        Ce qu'elle fait : `actifs` = (clé, état, chemin, logp) ; mode `relations` : premier niveau (les relations) puis, pour les relations à
        plusieurs cibles, un second niveau encodé à part (`encoder_cibles` sur une copie de l'état) ; au dernier pas seule « répondre ici »
        reste ouverte ; deux chemins arrivés au même nœud par les mêmes rôles sont confondus (le plus probable reste).
        """
        B = self.faisceau
        candidats: dict[int, list[Candidat]] = {cle: [] for cle, _ in departs}
        actifs: list[tuple[int, Etat, list[int], list[Sortie], float]] = [(cle, etat, [etat.depart], [], 0.0) for cle, etat in departs]
        for pas in range(h + 1):
            if not actifs:
                break
            if self.g.mode == "relations":
                exemples = [self._encoder(self.enc.encoder_relations, etat) for _, etat, _, _, _ in actifs]
            else:
                exemples = [self._encoder(self.enc.encoder, etat) for _, etat, _, _, _ in actifs]
            if pas == h:
                for ex in exemples:
                    ex.masque[:CASES_SORTIES] = 0.0
            with torch.no_grad():
                logps = self._log_probs(exemples)
            enfants: dict[int, list[tuple[Etat, list[int], list[Sortie], float]]] = {}
            second: list[tuple[int, Etat, list[int], list[Sortie], float, Relation]] = []
            for (cle, etat, noeuds, chemin, logp), ex, lp in zip(actifs, exemples, logps):
                n_actions = int(ex.masque.sum())
                valeurs, indices = torch.topk(lp, min(B, n_actions))
                for v, c in zip(valeurs.tolist(), indices.tolist()):
                    if v < -1e8:
                        continue
                    if c == CASE_REPONDRE:
                        candidats[cle].append(Candidat(etat.depart, list(noeuds), list(chemin), etat.courant, logp + v))
                        continue
                    if self.g.mode == "relations":
                        rel: Relation = ex.sorties[c]
                        if len(rel.cibles) == 1:
                            sortie = rel.cibles[0]
                        else:
                            second.append((cle, etat, noeuds, chemin, logp + v, rel))
                            continue
                    else:
                        sortie = ex.sorties[c]
                    enfants.setdefault(cle, []).append((etat, noeuds + [sortie.cible], chemin + [sortie], logp + v))
            if second:
                copies = [Etat(e.question, e.depart, e.courant, list(e.pas), e.k, e.n_entites) for _, e, _, _, _, _ in second]
                exemples2 = [self._encoder(self.enc.encoder_cibles, copie, rel) for copie, (_, _, _, _, _, rel) in zip(copies, second)]
                with torch.no_grad():
                    logps2 = self._log_probs(exemples2)
                for (cle, etat, noeuds, chemin, logp, rel), ex, lp in zip(second, exemples2, logps2):
                    valeurs, indices = torch.topk(lp, min(B, int(ex.masque.sum())))
                    for v, c in zip(valeurs.tolist(), indices.tolist()):
                        if v < -1e8:
                            continue
                        sortie = ex.sorties[c]
                        enfants.setdefault(cle, []).append((etat, noeuds + [sortie.cible], chemin + [sortie], logp + v))
            actifs = []
            for cle, liste in enfants.items():
                liste.sort(key=lambda x: -x[3])
                vus: set[tuple] = set()
                garde = 0
                for etat, noeuds, chemin, logp in liste:
                    signature = (noeuds[-1], tuple(s.cle_relation for s in chemin))
                    if signature in vus:
                        continue
                    vus.add(signature)
                    suivant = Etat(etat.question, etat.depart, noeuds[-1], list(chemin), etat.k, etat.n_entites)
                    actifs.append((cle, suivant, noeuds, chemin, logp))
                    garde += 1
                    if garde >= B:
                        break
            for cle in candidats:
                candidats[cle].sort(key=lambda c: -c.logp)
                del candidats[cle][B:]
        return candidats

    def repondre_faisceau(self, questions: list[tuple[str, list | None, list[tuple[str, int | None]]]], h: int = H) -> list[Reponse]:
        """Comme `repondre_lot`, par le faisceau : les candidats de chaque marche, le meilleur gardé (le score du vérificateur s'il existe,
        sinon la log-probabilité), le refus sous `seuil`, puis la décision pour deux entités."""
        reponses: list[Reponse] = []
        departs: list[tuple[int, Etat]] = []
        PROFIL["questions"] += len(questions)
        for qi, (q, _, entites) in enumerate(questions):
            ids = [e for _, e in entites if e is not None][:2]
            r = Reponse(q, entites, [])
            reponses.append(r)
            if not ids or len(ids) != len(entites[:2]) or not entites:
                r.raison = "entité absente"
                continue
            n = len(ids)
            for k, e in enumerate(ids):
                departs.append((qi * 2 + k, Etat(q, e, e, [], k=(k + 1) if n == 2 else 0, n_entites=n)))
        candidats = self.marcher_faisceau(departs, h)
        self._juger(candidats, {cle: etat for cle, etat in departs})
        decisions = []
        for qi, r in enumerate(reponses):
            if r.raison:
                continue
            n = len([e for _, e in r.entites if e is not None][:2])
            for k in range(n):
                cands = candidats.get(qi * 2 + k, [])
                r.candidats.append(cands)
                if not cands:
                    r.marches.append(Marche(r.entites[k][1], [r.entites[k][1]], [], None))
                    continue
                meilleur = max(cands, key=lambda c: (c.score, c.logp))
                r.marches.append(meilleur.marche())
            r.confiance = min((max((c.score for c in cands), default=0.0) for cands in r.candidats), default=0.0)
            if self.seuil > 0 and r.confiance < self.seuil:
                r.raison = "refus : confiance insuffisante"
                continue
            if n == 1:
                r.texte = self.g.texte(r.marches[0].arret) if r.marches[0].arret is not None else None
                if r.texte is None:
                    r.raison = "arrêt sans texte"
            else:
                fins = (r.marches[0].arret, r.marches[1].arret)
                decisions.append((qi, Etat(r.question, r.marches[0].depart, r.marches[0].depart, [], k=0, n_entites=2, decision=True, fins=fins)))
        if decisions:
            exemples = [self._encoder(self.enc.encoder, etat) for _, etat in decisions]
            with torch.no_grad():
                choix, _ = self._choisir(exemples, False)
            for (qi, _), c in zip(decisions, choix):
                r = reponses[qi]
                r.finale = FINALES[c - CASE_REPONDRE - 1]
                if r.finale in ("oui", "non"):
                    r.texte = "yes" if r.finale == "oui" else "no"
                else:
                    r.texte = PARENTHESE_FINALE.sub("", r.entites[int(r.finale[-1]) - 1][0])
        return reponses

    def traits_candidat(self, c: Candidat, rang: int, n: int, logp_max: float) -> np.ndarray:
        """Les traits d'un chemin complet pour le vérificateur : sa log-probabilité, son nombre de pas, combien de liens génériques et de
        pas via un alias, la part des pas dont la provenance est l'article de départ, l'arrêt est-il une date ou un composé, son rang dans
        le faisceau, la taille du faisceau, l'écart de log-probabilité au meilleur."""
        g = self.g
        doc = g.doc_principal(c.depart)
        n_pas = len(c.sorties)
        return np.array([c.logp / 10.0, n_pas / H, sum(s.generique for s in c.sorties) / max(1, n_pas), sum(s.via_alias is not None for s in c.sorties) / max(1, n_pas),
                         (sum(doc in s.provenance for s in c.sorties) / n_pas) if (doc is not None and n_pas) else 0.0,
                         float(g.est_date(c.arret)), float(g.base.is_compound(c.arret)), rang / max(1, n), n / 8.0, (c.logp - logp_max) / 10.0], np.float32)

    def logits_candidats(self, candidats: dict[int, list[Candidat]], etats: dict[int, Etat]) -> dict[int, torch.Tensor]:
        """Les logits du vérificateur pour les candidats de chaque marche (clé → tenseur [n]), en un passage par lots ; gradients gardés
        si le réseau est en mode entraînement."""
        paires = [(cle, i, c) for cle, liste in candidats.items() for i, c in enumerate(liste)]
        if not paires:
            return {}
        exemples, traits = [], []
        for cle, i, c in paires:
            e0 = etats[cle]
            liste = candidats[cle]
            etat = Etat(e0.question, e0.depart, c.arret, list(c.sorties), e0.k, e0.n_entites)
            exemples.append(self._encoder(self.enc.encoder_relations if self.g.mode == "relations" else self.enc.encoder, etat))
            traits.append(self.traits_candidat(c, i, len(liste), max(x.logp for x in liste)))
        logits = []
        for debut in range(0, len(exemples), 256):
            lot = next(lots(exemples[debut:debut + 256], 256, self.appareil))
            t = torch.tensor(np.stack(traits[debut:debut + 256]), device=self.appareil)
            logits.append(self.reseau.juger(*lot[:8], t))
        tout = torch.cat(logits)
        out: dict[int, list] = {}
        for (cle, _, _), lg in zip(paires, tout):
            out.setdefault(cle, []).append(lg)
        return {cle: torch.stack(v) for cle, v in out.items()}

    def _juger(self, candidats: dict[int, list[Candidat]], etats: dict[int, Etat]) -> None:
        """Le vérificateur : pour chaque marche, un softmax sur ses candidats et « aucun » ; chaque candidat reçoit sa probabilité
        (`score`), et le meilleur par score gagne ; sans vérificateur entraîné, 0 pour tous (le plus probable gagne)."""
        if not getattr(self.reseau, "verif_entraine", False):
            return
        with torch.no_grad():
            logits = self.logits_candidats(candidats, etats)
            for cle, lg in logits.items():
                probas = torch.softmax(torch.cat([lg, self.reseau.verif_aucun]), dim=0).tolist()
                for c, pr in zip(candidats[cle], probas):
                    c.score = float(pr)

    def _choisir(self, exemples: list[Exemple], echantillonner: bool) -> tuple[list[int], list[torch.Tensor]]:
        t0 = time.perf_counter()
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
        PROFIL["carte_s"] += time.perf_counter() - t0
        return choix, lps

    def _encoder(self, fonction, *args) -> Exemple:
        t0 = time.perf_counter()
        ex = fonction(*args)
        PROFIL["encodage_s"] += time.perf_counter() - t0
        return ex

    def _avancer(self, etat: Etat, marche: Marche, s: Sortie) -> None:
        marche.sorties.append(s)
        marche.noeuds.append(s.cible)
        etat.courant = s.cible
        etat.pas.append(s)
        etat.relation = None

    def repondre_lot(self, questions: list[tuple[str, list | None, list[tuple[str, int | None]]]], echantillonner: bool = False,
                     h: int = H) -> list[Reponse]:
        """`questions` : (question, contexte, entités déjà résolues) ; rend une `Reponse` par question, dans l'ordre. Avec un faisceau
        (B > 1) et sans échantillonnage, c'est `repondre_faisceau` qui marche."""
        if self.faisceau > 1 and not echantillonner:
            return self.repondre_faisceau(questions, h)
        reponses: list[Reponse] = []
        actifs: list[tuple[int, Etat, Marche]] = []
        PROFIL["questions"] += len(questions)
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
            if self.g.mode == "relations":
                exemples = [self._encoder(self.enc.encoder_relations, etat) for _, etat, _ in actifs]
            else:
                exemples = [self._encoder(self.enc.encoder, etat) for _, etat, _ in actifs]
            if pas == h:
                for ex in exemples:                       # au dernier pas, seule « répondre ici » reste ouverte
                    ex.masque[:CASES_SORTIES] = 0.0
            choix, lps = self._choisir(exemples, echantillonner)
            suivants = []
            second_niveau = []
            for (qi, etat, marche), ex, c, lp in zip(actifs, exemples, choix, lps):
                marche.log_probs.append(lp)
                if c == CASE_REPONDRE:
                    marche.arret = etat.courant
                    continue
                if self.g.mode == "relations":
                    rel: Relation = ex.sorties[c]
                    marche.relations_vues += len(ex.sorties)
                    if len(rel.cibles) == 1:
                        self._avancer(etat, marche, rel.cibles[0])
                        suivants.append((qi, etat, marche))
                    else:
                        second_niveau.append((qi, etat, marche, rel))
                else:
                    self._avancer(etat, marche, ex.sorties[c])
                    suivants.append((qi, etat, marche))
            if second_niveau:
                exemples2 = [self._encoder(self.enc.encoder_cibles, etat, rel) for _, etat, _, rel in second_niveau]
                choix2, lps2 = self._choisir(exemples2, echantillonner)
                for (qi, etat, marche, rel), ex, c, lp in zip(second_niveau, exemples2, choix2, lps2):
                    marche.log_probs.append(lp)
                    marche.cibles_vues += len(ex.sorties)
                    self._avancer(etat, marche, ex.sorties[c])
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
            exemples = [self._encoder(self.enc.encoder, etat) for _, etat in decisions]
            choix, lps = self._choisir(exemples, echantillonner)
            for (qi, _), c, lp in zip(decisions, choix, lps):
                r = reponses[qi]
                r.log_probs.append(lp)
                r.finale = FINALES[c - CASE_REPONDRE - 1]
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


def partage(question: str) -> str:
    """Les trois parts, par le crc32 du texte : « test » (crc32 % 5 == 0 : 20 %, exactement les mêmes questions que `au_test`),
    « validation » (crc32 % 10 == 1 : 10 %, pour décider l'arrêt), « entrainement » (le reste, 70 %). Le test ne décide jamais rien."""
    h = zlib.crc32(question.encode())
    if h % 5 == 0:
        return "test"
    return "validation" if h % 10 == 1 else "entrainement"


RANG_DE_NOM = re.compile(r"^(?:\d+(?:st|nd|rd|th)|[ivx]+|jr|sr)$")   # « 2nd », « iii », « jr » : un rang ne se confond jamais avec un autre


def mots_de_nom(texte: str) -> list[str]:
    """Les mots porteurs d'un nom de preuve : sans parenthèses ni guillemets, sans titres ni particules (`compose.TITRES_DE_PERSONNE`).
    Exemple : « Margaret Beaufort, Countess of Richmond » → [« margaret », « beaufort », « richmond »] ; « Eochaid (or Eochu) Ailtlethan »
    → [« eochaid », « ailtlethan »]."""
    t = re.sub(r"\([^)]*\)", " ", texte or "").replace('"', " ")
    return [m for m in normaliser_nom(t).split() if m not in TITRES_DE_PERSONNE]


def ressemblance_de_noms(a: str, b: str, mots_min: int = 1) -> int:
    """Deux noms d'une même chaîne de preuves désignent-ils la même entité ? 2 : le même nom normalisé (parenthèses ôtées) ; 1 : les mots
    porteurs de l'un sont tous dans l'autre (une initiale vaut un mot qui commence par elle, deux rangs sans rang commun s'excluent, le plus court
    a au moins `mots_min` mots porteurs) ; 0 sinon.

    À quoi ça sert : 2Wiki écrit le sujet d'un fait comme la première phrase de l'article, pas comme le titre ni comme l'objet du fait
    précédent : « Philip V » (objet de « spouse ») puis « Philip V of Spain » (sujet de « father ») ; le titre « Clara Novello » et le sujet
    « Clara Anastasia Novello » ; « Albert G. Simms » et « Albert Gallatin Simms ». Lue à l'égalité stricte, la chaîne s'arrêtait au
    premier bond (ou n'avait aucun bond) : 22 des 60 premières questions sachables où la démonstration guidée échouait.
    Exemple : (« Arthur Gore, 2nd Earl of Arran », « Arthur Saunders Gore, 2nd Earl of Arran ») → 1 ; (« Arthur Gore, 1st Earl of Arran »,
    « Arthur Gore, 2nd Earl of Arran ») → 0 (deux rangs) ; (« Hungarian », « Hungarian Rhapsody (1979 film) », mots_min=2) → 0.
    """
    na = normaliser_nom(re.sub(r"\([^)]*\)", " ", a or ""))
    nb = normaliser_nom(re.sub(r"\([^)]*\)", " ", b or ""))
    if na and na == nb:
        return 2
    ma, mb = mots_de_nom(a), mots_de_nom(b)
    if not ma or not mb:
        return 0
    rangs_a, rangs_b = {m for m in ma if RANG_DE_NOM.match(m)}, {m for m in mb if RANG_DE_NOM.match(m)}
    if rangs_a and rangs_b and not rangs_a & rangs_b:
        return 0
    petit, grand = sorted((ma, mb), key=len)
    if len(petit) < mots_min:
        return 0

    def dedans(m: str) -> bool:
        return m in grand or (len(m) == 1 and any(g.startswith(m) for g in grand))

    return 1 if all(dedans(m) for m in petit) else 0


def chaine_de_preuves(q: dict, texte: str) -> list[tuple[str, str]]:
    """Les bonds de la chaîne de preuves de 2Wiki depuis une entité : [(relation, objet), …], de sujet en objet.

    Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? », entité « Polish-Russian War (Film) » →
    [("director", "Xawery Żuławski"), ("mother", "Małgorzata Braunek")] ; pour une comparaison, un seul bond par entité
    ([("publication date", "2003")]) ; « Maria Luisa of Savoy » → [("spouse", "Philip V"), ("father", "Louis, Grand Dauphin")] alors que la
    seconde preuve a pour sujet « Philip V of Spain ».
    Ce qu'elle fait : depuis le titre de l'entité, prend la preuve pas encore employée dont le sujet ressemble le plus au sujet courant
    (`ressemblance_de_noms` : le même nom d'abord, sinon un nom inclus dans l'autre ; à égalité, la première dans l'ordre de 2Wiki), et
    continue depuis son objet ; au plus 4 bonds, chaque preuve une fois. Depuis un objet, l'inclusion demande deux mots porteurs au nom
    court : sinon la valeur « Hungarian » (nationalité du premier réalisateur) se prolongeait dans « Hungarian Rhapsody (1979 film) », le
    film de l'autre entité ; depuis le titre, un mot suffit (le sujet « Olaf » pour le titre « Olaf (II) Haraldsen »).
    """
    preuves = list(q.get("evidences", []))
    employees: set[int] = set()
    sujet = texte
    out: list[tuple[str, str]] = []
    for _ in range(4):
        meilleur: tuple[int, int] | None = None
        for i, (s, _, _) in enumerate(preuves):
            if i in employees:
                continue
            score = ressemblance_de_noms(s, sujet, mots_min=1 if not out else 2)
            if score and (meilleur is None or score > meilleur[0]):
                meilleur = (score, i)
        if meilleur is None:
            break
        employees.add(meilleur[1])
        _, r, o = preuves[meilleur[1]]
        out.append((r, o))
        sujet = o
    return out


def chaine_de_la_question(q: dict, texte: str, deux: bool) -> list[tuple[str, str]]:
    """La chaîne de preuves qu'une démonstration guidée suit depuis l'entité `texte`.

    À quoi ça sert : pour une question à une entité, la chaîne doit finir sur la réponse (sinon elle décrit autre chose) et s'y arrêter.
    Quand les noms ne se lisent pas de proche en proche (« Charles VII of Naples » objet, « Charles III of Spain » sujet : le même roi sous
    deux règnes ; « Kaneto Shindō » puis « Shindo »), les preuves de 2Wiki d'une question à une entité sont données dans l'ordre de la
    chaîne : on les prend dans cet ordre.
    Exemple : « Who is Ferdinand I Of The Two Sicilies's paternal grandfather? », preuves [(Ferdinand I…, father, Charles VII of Naples),
    (Charles III of Spain, father, Philip V)], réponse « Philip V » → [("father", "Charles VII of Naples"), ("father", "Philip V")].
    Ce qu'elle fait : `chaine_de_preuves` ; pour deux entités, rien de plus ; pour une, coupée au premier bond dont l'objet est la réponse
    (`meme_reponse`), sinon les preuves dans leur ordre si la dernière a la réponse pour objet, sinon rien.
    """
    chaine = chaine_de_preuves(q, texte)
    if deux:
        return chaine

    def est_reponse(o: str) -> bool:
        return meme_reponse(o, q["answer"]) or meme_reponse(q["answer"], o)

    fin = next((i for i, (_, o) in enumerate(chaine) if est_reponse(o)), None)
    if fin is not None:
        return chaine[:fin + 1]
    preuves = q.get("evidences", [])
    if preuves and est_reponse(preuves[-1][2]):
        return [(r, o) for _, r, o in preuves]
    return []


def sous_buts(q: dict, entites: list[tuple[str, int | None]]) -> list[str | None]:
    """Pour une question à deux entités, ce que chaque marche doit atteindre : le dernier objet de la chaîne de preuves de l'entité
    (`chaine_de_preuves`). Exemple : El Tonto → director → Charlie Day → date of birth → « February 9, 1976 » : le sous-but de l'entité 1 est
    cette date."""
    out: list[str | None] = []
    for texte, _ in entites[:2]:
        c = chaine_de_preuves(q, texte)
        out.append(c[-1][1] if c else None)
    return out


def _arrivee(graphe: Graphe, depart: int, chemin: list[tuple[int, int]]) -> int:
    """Le nœud où un chemin (nœud, indice de sortie) arrive ; le départ si le chemin est vide."""
    if not chemin:
        return depart
    n, i = chemin[-1]
    return graphe.sorties(n)[i].cible


def bonds_possibles(graphe: Graphe, departs: list[int], objet: str, h: int = 2, chemins_max: int = 6) -> list[tuple[int, Demonstration, But]]:
    """Les façons de faire un bond de la chaîne de preuves : les plus courts chemins (≤ `h` pas, sorties directes) d'un des nœuds de
    départ vers l'objet du fait, la plus sûre d'abord.

    À quoi ça sert : l'objet du fait précédent peut être plusieurs nœuds (« björk » et « icelandic musician björk », tous deux à un pas du
    morceau « Pluto ») ; un seul porte le fait suivant (`björk →lieu_naissance→ reykjavík`). L'objet peut être écrit plus court par 2Wiki que
    par la base (« Davao » pour `davao city`). Et le niveau large peut trouver une coïncidence plus courte que le vrai nœud (`louis iii count
    of blois` → un « louis » à un pas, quand `louis ii count of blois` est à deux) : c'est le bond suivant qui départage, d'où une liste.
    Exemple : départs [`icelandic musician björk`, `björk`], objet « Reykjavík » → [(`björk`, la démonstration d'un pas `→lieu_naissance→`,
    le but exact)] (rien depuis le premier départ).
    Ce qu'elle fait : pour chaque départ, dans l'ordre donné (le meilleur d'abord), la recherche en largeur vers `But(objet, "exact")` et vers
    `But(objet, "large")` ; les deux sont proposées, la plus courte d'abord, l'exacte d'abord à longueur égale (et le large n'est pas repris
    s'il arrive aux mêmes nœuds que l'exact). Rend des (départ, démonstration, but).
    """
    out: list[tuple[int, Demonstration, But]] = []
    for s in departs:
        options = []
        for rang, niveau in enumerate(("exact", "large")):
            but = But(graphe, objet, niveau)
            d = plus_courts_chemins(graphe, s, but, h=h, sorties_fn=graphe.sorties_directes, chemins_max=chemins_max)
            if d is not None and d.chemins and all(d.buts != o[2].buts for o in options):
                options.append((d.longueur, rang, d, but))
        out += [(s, d, but) for _, _, d, but in sorted(options, key=lambda o: (o[0], o[1]))]
    return out


def demo_guidee(graphe: Graphe, depart: int, chaine: list[tuple[str, str]], h_par_bond: int = 2, chemins_max: int = 6,
                essais_max: int = 64) -> Demonstration | None:
    """La démonstration guidée par les preuves : un plus court chemin par bond de la chaîne (≤ `h_par_bond` pas, sorties directes), de
    l'entité à l'objet du premier bond, puis de là à l'objet du suivant, mis bout à bout. Rien si un bond n'a pas de chemin.

    À quoi ça sert : le plus court chemin vers la réponse seule est souvent une coïncidence — le pays du film au lieu de la nationalité
    de son réalisateur, un saut `closest` en un pas, un lien générique vers le verbe (`→patient→ direct`) : sur le test du 25 octobre,
    358 des 429 « mauvais pas » étaient un premier pas différent de la démonstration, et c'est la démonstration qui était la coïncidence.
    Avec la chaîne de preuves, chaque bond est le fait que la question nomme ; rien de la chaîne n'est employé à l'épreuve.
    Exemple : depuis `polish russian war`, chaîne [("director", "Xawery Żuławski"), ("mother", "Małgorzata Braunek")] →
    `Demonstration(longueur=2, …)` de rôles « patient→agent(direct) · enfant→parent(parent) » ; chaîne [("director", "Li Yang")] (un
    autre film) → `None`.
    Ce qu'elle fait : une recherche en profondeur sur les bonds : pour chaque bond, les façons de le faire (`bonds_possibles`) depuis les
    nœuds d'arrivée du bond précédent (ceux dont le nom est l'objet d'abord, puis ceux qui ne le sont que par un alias ou par le niveau
    large) ; la première suite de bonds qui va jusqu'au bout est gardée (au plus `essais_max` bonds essayés). Quand le bond suivant part
    d'un seul des nœuds d'arrivée, le bond précédent est recalculé vers lui seul : ses bonnes sorties (`bons`) ne mènent plus aux autres
    (avant, elles menaient à tous, et la suite partait toujours du premier chemin trouvé, même quand c'était l'autre nœud qui portait le
    fait suivant). Les bonnes sorties des bonds s'additionnent ; les chemins sont les concaténations de ceux des bonds ; `longueur` est la
    somme ; `buts` ceux du dernier bond.
    """
    essais = [0]

    def suite(k: int, departs: list[int]) -> list[Demonstration] | None:
        if k == len(chaine):
            return []
        for s, d, but in bonds_possibles(graphe, departs, chaine[k][1], h=h_par_bond, chemins_max=chemins_max):
            essais[0] += 1
            if essais[0] > essais_max:
                return None
            reste = suite(k + 1, sorted(d.buts, key=lambda n: (not but.direct(n), n)))
            if reste is not None:
                if reste and len(d.buts) > 1:
                    vers = reste[0].depart
                    restreint = plus_courts_chemins(graphe, s, lambda n, v=vers: n == v, h=d.longueur, sorties_fn=graphe.sorties_directes,
                                                    chemins_max=chemins_max)
                    d = restreint if restreint is not None else d
                return [d] + reste
        return None

    segments = suite(0, [depart])
    if segments is None:
        return None
    bons: dict[int, set[int]] = {}
    chemins: list[list[tuple[int, int]]] = [[]]
    for d in segments:
        for n, v in d.bons.items():
            bons.setdefault(n, set()).update(v)
        chemins = [c1 + c2 for c1 in chemins for c2 in d.chemins][:chemins_max]
    buts = segments[-1].buts if segments else {depart}
    return Demonstration(depart, sum(d.longueur for d in segments), {n: sorted(v) for n, v in bons.items()}, buts, chemins,
                         sum(d.developpes for d in segments), False)


def finale_attendue(q: dict, entites: list[tuple[str, int | None]]) -> str | None:
    """L'action finale juste d'une question à deux entités : « oui » / « non », ou l'entité dont le titre est la réponse."""
    a = q["answer"].strip().lower()
    if a in ("yes", "no"):
        return "oui" if a == "yes" else "non"
    reponses = {q["answer"], PARENTHESE_FINALE.sub("", q["answer"])}
    for k, (texte, _) in enumerate(entites[:2]):
        for t in {texte, PARENTHESE_FINALE.sub("", texte)}:
            # le titre et la réponse, chacun avec et sans sa parenthèse finale : « 1990-Sick (Get 'Em All) » est un titre entier
            if any(meme_reponse(t, a) or meme_reponse(a, t) for a in reponses):
                return f"entite_{k + 1}"
    return None


def exemples_de_demonstration(enc: Encodeur, question: str, demo: Demonstration, k: int, n_entites: int) -> list[Exemple]:
    """Les exemples d'imitation d'une démonstration : pour chaque état le long des chemins (jusqu'à 6), les bonnes sorties ; au but,
    « répondre ici ». Mode `relations` : à chaque état, un exemple de premier niveau (les bonnes relations) et un exemple de second
    niveau par bonne relation à plusieurs cibles (les bonnes cibles)."""
    g = enc.g
    out: list[Exemple] = []
    vus: set[tuple[int, tuple[int, ...]]] = set()

    def ajouter(etat: Etat, justes: set[int]) -> None:
        if g.mode == "plat":
            out.append(enc.encoder(etat, justes=justes))
            return
        out.append(enc.encoder_relations(etat, justes=justes))
        rels = g.relations(etat.courant)
        for ri in sorted({g.position(etat.courant, i)[0] for i in justes if i != CASE_REPONDRE}):
            if ri < len(rels) and len(rels[ri].cibles) > 1:
                out.append(enc.encoder_cibles(Etat(etat.question, etat.depart, etat.courant, list(etat.pas), etat.k, etat.n_entites), rels[ri], justes))

    for chemin in demo.chemins:
        pas: list[Sortie] = []
        courant = demo.depart
        for n, i in chemin:
            cle = (n, tuple(id(s) for s in pas))
            if cle not in vus:
                vus.add(cle)
                ajouter(Etat(question, demo.depart, n, list(pas), k=k, n_entites=n_entites), set(demo.bons[n]))
            s = g.sorties(n)[i]
            pas.append(s)
            courant = s.cible
        cle = (courant, tuple(id(s) for s in pas))
        if cle not in vus:
            vus.add(cle)
            ajouter(Etat(question, demo.depart, courant, list(pas), k=k, n_entites=n_entites), {CASE_REPONDRE})
    return out


def charger(chemin_base: Path, chemin_modele: Path | None = None, k: int = K, mode: str = "plat", sauts: bool = False,
            decision: str = "compose", d: int = 256, couches: int = 2, faisceau: int = 1):
    """La base, le graphe, les plongements (`<base>.plongements.npz`, calculés avant par `plongements.py`), l'encodeur, le réseau. Un modèle
    sauvé impose son mode, ses sauts, sa décision et la forme du réseau (d, couches)."""
    import takalaya
    base = takalaya.Archive.open(str(chemin_base))   # lecture seule, sans copie (plan 1 §4.3)
    pl = Plongements.charger(chemin_base.with_suffix(".plongements.npz"))
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    if chemin_modele is not None:
        sauve = torch.load(chemin_modele, map_location=appareil, weights_only=False)
        forme = sauve.get("forme", {})
        graphe = Graphe(base, k=k, mode=forme.get("mode", mode), sauts=forme.get("sauts", sauts))
        enc = Encodeur(graphe, pl, sauve["roles"], decision=forme.get("decision", decision))
        reseau = ReseauMarcheur(enc.n_roles, d=forme.get("d", 256), couches=forme.get("couches", 2)).to(appareil)
        etat_sauve = dict(sauve["etat"])
        # un modèle sauvé avec moins de traits d'action (avant `via_alias`, par exemple) : les colonnes nouvelles reçoivent un poids nul,
        # le trait est neutre jusqu'au prochain entraînement
        for nom, tenseur in list(etat_sauve.items()):
            courant = reseau.state_dict().get(nom)
            if courant is not None and tenseur.dim() == 2 and tenseur.shape[0] == courant.shape[0] and tenseur.shape[1] < courant.shape[1]:
                # les traits nouveaux s'insèrent AVANT les 7 traits de fin (décision, rang, score) et les 64 colonnes des rôles d'action :
                # la queue garde ses colonnes, sinon le modèle lit le rang là où il attendait le score (mesuré : 49 % → 31 %)
                manque = courant.shape[1] - tenseur.shape[1]
                queue = 7 + 64 if nom.startswith("action.") else 0
                complete = torch.zeros_like(courant)
                complete[:, :tenseur.shape[1] - queue] = tenseur[:, :tenseur.shape[1] - queue]
                complete[:, tenseur.shape[1] - queue + manque:] = tenseur[:, tenseur.shape[1] - queue:]
                etat_sauve[nom] = complete
        reseau.load_state_dict(etat_sauve, strict=False)                    # un modèle d'avant le vérificateur n'a pas sa tête
        reseau.verif_entraine = bool(forme.get("verif_entraine", False))
    else:
        graphe = Graphe(base, k=k, mode=mode, sauts=sauts)
        enc = Encodeur(graphe, pl, decision=decision)
        reseau = ReseauMarcheur(enc.n_roles, d=d, couches=couches).to(appareil)
    reseau.eval()
    forme_sauvee = sauve.get("forme", {}) if chemin_modele is not None else {}
    return base, graphe, enc, Marcheur(graphe, enc, reseau, appareil, faisceau=int(forme_sauvee.get("faisceau", faisceau)),
                                       seuil=float(forme_sauvee.get("seuil", 0.0)))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--modele", type=Path, default=None)
    p.add_argument("--depart", choices=["titres", "question"], default="titres")
    args = p.parse_args(argv)
    base, graphe, enc, marcheur = charger(args.base, args.modele)
    depart = Depart(base, args.depart)
    if args.question:
        entites = depart.entites(args.question)
        print("entités :", entites)
        with torch.no_grad():
            r = marcheur.repondre_lot([(args.question, None, entites)])[0]
        print(marcheur.lire(r))


if __name__ == "__main__":
    main()
