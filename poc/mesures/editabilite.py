#!/usr/bin/env python3
"""La mesure d'éditabilité (PLAN-INTELLECT.md §4.3, « la thèse du projet ») : on modifie un fait dans takalaya, la réponse doit suivre.

    cd poc && ../.venv/bin/python mesures/editabilite.py --base data/takalaya/2wiki-contextes.rkyv \\
        --details data/jeux/2wiki/dev.json.compose.2wiki-contextes.jsonl --nombre 100

À quoi ça sert : prouver que le répondeur lit la base au lieu de « savoir » les faits. On prend 100 questions auxquelles le
répondeur composé (`intellect/compose.py`) répond juste, on repère pour chacune LE fait de la base qui porte la réponse (le dernier
saut non vide : le lien `charles brabin →naissance→ date{valeur: 18820417}`, ou l'événement `direct{agent: charles brabin, patient:
the mask of fu manchu}`), on le modifie EN MÉMOIRE (jamais `save`), on repose la question, et on compte les réponses qui suivent la
modification. Réussi si au moins 95 sur 100 suivent.

Comment on modifie un fait, avec la façade takalaya telle qu'elle est :
- un lien `source →rôle→ cible` : `base.replace(source, rôle, ancienne_cible, 0)` met le compte de l'ancien lien à zéro (l'arête
  reste dans `links()`, avec un compte 0), puis `base.accumulate(source, rôle, nouvelle_cible, 1)` écrit le nouveau ; le répondeur
  trie les cibles par compte décroissant, donc il lit la nouvelle ;
- un événement `verbe{rôle: partie, …}` : la façade n'a AUCUNE méthode qui baisse ou retire le compte d'un composé
  (`replace_in_family` refuse la famille des structures, `compound(tête, parties, n)` ne fait qu'ajouter n). On écrit donc le nouvel
  événement (les mêmes parties, la partie visée remplacée) par `base.compound(tête, parties, ancien_compte_max + 1)` : il passe devant
  l'ancien au tri par `compound_count`. L'ancien événement reste dans la base avec son compte : c'est la limite à retenir.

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

from intellect.compose import RepondeurCompose, meme_reponse  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402

DIX_ANS = 100000            # dans une valeur AAAAMMJJ, dix ans = +100000 : 19040408 → 19140408
SAUTS_DATE = ("naissance", "mort", "publication")
SAUTS_LIEU = ("lieu_bear", "lieu_die")
# un saut qui lit un événement → la tête de l'événement qu'il lit
VERBE_DU_SAUT = {"director": "direct", "performer": "perform", "composer": "compose", "father": "parent", "mother": "parent",
                 "parent": "parent", "child": "parent", "spouse": "conjoint", "sibling": "frere_soeur",
                 "naissance": "bear", "mort": "die", "publication": "release", "lieu_bear": "bear", "lieu_die": "die"}
# un saut qui lit un lien → les rôles de lien qu'il essaie, dans l'ordre du répondeur
ROLES_DU_SAUT = {"naissance": ["naissance"], "mort": ["mort"], "publication": ["publication", "temps"],
                 "lieu_bear": ["lieu_naissance"], "lieu_die": ["lieu_mort"], "pays": ["nationalite", "pays", "lieu_naissance"]}


class RepondeurTrace(RepondeurCompose):
    """Le répondeur composé, avec l'id de chaque résultat dans la trace des sauts.

    À quoi ça sert : `compose.py` ne garde que le nom du résultat de chaque saut ; pour modifier le fait, il faut l'id de l'entité
    qui le porte (le réalisateur dont on change la date de naissance) et l'id du résultat (l'ancienne date, l'ancien réalisateur).
    Exemple : « When was the director of film X born? » → sauts `[{saut: entite, id: 10149}, {saut: director, id: 2231,
    resultat: "john francis dillon"}, {saut: naissance, id: 18870000.0, resultat: 18870000.0}]`.
    Ce qu'elle fait : la copie de `RepondeurCompose._chaine`, avec la clé `id` (un id de notion, ou la valeur de la date) ajoutée à
    chaque saut.
    """

    def _chaine(self, texte_entite: str, chaine: list[str], sauts: list[dict]):
        e = self.entite(texte_entite)
        sauts.append({"saut": "entite", "texte": texte_entite, "id": e, "nom": self._nom(e)})
        if e is None:
            return None, "entité absente"
        courant: int | float | None = e
        for s in chaine:
            courant = self._saut(courant, s)
            sauts.append({"saut": s, "id": courant, "resultat": courant if isinstance(courant, float) else self._nom(courant)})
            if courant is None:
                return None, f"saut vide : {s}"
        return courant, ""


@dataclass
class Fait:
    """Un fait de la base, localisé : un lien de profil ou une partie d'un événement.

    Exemple (lien) : `Fait("lien", source=461, role=12, ancien=8536, compte=1)` pour `charles brabin →naissance→ date{valeur: 18820417}`.
    Exemple (événement) : `Fait("evenement", source=10149, role=agent, ancien=2231, compte=1, evenement=55021, tete=direct)` pour
    `direct{agent: john francis dillon, patient: the half way girl}` : la partie `agent` est ce qu'on remplacera.
    """
    genre: str
    source: int
    role: int
    ancien: int
    compte: int
    evenement: int | None = None
    tete: int | None = None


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
        for nom_role in ROLES_DU_SAUT.get(saut, []):
            f = self._lien(porteur, nom_role, resultat)
            if f is not None:
                return f
        verbe = VERBE_DU_SAUT.get(saut)
        if verbe is None:
            return None
        return self._partie_evenement(porteur, verbe, lambda partie: partie == resultat)

    def _localiser_date(self, porteur: int, saut: str, valeur: float) -> Fait | None:
        """Même ordre que `RepondeurCompose.date` : le lien du rôle, l'événement (`bear`, `die`, `release`) avec sa partie `temps`,
        puis pour une publication le lien `temps` du titre et les événements de sortie (`premiere`, `air`…)."""
        meme_date = lambda q: self.rep.valeur_date(q) == valeur  # noqa: E731
        f = self._lien(porteur, saut, None, meme_date)
        if f is not None:
            return f
        f = self._partie_evenement(porteur, VERBE_DU_SAUT[saut], meme_date, role=self.rep.roles["temps"])
        if f is not None or saut != "publication":
            return f
        f = self._lien(porteur, "temps", None, meme_date)
        if f is not None:
            return f
        for ev in self.base.occurrences_all(porteur)[:20]:
            if self.base.head(ev) in self.rep.verbes_sortie:
                q = self.base.part(ev, self.rep.roles["temps"])
                if q is not None and meme_date(q):
                    return Fait("evenement", porteur, self.rep.roles["temps"], q, self.base.compound_count(ev) or 0, ev, self.base.head(ev))
        return None

    def _lien(self, porteur: int, nom_role: str, cible: int | None, critere=None) -> Fait | None:
        r = self.rep.roles.get(nom_role)
        if r is None:
            return None
        for c, compte in self.base.links(porteur, r):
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

        Un lien : `replace(source, rôle, ancien, 0)` puis `accumulate(source, rôle, nouveau, 1)`.
        Un événement : `compound(tête, parties avec la partie remplacée, compte_max + 1)` — l'ancien événement reste (la façade
        ne sait pas baisser le compte d'un composé) ; le nouveau passe devant au tri par compte.
        """
        b = self.base
        if fait.genre == "lien":
            b.replace(fait.source, fait.role, fait.ancien, 0)
            compte_nouveau = b.weight(fait.source, fait.role, nouveau) or 0
            b.accumulate(fait.source, fait.role, nouveau, 1)
            inverses = [(b.replace, (fait.source, fait.role, fait.ancien, fait.compte)),
                        (b.replace, (fait.source, fait.role, nouveau, compte_nouveau))]
            desc = f"lien {b.name(fait.source)} →{b.name(fait.role)}→ {b.render(fait.ancien)} (compte {fait.compte} → 0) ; nouveau : {b.render(nouveau)} (+1)"
            return Modification(fait, nouveau, desc, inverses)
        parties = b.parts(fait.evenement)
        parties_nouvelles = [(r, nouveau if (r == fait.role and p == fait.ancien) else p) for r, p in parties]
        compte_max = max((b.compound_count(ev) or 0) for ev in b.occurrences_all(fait.source) if b.head(ev) == fait.tete)
        ev_nouveau, _ = b.compound(fait.tete, parties_nouvelles, compte_max + 1)
        # défaire : on ne peut pas baisser le compte du nouveau ; on remet l'ancien devant en le relevant au-dessus
        inverses = [(b.compound, (fait.tete, parties, compte_max + 2))]
        desc = f"événement {b.render(fait.evenement)} (compte {fait.compte}) ; nouveau : {b.render(ev_nouveau)} (compte {compte_max + 1})"
        return Modification(fait, nouveau, desc, inverses)

    def defaire(self, modification: Modification) -> None:
        """Rejoue les opérations inverses : les comptes des liens reviennent à leur valeur ; l'ancien événement repasse devant."""
        for fonction, arguments in modification.inverses:
            fonction(*arguments)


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
    """Les faits modifiables d'une question répondue juste : le dernier saut (une date, un lieu, un pays), et le saut `director` s'il
    y en a un (changer le réalisateur, la date lue ensuite doit être celle du nouveau)."""
    sauts = q["sauts"]
    out: list[Edition] = []
    dernier = sauts[-1]
    if dernier["saut"] in SAUTS_DATE:
        out.append(Edition(q, len(sauts) - 1, "date-comparaison" if len(cotes(sauts)) == 2 else "date-composition"))
    elif dernier["saut"] in SAUTS_LIEU:
        out.append(Edition(q, len(sauts) - 1, "lieu"))
    elif dernier["saut"] == "pays":
        out.append(Edition(q, len(sauts) - 1, "pays"))
    elif dernier["saut"] == "director":   # « Who is the director of film X? » : le réalisateur est le fait final
        out.append(Edition(q, len(sauts) - 1, "realisateur"))
        return out
    for i, s in enumerate(sauts):
        if s["saut"] == "director":
            out.append(Edition(q, i, "realisateur"))
            break
    return out


def choisir(questions: list[dict], nombre: int) -> list[Edition]:
    """Prend `nombre` éditions, une question au plus une fois, en tournant sur les catégories (date-comparaison, date-composition, lieu,
    realisateur, pays) pour varier : une catégorie épuisée laisse sa place aux autres."""
    par_categorie: dict[str, list[Edition]] = {}
    for q in questions:
        for e in editions_possibles(q):
            par_categorie.setdefault(e.categorie, []).append(e)
    choisies: list[Edition] = []
    vues: set[str] = set()
    while len(choisies) < nombre and any(par_categorie.values()):
        for cat in list(par_categorie):
            file = par_categorie[cat]
            while file:
                e = file.pop(0)
                if e.question["question"] not in vues:
                    vues.add(e.question["question"])
                    choisies.append(e)
                    break
            if len(choisies) >= nombre:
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
                for s in r["sauts"]:
                    if s["saut"] != "entite" and isinstance(s["id"], int):
                        self.reservoirs.setdefault(s["saut"], []).append(s["id"])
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
        if saut["saut"] == "director":
            return self._preparer_realisateur(ed, porteur)
        fait = self.editeur.localiser(porteur, saut["saut"], saut["id"])
        if fait is None:
            return None, None, None, "fait non localisé"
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
        # un lieu ou un pays : une autre notion existante, rencontrée comme résultat du même saut ailleurs
        for candidat in self.reservoirs.get(saut["saut"], []):
            if candidat not in (saut["id"], porteur):
                return fait, candidat, self.base.name(candidat), ""
        return None, None, None, "pas d'autre notion pour ce saut"

    def _preparer_realisateur(self, ed: Edition, film: int):
        """Changer le réalisateur : le nouveau est un autre réalisateur de la base dont la suite des sauts (naissance, lieu…) se lit,
        et, pour une comparaison, dont la valeur fait basculer le gagnant."""
        sauts, i = ed.question["sauts"], ed.indice
        fait = self.editeur.localiser(film, "director", sauts[i]["id"])
        if fait is None:
            return None, None, None, "fait non localisé"
        suite: list[str] = []            # les sauts lus après le réalisateur, jusqu'à l'entité suivante : [naissance], [lieu_bear]…
        for s in sauts[i + 1:]:
            if s["saut"] == "entite":
                break
            suite.append(s["saut"])
        cs = cotes(sauts)
        for candidat in self.reservoirs.get("director", []):
            if candidat in (sauts[i]["id"], film):
                continue
            courant: int | float | None = candidat
            for s in suite:
                courant = self.rep._saut(courant, s)
                if courant is None:
                    break
            if courant is None or courant == sauts[-1]["id"]:
                continue
            if len(cs) == 2:   # bridge_comparison : le candidat doit faire basculer la réponse
                attendu = self._gagnant_si(sauts, i, courant)
                if attendu is None or normaliser(attendu) == normaliser(self.derniere_reponse):
                    continue
            else:
                attendu = self.rep._date_texte(courant) if isinstance(courant, float) else self.base.name(courant)
            return fait, candidat, attendu, ""
        return None, None, None, "aucun autre réalisateur ne donne une réponse différente"

    def _gagnant_si(self, sauts: list[dict], i: int, nouvelle_valeur) -> str | None:
        """Le texte de l'entité qui gagnerait la comparaison si le côté du saut `i` lisait `nouvelle_valeur`."""
        if not isinstance(nouvelle_valeur, float):
            return None
        cs = cotes(sauts)
        (texte_a, segs_a), (texte_b, segs_b) = cs
        ga, gb = grandeur(segs_a), grandeur(segs_b)
        if ga is None or gb is None or ga == gb:
            return None
        ancien = normaliser(self.derniere_reponse)
        b_gagne = ancien == normaliser(texte_b)
        sens_min = (gb < ga) if b_gagne else (ga < gb)
        cote_b = i >= len(sauts) - sum(len(seg) for seg in segs_b)
        ga2, gb2 = (ga, nouvelle_valeur) if cote_b else (nouvelle_valeur, gb)
        if ga2 == gb2:
            return None
        return texte_a if ((ga2 < gb2) == sens_min) else texte_b

    # ── la boucle ──
    def mesurer(self, questions: list[dict], nombre: int) -> dict:
        """Choisit les éditions, les applique une à une (modifier → reposer → classer → défaire), rend le tableau et les exemples."""
        editions = choisir(questions, nombre)
        tableau = {"total": 0, "suivent": 0, "restent": 0, "autres": 0, "non_restaures": 0, "ecartees": Counter(),
                   "par_categorie": Counter(), "echecs": [], "exemples_suivent": []}
        for ed in editions:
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
            detail = {"cas": cas, "categorie": ed.categorie, "question": ed.question["question"], "ancienne": ed.question["reponse"],
                      "attendu": attendu, "obtenu": obtenu, "modification": modification.description,
                      "raison": r["raison"] or ("l'ancienne valeur est encore lue" if cas == "restent" else "")}
            (tableau["exemples_suivent"] if cas == "suivent" else tableau["echecs"]).append(detail)
            self.editeur.defaire(modification)
            if not meme_reponse(self.rep.repondre(ed.question["question"])["reponse"], ed.question["reponse"]):
                tableau["non_restaures"] += 1
        return tableau


def imprimer(tableau: dict) -> None:
    """Le tableau, puis cinq exemples par cas d'échec."""
    t = tableau
    print(f"total {t['total']} · suivent {t['suivent']} · restent {t['restent']} · autres {t['autres']}"
          f" · non restaurées après annulation {t['non_restaures']}"
          f" · {'RÉUSSI' if t['total'] and t['suivent'] >= 0.95 * t['total'] else 'RATÉ'} (critère : ≥ 95 %)")
    print("  par catégorie : " + ", ".join(f"{c} {n}" for c, n in t["par_categorie"].most_common()))
    if t["ecartees"]:
        print("  éditions écartées (hors total) : " + ", ".join(f"{r} {n}" for r, n in t["ecartees"].most_common()))
    for cas in ("restent", "autres"):
        exemples = [e for e in t["echecs"] if e["cas"] == cas][:5]
        if exemples:
            print(f"\n{cas} — {len([e for e in t['echecs'] if e['cas'] == cas])} cas, exemples :")
        for e in exemples:
            print(f"  · {e['question']}\n    ancienne « {e.get('ancienne')} » · attendue « {e.get('attendu')} » · obtenue « {e.get('obtenu')} »"
                  f"\n    {e.get('modification', '')}\n    raison : {e['raison']}")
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
