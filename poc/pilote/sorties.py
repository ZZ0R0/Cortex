"""Les sorties génériques de la prose de 2Wiki : ce qu'un nœud a réellement dans la base, sans la table des 28 relations
(PLAN-REFLEXION §2.2, §5 point 5, §16).

À quoi ça sert : jusqu'ici, sur 2Wiki, `follow` passait par la table figée du banc (`mesures.banc_extracteur.RELATIONS_TAKALAYA`) :
`director` → l'événement `direct{patient: film, agent: X}`, `date of birth` → le lien `naissance` ou `bear{…, moment}`… ; le pilote ne
pouvait suivre que ces 28 noms, et chacun cachait des règles (le nœud étendu à ses graphies, le repli `precise` / `generalise`, les rôles
stricts de `father`, l'union de plusieurs têtes pour `educated at`). Ici, les sorties d'un nœud sont celles que takalaya a pour lui, comme
sur la base à calques (`etat.SortiesGeneriques`) :

- chaque **rôle de lien** du nœud (`naissance`, `lieu_naissance`, `nationalite`, `alias`, `generalise`, `dans`…), les rangs regroupés ;
- chaque **couple (verbe, rôle)** d'un composé où le nœud tient un rôle, écrit `tête/rôle du nœud/autre rôle` : `direct/patient/agent` (le
  film est le patient d'un `direct` dont l'agent est le réalisateur), `parent/enfant/mere`, `parent/enfant/parent` (un parent sans sexe),
  `bear/agent/moment` ;
- les **alias entrants** (§16.7), écrits `alias←` : les nœuds qui pointent vers le nœud par `alias`. Un alias entrant n'est pas un lien du
  nœud (« john the fearless duke burgundy →alias→ john the fearless » est un lien du premier, pas du second) ; la table le suivait en
  cachette (`Banc.etendre` : les alias dans les deux sens). Les sources lues sont bornées (`SOURCES_MAX`, comme `couverture.gratuits`).

Seuls les faits de compte positif comptent, et une sortie n'est présentée que si elle mène à au moins une valeur autre que le nœud. Les
sorties sont rangées de la plus comptée à la moins comptée (puis par nombre de valeurs, puis par nom : l'ordre est déterministe) ; les
`SORTIES_PROSE_MAX` premières sont présentées au réseau. **Suivre une sortie** rend ses valeurs, de la plus comptée à la moins comptée,
les graphies d'une même valeur regroupées (`requetes.Executeur.regrouper` : « Xi'an, Shaanxi (1) ; Xi'an (1) » → une valeur) — rien
d'autre : le nœud n'est pas étendu à ses graphies (suivre `alias` est une action du pilote), aucune sortie n'est préférée à une autre.

Exemple réel (dev, base `2wiki-contextes.rkyv`) : « Xawery Żuławski » (#108) a 27 sorties ; les premières : `agent` (15), `direct/agent/
patient` (9), `enfant` (6), `naissance` (5), `lieu_naissance` (4), `nationalite` (3), `epoux` (3), `parent/enfant/pere` (3)…, et
`parent/enfant/mere` (2) ; `suivre(108, "parent/enfant/mere")` → [(#131 Małgorzata Braunek, 2)].

Le coût : un passage sur les liens et les occurrences du nœud (au plus `OCCURRENCES_MAX`, la borne du banc), gardé en cache.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from cortex.transition_v3 import premieres_sources  # noqa: E402
from intellect.requetes import RELATIONS_TAKALAYA, VALEURS_MAX, Executeur, Resultat, ecrire_resultat  # noqa: E402

SORTIES_PROSE_MAX = 48       # les sorties présentées d'un nœud de la prose (sur 2 000 questions du dev, 7 pas sur 4 400 veulent une sortie au-delà)
OCCURRENCES_MAX = 3000       # les occurrences lues d'un nœud (un moyeu, « united states », en a des dizaines de milliers) : la borne du banc
ROLES_NON_SORTIES = frozenset({"octet"})    # la place d'un nœud dans le texte n'est pas une sortie (sur la prose, `dans` est l'englobant)
CACHE_MAX = 100_000          # les nœuds gardés en cache (au-delà, le cache est vidé)
ALIAS_ENTRANT = "alias←"     # §16.7 : les nœuds dont le nœud est l'alias (le lien `alias` lu à l'envers)
SOURCES_MAX = 200            # les sources lues d'un nœud pour trouver ses alias entrants (la borne de `couverture.gratuits`)
# les sorties qui mènent au même nom écrit autrement (la table les suivait en cachette) ; l'alias entrant en dernier : les conversions qui
# passaient par une autre graphie ne changent pas
GRAPHIES = ("alias", "generalise", "precise", "dans", ALIAS_ENTRANT)


def carte_de_relation(relation: str) -> frozenset[str]:
    """Les sorties génériques qui portent une relation de la table de 2Wiki : ses rôles de lien, et chaque couple (tête, rôle du sujet,
    rôle de l'objet) de ses événements. Sert seulement à convertir les démonstrations de la politique (qui suit la table) et à mesurer ;
    le pilote ne voit jamais cette carte. Exemple : « director » → {direct/patient/agent} ; « mother » → {parent/enfant/mere,
    parent/enfant/parent} ; « date of birth » → {naissance, bear/agent/moment, bear/patient/moment}."""
    table = RELATIONS_TAKALAYA[relation]
    sortie = set(table["liens"])
    for tete, roles_sujet, roles_objet in table["evenements"]:
        sortie |= {f"{tete}/{a}/{o}" for a in roles_sujet for o in roles_objet}
    return frozenset(sortie)


CARTES = {r: carte_de_relation(r) for r in RELATIONS_TAKALAYA}


def strictes_de_relation(relation: str) -> frozenset[str]:
    """Les sorties de la carte que la table lit en premier (ses rôles stricts, ses têtes strictes) : pour « father », `parent/enfant/pere`
    (et non `parent/enfant/parent`, un parent sans sexe, que la table ne lit jamais pour father) ; pour « publication date », le lien
    `publication` (et non `moment`) ; pour « composer », `compose/patient/agent` (et non `write/…`). Sert à choisir, dans la conversion des
    démonstrations, la sortie qui dit ce que la relation dit quand plusieurs rendent la même valeur."""
    table = RELATIONS_TAKALAYA[relation]
    stricts = table.get("stricts")
    tetes = table.get("tetes_strictes")
    sortie = {r for r in table["liens"] if stricts is None or r in stricts}
    for tete, roles_sujet, roles_objet in table["evenements"]:
        if tetes is not None and tete not in tetes:
            continue
        sortie |= {f"{tete}/{a}/{o}" for a in roles_sujet for o in roles_objet if stricts is None or o in stricts}
    return frozenset(sortie)


STRICTES = {r: strictes_de_relation(r) for r in RELATIONS_TAKALAYA}


class SortiesDeLaProse:
    """Les sorties génériques d'un nœud de la prose et leurs valeurs (voir le docstring du module). `ex` : un `requetes.Executeur` (pour
    `base`, `date_iso`, `regrouper`). Appelée sur un nœud, rend le tuple des sorties présentées (vide pour un composé ou une date)."""

    def __init__(self, ex, maximum: int = SORTIES_PROSE_MAX) -> None:
        self.ex = ex
        self.b = ex.base
        self.maximum = maximum
        self.noms: dict[int, str] = {}
        self.cache: dict[int, dict[str, Counter]] = {}
        self.cache_suivre: dict[tuple[int, str], list[tuple[int, int]]] = {}
        self.cache_presentees: dict[int, tuple[str, ...]] = {}
        self.role_alias = ex.banc.role_id.get("alias")

    def nom_du_role(self, r: int) -> str:
        """Le rôle sans son rang : « corps#3 » → « corps »."""
        if r not in self.noms:
            self.noms[r] = (self.b.name(r) or f"#{r}").split("#", 1)[0]
        return self.noms[r]

    def valeurs_brutes(self, n: int) -> dict[str, Counter]:
        """Sortie → Counter(valeur → compte), en un passage sur les liens et les occurrences de n (faits de compte positif)."""
        if n in self.cache:
            return self.cache[n]
        if len(self.cache) >= CACHE_MAX:          # la mémoire d'un ouvrier reste bornée (le résultat ne dépend pas du cache)
            self.oublier()
        b = self.b
        d: dict[str, Counter] = {}
        if not b.is_compound(n):
            for r, cible, compte in b.links_typed(n):
                if compte <= 0 or cible is None or cible == n:
                    continue
                nom = self.nom_du_role(r)
                if nom not in ROLES_NON_SORTIES:
                    d.setdefault(nom, Counter())[cible] += compte
            if self.role_alias is not None:
                for source, _ in premieres_sources(b, n, SOURCES_MAX):
                    if source == n or b.is_compound(source):
                        continue
                    compte = b.weight(source, self.role_alias, n) or 0
                    if compte > 0:
                        d.setdefault(ALIAS_ENTRANT, Counter())[source] += compte
            for ev in b.occurrences_all(n)[:OCCURRENCES_MAX]:
                if not b.is_compound(ev):
                    continue
                compte = b.compound_count(ev) or 0
                if compte <= 0:
                    continue
                parties = [(self.nom_du_role(r), x) for r, x in b.parts(ev)]
                miens = [r for r, x in parties if x == n and r not in ROLES_NON_SORTIES]
                if not miens:
                    continue
                tete = b.name(b.head(ev)) or "?"
                for mien in dict.fromkeys(miens):
                    for autre, x in parties:
                        if x != n and autre not in ROLES_NON_SORTIES:
                            d.setdefault(f"{tete}/{mien}/{autre}", Counter())[x] += compte
        self.cache[n] = d
        return d

    def toutes(self, n: int) -> list[str]:
        """Toutes les sorties de n, la plus comptée d'abord (puis le plus de valeurs, puis le nom)."""
        d = self.valeurs_brutes(n)
        return sorted(d, key=lambda s: (-sum(d[s].values()), -len(d[s]), s))

    def __call__(self, n: int | None) -> tuple[str, ...]:
        if n is None:
            return ()
        if n not in self.cache_presentees:
            if self.b.is_compound(n) or self.ex.date_iso(n) is not None:
                self.cache_presentees[n] = ()
            else:
                self.cache_presentees[n] = tuple(self.toutes(n)[:self.maximum])
        return self.cache_presentees[n]

    def suivre(self, n: int, sortie: str) -> list[tuple[int, int]]:
        """Les valeurs d'une sortie : [(nœud, compte)], la plus comptée d'abord, les graphies d'une même valeur regroupées — sauf pour une
        sortie de graphie (`GRAPHIES`, §16.7) : ses valeurs sont toutes des graphies du nœud, les regrouper n'en montrerait qu'une.
        Exemple : `alias` de « bolesław iii wrymouth duke of poland » → « bolesław iii wrymouth duke poland (2) ; bolesław iii wrymouth (2) ;
        bolesław iii wrymouth duke (2) » (regroupées : la première seule, au compte 6 ; le père n'est écrit que sous la deuxième)."""
        cle = (n, sortie)
        if cle not in self.cache_suivre:
            c = self.valeurs_brutes(n).get(sortie)
            tries = sorted(c.items(), key=lambda x: (-x[1], x[0])) if c else []
            self.cache_suivre[cle] = tries if sortie in GRAPHIES else self.ex.regrouper(tries) if tries else []
        return self.cache_suivre[cle]

    def oublier(self) -> None:
        """Vide les caches (après une modification de la base : le test d'éditabilité)."""
        self.cache.clear()
        self.cache_suivre.clear()
        self.cache_presentees.clear()


FOLLOW = re.compile(r"follow\s+([#$]\d+)\s+(.+?)\s*")


class ExecuteurGenerique(Executeur):
    """L'exécuteur de la prose de 2Wiki où `follow #n <sortie>` suit une sortie générique (`SortiesDeLaProse`) ; tout le reste (`resolve`,
    `compare`, `same`, `duration`, la conversation) est celui de `requetes.Executeur`. Le résultat a la forme d'avant : « #131 Małgorzata
    Braunek (2) person » (avec la nature en monde B), et, dans une conversation, chaque valeur est écrite comme fait du tour (sa relation
    est le nom de la sortie : `direct/patient/agent`).

    Exemple : `ex = ExecuteurGenerique(base, graphies, titres=titres, natures=True)` ; `ex.executer("follow #367 direct/patient/agent", s)`
    → « #108 Xawery Żuławski (3) person »."""

    def __init__(self, *args, sorties_max: int = SORTIES_PROSE_MAX, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.sorties = SortiesDeLaProse(self, sorties_max)

    def _executer(self, requete: str, session):
        m = FOLLOW.fullmatch(requete.strip())
        if m is None or m.group(2) in RELATIONS_TAKALAYA:
            return super()._executer(requete, session)
        sujet = session.reperes.get(m.group(1))
        if sujet is None:
            return Resultat(f"error: unknown {m.group(1)}", appel="follow", erreur="repère inconnu")
        if sujet.noeud is None:
            return Resultat("error: malformed query", appel="follow", erreur="malformed")
        sortie = m.group(2)
        valeurs = [self.valeur(i, n, self.natures) for i, n in self.sorties.suivre(sujet.noeud, sortie)[:VALEURS_MAX]]
        for v in valeurs:
            session.reperes[v.repere] = v
        r = Resultat(" ; ".join(v.rendu() for v in valeurs) or "none", "follow", [sujet, sortie], valeurs)
        if session.conversation is not None and valeurs:
            ecrire_resultat(session.conversation, r, requete, self.nom_de_base)
        return r

    def oublier(self) -> None:
        super().oublier()
        self.sorties.oublier()
