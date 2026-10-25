#!/usr/bin/env python3
"""La mesure d'éditabilité (PLAN-INTELLECT.md §4.3, « la thèse du projet ») : on modifie un fait dans takalaya, la réponse doit suivre.

    cd poc && ../.venv/bin/python mesures/editabilite.py --base data/takalaya/2wiki-contextes.rkyv \\
        --details data/jeux/2wiki/dev.json.compose.2wiki-contextes.jsonl --nombre 100

À quoi ça sert : prouver que le répondeur lit la base au lieu de « savoir » les faits. On prend 100 questions auxquelles le
répondeur composé (`intellect/compose.py`) répond juste, on repère pour chacune LE fait de la base qui porte la réponse (le dernier
saut non vide : le lien `charles brabin →naissance→ date{valeur: 18820417}`, ou l'événement `direct{agent: charles brabin, patient:
the mask of fu manchu}`), on le modifie EN MÉMOIRE (jamais `save`), on repose la question, et on compte les réponses qui suivent la
modification. Réussi si au moins 95 sur 100 suivent.

Comment on modifie un fait, avec la façade takalaya :
- un lien `source →rôle→ cible` : `base.replace(source, rôle, ancienne_cible, 0)` met le compte de l'ancien lien à zéro (l'arête
  reste dans `links()`, avec un compte 0 : la façade n'a pas de méthode qui retire une arête), puis `base.accumulate(source, rôle,
  nouvelle_cible, 1)` écrit le nouveau ; le répondeur trie les cibles par compte décroissant, donc il lit la nouvelle ;
- un événement `verbe{rôle: partie, …}` : `base.set_compound_count(ancien, 0)` met le compte de l'ancien composé à zéro (il reste
  dans `occurrences_all`, mais ne pèse plus rien : le répondeur trie les événements par compte décroissant), puis
  `base.compound(tête, parties, 1)` écrit le nouvel événement (les mêmes parties, la partie visée remplacée) ; pour défaire :
  `set_compound_count(ancien, ancien_compte)` et `set_compound_count(nouveau, 0)`.

Un fait a parfois plusieurs porteurs dans la base, qu'on traite ensemble (ses « jumeaux ») : le même réalisateur dans deux événements
`direct` du même film (deux phrases), ou un lieu écrit maillon par maillon (« sydney australia », « sydney », « australia » : la règle
des lieux écrit la chaîne et chaque maillon). Deux valeurs différentes (deux dates de naissance) ne sont PAS le même fait : on ne
remplace que celle que le répondeur a lue, et si l'autre est lue ensuite, c'est un échec expliqué (« second fait lu à la place »).

Ce qu'elle rend : le tableau (total, suivent, restent, autres), les faits non localisables, et cinq exemples par cas d'échec avec la
raison lisible. La base en mémoire est remise dans son état après chaque question (opérations inverses), et rechargée depuis le
fichier à la fin pour vérifier que le disque n'a pas bougé.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from intellect.compose import AMBIGU, RepondeurCompose, meme_pays, meme_reponse, pays_canonique  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402

DIX_ANS = 100000            # dans une valeur AAAAMMJJ, dix ans = +100000 : 19040408 → 19140408
SAUTS_DATE = ("naissance", "mort", "publication")
SAUTS_LIEU = ("lieu_bear", "lieu_die")
# un saut qui lit un événement → la tête de l'événement qu'il lit
VERBE_DU_SAUT = {"director": "direct", "performer": "perform", "composer": "compose", "father": "parent", "mother": "parent",
                 "parent": "parent", "child": "parent", "spouse": "conjoint", "sibling": "frere_soeur",
                 "naissance": "bear", "mort": "die", "publication": "release", "lieu_bear": "bear", "lieu_die": "die"}
# un saut qui lit un lien → les rôles de lien qu'il essaie, dans l'ordre du répondeur
ROLES_DU_SAUT = {"naissance": ["naissance"], "mort": ["mort"], "publication": ["publication", "moment"],
                 "lieu_bear": ["lieu_naissance"], "lieu_die": ["lieu_mort"], "pays": ["nationalite", "pays"]}
CATEGORIE_DU_SAUT = {**{s: "date" for s in SAUTS_DATE}, **{s: "lieu" for s in SAUTS_LIEU}, "pays": "pays", "director": "realisateur",
                     "father": "parente", "mother": "parente", "parent": "parente", "child": "parente", "spouse": "parente", "sibling": "parente"}


class RepondeurTrace(RepondeurCompose):
    """Le répondeur composé, avec l'id de chaque résultat dans la trace des sauts.

    À quoi ça sert : `compose.py` ne garde que le nom du résultat de chaque saut ; pour modifier le fait, il faut l'id de l'entité
    qui le porte (le réalisateur dont on change la date de naissance) et l'id du résultat (l'ancienne date, l'ancien réalisateur).
    Exemple : « When was the director of film X born? » → sauts `[{saut: entite, id: 10149}, {saut: director, id: 2231,
    resultat: "john francis dillon"}, {saut: naissance, id: 18870000.0, resultat: 18870000.0}]`.
    Ce qu'elle fait : la copie de `RepondeurCompose._chaine`, avec la clé `id` (un id de notion, la valeur d'une date, ou le nom
    canonique d'un pays — le saut `pays` rend un texte) ajoutée à chaque saut.
    """

    def _chaine(self, texte_entite: str, chaine: list[str], sauts: list[dict]):
        e = self.entite(texte_entite)
        sauts.append({"saut": "entite", "texte": texte_entite, "id": e, "nom": self._nom(e)})
        if e is None:
            return None, "entité absente"
        courant = e
        for i, s in enumerate(chaine):
            courant = self._saut(courant, s, dernier=(i == len(chaine) - 1))
            sauts.append({"saut": s, "id": courant,
                          "resultat": courant if isinstance(courant, (float, str)) else self._nom(courant)})
            if courant is AMBIGU:
                return None, f"ambigu : {s}"
            if courant is None:
                return None, f"saut vide : {s}"
        return courant, ""


@dataclass
class Fait:
    """Un fait de la base, localisé : un lien de profil ou une partie d'un événement, avec ses jumeaux.

    Exemple (lien) : `Fait("lien", source=461, role=12, ancien=8536, compte=1)` pour `charles brabin →naissance→ date{valeur: 18820417}`.
    Exemple (événement) : `Fait("evenement", source=10149, role=agent, ancien=2231, compte=1, evenement=55021, tete=direct)` pour
    `direct{agent: john francis dillon, patient: the half way girl}` : la partie `agent` est ce qu'on remplacera.
    `jumeaux` : les autres porteurs du même fait, (id, compte) — d'autres événements `direct` du film avec le même agent, ou les
    maillons d'un lieu (`sydney`, `australia` pour `sydney australia`) ; mis à zéro et restaurés avec le fait.
    """
    genre: str
    source: int
    role: int
    ancien: int
    compte: int
    evenement: int | None = None
    tete: int | None = None
    jumeaux: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class Modification:
    """Ce qu'on a changé, et comment le défaire. `inverses` : les appels à rejouer pour remettre la lecture dans son état."""
    fait: Fait
    nouveau: int
    description: str
    inverses: list = field(default_factory=list)


class Editeur:
    """Localiser un fait derrière un saut, le modifier en mémoire, le défaire.

    À quoi ça sert : le cœur de la mesure, séparé du choix des questions pour être testé sur une base minuscule.
    Exemple : `ed = Editeur(base, rep)` ; `f = ed.localiser(brabin, "naissance", 18820417.0)` ; `m = ed.remplacer(f, ed.date(18920417))` ;
    la question donne « 1892-04-17 » ; `ed.defaire(m)` ; la question redonne « 1882-04-17 ».
    """

    def __init__(self, base, rep: RepondeurCompose) -> None:
        self.base = base
        self.rep = rep
        self.unite_date = base.id("date")

    # ── localiser ──
    def localiser(self, porteur: int, saut: str, resultat) -> Fait | None:
        """Le fait qui a produit `resultat` au saut `saut` depuis `porteur`, dans l'ordre où le répondeur lit : les liens d'abord,
        puis les événements. Rien si aucun lien ni événement ne porte ce résultat (le répondeur l'a lu par un chemin non prévu ici)."""
        if saut in SAUTS_DATE:
            return self._localiser_date(porteur, saut, resultat)
        if saut == "pays":   # le résultat est un nom canonique de pays (« germany ») : le lien `nationalite` / `pays` qui le donne
            for nom_role in ROLES_DU_SAUT["pays"]:
                f = self._lien(porteur, nom_role, None, lambda c: (pays_canonique(self.base.name(c)) or self.base.name(c)) == resultat)
                if f is not None:   # le même pays sous ses autres formes (« german » et « germany », « american », « u.s. », « america »)
                    f.jumeaux = [(c, n) for c, n in self.base.links(porteur, f.role)
                                 if c != f.ancien and n > 0 and meme_pays(self.base.name(c), resultat)]
                    return f
            return None
        for nom_role in ROLES_DU_SAUT.get(saut, []):
            f = self._lien(porteur, nom_role, resultat)
            if f is not None:
                if saut in SAUTS_LIEU:   # les maillons du même lieu, écrits au même moment par la règle des lieux
                    mots = set(self.base.name(resultat).split())
                    f.jumeaux = [(c, n) for c, n in self.base.links(porteur, f.role)
                                 if c != resultat and n > 0 and set(self.base.name(c).split()) <= mots]
                return f
        verbe = VERBE_DU_SAUT.get(saut)
        if verbe is None:
            return None
        f = self._partie_evenement(porteur, verbe, lambda partie: partie == resultat)
        if f is not None:   # le même fait dans d'autres événements du même verbe (deux phrases) : même rôle, même partie
            f.jumeaux = [(ev, self.base.compound_count(ev) or 0) for ev in self.rep.evenements(porteur, verbe)
                         if ev != f.evenement and (self.base.compound_count(ev) or 0) > 0 and (f.role, resultat) in self.base.parts(ev)]
        return f

    def _localiser_date(self, porteur: int, saut: str, valeur: float) -> Fait | None:
        """Même ordre que `RepondeurCompose.date` : le lien du rôle, l'événement (`bear`, `die`, `release`) avec sa partie `temps`,
        puis pour une publication le lien `temps` du titre et les événements de sortie (`premiere`, `air`…)."""
        meme_date = lambda q: self.rep.valeur_date(q) == valeur  # noqa: E731
        f = self._lien(porteur, saut, None, meme_date)
        if f is not None:
            return f
        f = self._partie_evenement(porteur, VERBE_DU_SAUT[saut], meme_date, role=self.rep.roles["moment"])
        if f is not None or saut != "publication":
            return f
        f = self._lien(porteur, "moment", None, meme_date)
        if f is not None:
            return f
        for ev in self.base.occurrences_all(porteur)[:20]:
            if self.base.head(ev) in self.rep.verbes_sortie:
                q = self.base.part(ev, self.rep.roles["moment"])
                if q is not None and meme_date(q):
                    return Fait("evenement", porteur, self.rep.roles["moment"], q, self.base.compound_count(ev) or 0, ev, self.base.head(ev))
        return None

    def _lien(self, porteur: int, nom_role: str, cible: int | None, critere=None) -> Fait | None:
        r = self.rep.roles.get(nom_role)
        if r is None:
            return None
        for c, compte in sorted(self.base.links(porteur, r), key=lambda x: -x[1]):
            if compte > 0 and (c == cible if critere is None else critere(c)):
                return Fait("lien", porteur, r, c, compte)
        return None

    def _partie_evenement(self, porteur: int, verbe: str, critere, role: int | None = None) -> Fait | None:
        """Le premier événement de tête `verbe` (le plus compté) où une partie (du rôle `role`, ou n'importe lequel) satisfait le critère."""
        for ev in self.rep.evenements(porteur, verbe):
            for r, p in self.base.parts(ev):
                if (role is None or r == role) and p != porteur and critere(p):
                    return Fait("evenement", porteur, r, p, self.base.compound_count(ev) or 0, ev, self.base.head(ev))
        return None

    # ── modifier ──
    def date(self, valeur: float) -> int:
        """La quantité `date{valeur: n}` d'une valeur AAAAMMJJ, créée si elle manque (hash-consée : la même valeur → le même id)."""
        return self.base.quantity(self.unite_date, self.base.number(f"{int(valeur):08d}"), None)

    def remplacer(self, fait: Fait, nouveau: int) -> Modification:
        """Remplace `fait.ancien` par `nouveau` dans la base, en mémoire, et rend ce qu'il faut pour défaire.

        Un lien : `replace(source, rôle, ancien, 0)` (et chaque jumeau à 0) puis `accumulate(source, rôle, nouveau, 1)`.
        Un événement : `set_compound_count(ancien, 0)` (et chaque jumeau à 0) puis `compound(tête, parties avec la partie remplacée, 1)` ;
        si le nouvel événement existait déjà (hash-consé), son compte monte de 1 et redescend à sa valeur au défaire.
        """
        b = self.base
        if fait.genre == "lien":
            b.replace(fait.source, fait.role, fait.ancien, 0)
            for c, _ in fait.jumeaux:
                b.replace(fait.source, fait.role, c, 0)
            compte_nouveau = b.weight(fait.source, fait.role, nouveau) or 0
            b.accumulate(fait.source, fait.role, nouveau, 1)
            inverses = [(b.replace, (fait.source, fait.role, fait.ancien, fait.compte)),
                        (b.replace, (fait.source, fait.role, nouveau, compte_nouveau))]
            inverses += [(b.replace, (fait.source, fait.role, c, n)) for c, n in fait.jumeaux]
            desc = (f"lien {b.name(fait.source)} →{b.name(fait.role)}→ {b.render(fait.ancien)} (compte {fait.compte} → 0"
                    + (f", {len(fait.jumeaux)} maillon(s) à 0" if fait.jumeaux else "") + f") ; nouveau : {b.render(nouveau)} (+1)")
            return Modification(fait, nouveau, desc, inverses)
        parties = b.parts(fait.evenement)
        parties_nouvelles = [(r, nouveau if (r == fait.role and p == fait.ancien) else p) for r, p in parties]
        b.set_compound_count(fait.evenement, 0)
        for ev, _ in fait.jumeaux:
            b.set_compound_count(ev, 0)
        ev_nouveau, cree = b.compound(fait.tete, parties_nouvelles, 1)
        compte_nouveau_avant = 0 if cree else (b.compound_count(ev_nouveau) or 1) - 1
        inverses = [(b.set_compound_count, (fait.evenement, fait.compte)),
                    (b.set_compound_count, (ev_nouveau, compte_nouveau_avant))]
        inverses += [(b.set_compound_count, (ev, n)) for ev, n in fait.jumeaux]
        desc = (f"événement {b.render(fait.evenement)} (compte {fait.compte} → 0" + (f", {len(fait.jumeaux)} jumeau(x) à 0" if fait.jumeaux else "")
                + f") ; nouveau : {b.render(ev_nouveau)} (compte {b.compound_count(ev_nouveau)})")
        return Modification(fait, nouveau, desc, inverses)

    def defaire(self, modification: Modification) -> None:
        """Rejoue les opérations inverses : les comptes des liens et des composés reviennent à leur valeur."""
        for fonction, arguments in modification.inverses:
            fonction(*arguments)

    def concurrents(self, fait: Fait, nouveau: int) -> list[str]:
        """Ce que la base porte ENCORE, après la modification, au même rôle du même porteur et avec un compte > 0 : un second fait
        (« date{valeur: 13110000} ×1 ») que le répondeur peut lire à la place du nouveau. Sert à expliquer un échec."""
        b = self.base
        if fait.genre == "lien":
            return [f"{b.render(c)} ×{n}" for c, n in b.links(fait.source, fait.role) if n > 0 and c != nouveau]
        return [f"{b.render(ev)} ×{b.compound_count(ev)}" for ev in b.occurrences_all(fait.source)
                if b.head(ev) == fait.tete and (b.compound_count(ev) or 0) > 0 and nouveau not in [p for _, p in b.parts(ev)]]


# ── la lecture d'une trace : les côtés d'une comparaison, le fait final ──
def segments(sauts: list[dict]) -> list[list[dict]]:
    """Découpe la trace à chaque saut `entite` : « Who is older, A or B? » → `[[entite A, naissance], [entite B, naissance]]`."""
    out: list[list[dict]] = []
    for s in sauts:
        if s["saut"] == "entite":
            out.append([s])
        elif out:
            out[-1].append(s)
    return out


def cotes(sauts: list[dict]) -> list[tuple[str, list[list[dict]]]]:
    """Les côtés d'une comparaison, dans l'ordre : (texte de l'entité, ses segments). « lived longer » lit chaque entité deux fois
    (naissance puis mort) : les deux segments vont au même côté."""
    out: list[tuple[str, list[list[dict]]]] = []
    for seg in segments(sauts):
        if out and out[-1][0] == seg[0]["texte"]:
            out[-1][1].append(seg)
        else:
            out.append((seg[0]["texte"], [seg]))
    return out


def grandeur(segs: list[list[dict]]) -> float | None:
    """La grandeur comparée d'un côté : la durée de vie (mort − naissance) quand les deux sont lues, sinon la dernière valeur."""
    valeurs = {seg[-1]["saut"]: seg[-1]["id"] for seg in segs if isinstance(seg[-1]["id"], float)}
    if "naissance" in valeurs and "mort" in valeurs and len(segs) == 2:
        return valeurs["mort"] - valeurs["naissance"]
    return segs[-1][-1]["id"] if isinstance(segs[-1][-1]["id"], float) else None


@dataclass
class Edition:
    """Une édition prévue : la question, le saut qu'on modifie (indice dans la trace), la catégorie (pour varier les 100)."""
    question: dict
    indice: int
    categorie: str


def editions_possibles(q: dict) -> list[Edition]:
    """Les faits modifiables d'une question répondue juste : le dernier saut (une date, un lieu, un pays, un parent, un réalisateur),
    et le saut `director` s'il y en a un avant (changer le réalisateur : la date lue ensuite doit être celle du nouveau)."""
    sauts = q["sauts"]
    out: list[Edition] = []
    dernier = sauts[-1]
    cat = CATEGORIE_DU_SAUT.get(dernier["saut"])
    if cat == "date":
        cat = "date-comparaison" if len(cotes(sauts)) == 2 else "date-composition"
    if cat is not None:
        out.append(Edition(q, len(sauts) - 1, cat))
    if dernier["saut"] != "director":
        for i, s in enumerate(sauts):
            if s["saut"] == "director":
                out.append(Edition(q, i, "realisateur"))
                break
    return out


def choisir(questions: list[dict], nombre: int | None = None) -> list[Edition]:
    """Les éditions dans l'ordre où on les tente : une question au plus une fois, en tournant sur les catégories (date-comparaison,
    date-composition, lieu, realisateur, parente, pays) pour varier ; une catégorie épuisée laisse sa place aux autres. `nombre`
    borne la liste (sans borne : toutes, pour que la mesure continue quand un fait n'est pas localisable)."""
    par_categorie: dict[str, list[Edition]] = {}
    for q in questions:
        for e in editions_possibles(q):
            par_categorie.setdefault(e.categorie, []).append(e)
    choisies: list[Edition] = []
    vues: set[str] = set()
    while (nombre is None or len(choisies) < nombre) and any(par_categorie.values()):
        for cat in list(par_categorie):
            file = par_categorie[cat]
            while file:
                e = file.pop(0)
                if e.question["question"] not in vues:
                    vues.add(e.question["question"])
                    choisies.append(e)
                    break
            if nombre is not None and len(choisies) >= nombre:
                break
    return choisies


class Mesure:
    """La mesure sur une base et un répondeur : pour chaque édition, localise, modifie, repose, classe, défait.

    Exemple : `Mesure(base).mesurer(justes, 100)` rend `{"total": 100, "suivent": 97, "restent": 2, "autres": 1, …}`.
    """

    def __init__(self, base) -> None:
        self.base = base
        self.rep = RepondeurTrace(base)
        self.editeur = Editeur(base, self.rep)
        self.reservoirs: dict[str, list[int]] = {}   # saut → les ids rencontrés comme résultat (pour choisir une autre notion existante)

    def justes(self, details: Path, limite: int | None = None) -> list[dict]:
        """Les questions marquées justes dans le `.jsonl` des détails, reposées au répondeur tracé (pour les ids) et encore justes."""
        out: list[dict] = []
        with open(details, encoding="utf-8") as f:
            for ligne in f:
                d = json.loads(ligne)
                if not d.get("juste"):
                    continue
                r = self.rep.repondre(d["question"])
                if r["reponse"] is None or not meme_reponse(r["reponse"], d["attendu"]):
                    continue
                r["attendu"] = d["attendu"]
                r["type"] = d.get("type")
                out.append(r)
                for i, s in enumerate(r["sauts"]):
                    if s["saut"] == "entite":
                        continue
                    if isinstance(s["id"], int):
                        self.reservoirs.setdefault(s["saut"], []).append(s["id"])
                    elif s["saut"] == "pays":   # le résultat est un texte : l'id de la cible du lien qui le porte
                        fait = self.editeur.localiser(r["sauts"][i - 1]["id"], "pays", s["id"])
                        if fait is not None and fait.ancien not in self.reservoirs.setdefault("pays", []):
                            self.reservoirs["pays"].append(fait.ancien)
                if limite and len(out) >= limite:
                    break
        return out

    # ── la nouvelle valeur et la réponse attendue ──
    def nouvelle_date_comparaison(self, sauts: list[dict], indice: int) -> tuple[float, str] | None:
        """Pour une comparaison, la date qui fait basculer le gagnant, et le texte de l'entité attendue ensuite.
        « Who is older, A (1913) or B (1983)? » répond A ; on met B en 1903 : la réponse attendue devient B."""
        cs = cotes(sauts)
        if len(cs) != 2:
            return None
        (texte_a, segs_a), (texte_b, segs_b) = cs
        ga, gb = grandeur(segs_a), grandeur(segs_b)
        if ga is None or gb is None or ga == gb:
            return None
        ancien = normaliser(self.derniere_reponse)
        b_gagne = ancien == normaliser(texte_b)
        a_gagne = ancien == normaliser(texte_a)
        if not (a_gagne or b_gagne):
            return None
        sens_min = (gb < ga) if b_gagne else (ga < gb)       # le gagnant a la plus petite grandeur → sens « min »
        # la nouvelle grandeur de B : de l'autre côté de A, à dix ans
        if b_gagne:
            gb_nouvelle = ga + DIX_ANS if sens_min else ga - DIX_ANS
        else:
            gb_nouvelle = ga - DIX_ANS if sens_min else ga + DIX_ANS
        valeur_b = sauts[indice]["id"]
        return valeur_b + (gb_nouvelle - gb), (texte_a if b_gagne else texte_b)

    def preparer(self, ed: Edition) -> tuple[Fait | None, int | None, str | None, str]:
        """Le fait à modifier, la nouvelle valeur (un id), la réponse attendue après, et une raison si on ne peut pas."""
        sauts, i = ed.question["sauts"], ed.indice
        saut = sauts[i]
        porteur = sauts[i - 1]["id"]
        if saut["saut"] == "director" and i < len(sauts) - 1:
            return self._preparer_realisateur(ed, porteur)
        fait = self.editeur.localiser(porteur, saut["saut"], saut["id"])
        if fait is None:
            return None, None, None, f"fait non localisé : {saut['saut']}"
        if saut["saut"] in SAUTS_DATE:
            if ed.categorie == "date-comparaison":
                r = self.nouvelle_date_comparaison(sauts, i)
                if r is None:
                    return None, None, None, "comparaison illisible"
                valeur, attendu = r
            else:
                valeur = saut["id"] + DIX_ANS
                attendu = self.rep._date_texte(valeur)
            if valeur <= 0:
                return None, None, None, "date hors domaine"
            return fait, self.editeur.date(valeur), attendu, ""
        if saut["saut"] == "pays":
            return self._preparer_pays(ed, fait, porteur)
        # un lieu, un parent, un réalisateur final : une autre notion existante, rencontrée comme résultat du même saut ailleurs
        for candidat in self.reservoirs.get(saut["saut"], []):
            if candidat not in (saut["id"], porteur) and candidat not in [c for c, _ in fait.jumeaux]:
                return fait, candidat, self.base.name(candidat), ""
        return None, None, None, "pas d'autre notion pour ce saut"

    def _preparer_pays(self, ed: Edition, fait: Fait, porteur: int):
        """Un pays : pour « What nationality is X? », un autre pays de la base ; pour « Are A and B from the same country? », le pays de
        B devient un autre pays (« yes » → « no ») ou celui de A (« no » → « yes »)."""
        sauts = ed.question["sauts"]
        ancien_texte = sauts[-1]["id"]
        reponse = self.derniere_reponse
        if reponse == "no":
            cs = cotes(sauts)
            if len(cs) != 2 or cs[0][1][-1][-1]["saut"] != "pays":
                return None, None, None, "comparaison illisible"
            seg_a = cs[0][1][-1]
            fait_a = self.editeur.localiser(seg_a[-2]["id"], "pays", seg_a[-1]["id"])
            if fait_a is None:
                return None, None, None, "fait non localisé : pays de A"
            return fait, fait_a.ancien, "yes", ""
        for candidat in self.reservoirs.get("pays", []):
            if candidat != fait.ancien and not meme_pays(self.base.name(candidat), ancien_texte):
                attendu = "no" if reponse == "yes" else (pays_canonique(self.base.name(candidat)) or self.base.name(candidat))
                return fait, candidat, attendu, ""
        return None, None, None, "pas d'autre pays"

    def _preparer_realisateur(self, ed: Edition, film: int):
        """Changer le réalisateur quand un saut suit : le nouveau est un autre réalisateur de la base dont la suite des sauts (naissance,
        lieu…) se lit, et, pour une comparaison, dont la valeur fait basculer le gagnant."""
        sauts, i = ed.question["sauts"], ed.indice
        fait = self.editeur.localiser(film, "director", sauts[i]["id"])
        if fait is None:
            return None, None, None, "fait non localisé : director"
        suite: list[str] = []            # les sauts lus après le réalisateur, jusqu'à l'entité suivante : [naissance], [lieu_bear]…
        for s in sauts[i + 1:]:
            if s["saut"] == "entite":
                break
            suite.append(s["saut"])
        cs = cotes(sauts)
        for candidat in self.reservoirs.get("director", []):
            if candidat in (sauts[i]["id"], film):
                continue
            courant = candidat
            for k, s in enumerate(suite):
                courant = self.rep._saut(courant, s, dernier=(k == len(suite) - 1))
                if courant is None or courant is AMBIGU:
                    courant = None
                    break
            if courant is None or courant == sauts[-1]["id"]:
                continue
            if len(cs) == 2:   # bridge_comparison : le candidat doit faire basculer la réponse
                attendu = self._gagnant_si(sauts, i, courant)
                if attendu is None or normaliser(attendu) == normaliser(self.derniere_reponse):
                    continue
            elif isinstance(courant, float):
                attendu = self.rep._date_texte(courant)
            else:
                attendu = courant if isinstance(courant, str) else self.base.name(courant)
            return fait, candidat, attendu, ""
        return None, None, None, "aucun autre réalisateur ne donne une réponse différente"

    def _gagnant_si(self, sauts: list[dict], i: int, nouvelle_valeur) -> str | None:
        """Le texte de l'entité qui gagnerait la comparaison si le côté du saut `i` lisait `nouvelle_valeur`."""
        if not isinstance(nouvelle_valeur, float):
            return None
        (texte_a, segs_a), (texte_b, segs_b) = cotes(sauts)
        ga, gb = grandeur(segs_a), grandeur(segs_b)
        if ga is None or gb is None or ga == gb:
            return None
        ancien = normaliser(self.derniere_reponse)
        b_gagne = ancien == normaliser(texte_b)
        sens_min = (gb < ga) if b_gagne else (ga < gb)
        cote_b = i >= len(sauts) - sum(len(seg) for seg in segs_b)
        ga2, gb2 = (ga, nouvelle_valeur) if cote_b else (nouvelle_valeur, gb)
        if ga2 == gb2 or not self.rep.comparables(ga2, gb2):
            return None
        return texte_a if ((ga2 < gb2) == sens_min) else texte_b

    # ── la boucle ──
    def mesurer(self, questions: list[dict], nombre: int) -> dict:
        """Tente les éditions dans l'ordre de `choisir` jusqu'à en avoir mesuré `nombre` (modifier → reposer → classer → défaire) ; les
        faits non localisables sont comptés à part. Rend le tableau et les exemples."""
        tableau = {"total": 0, "suivent": 0, "restent": 0, "autres": 0, "non_restaures": 0, "ecartees": Counter(),
                   "par_categorie": Counter(), "echecs": [], "exemples_suivent": [], "exemples_non_restaures": []}
        for ed in choisir(questions):
            if tableau["total"] >= nombre:
                break
            self.derniere_reponse = ed.question["reponse"]
            fait, nouveau, attendu, raison = self.preparer(ed)
            if fait is None:
                tableau["ecartees"][raison] += 1
                continue
            try:
                modification = self.editeur.remplacer(fait, nouveau)
            except Exception as erreur:
                tableau["total"] += 1
                tableau["autres"] += 1
                tableau["echecs"].append({"cas": "autres", "question": ed.question["question"], "raison": f"modification refusée : {erreur}",
                                          "categorie": ed.categorie})
                continue
            r = self.rep.repondre(ed.question["question"])
            obtenu = r["reponse"]
            tableau["total"] += 1
            tableau["par_categorie"][ed.categorie] += 1
            if obtenu is not None and meme_reponse(obtenu, attendu):
                cas = "suivent"
            elif obtenu is not None and meme_reponse(obtenu, ed.question["reponse"]):
                cas = "restent"
            else:
                cas = "autres"
            tableau[cas] += 1
            if cas == "suivent":
                tableau["par_categorie"][ed.categorie + " suivent"] += 1
            raison = r["raison"]
            if cas != "suivent" and not raison:
                concurrents = self.editeur.concurrents(fait, nouveau)
                raison = ("second fait lu à la place, encore dans la base : " + " ; ".join(concurrents[:3])) if concurrents \
                    else "le répondeur ne lit pas le fait modifié"
            detail = {"cas": cas, "categorie": ed.categorie, "question": ed.question["question"], "ancienne": ed.question["reponse"],
                      "attendu": attendu, "obtenu": obtenu, "modification": modification.description, "raison": raison}
            (tableau["exemples_suivent"] if cas == "suivent" else tableau["echecs"]).append(detail)
            self.editeur.defaire(modification)
            apres = self.rep.repondre(ed.question["question"])["reponse"]
            if not meme_reponse(apres, ed.question["reponse"]):
                tableau["non_restaures"] += 1
                tableau["exemples_non_restaures"].append({"question": ed.question["question"], "ancienne": ed.question["reponse"],
                                                          "apres": apres, "modification": modification.description})
        return tableau


def imprimer(tableau: dict) -> None:
    """Le tableau, puis cinq exemples par cas d'échec."""
    t = tableau
    print(f"total {t['total']} · suivent {t['suivent']} · restent {t['restent']} · autres {t['autres']}"
          f" · non restaurées après annulation {t['non_restaures']}"
          f" · {'RÉUSSI' if t['total'] and t['suivent'] >= 0.95 * t['total'] else 'RATÉ'} (critère : ≥ 95 %)")
    cats = [c for c in t["par_categorie"] if not c.endswith(" suivent")]
    print("  par catégorie (suivent / total) : " + ", ".join(f"{c} {t['par_categorie'][c + ' suivent']} / {t['par_categorie'][c]}" for c in cats))
    if t["ecartees"]:
        print("  éditions écartées (hors total) : " + ", ".join(f"{r} {n}" for r, n in t["ecartees"].most_common()))
    causes = Counter(e["raison"].split(" : ")[0] for e in t["echecs"])
    if causes:
        print("  causes des échecs : " + " ; ".join(f"{c} {n}" for c, n in causes.most_common()))
    for cas in ("restent", "autres"):
        exemples = [e for e in t["echecs"] if e["cas"] == cas][:5]
        if exemples:
            print(f"\n{cas} — {len([e for e in t['echecs'] if e['cas'] == cas])} cas, exemples :")
        for e in exemples:
            print(f"  · {e['question']}\n    ancienne « {e.get('ancienne')} » · attendue « {e.get('attendu')} » · obtenue « {e.get('obtenu')} »"
                  f"\n    {e.get('modification', '')}\n    raison : {e['raison']}")
    if t["exemples_non_restaures"]:
        print(f"\nnon restaurées — {t['non_restaures']} cas, exemples :")
        for e in t["exemples_non_restaures"][:5]:
            print(f"  · {e['question']}\n    d'origine « {e['ancienne']} » · après annulation « {e['apres']} »\n    {e['modification']}")
    if t["exemples_suivent"]:
        print("\nsuivent — 3 exemples :")
        for e in t["exemples_suivent"][:3]:
            print(f"  · {e['question']}\n    « {e['ancienne']} » → « {e['obtenu']} » · {e['modification']}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--details", type=Path, required=True, help="le .jsonl des détails de compose.py (question, attendu, juste, sauts)")
    p.add_argument("--nombre", type=int, default=100)
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    base = takalaya.Takalaya.load(str(args.base))
    mesure = Mesure(base)
    justes = mesure.justes(args.details)
    print(f"{len(justes)} questions justes relues en {time.time() - t0:.0f} s")
    tableau = mesure.mesurer(justes, args.nombre)
    imprimer(tableau)
    # le disque n'a pas bougé : on recharge et on repose dix questions
    base2 = takalaya.Takalaya.load(str(args.base))
    rep2 = RepondeurCompose(base2)
    identiques = sum(meme_reponse(rep2.repondre(q["question"])["reponse"], q["attendu"]) for q in justes[:10])
    print(f"\nbase rechargée depuis le fichier : {identiques} / 10 questions redonnent la réponse d'origine")


if __name__ == "__main__":
    main()
