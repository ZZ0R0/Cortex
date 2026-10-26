#!/usr/bin/env python3
"""Les liens `alias` entre deux entités distinctes : une passe sur la base, après la consolidation et avant les précisions, qui les
remet à 0 et écrit à la place `precise` / `generalise` quand l'un des deux noms est contenu dans l'autre (PLAN-INTELLECT §8.8,
« Les homonymes absorbés par les alias »).

À quoi ça sert : `alias` veut dire « la même chose écrite autrement ». Les lecteurs le traversent sans compter de saut : le banc
(`couverture.Chemins.gratuits`), la couverture, le marcheur (`Marcheur.alias`). Or l'ingestion écrit aussi des `alias` vers un nom court
que plusieurs personnes portent. L'article d'Henri IV de France écrit `henry iv of france →alias→ henry iv` (sa forme courte) ; douze
autres noms longs ont le même alias (`emperor henry iv`, `henry iv of castile`, `henry iv duke of limburg`…). Le nœud `henry iv` porte
alors les faits de tous les Henri IV que les autres articles nomment ainsi : le banc lisait « agnes of poitou » (la mère de l'empereur
Henri IV) comme mère d'Henri IV de France. Sur la base canonique du 26 octobre 2026, 1 088 faits « juste ambigu / juste non lu » avaient
leur valeur fausse dominante portée par un autre sujet ; 174 venaient d'un `alias` de ce genre (consolidation 73, parenté 53, identité 25,
sujet au titre 17, première phrase 13) — les autres, d'heuristiques du banc (`banc_extracteur.titres_apparentes`, corrigée à part).

Ce qu'elle fait, pour chaque lien `alias` de compte non nul entre deux notions A et B :

1. **nœud partagé** : un nom court N dont les voisins par `alias` (les deux sens) qui le contiennent (`contenu`) comptent deux noms qui ne
   peuvent pas être la même personne (`meme_entite_possible` : les mots porteurs de l'un ne sont pas dans ceux de l'autre, ou les rangs
   diffèrent) — `henry iv` (voisins `henry iv of france` et `henry iv of castile`), `james tuchet` (`… 5th earl of castlehaven`, `… 6th earl
   of castlehaven`). Ses liens `alias` vers ces noms plus longs sont retirés (pas ceux vers une autre graphie : « henri iv ») ;
2. **deux articles** : A et B sont chacun le nœud d'un article du corpus (`entites.cle_du_sujet` d'un titre), et pas du même —
   `jérôme bonaparte` / `jérôme napoléon bonaparte`, `wrong turn` / `wrong turn 5: bloodlines`, `henry ford` / `henry ford ii` ; ou B est la
   clé d'un article et A sa forme courte partagée (`david stiff` / `david stiff (basketball)`, l'ancien lien de `operations_a_la_cle`) ;
3. **nom ambigu** (`CORTEX_HOMONYMES=…,ambigu`, coupée par défaut, mesurée à part) : le plus court des deux n'a qu'un mot porteur
   (`afonso iii`, `maria`) — un prénom et un rang désignent trop de personnes (`precisions.nom_assez_long`).

Un lien retiré passe à 0 (`replace` : rien n'est supprimé, D15) ; si les mots porteurs du plus court sont dans ceux du plus long et que
les rangs s'accordent, `court →precise→ long` et `long →generalise→ court` sont écrits (compte 1, s'ils n'existent pas déjà) : un saut
ordinaire pour le marcheur, que le banc ne traverse pas.

Les drapeaux, pour la mesure témoin dans le même état de l'arbre : `CORTEX_SANS_HOMONYMES=1` (rien n'est fait) ;
`CORTEX_HOMONYMES=partage,articles` (les règles actives ; par défaut `REGLES_PAR_DEFAUT`).
"""

from __future__ import annotations

import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from ingestion.precisions import ROLE_GENERALISE, ROLE_PRECISE, mots_de_graphie, mots_porteurs, rangs, rangs_compatibles  # noqa: E402

ROLE_ALIAS = "alias"
REGLES = ("partage", "articles", "ambigu")
REGLES_PAR_DEFAUT = ("partage", "articles")
EXEMPLES_MAX = 30


def regles_actives() -> set[str]:
    """Les règles à appliquer, lues dans l'environnement.

    Exemple : sans variable → {"partage", "articles"} ; `CORTEX_HOMONYMES=partage,articles,ambigu` → les trois ;
    `CORTEX_SANS_HOMONYMES=1` → set().
    """
    if os.environ.get("CORTEX_SANS_HOMONYMES", "") not in ("", "0"):
        return set()
    demande = os.environ.get("CORTEX_HOMONYMES", "")
    return {r for r in REGLES if r in demande.split(",")} if demande else set(REGLES_PAR_DEFAUT)


def porteurs(nom: str) -> frozenset[str]:
    """Les mots qui désignent la personne, sans titre, particule ni rang (`precisions.mots_porteurs`).
    Exemple : « henry iv of france » → {henry, france} ; « emperor henry iv » → {henry} ; « james tuchet 6th earl of castlehaven » →
    {james, tuchet, castlehaven}."""
    return frozenset(mots_porteurs(mots_de_graphie(nom)))


def meme_entite_possible(a: str, b: str) -> bool:
    """Deux noms peuvent-ils désigner la même personne ? Vrai si les mots porteurs de l'un sont tous dans ceux de l'autre et que les rangs
    s'accordent (`precisions.rangs_compatibles`).

    À quoi ça sert : décider qu'un nœud court est partagé. « emperor henry iv » et « henry iv of france » : {henry} ⊂ {henry, france}, mêmes
    rangs → possible (un titre en plus ne fait pas une autre personne) ; « henry iv of france » et « henry iv of castile » : ni l'un ni
    l'autre → deux personnes ; « james tuchet 5th earl of castlehaven » et « … 6th earl … » : rangs différents → deux personnes.
    """
    pa, pb = porteurs(a), porteurs(b)
    if not pa or not pb:
        return False
    court, long_ = (a, b) if len(pa) <= len(pb) else (b, a)
    if not rangs_compatibles(mots_de_graphie(court), mots_de_graphie(long_)):
        return False
    return pa <= pb or pb <= pa


def le_plus_court(a: str, b: str) -> tuple[str, str]:
    """(court, long) : le moins de mots porteurs, puis le moins de mots, puis le moins de caractères.
    Exemple : (« henry iv of france », « henry iv ») → (« henry iv », « henry iv of france »)."""
    cle = lambda n: (len(porteurs(n)), len(mots_de_graphie(n)), len(n))  # noqa: E731
    return (a, b) if cle(a) <= cle(b) else (b, a)


def contenu(court: str, long_: str) -> bool:
    """Le nom court est-il une écriture moins précise du long (mots porteurs inclus, rangs accordés) ? Décide si `precise` remplace l'alias.
    Exemple : (« henry iv », « henry iv of france ») → vrai ; (« jérôme bonaparte », « jérôme napoléon bonaparte ») → vrai ;
    (« countess lerchenfeld », « marie antoinette ») → faux (rien n'est écrit à la place)."""
    pc, pl = porteurs(court), porteurs(long_)
    return bool(pc) and pc <= pl and rangs_compatibles(mots_de_graphie(court), mots_de_graphie(long_))


class Homonymes:
    """La passe sur une base takalaya vivante.

    Exemple : `Homonymes(base, titres).appliquer()` → {"alias_retires": 2 410, "par_regle": {"partage": 1 980, …}, "precises_ecrits": 2 100,
    "exemples": {…}}.
    """

    def __init__(self, base, titres: list[str] | None = None, regles: set[str] | None = None) -> None:
        self.base = base
        self.regles = regles_actives() if regles is None else regles
        self.role_alias = base.vocabulary_id(ROLE_ALIAS)
        self.compteurs: Counter = Counter()
        self.exemples: dict[str, list[list[str]]] = defaultdict(list)
        # le nœud de chaque article : sa clé (`cle_du_sujet` : le titre complet pour un homonyme, la forme courte sinon)
        self.articles: dict[str, set[str]] = defaultdict(set)
        # la forme courte partagée de chaque clé à parenthèse : « fame (1936 film) » → « fame »
        self.forme_courte_de_la_cle: dict[str, str] = {}
        if titres:
            from ingestion.entites import cle_du_sujet, forme_du_titre
            for t in titres:
                if not t:
                    continue
                cle, courte = cle_du_sujet(t), forme_du_titre(t)
                self.articles[cle].add(t)
                if cle != courte:
                    self.forme_courte_de_la_cle[cle] = courte

    def liens_alias(self) -> list[tuple[int, int, int]]:
        """Tous les liens `alias` de compte non nul : [(source, cible, compte)], en un passage sur les ids."""
        if self.role_alias is None:
            return []
        out = []
        for ident in range(self.base.allocated()):
            if self.base.is_compound(ident):
                continue
            for cible, n in self.base.links(ident, self.role_alias):
                if n > 0 and cible != ident:
                    out.append((ident, cible, n))
        return out

    def noeuds_partages(self, voisins: dict[int, set[int]]) -> set[int]:
        """Les noms courts dont deux voisins par `alias` qui les contiennent ne peuvent pas être la même personne (règle 1).
        Exemple : `henry iv` (voisins `henry iv of france`, `henry iv of castile`, `emperor henry iv`…) → dedans ; `edward iii` (voisins
        `king edward iii`, `edward iii of england` : {edward} ⊂ {edward, england}) → dehors ; `henry iv of france` (voisins `henry iv`,
        `henri iv` : aucun ne le contient) → dehors."""
        partages = set()
        for n, vs in voisins.items():
            nom = self.base.name(n) or ""
            noms = sorted({x for x in (self.base.name(v) or "" for v in vs) if x and x != nom and contenu(nom, x)})
            if len(noms) < 2:
                continue
            if any(not meme_entite_possible(a, b) for i, a in enumerate(noms) for b in noms[i + 1:]):
                partages.add(n)
        return partages

    def deux_articles(self, a: str, b: str) -> bool:
        """Règle 2 : A et B sont les nœuds de deux articles différents, ou l'un est la forme courte partagée de la clé de l'autre.
        Exemple : (« henry ford », « henry ford ii ») → vrai si les deux sont des titres du corpus ; (« david stiff », « david stiff
        (basketball) ») → vrai ; (« charles saunders », « charles joel saunders ») → faux (un seul est un article)."""
        if self.forme_courte_de_la_cle.get(a) == b or self.forme_courte_de_la_cle.get(b) == a:
            return True
        ta, tb = self.articles.get(a), self.articles.get(b)
        return bool(ta) and bool(tb) and not (ta & tb)

    def appliquer(self) -> dict:
        """Retire les liens `alias` entre entités distinctes ; rend le rapport (comptes par règle, exemples)."""
        t0 = time.time()
        if not self.regles or self.role_alias is None:
            return {"regles": sorted(self.regles), "alias_retires": 0, "duree_s": 0.0}
        base = self.base
        liens = self.liens_alias()
        voisins: dict[int, set[int]] = defaultdict(set)
        for s, c, _ in liens:
            voisins[s].add(c)
            voisins[c].add(s)
        partages = self.noeuds_partages(voisins) if "partage" in self.regles else set()
        role_precise = role_generalise = None
        for s, c, n in liens:
            nom_s, nom_c = base.name(s) or "", base.name(c) or ""
            court, long_ = le_plus_court(nom_s, nom_c)
            regle = None
            if (s in partages and contenu(nom_s, nom_c)) or (c in partages and contenu(nom_c, nom_s)):
                regle = "partage"
            elif "articles" in self.regles and self.deux_articles(nom_s, nom_c):
                regle = "articles"
            elif "ambigu" in self.regles and len(porteurs(court)) < 2:
                regle = "ambigu"
            if regle is None:
                continue
            base.replace(s, self.role_alias, c, 0)
            self.compteurs["alias_retires"] += 1
            self.compteurs[f"regle_{regle}"] += 1
            ecrit = ""
            if contenu(court, long_):
                if role_precise is None:
                    role_precise, role_generalise = base.role(ROLE_PRECISE), base.role(ROLE_GENERALISE)
                i_court, i_long = (s, c) if court == nom_s else (c, s)
                if not base.weight(i_court, role_precise, i_long):
                    base.accumulate(i_court, role_precise, i_long, 1)
                    base.accumulate(i_long, role_generalise, i_court, 1)
                    self.compteurs["precises_ecrits"] += 1
                ecrit = "precise"
            if len(self.exemples[regle]) < EXEMPLES_MAX:
                self.exemples[regle].append([nom_s, "alias", nom_c, ecrit or "retiré"])
        return {"regles": sorted(self.regles), "alias_lus": len(liens), "noeuds_partages": len(partages),
                "alias_retires": self.compteurs["alias_retires"],
                "par_regle": {r: self.compteurs[f"regle_{r}"] for r in REGLES if self.compteurs[f"regle_{r}"]},
                "precises_ecrits": self.compteurs["precises_ecrits"], "exemples": dict(self.exemples),
                "duree_s": round(time.time() - t0, 1)}


def separer_si_demande(base, titres: list[str] | None) -> dict:
    """L'appel de `vers_takalaya.main`, après la consolidation et avant les précisions : la passe, sauf `CORTEX_SANS_HOMONYMES=1`.
    Exemple : `rapport["homonymes"] = separer_si_demande(base, tous_les_titres)` → imprime « │  homonymes    2 410 alias retirés … »."""
    if not regles_actives():
        print("│  homonymes    coupés (CORTEX_SANS_HOMONYMES)")
        return {"regles": [], "alias_retires": 0}
    rapport = Homonymes(base, titres).appliquer()
    resume = " · ".join(f"{r} {n:,}" for r, n in rapport.get("par_regle", {}).items())
    print(f"│  homonymes    {rapport['alias_retires']:,} alias retirés sur {rapport.get('alias_lus', 0):,} ({resume}), "
          f"{rapport.get('precises_ecrits', 0):,} precise/generalise à la place, en {rapport['duree_s']:.0f} s")
    return rapport
