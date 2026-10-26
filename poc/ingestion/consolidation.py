#!/usr/bin/env python3
"""La consolidation : une passe sur la base, après l'ingestion et avant le sommeil, qui ramène à une valeur les relations qui n'en
admettent qu'une (PLAN-INTELLECT §7.4, « La consolidation »).

    .venv/bin/python poc/ingestion/consolidation.py --base poc/data/takalaya/2wiki-contextes.rkyv --mesure
    .venv/bin/python poc/ingestion/consolidation.py --base poc/data/takalaya/2wiki-contextes.rkyv --sortie /tmp/consolidee.rkyv

À quoi ça sert : l'ingestion écrit chaque fait lu, de chaque source (les règles, l'extracteur général, le lecteur appris) et de chaque
article. Une même personne reçoit alors plusieurs valeurs d'une relation qui n'en a qu'une. Sur 2wiki-contextes (26 octobre 2026),
10 295 des 22 240 enfants d'un événement `parent{enfant: E, pere: X}` ont plusieurs pères ; « Joan II of Navarre » a pour pères
`louis x`, `louis x france`, `louis x france king france` (trois graphies du même homme), `philip v` et `joan` (deux erreurs de
lecture). Le répondeur composé (`intellect/compose.py`) refuse alors de choisir (« ambigu : father », 1 475 questions du dev).

Ce qu'elle fait, pour chaque sujet et chaque relation fonctionnelle (`RELATIONS`) qui a deux valeurs ou plus, aux comptes non nuls :

1. elle range les valeurs en **grappes** : une grappe est une valeur maximale et les valeurs qui en sont une forme réduite — pour une
   personne, une graphie dont les mots sont dans ceux de la maximale (« louis x » dans « louis x france ») ; pour une date, la même
   date moins précise (« 1904 » sous « 1904-04-08 ») ; pour un lieu, une graphie de mêmes mots (« berlin- » et « berlin ») ou un
   maillon de la chaîne (« michigan » sous « saginaw michigan », ou par un lien `dans`). Une valeur réduite de deux maximales
   différentes (« john » sous « john smith » et « john doe ») n'est dans aucune : on ne la touche pas ;
2. règle **graphies** (a) et règle **dates** (b) : dans une grappe, une seule valeur reste lue — pour une personne la canonique
   (`identite.canonique_connue`, sinon la plus longue), les autres reçoivent un lien `canonique →alias→ autre` ; pour une date, la plus
   précise ; pour un lieu, seules les graphies de mêmes mots sont fusionnées (un maillon n'est pas un alias de sa chaîne) ;
3. règle **choix** (c) : entre grappes incompatibles, celle écrite dans l'article du sujet (la provenance d'un événement est le
   document qui l'a écrit ; un lien de profil n'en a pas) gagne ; à défaut, la plus comptée (somme des comptes de la grappe) ; à
   égalité, toutes les premières restent. Un sujet dont les faits viennent de deux articles homonymes (« Philip of Ibelin (died
   1318) » et « Philip of Ibelin (1180–1227) » : une seule notion `philip of ibelin`) n'est pas tranché.

Rien n'est supprimé : un fait perdant passe à compte 0 (`replace` pour un lien, `set_compound_count` pour un événement). Il reste
visible (D15) ; les lecteurs (`compose.py`, le banc) ignorent les comptes nuls.

Les drapeaux, pour la mesure témoin dans le même état de l'arbre : `CORTEX_SANS_CONSOLIDATION=1` (rien n'est fait) ;
`CORTEX_CONSOLIDATION=graphies,dates,choix` (les règles actives, toutes par défaut) ; `CORTEX_CONSOLIDATION_RELATIONS=naissance,mort`
(les relations traitées ; par défaut le père et la mère, `RELATIONS_PAR_DEFAUT` : sur les dates et les lieux, les règles ont été
mesurées sans gain).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from ingestion.entites import cle_du_sujet  # noqa: E402
from ingestion.identite import normaliser  # noqa: E402

LANGUE_DOCUMENTS = "doc"
# les relations qui n'admettent qu'une valeur, et leur genre : par lien de profil (`sujet →rôle→ valeur`) ou par l'événement `parent`
RELATIONS_PAR_LIEN = {"naissance": "date", "mort": "date", "publication": "date", "lieu_naissance": "lieu", "lieu_mort": "lieu"}
RELATIONS_PAR_PARENT = {"pere": "personne", "mere": "personne"}
RELATIONS = tuple(RELATIONS_PAR_PARENT) + tuple(RELATIONS_PAR_LIEN)
# les relations traitées par défaut : le père et la mère. Sur les dates et les lieux, mesuré le 26 octobre 2026 (2wiki-contextes) : la
# règle choix fait perdre au banc 24 faits justes de dates et 27 de lieux sans rien gagner au répondeur (il lit déjà le lien le plus
# compté) ; la règle dates seule ne change pas le banc et coûte 2 réponses justes au répondeur. Elles restent appelables :
# `CORTEX_CONSOLIDATION_RELATIONS=naissance,mort,publication,lieu_naissance,lieu_mort`.
RELATIONS_PAR_DEFAUT = tuple(RELATIONS_PAR_PARENT)
# mesurées, jamais consolidées : plusieurs valeurs y sont légitimes (double nationalité, coproduction)
RELATIONS_MESUREES_SEULEMENT = ("nationalite", "pays")
REGLES = ("graphies", "dates", "choix")
EXEMPLES_MAX = 20


# ── les drapeaux ──

def regles_actives() -> set[str]:
    """Les règles de consolidation à appliquer, lues dans l'environnement.

    À quoi ça sert : mesurer chaque règle seule, et le témoin sans aucune, sur la même base.
    Exemple : sans variable → {"graphies", "dates", "choix"} ; `CORTEX_CONSOLIDATION=choix` → {"choix"} ; `CORTEX_SANS_CONSOLIDATION=1` → set().
    Ce qu'elle fait : `CORTEX_SANS_CONSOLIDATION` non vide et différent de « 0 » coupe tout ; sinon `CORTEX_CONSOLIDATION` (des noms
    séparés par des virgules) restreint `REGLES`.
    """
    if os.environ.get("CORTEX_SANS_CONSOLIDATION", "") not in ("", "0"):
        return set()
    demande = os.environ.get("CORTEX_CONSOLIDATION", "")
    return {r for r in REGLES if not demande or r in demande.split(",")}


def relations_actives() -> tuple[str, ...]:
    """Les relations à consolider : `CORTEX_CONSOLIDATION_RELATIONS` (des noms de `RELATIONS` séparés par des virgules), sinon
    `RELATIONS_PAR_DEFAUT`. Exemple : sans variable → ("pere", "mere") ; `CORTEX_CONSOLIDATION_RELATIONS=naissance` → ("naissance",)."""
    demande = os.environ.get("CORTEX_CONSOLIDATION_RELATIONS", "")
    return tuple(r for r in RELATIONS if r in demande.split(",")) if demande else RELATIONS_PAR_DEFAUT


# ── les valeurs d'un sujet ──

@dataclass
class Valeur:
    """Une valeur d'une relation pour un sujet, avec les faits qui la portent.

    Exemple : pour `joan ii of navarre` et `pere`, la valeur `louis x` (id 5120) portée par l'événement 40211 au compte 1, écrit dans
    l'article « Joan II of Navarre » : `Valeur(5120, "louis x", 1, evenements=[40211], documents={"joan ii of navarre"})`.
    """
    ident: int
    nom: str
    compte: int
    evenements: list[int] = field(default_factory=list)   # les événements `parent` qui la portent (vide pour un lien)
    documents: set[str] = field(default_factory=set)      # les nœuds sujets (`cle_du_sujet`) des articles qui l'ont écrite
    date: str = ""                                        # « 19040408 » pour une date


def mots_du_nom(nom: str) -> frozenset[str]:
    """Les mots d'un nom, écrits comme un titre d'article : « Renée Saint- Cyr » → {renée, saint, cyr} ; « berlin- » → {berlin}."""
    return frozenset(normaliser(nom).split())


def valeur_de_date(base, quantite: int) -> str:
    """La date AAAAMMJJ d'une quantité `date{valeur: n}` sur huit chiffres, ou "" si ce n'est pas une date.
    Exemple : `date{valeur: 19040408}` → "19040408" ; `date{valeur: 370000}` (l'an 37) → "00370000"."""
    if not base.is_compound(quantite) or base.head(quantite) != base.id("date"):
        return ""
    n = base.part(quantite, base.vocabulary_id("valeur"))
    v = None if n is None else base.numeric(n)
    return "" if v is None else f"{int(v):08d}"


def date_sous(courte: str, longue: str) -> bool:
    """La date `courte` est-elle la date `longue` écrite avec moins de précision ?
    Exemple : « 19040000 » sous « 19040408 » → vrai ; « 19040400 » sous « 19040408 » → vrai ; « 19040000 » sous « 19050408 » → faux ;
    une date sous elle-même → faux."""
    if courte == longue or courte[:4] != longue[:4]:
        return False
    if courte[4:] == "0000":
        return longue[4:] != "0000"
    return courte[6:] == "00" and courte[4:6] == longue[4:6] and longue[6:] != "00"


def fragment_du_sujet(nom_valeur: str, mots_sujet: frozenset[str]) -> bool:
    """La valeur n'est-elle qu'un morceau du nom du sujet, sans autre nom propre que son prénom ?

    À quoi ça sert : la parenté lit souvent le sujet lui-même comme son père (« robert count » pour `robert count of eu`, « 1st duke » pour
    `george fitzroy 1st duke of northumberland`). Mais un père porte souvent le nom de son fils : « george nevill » est bien le père de
    `george nevill 12th baron bergavenny` ; ce n'est pas un fragment.
    Exemple : (« robert count », {robert, count, of, eu}) → vrai ; (« earl rockingham », {thomas, watson, 3rd, earl, of, rockingham}) →
    vrai ; (« hibbert newton binney », {hibbert, newton, binney}) → vrai (le sujet lui-même) ; (« george nevill », {george, nevill, 12th,
    baron, bergavenny}) → faux ; (« william i count of eu », {robert, count, of, eu}) → faux.
    Ce qu'elle fait : vrai si les mots de la valeur sont ceux du sujet, ou s'ils sont tous dans le nom du sujet et qu'il en reste au plus
    un une fois retirés les titres (`identite.TITRES_APPOSES`), les mots outils, les ordinaux et les numéraux de règne.
    """
    from ingestion.identite import MOTS_OUTILS_EN_TETE, NUMERAL_REGNAL, TITRES_APPOSES
    mots = mots_du_nom(nom_valeur)
    if not mots or not mots <= mots_sujet:
        return False
    if mots == mots_sujet:
        return True
    return sum(1 for m in mots if m not in TITRES_APPOSES and m not in MOTS_OUTILS_EN_TETE and not NUMERAL_REGNAL.match(m)) <= 1


class Consolidation:
    """La passe de consolidation sur une base takalaya vivante.

    À quoi ça sert : porter les ids des rôles, le cache des titres de documents, les compteurs et les exemples du rapport.
    Exemple : `Consolidation(base).appliquer()` → {"pere": {"sujets_a_plusieurs_valeurs": 10295, "faits_a_zero": …}, …}.
    """

    def __init__(self, base, regles: set[str] | None = None, relations: tuple[str, ...] | None = None) -> None:
        self.base = base
        self.regles = regles_actives() if regles is None else regles
        self.relations = relations_actives() if relations is None else relations
        self.role = {nom: base.vocabulary_id(nom) for nom in
                     ("enfant", "pere", "mere", "parent", "alias", "dans", *RELATIONS_PAR_LIEN, *RELATIONS_MESUREES_SEULEMENT)}
        self.tete_parent = base.id("parent")
        self.formes_documents: dict[int, str] = {}
        self.compteurs: dict[str, Counter] = defaultdict(Counter)
        self.exemples: dict[str, list[dict]] = defaultdict(list)
        self.homonymes: dict[int, bool] = {}

    # ── la lecture ──
    def forme_document(self, document: int) -> str:
        """Le nœud du sujet d'un document (`entites.cle_du_sujet` : la forme du titre, ou la clé complète d'un article homonyme), en cache :
        « Philip of Ibelin (died 1318) » → « philip of ibelin (died 1318) » si « philip of ibelin » est partagée, « philip of ibelin » sinon."""
        forme = self.formes_documents.get(document)
        if forme is None:
            forme = cle_du_sujet(self.base.name_in(document, LANGUE_DOCUMENTS) or "")
            self.formes_documents[document] = forme
        return forme

    def valeurs_par_sujet(self) -> dict[str, dict[int, list[Valeur]]]:
        """Toutes les valeurs des relations fonctionnelles, par relation puis par sujet, comptes non nuls seulement.

        Exemple : {"pere": {id de joan ii of navarre: [Valeur(louis x), Valeur(philip v), …]}, "naissance": {…}, "parent": {…}}.
        Ce qu'elle fait : un passage sur tous les ids ; un événement de tête `parent` donne une valeur `pere`, `mere` ou `parent` à son
        `enfant` (avec sa provenance) ; une notion donne ses liens de chaque rôle de `RELATIONS_PAR_LIEN` et `RELATIONS_MESUREES_SEULEMENT`.
        Le rôle `parent` (sexe inconnu) n'est jamais consolidé : il appuie la grappe d'un père ou d'une mère de même nom.
        """
        base = self.base
        par_relation: dict[str, dict[int, dict[int, Valeur]]] = defaultdict(lambda: defaultdict(dict))
        roles_parent = {self.role[r]: r for r in ("pere", "mere", "parent") if self.role[r] is not None}
        roles_liens = {r: self.role[r] for r in (*RELATIONS_PAR_LIEN, *RELATIONS_MESUREES_SEULEMENT) if self.role[r] is not None}
        for ident in range(base.allocated()):
            try:
                compose = base.is_compound(ident)
            except Exception:  # un id non attribué
                continue
            if compose:
                if self.tete_parent is None or base.head(ident) != self.tete_parent:
                    continue
                compte = base.compound_count(ident) or 0
                if compte <= 0:
                    continue
                parties = base.parts(ident)
                enfants = [p for r, p in parties if r == self.role["enfant"]]
                if len(enfants) != 1:
                    continue
                for r, p in parties:
                    relation = roles_parent.get(r)
                    if relation is None:
                        continue
                    valeurs = par_relation[relation][enfants[0]]
                    v = valeurs.get(p)
                    if v is None:
                        v = valeurs[p] = Valeur(p, base.name(p) or "", 0)
                    v.compte += compte
                    v.evenements.append(ident)
                    v.documents |= {self.forme_document(d) for d in (base.provenance(ident) or [])}
                continue
            for relation, rid in roles_liens.items():
                liens = [(c, n) for c, n in base.links(ident, rid) if n > 0]
                if not liens:
                    continue
                genre = RELATIONS_PAR_LIEN.get(relation, "lieu")
                for c, n in liens:
                    nom = base.render(c) if base.is_compound(c) else (base.name(c) or "")
                    par_relation[relation][ident][c] = Valeur(c, nom, n, date=valeur_de_date(base, c) if genre == "date" else "")
        return {r: {s: list(vs.values()) for s, vs in sujets.items()} for r, sujets in par_relation.items()}

    def sujet_homonyme(self, sujet: int) -> bool:
        """Les faits du sujet viennent-ils de deux articles différents dont le titre a la forme du sujet ?

        Exemple : `philip of ibelin` est écrit par « Philip of Ibelin (died 1318) », « Philip of Ibelin (died 1304) » et « Philip of Ibelin
        (1180–1227) » → vrai : trois hommes sous une notion, la base ne peut pas dire lequel a quel père. `joan ii of navarre` → faux.
        Ce qu'elle fait : les provenances de tous les événements où le sujet est une partie (`occurrences_all`), réduites aux documents
        dont la forme du titre est le nom du sujet ; vrai s'il en reste deux ou plus.
        """
        if sujet not in self.homonymes:
            nom = self.base.name(sujet) or ""
            documents = {d for ev in self.base.occurrences_all(sujet) for d in (self.base.provenance(ev) or [])
                         if self.forme_document(d) == nom}
            self.homonymes[sujet] = len(documents) >= 2
        return self.homonymes[sujet]

    # ── les grappes ──
    def sous(self, petite: Valeur, grande: Valeur, genre: str, mots: dict[int, frozenset[str]]) -> bool:
        """La valeur `petite` est-elle une forme réduite de `grande` (la même chose, dite moins complètement) ?

        Exemple : personne « louis x » sous « louis x france » → vrai ; date 1904 sous 1904-04-08 → vrai ; lieu « michigan » sous
        « saginaw michigan » → vrai, et « canada » sous « winnipeg manitoba » quand la base a `winnipeg manitoba →dans→ … canada`.
        Ce qu'elle fait : pour une date, `date_sous` ; sinon les mots de la petite strictement dans ceux de la grande ; pour un lieu, aussi
        un englobant atteint par un ou deux liens `dans`.
        """
        if genre == "date":
            return bool(petite.date and grande.date) and date_sous(petite.date, grande.date)
        if mots[petite.ident] < mots[grande.ident]:
            return True
        if genre == "lieu" and self.role["dans"] is not None:
            premiers = [c for c, n in self.base.links(grande.ident, self.role["dans"]) if n > 0]
            if petite.ident in premiers:
                return True
            return any(petite.ident == c for p in premiers for c, n in self.base.links(p, self.role["dans"]) if n > 0)
        return False

    def grappes(self, valeurs: list[Valeur], genre: str) -> tuple[list[list[Valeur]], list[Valeur]]:
        """Les grappes des valeurs (la maximale d'abord), et les valeurs réduites de plusieurs maximales (laissées telles quelles).

        Exemple : [louis x, louis x france, louis x france king france, philip v, joan] → grappes [[louis x france king france, louis x
        france, louis x], [philip v], [joan]], ambiguës [] ; [john smith, john doe, john] → [[john smith], [john doe]], ambiguës [john].
        Ce qu'elle fait : deux valeurs de mêmes mots (« renée saint- cyr », « renée saint cyr ») sont une seule maximale, la plus comptée
        puis la plus longue en tête ; une valeur est maximale si aucune autre ne la contient ; chaque autre va dans la grappe de son unique
        maximale englobante.
        """
        mots = {v.ident: mots_du_nom(v.nom) for v in valeurs}
        ordre = sorted(valeurs, key=lambda v: (-len(mots[v.ident]), -v.compte, -len(v.nom), v.ident))
        maximales: list[list[Valeur]] = []
        reduites: list[Valeur] = []
        for v in ordre:
            meme = next((g for g in maximales if genre != "date" and mots[g[0].ident] == mots[v.ident] and mots[v.ident]), None)
            if meme is not None:
                meme.append(v)
            elif any(self.sous(v, autre, genre, mots) for autre in valeurs if autre is not v):
                reduites.append(v)
            else:
                maximales.append([v])
        ambigues: list[Valeur] = []
        for v in reduites:
            englobantes = [g for g in maximales if self.sous(v, g[0], genre, mots)]
            if len(englobantes) == 1:
                englobantes[0].append(v)
            else:
                ambigues.append(v)
        return maximales, ambigues

    # ── l'écriture ──
    def mettre_a_zero(self, sujet: int, relation: str, v: Valeur) -> int:
        """Le fait `sujet —relation→ v` passe à compte 0 (visible, non lu) ; rend le nombre de faits touchés.
        Exemple : le lien `friedrich schiller →mort→ date{valeur: 18050000}` → `replace(…, 0)` ; la valeur `philip v` du père de Joan II →
        `set_compound_count(ev, 0)` pour chacun de ses événements `parent`."""
        if relation in RELATIONS_PAR_PARENT:
            for ev in v.evenements:
                self.base.set_compound_count(ev, 0)
            return len(v.evenements)
        self.base.replace(sujet, self.role[relation], v.ident, 0)
        return 1

    def canonique(self, grappe: list[Valeur], genre: str) -> Valeur:
        """La valeur qui reste lue dans une grappe.
        Exemple : personne [edward iv of england king of england, edward iv of england, edward iv] → « edward iv of england »
        (`canonique_connue`, quand l'index d'identité est chargé), sinon la maximale (la plus longue) ; date [1904-04-08, 1904] → 1904-04-08."""
        if genre == "personne":
            from ingestion.identite import canonique_connue
            connue = canonique_connue([v.nom for v in grappe])
            for v in grappe:
                if connue is not None and normaliser(v.nom) == connue:
                    return v
        return grappe[0]

    def fusionner(self, sujet: int, relation: str, genre: str, grappe: list[Valeur]) -> list[Valeur]:
        """Règles graphies (a) et dates (b) dans une grappe : une valeur reste ; rend les valeurs mises à 0.

        Exemple : pere de joan ii of navarre, grappe [louis x france king france, louis x france, louis x] → la canonique reste, les deux
        autres passent à 0 et reçoivent `canonique →alias→ autre` ; naissance [1892-06-20, 1892] → 1892 à 0, pas d'alias (une date).
        Ce qu'elle fait : pour un lieu, seules les graphies de mêmes mots que la canonique sont fusionnées — un maillon (« michigan » sous
        « saginaw michigan ») reste lu ; un alias n'est écrit que vers un nom de deux mots au moins (« john →alias→ » ferait de tous les
        John la même personne).
        """
        regle = "dates" if genre == "date" else "graphies"
        if regle not in self.regles or len(grappe) < 2:
            return []
        garde = self.canonique(grappe, genre)
        mots_garde = mots_du_nom(garde.nom)
        perdus = [v for v in grappe if v is not garde and (genre != "lieu" or mots_du_nom(v.nom) == mots_garde)]
        for v in perdus:
            self.compteurs[relation][f"faits_a_zero_{regle}"] += self.mettre_a_zero(sujet, relation, v)
            if genre != "date" and len(mots_du_nom(v.nom)) >= 2:
                if self.role["alias"] is None:   # une base sans aucun alias encore : le rôle est créé
                    self.role["alias"] = self.base.role("alias")
                self.base.accumulate(garde.ident, self.role["alias"], v.ident, 1)
                self.compteurs[relation]["alias_ecrits"] += 1
        if perdus:
            self.compteurs[relation][f"sujets_{regle}"] += 1
            self.noter(relation, regle, sujet, [garde], perdus)
        return perdus

    def choisir(self, sujet: int, relation: str, grappes: list[list[Valeur]], appuis: list[Valeur]) -> tuple[list[list[Valeur]], str]:
        """Règle choix (c) : les grappes gagnantes entre grappes incompatibles, et le motif du choix.

        Exemple : yuen woo ping, pere : [jackie chan] (écrit dans « Yuen Siu-tien ») et [yuen siu tien] (écrit dans « Snake in the Eagle's
        Shadow », et appuyé par `parent{enfant: yuen woo ping, parent: yuen siu tien}` de l'article « Yuen Woo-ping ») → [[yuen siu tien]],
        "article". Bonne of Bourbon : [peter i duke of bourbon] au compte 2, [amadeus viii duke of savoy] au compte 1 → la première,
        "compte". Deux grappes au compte 1 → les deux, "égalité".
        Ce qu'elle fait : un sujet homonyme (`sujet_homonyme`) n'est pas tranché ; les grappes écrites dans l'article du sujet (provenance
        dont la forme du titre est le nom du sujet, appuis compris) gagnent sur les autres ; puis la plus comptée (somme de la grappe et de
        ses appuis), à égalité toutes les premières. Avant tout, pour un père ou une mère, une grappe faite de fragments du nom du sujet
        (`fragment_du_sujet`) perd contre toute autre.
        """
        if self.sujet_homonyme(sujet):
            return grappes, "homonyme"
        nom = self.base.name(sujet) or ""
        genre_personne = relation in RELATIONS_PAR_PARENT
        mots_appuis = [(mots_du_nom(a.nom), a) for a in appuis]

        def appuis_de(g: list[Valeur]) -> list[Valeur]:
            mots_g = mots_du_nom(g[0].nom)
            return [a for m, a in mots_appuis if m and m <= mots_g]

        restantes, motif = grappes, ""
        # un fragment du nom du sujet n'est pas un candidat : « robert count » et « robert » pour père de `robert count of eu`, « 1st earl »
        # pour `richard burke 4th earl of clanricarde` (le sujet lui-même, mal lu) ; il perd contre toute grappe qui n'en est pas un
        if genre_personne:
            mots_sujet = mots_du_nom(nom)
            vraies = [g for g in grappes if not all(fragment_du_sujet(v.nom, mots_sujet) for v in g)]
            if vraies and len(vraies) < len(grappes):
                restantes, motif = vraies, "fragment"
        dans_l_article = [g for g in restantes if any(nom in v.documents for v in g + appuis_de(g))]
        if dans_l_article and len(dans_l_article) < len(restantes):
            restantes, motif = dans_l_article, (motif + "+" if motif else "") + "article"
        # le score d'une grappe : le compte de sa maximale, plus celui de ses autres graphies d'au moins deux mots. Un prénom seul sous la
        # maximale (« louis » sous « louis xi ») est le plus souvent la même mention relue : le compter faisait gagner « louis xi » (1 + 1)
        # contre le vrai père au compte 1. Mesuré le 26 octobre 2026 sur 2wiki-contextes (pere et mere, banc father juste / compose justes,
        # ambigus) : somme de toute la grappe et des appuis `parent` 2 803 / 6 890, 551 ; ce score 2 825 / 6 813, 750 ; le plus grand
        # compte de la grappe 2 834 / 6 742, 1 013. Les appuis `parent` ne comptent pas : c'est souvent la mère (« caterina sforza »).
        score = {id(g): g[0].compte + sum(v.compte for v in g[1:] if len(mots_du_nom(v.nom)) >= 2) for g in restantes}
        meilleur = max(score.values())
        premieres = [g for g in restantes if score[id(g)] == meilleur]
        if len(premieres) < len(restantes):
            motif = (motif + "+" if motif else "") + "compte"
        if len(premieres) > 1:
            motif = (motif + "+" if motif else "") + "égalité"
        return premieres, motif

    def noter(self, relation: str, regle: str, sujet: int, gardes: list[Valeur], perdus: list[Valeur]) -> None:
        """Un exemple lisible pour le rapport, au plus `EXEMPLES_MAX` par relation et par règle."""
        cle = f"{relation}/{regle}"
        if len(self.exemples[cle]) < EXEMPLES_MAX:
            self.exemples[cle].append({"sujet": self.base.name(sujet), "garde": [f"{v.nom} ({v.compte})" for v in gardes],
                                       "a_zero": [f"{v.nom} ({v.compte})" for v in perdus]})

    # ── la passe ──
    def appliquer(self) -> dict:
        """La passe entière : mesure, puis les règles actives sur les relations actives ; rend le rapport.

        Exemple : sur 2wiki-contextes, {"regles": ["choix", "dates", "graphies"], "par_relation": {"pere": {"sujets": 22240,
        "sujets_a_plusieurs_valeurs": 10295, "faits_a_zero_choix": …}, …}, "exemples": {…}, "duree_s": 3}.
        Ce qu'elle fait : `valeurs_par_sujet` ; pour chaque relation de `RELATIONS_MESUREES_SEULEMENT`, les comptes seulement ; pour chaque
        relation active, chaque sujet à deux valeurs ou plus : les grappes, la règle choix (c) si active, les perdantes entières à 0, puis
        les règles graphies et dates dans les grappes gagnantes (dans toutes, si la règle choix n'est pas active).
        """
        debut = time.time()
        toutes = self.valeurs_par_sujet()
        for relation in (*RELATIONS, *RELATIONS_MESUREES_SEULEMENT):
            sujets = toutes.get(relation, {})
            self.compteurs[relation]["sujets"] = len(sujets)
            self.compteurs[relation]["sujets_a_plusieurs_valeurs"] = sum(1 for vs in sujets.values() if len(vs) > 1)
        appuis_parent = toutes.get("parent", {})
        for relation in self.relations if self.regles else ():
            genre = RELATIONS_PAR_PARENT.get(relation) or RELATIONS_PAR_LIEN[relation]
            for sujet, valeurs in toutes.get(relation, {}).items():
                if len(valeurs) < 2:
                    continue
                grappes, _ = self.grappes(valeurs, genre)
                gagnantes = grappes
                if "choix" in self.regles and len(grappes) > 1:
                    gagnantes, motif = self.choisir(sujet, relation, grappes, appuis_parent.get(sujet, []) if genre == "personne" else [])
                    self.compteurs[relation][f"choix_{motif}"] += 1
                    ids_gagnantes = {id(g) for g in gagnantes}
                    perdants = [v for g in grappes if id(g) not in ids_gagnantes for v in g]
                    for v in perdants:
                        self.compteurs[relation]["faits_a_zero_choix"] += self.mettre_a_zero(sujet, relation, v)
                    if perdants:
                        self.noter(relation, "choix:" + motif, sujet, [v for g in gagnantes for v in g], perdants)
                for g in gagnantes:
                    self.fusionner(sujet, relation, genre, g)
        return {"regles": sorted(self.regles), "relations": list(self.relations),
                "par_relation": {r: dict(c) for r, c in self.compteurs.items()}, "exemples": dict(self.exemples),
                "duree_s": round(time.time() - debut, 1)}


def consolider_si_demande(base) -> dict:
    """L'appel de `vers_takalaya.main`, après l'ingestion et avant `base.sleep()` : la passe, sauf `CORTEX_SANS_CONSOLIDATION=1`.

    À quoi ça sert : une seule ligne dans `main` ; le rapport va dans `<base>.rapport.json` sous la clé « consolidation ».
    Exemple : `rapport["consolidation"] = consolider_si_demande(base)` → imprime « │  consolidation  pere 4 012 faits à 0 · … en 3 s ».
    Ce qu'elle fait : `Consolidation(base).appliquer()` et une ligne de résumé par relation traitée.
    """
    if not regles_actives():
        print("│  consolidation  coupée (CORTEX_SANS_CONSOLIDATION)")
        return {"regles": []}
    rapport = Consolidation(base).appliquer()
    resume = " · ".join(f"{r} {sum(n for k, n in c.items() if k.startswith('faits_a_zero')):,}"
                        for r, c in rapport["par_relation"].items() if r in rapport["relations"])
    print(f"│  consolidation  faits mis à 0 : {resume} ; règles {','.join(rapport['regles'])} en {rapport['duree_s']:.0f} s")
    return rapport


def main(argv: list[str] | None = None) -> None:
    """La passe sur une base déjà sauvée, pour l'essai : `--mesure` (rien n'est écrit) ou `--sortie` (la base consolidée)."""
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--sortie", type=Path, default=None, help="la base consolidée (.rkyv) ; sans elle, rien n'est sauvé")
    p.add_argument("--mesure", action="store_true", help="les comptes seulement, aucune règle")
    p.add_argument("--rapport", type=Path, default=None, help="le rapport JSON")
    args = p.parse_args(argv)
    import takalaya

    base = takalaya.Takalaya.load(str(args.base))
    consolidation = Consolidation(base, regles=set() if args.mesure else None)
    rapport = consolidation.appliquer()
    for relation, c in rapport["par_relation"].items():
        print(f"{relation:15s} " + " · ".join(f"{k} {n:,}" for k, n in sorted(c.items())))
    if args.rapport:
        args.rapport.write_text(json.dumps(rapport, indent=1, ensure_ascii=False), encoding="utf-8")
    if args.sortie and not args.mesure:
        base.sleep()
        base.save(str(args.sortie))
        print(f"→ {args.sortie}")


if __name__ == "__main__":
    main()
