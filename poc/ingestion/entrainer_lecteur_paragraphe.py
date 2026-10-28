#!/usr/bin/env python3
"""Entraîne et évalue le lecteur au niveau du paragraphe (`lecteur_paragraphe.py`, PLAN-INTELLECT §8.8 étape 3, §7.4).

    .venv/bin/python poc/ingestion/entrainer_lecteur_paragraphe.py --epoques 4
    .venv/bin/python poc/ingestion/entrainer_lecteur_paragraphe.py --evaluer-seulement     # le modèle installé, sur dev
    .venv/bin/python poc/ingestion/entrainer_lecteur_paragraphe.py --v2 --epoques 5 --ouvriers 16   # le lecteur V2 (PLAN §8.16)
    .venv/bin/python poc/ingestion/entrainer_lecteur_paragraphe.py --v2 --parts-max 5 --epoques 2    # son essai court (≈ 1 % du train)
    .venv/bin/python poc/ingestion/entrainer_lecteur_paragraphe.py --mesurer-v2                     # V2 contre V1, cinq jeux

À quoi ça sert : apprendre les mentions, le regroupement et les faits sur le jeu de `jeux/supervision_paragraphe.py` (train), caler les seuils
par relation sur la validation (un paragraphe de train sur 20, précision ≥ 90 %), puis mesurer sur dev, contre le lecteur actuel sur les
mêmes paragraphes : précision, rappel, F1 par relation sur les faits de preuve, et à part sur les faits « coréférence » (la phrase de l'objet
ne nomme pas le sujet) et « fusion » (noms longs ou coupés).

Exemple de sortie (`data/modeles/lecteur_paragraphe.rapport.txt`) : « director  P 0,97 R 0,93 F1 0,95 | actuel P 0,96 R 0,90 F1 0,93 ».

La mesure, sur un cas. Le paragraphe de dev « Polish-Russian War (film) » porte le fait de preuve (Polish-Russian War, director, Xawery
Żuławski). Un lecteur qui écrit (titre, director, Xawery Żuławski) le trouve (rappel) ; un fait écrit est **jugé** quand son sujet et sa
relation sont ceux d'un fait de preuve du paragraphe (la case « réalisateur de ce film ») : il est juste si son objet est celui de la preuve,
faux sinon (« Borys Szyc » écrit réalisateur) ; un fait d'une case que 2Wiki ne met pas en preuve (l'année du film, si aucune question ne la
demande) n'est pas jugé. Les noms se comparent par leurs écritures (entier, sans parenthèse, sans titre de noblesse, nom de famille, pays par
l'adjectif) ; les dates par leurs composantes (même année, et même mois, même jour quand les deux les ont). Le lecteur actuel est lu dans ses
prédictions sur 2wiki-contextes (`data/analyse/2wiki-contextes/lecteur/partNNNN.jsonl.gz`, seuils de `seuils.json`) : ce sont exactement
les candidats que l'ingestion lui soumet (noms fusionnés par les règles, pronoms ramenés), avant `relation_corrigee`.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from ingestion.entites import forme_du_titre  # noqa: E402
from ingestion.lecteur import RELATIONS, TablePlongements  # noqa: E402
from ingestion.lecteur_paragraphe import (CHEMIN_MODELE_DEFAUT, CHEMIN_TABLE_DEFAUT, COUCHES, D, RELATIONS_V2_VALEUR, SCHEMA_V1,  # noqa: E402
                                          SCHEMA_V2, TETES, LecteurParagraphe, construire_reseau, encoder_ligne, tableaux_du_lot, tenseurs)
from jeux.supervision_distante import base_de_date, ecritures_du_pays, est_son_article, nom_court, sans_parenthese, \
    sans_titre_de_noblesse  # noqa: E402
from jeux.supervision_paragraphe import DOSSIER_SORTIE, est_une_forme_du_titre, normaliser  # noqa: E402

DONNEES = RACINE_POC / "data"
DOSSIER_ACTUEL = DONNEES / "analyse" / "2wiki-contextes"
TITRES_ACTUEL = DONNEES / "corpus" / "2wiki-contextes.titres.txt"


# ── les données ──

def lire_lignes(chemin: Path, limite: int | None = None) -> list[str]:
    """Les lignes brutes d'un `.jsonl` (décodées à la demande par le chargeur : 154 000 paragraphes décodés tiendraient 3 Go)."""
    lignes = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            lignes.append(ligne)
            if limite and len(lignes) >= limite:
                break
    return lignes


def charger_table(chemin: Path = CHEMIN_TABLE_DEFAUT) -> TablePlongements:
    """La table figée des plongements takalaya des mots, reprise du lecteur actuel (18 418 mots de 2wiki-tout, dimension 128)."""
    import torch
    sauve = torch.load(chemin, map_location="cpu", weights_only=False)
    return TablePlongements(sauve["table_mots"], np.asarray(sauve["table_vecteurs"], np.float16)[1:])


class JeuDeParagraphes:
    """Le jeu pour le chargeur torch : la ligne i décodée et encodée (`encoder_ligne`) à la demande, dans l'ouvrier du chargeur."""

    def __init__(self, lignes: list[str], table: TablePlongements) -> None:
        self.lignes = lignes
        self.table = table
        self.longueurs = [len(ligne) for ligne in lignes]

    def __len__(self) -> int:
        return len(self.lignes)

    def __getitem__(self, i: int):
        return encoder_ligne(json.loads(self.lignes[i]), self.table)


def lots_par_longueur(longueurs: list[int], lot: int, graine: int) -> list[list[int]]:
    """Les lots d'indices : mélangés, puis triés par longueur par paquets de 50 lots (moins de remplissage), puis les lots mélangés.
    Exemple : 1 000 paragraphes, lot 32 → 32 lots dont les paragraphes ont des longueurs voisines."""
    hasard = random.Random(graine)
    ordre = list(range(len(longueurs)))
    hasard.shuffle(ordre)
    lots = []
    paquet = lot * 50
    for debut in range(0, len(ordre), paquet):
        morceau = sorted(ordre[debut:debut + paquet], key=lambda i: longueurs[i])
        lots += [morceau[k:k + lot] for k in range(0, len(morceau), lot)]
    hasard.shuffle(lots)
    return lots


def _assembler(paragraphes):
    return tableaux_du_lot(paragraphes, echantillonner=True)


# ── la perte ──

def pertes(reseau, t: dict, poids_positifs=None) -> dict:
    """Les trois pertes d'un lot (tenseurs sur l'appareil) : étiquettes (entropie croisée par jeton du texte), regroupement (− log de la
    masse des bons antécédents), faits (entropie binaire par relation permise, moyenne par paire ; un positif de la relation r pèse
    `poids_positifs[r]` — voir `poids_des_positifs`)."""
    import torch
    import torch.nn.functional as F
    h = reseau.encoder(t["haches"], t["plong"], t["formes"], t["segments"], t["vide"])
    logits_e = reseau.tete_etiquettes(h)
    perte_e = F.cross_entropy(logits_e.reshape(-1, logits_e.shape[-1]).float(), t["etiquettes"].reshape(-1), ignore_index=-100)
    m = reseau.mentions(h, t["m_debut"], t["m_fin"], t["m_genre"])
    if t["c_anaphore"].numel():
        s = reseau.coref(m, t["c_anaphore"], t["c_antecedents"], t["c_distances"])
        perte_c = (torch.logsumexp(s, 1) - torch.logsumexp(s.masked_fill(~t["c_cibles"], -1e4), 1)).mean()
    else:
        perte_c = h.sum() * 0
    if t["r_paires"].shape[0]:
        logits_r = reseau.relations(m, t["r_paires"], t["r_masque"], t["r_distances"], t["r_phrases"], t["r_classes"])
        poids = t["r_classes"].float() * t["r_poids"]
        if poids_positifs is not None:
            poids = poids * (1 + (poids_positifs.unsqueeze(0) - 1) * t["r_etiquettes"])
        perte_r = (F.binary_cross_entropy_with_logits(logits_r, t["r_etiquettes"], reduction="none") * poids).sum(1).mean()
    else:
        perte_r = h.sum() * 0
    return {"etiquettes": perte_e, "regroupement": perte_c, "faits": perte_r}


def poids_des_positifs(chemin_stats: Path, plafond: float = 10.0) -> np.ndarray:
    """Le poids d'un positif par relation : la racine du rapport entre la relation la plus fréquente de train et celle-ci, entre 1 et
    `plafond`. Exemple : director 46 800 faits → 1 ; mother 1 170 → √40 ≈ 6,3 ; place of burial 87 → 10 (plafond). Sans ce poids, le
    lecteur v1 ne donnait jamais 0,5 à place of death (rappel 0,7 % sur dev)."""
    comptes = json.loads(chemin_stats.read_text(encoding="utf-8"))["sources"]["train"]["faits_par_relation"]
    plus = max(comptes.values())
    return np.array([min(plafond, max(1.0, (plus / max(1, comptes.get(r, 1))) ** 0.5)) for r in RELATIONS], np.float32)


def entrainer(lignes_train: list[str], lignes_validation: list[str], table: TablePlongements, epoques: int, lot: int, lr: float,
              appareil: str, d: int = D, couches: int = COUCHES, tetes: int = TETES, ouvriers: int = 6, graine: int = 0, journal=print,
              poids_positifs: np.ndarray | None = None):
    """L'entraînement : AdamW, montée linéaire sur 1 000 pas puis cosinus, bf16, gradient borné à 1 ; une mesure sur la validation à la
    fin de chaque époque (`mesurer_validation`). Rend le réseau et l'historique."""
    import torch
    torch.manual_seed(graine)
    reseau = construire_reseau(table, d=d, couches=couches, tetes=tetes).to(appareil)
    appris = [p for p in reseau.parameters() if p.requires_grad]
    optimiseur = torch.optim.AdamW(appris, lr=lr, weight_decay=0.01)
    jeu = JeuDeParagraphes(lignes_train, table)
    pas_par_epoque = math.ceil(len(jeu) / lot)
    total = pas_par_epoque * epoques
    montee = min(1000, total // 10)

    def taux(pas: int) -> float:
        if pas < montee:
            return (pas + 1) / montee
        return 0.5 * (1 + math.cos(math.pi * (pas - montee) / max(1, total - montee)))

    planificateur = torch.optim.lr_scheduler.LambdaLR(optimiseur, taux)
    poids_t = None if poids_positifs is None else torch.as_tensor(poids_positifs).to(appareil)
    historique = []
    pas = 0
    for epoque in range(epoques):
        reseau.train()
        chargeur = torch.utils.data.DataLoader(jeu, batch_sampler=lots_par_longueur(jeu.longueurs, lot, graine + epoque),
                                               collate_fn=_assembler, num_workers=ouvriers, persistent_workers=False, prefetch_factor=4)
        t0 = time.time()
        cumul = Counter()
        for k, t in enumerate(chargeur):
            t = tenseurs(t, appareil)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=appareil.startswith("cuda")):
                p = pertes(reseau, t, poids_t)
            perte = p["etiquettes"] + p["regroupement"] + p["faits"]
            optimiseur.zero_grad(set_to_none=True)
            perte.backward()
            torch.nn.utils.clip_grad_norm_(appris, 1.0)
            optimiseur.step()
            planificateur.step()
            pas += 1
            for nom, v in p.items():
                cumul[nom] += float(v.detach())
            if (k + 1) % 500 == 0:
                journal(f"  époque {epoque + 1} pas {k + 1}/{pas_par_epoque} : " +
                        ", ".join(f"{n} {cumul[n] / 500:.4f}" for n in ("etiquettes", "regroupement", "faits")) + f" ({time.time() - t0:.0f} s)")
                cumul = Counter()
        mesure = mesurer_validation(reseau, lignes_validation, table, appareil)
        mesure.update(epoque=epoque + 1, duree_s=round(time.time() - t0, 1))
        historique.append({k: v for k, v in mesure.items() if k not in ("probabilites", "etiquettes_paires", "cases")})
        journal(f"époque {epoque + 1} : validation {json.dumps(historique[-1], ensure_ascii=False)}")
    return reseau, historique


def mesurer_validation(reseau, lignes: list[str], table: TablePlongements, appareil: str, lot: int = 16, schema=SCHEMA_V1) -> dict:
    """Sur la validation, structure donnée (mentions et entités du jeu) : exactitude des étiquettes de jetons, part des mentions dont le
    meilleur antécédent est juste, et les probabilités des paires d'entités avec leurs étiquettes (pour le calage des seuils). Les cases
    jugeables : pour une ligne V1, la case (sujet, relation) d'un fait de preuve (`cases_de_preuve`) ; pour une ligne V2, toute paire
    listée (fait gardé ou négatif gardé) dont la classe est permise et le fait n'est pas incertain."""
    import torch
    reseau.eval()
    R = len(schema.relations)
    justes_e = total_e = justes_c = total_c = 0
    probabilites, etiquettes, cases, poids_faux = [], [], [], []
    with torch.no_grad():
        for debut in range(0, len(lignes), lot):
            paragraphes = [encoder_ligne(json.loads(x), table, schema) for x in lignes[debut:debut + lot]]
            t = tenseurs(tableaux_du_lot(paragraphes), appareil)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=appareil.startswith("cuda")):
                h = reseau.encoder(t["haches"], t["plong"], t["formes"], t["segments"], t["vide"])
                e = reseau.tete_etiquettes(h).argmax(-1)
                m = reseau.mentions(h, t["m_debut"], t["m_fin"], t["m_genre"])
                valides = t["etiquettes"] >= 0
                justes_e += int(((e == t["etiquettes"]) & valides & (t["etiquettes"] > 0)).sum())
                total_e += int((valides & (t["etiquettes"] > 0)).sum())
                if t["c_anaphore"].numel():
                    s = reseau.coref(m, t["c_anaphore"], t["c_antecedents"], t["c_distances"])
                    choix = s.argmax(1)
                    justes_c += int(t["c_cibles"][torch.arange(len(choix), device=choix.device), choix].sum())
                    total_c += len(choix)
                if t["r_paires"].shape[0]:
                    logits = reseau.relations(m, t["r_paires"], t["r_masque"], t["r_distances"], t["r_phrases"], t["r_classes"])
                    probabilites.append(torch.sigmoid(logits.float()).cpu().numpy())
                    etiquettes.append(t["r_etiquettes"].cpu().numpy())
                    jugeables = (t["r_classes"] & (t["r_poids"] > 0)).cpu().numpy()
                    explicites = np.array([paragraphes[b].explicite for b, _, _ in t["r_qui"]], bool)[:, None]
                    cases.append(jugeables & (explicites | cases_de_preuve(paragraphes, t["r_qui"], R)))
                    faibles = ((t["r_poids"] > 0) & (t["r_poids"] < 1)).cpu().numpy()
                    poids_faux.append(np.where(faibles, POIDS_FAUX_FAIBLE, 1.0).astype(np.float32))
    probabilites = np.concatenate(probabilites) if probabilites else np.zeros((0, R))
    etiquettes = np.concatenate(etiquettes) if etiquettes else np.zeros((0, R))
    cases = np.concatenate(cases) if cases else np.zeros((0, R), bool)
    poids_faux = np.concatenate(poids_faux) if poids_faux else np.zeros((0, R), np.float32)
    predits = (probabilites >= 0.5) & cases
    vp = float((predits & (etiquettes > 0)).sum())
    reseau.train()
    return {"rappel_jetons_de_mention": round(justes_e / max(1, total_e), 4), "antecedent_juste": round(justes_c / max(1, total_c), 4),
            "faits_precision_05": round(vp / max(1, predits.sum()), 4),
            "faits_rappel_05": round(vp / max(1, ((etiquettes > 0) & cases).sum()), 4),
            "probabilites": probabilites, "etiquettes_paires": etiquettes, "cases": cases, "poids_faux": poids_faux}


def cases_de_preuve(paragraphes: list, qui: list[tuple[int, int, int]], nb_relations: int = len(RELATIONS)) -> np.ndarray:
    """[P, 26] : vrai quand la case (sujet, relation) de la paire porte un fait de preuve dans son paragraphe — la paire est alors jugeable,
    comme sur dev (`juger`). Exemple : le paragraphe d'un film dont la preuve dit le réalisateur : la case (titre, director) est jugeable
    pour toutes les paires (titre, X) ; la case (titre, performer) ne l'est pas si aucune question ne demande d'acteur (« starring Y, Z » :
    Y n'est pas un faux acteur)."""
    sortie = np.zeros((len(qui), nb_relations), bool)
    par_paragraphe = []
    for p in paragraphes:
        c: dict[int, set[int]] = {}
        for (h, _), rs in p.faits.items():
            c.setdefault(h, set()).update(rs)
        par_paragraphe.append(c)
    for k, (b, h, _) in enumerate(qui):
        for r in par_paragraphe[b].get(h, ()):
            sortie[k, r] = True
    return sortie


def precisions_aux_seuils(probabilites: np.ndarray, etiquettes: np.ndarray, cases: np.ndarray, seuils: dict[str, float],
                          relations: tuple[str, ...] = RELATIONS, poids_faux: np.ndarray | None = None) -> dict:
    """Par relation, sur la validation, la précision par case de preuve au seuil calé et le nombre de paires jugées au-dessus.
    Exemple : director → {"precision": 0.95, "juges": 2 410} ; publisher (seuil 2,0 : jamais écrit) → {"precision": 0.0, "juges": 0}.
    À quoi ça sert : l'arbitrage entre les deux lecteurs à l'ingestion (`regles/lecteur_paragraphe.py`) donne une relation au lecteur au
    niveau du paragraphe là où cette précision est ≥ 90 % sur assez de paires."""
    sortie = {}
    for k, r in enumerate(relations):
        garde = cases[:, k] & (probabilites[:, k] >= seuils.get(r, 2.0))
        n = int(garde.sum())
        y = etiquettes[garde, k] > 0
        w = poids_faux[garde, k] if poids_faux is not None else np.ones(n)
        sortie[r] = {"precision": round(float(y.sum() / max(1e-9, (y + w * ~y).sum())) if n else 0.0, 4), "juges": n}
    return sortie


def caler_seuils(probabilites: np.ndarray, etiquettes: np.ndarray, precision_voulue: float = 0.90, minimum: float = 0.5,
                 cases: np.ndarray | None = None, relations: tuple[str, ...] = RELATIONS,
                 poids_faux: np.ndarray | None = None) -> dict[str, float]:
    """Le seuil par relation : les paires triées par probabilité décroissante de la relation, le plus petit seuil (au moins `minimum`) tel que
    la précision des paires au-dessus soit ≥ `precision_voulue` ; 2,0 (jamais) si aucun n'y arrive. `cases` [P, 26] : ne compter, pour la
    relation r, que les paires dont la case (sujet, r) porte un fait de preuve (`cases_de_preuve`) — la précision de dev ; sans `cases`,
    toutes les paires (un acteur de « starring Y, Z » que 2Wiki ne met pas en preuve compterait faux).
    Exemple : 120 paires au-dessus de 0,5 pour « spouse », dont 100 justes (83 %) ; les 90 plus probables ont 82 justes (91 %) : le seuil est la
    probabilité de la 90ᵉ. `poids_faux` [P, R] : ce que compte un négatif au-dessus du seuil (1 par défaut ; 0,1 pour un négatif faible du jeu V2,
    presque toujours vrai quand le modèle y croit — `POIDS_FAUX_FAIBLE`)."""
    seuils = {}
    for k, r in enumerate(relations):
        p = probabilites[:, k]
        y = etiquettes[:, k] > 0
        w = poids_faux[:, k] if poids_faux is not None else np.ones(len(p))
        if cases is not None:
            p, y, w = p[cases[:, k]], y[cases[:, k]], w[cases[:, k]]
        ordre = np.argsort(-p)
        p, y, w = p[ordre], y[ordre], w[ordre]
        garde = p >= minimum
        if not garde.any():
            seuils[r] = 2.0 if not y.any() else float(minimum)
            continue
        cumul = np.cumsum(y[garde]) / np.maximum(1e-9, np.cumsum(y[garde] + w[garde] * ~y[garde]))
        bons = np.where(cumul >= precision_voulue)[0]
        seuils[r] = float(p[garde][bons[-1]]) if len(bons) else 2.0
    return seuils


# ── la comparaison des noms ──

def ecritures(nom: str) -> set[str]:
    """Les écritures normalisées d'un nom attendu : entier, sans parenthèse, sans titre de noblesse, forme du titre, nom de famille, autres
    écritures du pays. Exemple : « Robert North Bradbury » → {robert north bradbury, bradbury} ; « United States » → {united states,
    american, america, u s, usa, …}."""
    formes = {nom, sans_parenthese(nom), sans_titre_de_noblesse(sans_parenthese(nom)), forme_du_titre(nom)}
    court = nom_court(nom)
    if court:
        formes.add(court)
    formes |= set(ecritures_du_pays(nom))
    return {c for c in (normaliser(f) for f in formes) if c}


def composantes_de_date(texte: str) -> tuple[int, int, int] | None:
    """(année, mois, jour) d'une date écrite ou d'une base de l'ingestion (« d:1974-06-12 ») ; 0 pour une composante absente ; rien si ce
    n'est pas une date. Exemple : « 13 May 1877 » → (1877, 5, 13) ; « d:2003-00-00 » → (2003, 0, 0)."""
    m = re.fullmatch(r"d:(-?\d+)-(\d+)-(\d+)", texte.strip())
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not re.search(r"\d", texte):
        return None
    base = base_de_date(texte)
    if not base:
        return None
    a, mo, j = base[2:].split("-")
    return int(a), int(mo), int(j)


def correspond(predit: str, attendu: str) -> bool:
    """Le nom écrit par un lecteur est-il le nom attendu ? Une date : même année, et mêmes mois et jour quand les deux les ont ; un nom :
    son écriture normalisée est l'une des écritures de l'attendu, ou l'inverse. Exemple : (« american », « United States ») → vrai ;
    (« d:1886-03-23 », « March 23, 1886 ») → vrai ; (« st austell cornwall », « St Austell ») → faux (le nom est collé)."""
    da, dp = composantes_de_date(attendu), composantes_de_date(predit)
    if da is not None:
        if dp is None or dp[0] != da[0]:
            return False
        return all(x == y or x == 0 or y == 0 for x, y in zip(dp[1:], da[1:]))
    if dp is not None and not re.search(r"[A-Za-z]{3}", predit):
        return False
    p = normaliser(predit)
    return bool(p) and (p in ecritures(attendu) or normaliser(attendu) in ecritures(predit))


def sujet_correspond(sujet_predit: str | None, est_le_titre: bool, sujet_attendu: str, titre: str) -> bool:
    """Le sujet d'un fait écrit est-il celui du fait de preuve ? Le titre de l'article l'est quand la preuve parle de l'article
    (`est_son_article`, ou un nom qui ouvre le titre : « Ptolemy VI » pour « Ptolemy VI Philometor ») ; sinon par les noms."""
    if est_le_titre and (est_son_article(titre, sujet_attendu) or est_une_forme_du_titre(sujet_attendu, titre)):
        return True
    return sujet_predit is not None and correspond(sujet_predit, sujet_attendu)


# ── l'évaluation contre les faits de preuve ──

def juger(paragraphes: list[dict], predictions: dict, relations: tuple[str, ...] = RELATIONS, cle=None) -> dict:
    """Précision, rappel et F1 par relation, tous faits puis faits « coréférence » puis faits « fusion ».

    `paragraphes` : les lignes de dev (titre, faits de preuve alignés avec leurs marques) ; `predictions` : par titre, les faits écrits
    (sujet, sujet-est-le-titre, relation, objet). Exemple : une preuve (titre, director, X) et deux faits écrits (titre, director, X) et (titre,
    director, Y) → 1 trouvé sur 1 ; 2 jugés dont 1 juste. `relations` : les relations du rapport ; `cle` : la clé d'une ligne dans
    `predictions` (par défaut le titre ; le jeu V2 a plusieurs paragraphes par article : (titre, rang du paragraphe)). Une relation de
    valeur (« population ») compare les chiffres seuls (« 12,345 » = « 12345 »).
    """
    groupes = ("tous", "coreference", "fusion")
    comptes = {g: defaultdict(Counter) for g in groupes}
    for ligne in paragraphes:
        titre = ligne["titre"]
        preuves = [(f[5], f[1], f[6], bool(f[3]), bool(f[4])) for f in ligne["faits"]]
        ecrits = predictions.get(cle(ligne) if cle else titre, [])
        for s, r, o, coref, fusion in preuves:
            marques = ["tous"] + (["coreference"] if coref else []) + (["fusion"] if fusion else [])
            trouve = any(r2 == r and sujet_correspond(s2, est_titre, s, titre) and correspond_valeur(r, o2, o)
                         for s2, est_titre, r2, o2 in ecrits)
            for g in marques:
                comptes[g][r]["preuves"] += 1
                comptes[g][r]["trouves"] += trouve
        for s2, est_titre, r2, o2 in ecrits:
            cases = [(s, o, coref, fusion) for s, r, o, coref, fusion in preuves if r == r2 and sujet_correspond(s2, est_titre, s, titre)]
            if not cases:
                continue
            juste = any(correspond_valeur(r2, o2, o) for _, o, _, _ in cases)
            marques = ["tous"] + (["coreference"] if any(c[2] for c in cases) else []) + (["fusion"] if any(c[3] for c in cases) else [])
            for g in marques:
                comptes[g][r2]["juges"] += 1
                comptes[g][r2]["justes"] += juste
    sortie = {}
    for g in groupes:
        par_relation = {}
        total = Counter()
        for r in relations:
            c = comptes[g][r]
            total.update(c)
            par_relation[r] = mesures(c)
        sortie[g] = {"par_relation": par_relation, "micro": mesures(total)}
    return sortie


def correspond_valeur(relation: str, predit: str, attendu: str) -> bool:
    """`correspond`, sauf pour une relation de valeur (« population ») : les mêmes chiffres. Exemple : (population, « 12,345 », « 12345 »)
    → vrai."""
    if relation in RELATIONS_V2_VALEUR:
        return bool(re.sub(r"\D", "", predit)) and re.sub(r"\D", "", predit) == re.sub(r"\D", "", attendu)
    return correspond(predit, attendu)


def mesures(c: Counter) -> dict:
    """{preuves, trouvés, jugés, justes, précision, rappel, F1} depuis les comptes."""
    p = c["justes"] / c["juges"] if c["juges"] else 0.0
    r = c["trouves"] / c["preuves"] if c["preuves"] else 0.0
    return {"preuves": c["preuves"], "trouves": c["trouves"], "juges": c["juges"], "justes": c["justes"], "precision": round(p, 4),
            "rappel": round(r, 4), "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0}


def predictions_du_lecteur_actuel(titres_voulus: set[str], dossier: Path = DOSSIER_ACTUEL,
                                  chemin_titres: Path = TITRES_ACTUEL) -> dict[str, list[tuple[str, bool, str, str]]]:
    """Les faits écrits par le lecteur actuel sur les paragraphes de 2wiki-contextes : chaque ligne de prédiction (part, rang du document dans
    la part) retrouve son titre par `comptes.json` (documents par part) et `2wiki-contextes.titres.txt` ; gardée si sa confiance atteint le
    seuil de sa relation (`seuils.json`). Exemple : part0000, document 47, (« claude de la trémoille », date of death, « d:1604-00-00 »,
    0,94 ≥ 0,51) → le titre du 48ᵉ document → (claude de la trémoille, vrai, date of death, d:1604-00-00)."""
    titres = chemin_titres.read_text(encoding="utf-8").split("\n")
    comptes = json.loads((dossier / "comptes.json").read_text(encoding="utf-8"))
    seuils = json.loads((dossier / "lecteur" / "seuils.json").read_text(encoding="utf-8"))["seuils"]
    sortie: dict[str, set] = defaultdict(set)
    decalage = 0
    for numero, n in enumerate(comptes):
        chemin = dossier / "lecteur" / f"part{numero:04d}.jsonl.gz"
        if chemin.exists():
            with gzip.open(chemin, "rt", encoding="utf-8") as f:
                for ligne in f:
                    x = json.loads(ligne)
                    r = x["relation"]
                    if r == "aucune" or x["confiance"] < seuils.get(r, 2.0):
                        continue
                    titre = titres[decalage + x["document"]]
                    if titre not in titres_voulus:
                        continue
                    sortie[titre].add((x["sujet"], x["sujet"] == forme_du_titre(titre), r, x["objet"]))
        decalage += n
    return {t: sorted(v) for t, v in sortie.items()}


def predictions_du_lecteur_paragraphe(lecteur: LecteurParagraphe, paragraphes: list[dict], lot: int = 64) -> tuple[dict, dict]:
    """Les faits écrits par le lecteur au niveau du paragraphe sur les paragraphes de dev, et la vitesse (paragraphes par seconde, carte
    comprise, sans le décodage JSON). Le sujet est le nom représentant de l'entité (le titre pour l'entité 0)."""
    import torch
    paires = [(p["titre"], p["texte"]) for p in paragraphes]
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    t0 = time.time()
    lectures = lecteur.lire(paires, lot=lot)
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    duree = time.time() - t0
    sortie = {}
    for lecture in lectures:
        sortie[lecture.titre] = [(lecture.entites[h]["nom"], h == 0, r, lecture.entites[t]["nom"]) for h, r, t, _ in lecture.faits]
    vitesse = {"paragraphes": len(paires), "duree_s": round(duree, 1), "paragraphes_par_s": round(len(paires) / max(duree, 1e-9), 1)}
    return sortie, {"vitesse": vitesse, "lectures": lectures}


def rapport_lisible(rapport: dict) -> str:
    """Le rapport en texte : par relation, le nouveau lecteur et l'actuel côte à côte ; puis les deux cas, puis la vitesse et la taille."""
    lignes = []
    for groupe, titre in (("tous", "Tous les faits de preuve alignés"), ("coreference", "Cas coréférence (la phrase de l'objet ne nomme pas le "
                                                                                          "sujet)"), ("fusion", "Cas fusion (noms longs ou coupés)")):
        n, a = rapport["paragraphe"][groupe], rapport["actuel"][groupe]
        lignes.append(f"== {titre} ==")
        lignes.append(f"{'relation':24s} {'preuves':>7s} | {'P':>5s} {'R':>5s} {'F1':>5s} | actuel {'P':>5s} {'R':>5s} {'F1':>5s}")
        for r in RELATIONS + ("micro",):
            x = n["micro"] if r == "micro" else n["par_relation"][r]
            y = a["micro"] if r == "micro" else a["par_relation"][r]
            if not x["preuves"]:
                continue
            lignes.append(f"{r:24s} {x['preuves']:7d} | {x['precision']:5.3f} {x['rappel']:5.3f} {x['f1']:5.3f} | "
                          f"       {y['precision']:5.3f} {y['rappel']:5.3f} {y['f1']:5.3f}")
        lignes.append("")
    lignes.append(f"vitesse : {json.dumps(rapport.get('vitesse'), ensure_ascii=False)} ; taille : {json.dumps(rapport.get('taille'), ensure_ascii=False)}")
    return "\n".join(lignes)


def evaluer_dev(chemin_modele: Path, chemin_dev: Path, sortie: Path, limite: int | None = None) -> dict:
    """L'évaluation sur dev : les deux lecteurs, les mêmes paragraphes, les mêmes faits de preuve ; écrit `<modèle>.rapport.json/.txt` et
    `<modèle>.dev.lectures.jsonl` (les lectures du nouveau lecteur, pour lire le regroupement à la main)."""
    paragraphes = [json.loads(x) for x in lire_lignes(chemin_dev, limite)]
    lecteur = LecteurParagraphe.charger(chemin_modele)
    nouveau, infos = predictions_du_lecteur_paragraphe(lecteur, paragraphes)
    actuel = predictions_du_lecteur_actuel({p["titre"] for p in paragraphes})
    import torch
    appris = sum(p.numel() for p in lecteur.reseau.parameters() if p.requires_grad)
    rapport = {"paragraphe": juger(paragraphes, nouveau), "actuel": juger(paragraphes, actuel), "vitesse": infos["vitesse"],
               "taille": {"parametres_appris": int(appris), "fichier_mo": round(chemin_modele.stat().st_size / 2 ** 20, 1),
                          "table_figee": list(lecteur.table.vecteurs.shape)},
               "seuils": lecteur.seuils, "paragraphes_dev": len(paragraphes),
               "faits_dev": sum(len(p["faits"]) for p in paragraphes), "infos_modele": lecteur.infos,
               "appareil": lecteur.appareil, "carte": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
    base = sortie.with_suffix("")
    Path(f"{base}.rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(f"{base}.rapport.txt").write_text(rapport_lisible(rapport), encoding="utf-8")
    with open(f"{base}.dev.lectures.jsonl", "w", encoding="utf-8") as f:
        for lecture in infos["lectures"]:
            f.write(json.dumps({"titre": lecture.titre, "texte": lecture.texte, "mentions": lecture.mentions,
                                "entites": [{"nom": e["nom"], "genre": e["genre"], "mentions": e["mentions"]} for e in lecture.entites],
                                "faits": lecture.faits}, ensure_ascii=False) + "\n")
    return rapport


# ── le lecteur V2 : le jeu Wikipédia × Wikidata (PLAN §8.12, §8.16) ──

DOSSIER_V2 = DONNEES / "jeux" / "wikidata-aligne"
CACHE_V2 = DONNEES / "jeux" / "lecteur_v2"                   # l'index du train, les lignes V1 en parts
JOURNAUX_V2 = DONNEES / "journaux" / "lecteur_v2"            # TensorBoard
CHEMIN_MODELE_V2 = DONNEES / "modeles" / "lecteur_paragraphe_v2.pt"
PLAFOND_PAR_RELATION = 40_000      # faits d'une relation tirés par époque, au plus
PART_SANS_FAIT = 0.10              # paragraphes sans fait gardé mais avec des négatifs, en part des paragraphes tirés
TAMPON_PAR_OUVRIER = 4096          # paragraphes encodés avant d'être triés par longueur et coupés en lots
JETONS_PAR_LOT = 16384             # lot × longueur du plus long, au plus
PARAGRAPHES_PAR_LOT = 96


# un négatif faible (`lecteur_paragraphe.POIDS_NEGATIF_FAIBLE`) au-dessus du seuil compte pour un dixième de faux au calage. Lu le
# 27 octobre 2026 : sur 31 négatifs faibles du dev V2 que le modèle met au-dessus de 0,8 en mother, spouse, father, founded by, 28 sont des
# faits vrais que Wikidata n'a pas (« Theodor Caroli was the son of Eva Maria Simoniusin and Andreas Caroli » : la mère n'a pas d'élément).
# Comptés pour un faux entier, ils mettaient le seuil de mother à 2,0 (jamais écrit) et ceux de father, spouse, sibling, child entre 0,98 et
# 1,0 (premier calage) ; pour un demi-faux, mother restait à 2,0.
POIDS_FAUX_FAIBLE = 0.1


def parts_du_partage(partage: str, dossier: Path = DOSSIER_V2) -> list[Path]:
    """Les fichiers de paragraphes d'un partage du jeu V2, dans l'ordre. Exemple : « dev » → 512 chemins `…/dev/paragraphes-part0000.jsonl.gz`…"""
    return sorted((dossier / partage).glob("paragraphes-part*.jsonl.gz"))


def _indexer_une_part(chemin: Path) -> dict:
    """Une part : par paragraphe, sa longueur en caractères, ses faits gardés (indices de relation du schéma V2), son nombre de négatifs
    gardés."""
    longueurs, debuts, relations, negatifs = [], [], [], []
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        for ligne in f:
            x = json.loads(ligne)
            longueurs.append(len(x["texte"]))
            debuts.append(len(relations))
            relations += [SCHEMA_V2.relation_apprise(fait[1]) for fait in x["faits"] if len(fait) <= 8 or fait[8]]
            negatifs.append(sum(1 for *_, g in x.get("negatifs", []) if g))
    return {"longueurs": np.array(longueurs, np.int32), "debuts": np.array(debuts + [len(relations)], np.int64),
            "relations": np.array(relations, np.uint8), "negatifs": np.array(negatifs, np.int32)}


def indexer(partage: str = "train", processus: int = 32, cache: Path = CACHE_V2, parts: list[Path] | None = None) -> dict:
    """L'index d'un partage, calculé une fois (multiprocessus) et gardé dans `<cache>/index-<partage>.npz` : pour chaque paragraphe, sa part,
    son rang dans la part, sa longueur, ses faits gardés (en CSR : `debuts`, `relations`), ses négatifs gardés.
    Exemple : train → 9 355 906 paragraphes, 18 millions de faits ; le tirage équilibré (`tirage_equilibre`) en part."""
    import multiprocessing
    parts = parts if parts is not None else parts_du_partage(partage)
    chemin = cache / f"index-{partage}-{len(parts)}.npz"
    if chemin.exists():
        d = np.load(chemin, allow_pickle=False)
        return {k: d[k] for k in d.files} | {"parts": [Path(p) for p in d["parts"]]}
    cache.mkdir(parents=True, exist_ok=True)
    with multiprocessing.get_context("fork").Pool(processus) as bassin:
        morceaux = bassin.map(_indexer_une_part, parts, chunksize=1)
    sortie = {"part": np.concatenate([np.full(len(m["longueurs"]), k, np.int32) for k, m in enumerate(morceaux)]),
              "ligne": np.concatenate([np.arange(len(m["longueurs"]), dtype=np.int32) for m in morceaux]),
              "longueurs": np.concatenate([m["longueurs"] for m in morceaux]),
              "negatifs": np.concatenate([m["negatifs"] for m in morceaux]),
              "relations": np.concatenate([m["relations"] for m in morceaux])}
    decalage, debuts = 0, []
    for m in morceaux:
        debuts.append(m["debuts"][:-1] + decalage)
        decalage += len(m["relations"])
    sortie["debuts"] = np.concatenate(debuts + [np.array([decalage])])
    np.savez(chemin, parts=np.array([str(p) for p in parts]), **sortie)
    return sortie | {"parts": parts}


def tirage_equilibre(index: dict, nb_relations: int, plafond: int = PLAFOND_PAR_RELATION, graine: int = 0,
                     part_sans_fait: float = PART_SANS_FAIT) -> np.ndarray:
    """Les paragraphes d'une époque, tirés pour qu'aucune relation n'y ait beaucoup plus de `plafond` faits : occupation, instance of,
    country, date of birth font à elles quatre 39 % des faits du train ; sans plafond, une époque apprendrait surtout la première phrase des
    biographies.

    Exemple : plafond 40 000 ; « country » a 2 millions de faits dans le train, « mother » 18 000 → tous les paragraphes qui ont un fait
    « mother » sont pris, et des paragraphes qui ont « country » jusqu'à ce que « country » ait 40 000 faits (plus ceux des paragraphes pris
    pour une autre relation : une époque compte un peu plus que le plafond pour les relations qui vont avec d'autres).
    Ce qu'elle fait : une relation dont le train n'a pas `plafond` faits ne sature jamais, ses paragraphes sont tous pris d'abord ; puis les
    autres paragraphes, dans un ordre tiré au sort (`graine` : une époque = un tirage), sont pris tant qu'ils apportent un fait d'une
    relation non saturée ; enfin `part_sans_fait` × (paragraphes pris) paragraphes sans fait gardé mais avec des négatifs gardés.
    Rend les indices des paragraphes pris (dans l'index), triés.
    """
    hasard = np.random.default_rng(graine)
    debuts, relations = index["debuts"], index["relations"]
    n = len(debuts) - 1
    nb_faits = np.diff(debuts)
    total = np.bincount(relations, minlength=nb_relations)
    rares = total <= plafond
    proprietaire = np.repeat(np.arange(n), nb_faits)
    pris = np.zeros(n, bool)
    pris[np.unique(proprietaire[rares[relations]])] = True
    comptes = np.bincount(relations[pris[proprietaire]], minlength=nb_relations).astype(np.int64)
    restants = np.nonzero(~pris & (nb_faits > 0))[0]
    hasard.shuffle(restants)
    satures = comptes >= plafond
    rel = relations.tolist()
    deb = debuts.tolist()
    for i in restants.tolist():
        rs = rel[deb[i]:deb[i + 1]]
        if any(not satures[r] for r in rs):
            pris[i] = True
            for r in rs:
                comptes[r] += 1
                if comptes[r] >= plafond:
                    satures[r] = True
    sans_fait = np.nonzero((nb_faits == 0) & (index["negatifs"] > 0))[0]
    k = min(len(sans_fait), int(part_sans_fait * pris.sum()))
    if k:
        pris[hasard.choice(sans_fait, k, replace=False)] = True
    return np.nonzero(pris)[0]


def comptes_du_tirage(index: dict, choisis: np.ndarray, nb_relations: int) -> np.ndarray:
    """Les faits par relation des paragraphes tirés. Exemple : [40 812 (country), 41 220 (occupation), …, 16 230 (facet of), …]."""
    debuts, relations = index["debuts"], index["relations"]
    masque = np.zeros(len(debuts) - 1, bool)
    masque[choisis] = True
    proprietaire = np.repeat(np.arange(len(debuts) - 1), np.diff(debuts))
    return np.bincount(relations[masque[proprietaire]], minlength=nb_relations)


def preparer_v1_en_parts(source: Path = DOSSIER_SORTIE / "train.jsonl", cache: Path = CACHE_V2, nb_parts: int = 24) -> list[Path]:
    """Le train du jeu V1 (2Wiki, 166 959 paragraphes) coupé en `nb_parts` fichiers gz, pour que les ouvriers du chargeur le lisent comme
    les parts du jeu V2 (sans tenir 300 Mo de lignes chacun). Fait une fois. Exemple : → `…/lecteur_v2/v1/train-part0000.jsonl.gz` …"""
    dossier = cache / "v1"
    chemins = [dossier / f"train-part{k:04d}.jsonl.gz" for k in range(nb_parts)]
    if all(c.exists() for c in chemins):
        return chemins
    dossier.mkdir(parents=True, exist_ok=True)
    fichiers = [gzip.open(c.with_name(c.name + ".tmp"), "wt", encoding="utf-8", compresslevel=3) for c in chemins]
    with open(source, encoding="utf-8") as f:
        for k, ligne in enumerate(f):
            fichiers[k % nb_parts].write(ligne)
    for c, fichier in zip(chemins, fichiers):
        fichier.close()
        os.replace(c.with_name(c.name + ".tmp"), c)
    return chemins


def taches_de_l_epoque(index: dict, choisis: np.ndarray, parts_v1: list[Path], repetitions_v1: int, graine: int) -> list[tuple[str, list | None]]:
    """Les tâches des ouvriers pour une époque : (chemin d'une part, rangs des lignes tirées — `None` : toutes), dans un ordre tiré au sort ;
    les parts V1 y sont `repetitions_v1` fois. Exemple : 512 parts V2 et 2 × 24 parts V1 → 560 tâches."""
    parts = index["parts"]
    par_part: dict[int, list[int]] = defaultdict(list)
    for p, ligne in zip(index["part"][choisis].tolist(), index["ligne"][choisis].tolist()):
        par_part[p].append(ligne)
    taches = [(str(parts[p]), lignes) for p, lignes in par_part.items()] + [(str(c), None) for c in parts_v1] * repetitions_v1
    random.Random(graine).shuffle(taches)
    return taches


def _torch_jeu_en_flux():
    import torch

    class JeuEnFlux(torch.utils.data.IterableDataset):
        """Le jeu d'une époque pour le chargeur torch : chaque ouvrier lit ses tâches (une part sur `num_workers`), décode et encode les
        lignes tirées, en garde `TAMPON_PAR_OUVRIER`, les trie par longueur, les coupe en lots d'au plus `JETONS_PAR_LOT` jetons (lot ×
        longueur du plus long) et `PARAGRAPHES_PAR_LOT` paragraphes, et rend les lots dans un ordre tiré au sort, déjà assemblés
        (`tableaux_du_lot`, négatifs tirés)."""

        def __init__(self, taches, table, schema, graine: int, jetons_par_lot: int = JETONS_PAR_LOT,
                     paragraphes_par_lot: int = PARAGRAPHES_PAR_LOT) -> None:
            super().__init__()
            self.taches, self.table, self.schema, self.graine = taches, table, schema, graine
            self.jetons_par_lot, self.paragraphes_par_lot = jetons_par_lot, paragraphes_par_lot

        def lots(self, tampon, hasard):
            tampon.sort(key=lambda p: len(p.haches))
            lots, courant = [], []
            for p in tampon:
                if courant and (len(courant) >= self.paragraphes_par_lot or (len(courant) + 1) * len(p.haches) > self.jetons_par_lot):
                    lots.append(courant)
                    courant = []
                courant.append(p)
            if courant:
                lots.append(courant)
            hasard.shuffle(lots)
            for lot in lots:
                t = tableaux_du_lot(lot, echantillonner=True)
                t["nb_paragraphes"] = len(lot)
                yield t

        def __iter__(self):
            info = torch.utils.data.get_worker_info()
            rang, nombre = (info.id, info.num_workers) if info else (0, 1)
            hasard = random.Random(self.graine * 1000 + rang)
            tampon = []
            for chemin, lignes in self.taches[rang::nombre]:
                voulues = None if lignes is None else set(lignes)
                with gzip.open(chemin, "rt", encoding="utf-8") as f:
                    for k, ligne in enumerate(f):
                        if voulues is not None and k not in voulues:
                            continue
                        tampon.append(encoder_ligne(json.loads(ligne), self.table, self.schema, hasard=hasard))
                        if len(tampon) >= TAMPON_PAR_OUVRIER:
                            yield from self.lots(tampon, hasard)
                            tampon = []
            if tampon:
                yield from self.lots(tampon, hasard)

    return JeuEnFlux


def lignes_de_validation_v2(partage: str = "dev", nombre: int = 5000, graine: int = 0, parts_paires: bool | None = True) -> list[str]:
    """`nombre` lignes d'un partage V2 tirées au sort (parts paires : le calage ; impaires : la mesure ; `None` : toutes), qui ont au moins
    un fait gardé ou un négatif gardé. Exemple : dev, 5 000 → 5 000 lignes JSON brutes."""
    parts = parts_du_partage(partage)
    if parts_paires is not None:
        parts = [p for k, p in enumerate(parts) if (k % 2 == 0) == parts_paires]
    lignes = []
    for chemin in parts:
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                x = json.loads(ligne)
                if any(len(fait) <= 8 or fait[8] for fait in x["faits"]) or any(g for *_, g in x.get("negatifs", [])):
                    lignes.append(ligne)
    random.Random(graine).shuffle(lignes)
    return lignes[:nombre]


def _tel_quel(x):
    """Le lot tel que l'ouvrier l'a assemblé (le chargeur torch ne doit pas convertir les tableaux numpy)."""
    return x


def taux_appris(fraction: float, montee: float = 0.02) -> float:
    """Le facteur du taux d'apprentissage selon la part du parcours faite : montée linéaire sur les premiers 2 %, puis cosinus jusqu'à 0.
    Exemple : 0,01 → 0,5 ; 0,51 → 0,5 ; 1 → 0."""
    if fraction < montee:
        return (fraction + 1e-6) / montee
    return 0.5 * (1 + math.cos(math.pi * min(1.0, (fraction - montee) / (1 - montee))))


def entrainer_v2(table: TablePlongements, sortie: Path = CHEMIN_MODELE_V2, epoques: int = 6, lr: float = 3e-4, d: int = 512,
                 couches: int = 8, tetes: int = 8, ouvriers: int = 16, plafond: int = PLAFOND_PAR_RELATION, repetitions_v1: int = 2,
                 parts_max: int | None = None, nom_journal: str = "v2", reprendre: bool = False, graine: int = 0,
                 validation_v2: int = 5000, journal=print) -> tuple:
    """L'entraînement du lecteur V2 : `epoques` tirages équilibrés du train V2 (`tirage_equilibre`) mêlés au train V1 (`repetitions_v1` fois
    par époque, pour ne pas régresser sur 2Wiki), lus en flux par `ouvriers` processus ; AdamW, bf16, gradient borné à 1, taux en montée puis
    cosinus sur le nombre de paragraphes vus ; TensorBoard dans `JOURNAUX_V2/<nom_journal>` (pertes, taux, paragraphes par seconde, heures
    restantes, mesures de validation) ; un point de reprise à la fin de chaque époque (`<sortie>.reprise.pt`). `parts_max` : n'utiliser que
    les N premières parts du train (l'essai court : 5 parts ≈ 1 %). Rend (réseau, historique, infos)."""
    import torch
    from torch.utils.tensorboard import SummaryWriter
    torch.manual_seed(graine)
    torch.backends.cuda.matmul.allow_tf32 = True
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    schema = SCHEMA_V2
    R = len(schema.relations)
    parts = parts_du_partage("train")[:parts_max] if parts_max else None
    index = indexer("train", parts=parts)
    plafond_effectif = plafond if not parts_max else max(200, int(plafond * parts_max / 512))
    t0 = time.time()
    tirages = [tirage_equilibre(index, R, plafond_effectif, graine + e) for e in range(epoques)]
    journal(f"tirages : {[len(x) for x in tirages]} paragraphes par époque ({time.time() - t0:.0f} s)")
    comptes = comptes_du_tirage(index, tirages[0], R)
    journal("faits par relation (époque 1) : " + json.dumps({r: int(c) for r, c in zip(schema.relations, comptes)}, ensure_ascii=False))
    plus = comptes.max()
    poids = np.array([min(10.0, max(1.0, (plus / max(1, c)) ** 0.5)) for c in comptes], np.float32)
    parts_v1 = preparer_v1_en_parts()
    n_v1 = sum(1 for _ in open(DOSSIER_SORTIE / "train.jsonl", encoding="utf-8"))
    total = sum(len(x) for x in tirages) + epoques * repetitions_v1 * n_v1
    reseau = construire_reseau(table, d=d, couches=couches, tetes=tetes, schema=schema).to(appareil)
    appris = [p for p in reseau.parameters() if p.requires_grad]
    optimiseur = torch.optim.AdamW(appris, lr=lr, weight_decay=0.01, fused=appareil == "cuda")
    poids_t = torch.as_tensor(poids).to(appareil)
    depart, vus, historique = 0, 0, []
    reprise = Path(str(sortie) + ".reprise.pt")
    if reprendre and reprise.exists():
        etat = torch.load(reprise, map_location="cpu", weights_only=False)
        reseau.load_state_dict(etat["etat"])
        optimiseur.load_state_dict(etat["optimiseur"])
        depart, vus, historique = etat["epoque"], etat["vus"], etat["historique"]
        journal(f"reprise après l'époque {depart} ({vus:,} paragraphes vus)")
    validation = lignes_de_validation_v2("dev", validation_v2, graine)
    validation_v1 = lire_lignes(DOSSIER_SORTIE / "validation.jsonl")
    ecrivain = SummaryWriter(str(JOURNAUX_V2 / nom_journal))
    JeuEnFlux = _torch_jeu_en_flux()
    debut_course, vus_course = time.time(), 0
    pas = 0
    for epoque in range(depart, epoques):
        reseau.train()
        taches = taches_de_l_epoque(index, tirages[epoque], parts_v1, repetitions_v1, graine + epoque)
        chargeur = torch.utils.data.DataLoader(JeuEnFlux(taches, table, schema, graine + epoque), batch_size=None, num_workers=ouvriers,
                                               prefetch_factor=6 if ouvriers else None, collate_fn=_tel_quel, persistent_workers=False)
        t_epoque = time.time()
        cumul, n_cumul = Counter(), 0
        for t in chargeur:
            nb = t.pop("nb_paragraphes")
            facteur = taux_appris(vus / total)
            for groupe in optimiseur.param_groups:
                groupe["lr"] = lr * facteur
            t = tenseurs(t, appareil)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=appareil == "cuda"):
                p = pertes(reseau, t, poids_t)
            perte = p["etiquettes"] + p["regroupement"] + p["faits"]
            optimiseur.zero_grad(set_to_none=True)
            perte.backward()
            torch.nn.utils.clip_grad_norm_(appris, 1.0)
            optimiseur.step()
            pas += 1
            vus += nb
            vus_course += nb
            n_cumul += 1
            # les pertes s'additionnent sur la carte, en float64 (la même somme, dans le même ordre, que les `float(...)` d'avant) : lire
            # chaque perte à chaque pas faisait attendre la carte trois fois par pas (second audit d'optimisation §1.5) ; lues tous les 100 pas
            for nom, v in p.items():
                v = v.detach().double()
                cumul[nom] = cumul[nom] + v if nom in cumul else v
            if pas % 100 == 0:
                cumul = Counter({nom: float(v) for nom, v in cumul.items()})
                vitesse = vus_course / max(1e-9, time.time() - debut_course)
                reste_h = (total - vus) / max(vitesse, 1e-9) / 3600
                for nom in ("etiquettes", "regroupement", "faits"):
                    ecrivain.add_scalar(f"perte/{nom}", cumul[nom] / n_cumul, vus)
                ecrivain.add_scalar("perte/totale", sum(cumul.values()) / n_cumul, vus)
                ecrivain.add_scalar("course/taux", lr * facteur, vus)
                ecrivain.add_scalar("course/paragraphes_par_s", vitesse, vus)
                ecrivain.add_scalar("course/heures_restantes", reste_h, vus)
                ecrivain.add_scalar("course/epoque", epoque + vus / total, vus)
                if pas % 1000 == 0:
                    journal(f"  époque {epoque + 1} : {vus:,}/{total:,} paragraphes, " +
                            ", ".join(f"{n} {cumul[n] / n_cumul:.4f}" for n in ("etiquettes", "regroupement", "faits")) +
                            f", {vitesse:.0f} p/s, reste {reste_h:.2f} h")
                cumul, n_cumul = Counter(), 0
        mesure_v2 = mesurer_validation(reseau, validation, table, appareil, schema=schema)
        mesure_v1 = mesurer_validation(reseau, validation_v1, table, appareil, schema=schema)
        resume = {"epoque": epoque + 1, "duree_s": round(time.time() - t_epoque, 1), "paragraphes_vus": vus}
        for nom, m in (("v2", mesure_v2), ("v1", mesure_v1)):
            for k in ("rappel_jetons_de_mention", "antecedent_juste", "faits_precision_05", "faits_rappel_05"):
                resume[f"{nom}_{k}"] = m[k]
                ecrivain.add_scalar(f"validation_{nom}/{k}", m[k], vus)
        historique.append(resume)
        ecrivain.flush()
        journal(f"époque {epoque + 1} : {json.dumps(resume, ensure_ascii=False)}")
        temporaire = reprise.with_name(reprise.name + ".tmp")
        torch.save({"etat": reseau.state_dict(), "optimiseur": optimiseur.state_dict(), "epoque": epoque + 1, "vus": vus,
                    "historique": historique, "config": {"d": d, "couches": couches, "tetes": tetes, "schema": schema.nom}}, temporaire)
        os.replace(temporaire, reprise)
    ecrivain.close()
    infos = {"historique": historique, "epoques": epoques, "paragraphes_par_epoque": [len(x) for x in tirages], "v1_par_epoque":
             repetitions_v1 * n_v1, "plafond": plafond_effectif, "lr": lr, "parts_max": parts_max,
             "faits_par_relation_epoque1": {r: int(c) for r, c in zip(schema.relations, comptes)},
             "poids_positifs": [round(float(w), 3) for w in poids], "duree_entrainement_s": round(time.time() - debut_course, 1)}
    return reseau, historique, infos


def caler_v2(reseau, table: TablePlongements, appareil: str, nombre_v2: int = 30000, graine: int = 1, minimum: float = 0.5,
             precision_voulue: float = 0.90) -> tuple[dict, dict]:
    """Les seuils par relation du lecteur V2, calés sur `nombre_v2` paragraphes du dev V2 (parts paires) et la validation V1 ensemble
    (chacun avec ses cases jugeables, `mesurer_validation`) ; rend (seuils, précision de validation par relation)."""
    schema = SCHEMA_V2
    a = mesurer_validation(reseau, lignes_de_validation_v2("dev", nombre_v2, graine), table, appareil, schema=schema)
    b = mesurer_validation(reseau, lire_lignes(DOSSIER_SORTIE / "validation.jsonl"), table, appareil, schema=schema)
    prob = np.concatenate([a["probabilites"], b["probabilites"]])
    etiq = np.concatenate([a["etiquettes_paires"], b["etiquettes_paires"]])
    cases = np.concatenate([a["cases"], b["cases"]])
    poids_faux = np.concatenate([a["poids_faux"], b["poids_faux"]])
    seuils = caler_seuils(prob, etiq, precision_voulue, minimum, cases, schema.relations, poids_faux)
    seuils[schema.autre] = 2.0
    return seuils, precisions_aux_seuils(prob, etiq, cases, seuils, schema.relations, poids_faux)


# ── la mesure du lecteur seul sur un jeu de paragraphes à faits connus ──

def corrige_v2(partage: str, parts: list[Path] | None = None, limite: int | None = None, filtre: bool = True) -> list[dict]:
    """Les paragraphes d'un partage V2 qui ont au moins un fait gardé, au format de `juger` : {titre, texte, cle, faits: [[h, relation, t,
    coréférence, fusion, nom du sujet, forme de l'objet]]} — les faits gardés par le filtre, la relation renommée (« founder » → « founded
    by »), hors de la liste des 100 écartés (« autre » n'est pas une relation que le lecteur écrit). Exemple : test → 94 645 paragraphes lus.

    Avec `filtre=False` (27 octobre 2026, mesures honnêtes) : TOUS les faits alignés, gardés ou non par `garde_par_filtre` (§8.12.3) — le
    filtre retire un tiers des faits du test (182 874 gardés sur 275 660), dont des phrases qui disent le fait sous une forme que ses mots
    par relation ne reconnaissent pas ; la mesure filtrée seule ne voit que les formulations faciles. Exemple : « Ajax … In Etruscan legend »
    (participated in conflict, Trojan War, non gardé) entre au corrigé."""
    sortie = []
    for chemin in (parts if parts is not None else parts_du_partage(partage)):
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                x = json.loads(ligne)
                faits = []
                for fait in x["faits"]:
                    if filtre and len(fait) > 8 and not fait[8]:
                        continue
                    r = dict(SCHEMA_V2.renommer).get(fait[1], fait[1])
                    if r in SCHEMA_V2.indice_relation and r != SCHEMA_V2.autre:
                        faits.append([fait[0], r, fait[2], fait[3], fait[4], fait[5], fait[6]])
                if faits:
                    sortie.append({"titre": x["titre"], "texte": x["texte"], "cle": (x["titre"], x["paragraphe"]), "faits": faits})
                if limite and len(sortie) >= limite:
                    return sortie
    return sortie


def corrige_musique(chemin: Path = DONNEES / "jeux" / "musique" / "musique_ans_v1.0_dev.jsonl") -> list[dict]:
    """Les paragraphes de support du dev de MuSiQue avec leurs triplets (sous-questions « S >> relation », « #k » remplacés) dont la relation
    est l'une des 100 du lecteur V2 et dont l'objet est écrit dans le paragraphe (`banc_musique.objet_dans_le_paragraphe`), au format de
    `juger`, un paragraphe par (titre, texte). Exemple : (« Green (Steve Hillage album) », …, [0, performer, -1, …, « Green », « Steve
    Hillage »])."""
    from mesures.banc_musique import lire_questions, objet_dans_le_paragraphe, sous_questions
    par_paragraphe: dict[tuple[str, str], dict] = {}
    for question in lire_questions(chemin):
        for sq in sous_questions(question):
            if not sq["triplet"] or not sq["texte_support"]:
                continue
            s, r, o = sq["triplet"]
            r = dict(SCHEMA_V2.renommer).get(r, r)
            if r not in SCHEMA_V2.indice_relation or r == SCHEMA_V2.autre or not objet_dans_le_paragraphe(o, sq["texte_support"], r):
                continue
            cle = (sq["titre_support"], sq["texte_support"])
            ligne = par_paragraphe.setdefault(cle, {"titre": cle[0], "texte": cle[1], "cle": cle, "faits": []})
            fait = [0, r, -1, False, False, s, o]
            if fait not in ligne["faits"]:
                ligne["faits"].append(fait)
    return list(par_paragraphe.values())


def corrige_v1(chemin: Path = DOSSIER_SORTIE / "dev.jsonl", limite: int | None = None) -> list[dict]:
    """Le dev du jeu V1 (2Wiki) au format de `juger`, la clé étant le titre (un paragraphe par titre)."""
    sortie = []
    for x in (json.loads(ligne) for ligne in lire_lignes(chemin, limite)):
        sortie.append({"titre": x["titre"], "texte": x["texte"], "cle": x["titre"], "faits": x["faits"]})
    return sortie


def lire_et_juger(lecteur: LecteurParagraphe, corrige: list[dict], relations: tuple[str, ...], lot: int = 64) -> tuple[dict, list]:
    """Le lecteur lit chaque paragraphe du corrigé ; ses faits sont jugés (`juger`, clé du paragraphe). Rend (rapport, lectures)."""
    import torch
    t0 = time.time()
    lectures = lecteur.lire([(x["titre"], x["texte"]) for x in corrige], lot=lot)
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    duree = time.time() - t0
    predictions = {}
    for x, lecture in zip(corrige, lectures):
        predictions[x["cle"]] = [(lecture.entites[h]["nom"], h == 0, r, lecture.entites[t]["nom"]) for h, r, t, _ in lecture.faits]
    rapport = juger(corrige, predictions, relations, cle=lambda ligne: ligne["cle"])
    rapport["vitesse"] = {"paragraphes": len(corrige), "duree_s": round(duree, 1), "paragraphes_par_s": round(len(corrige) / max(duree, 1e-9), 1)}
    return rapport, lectures


def rapport_comparatif(nom_jeu: str, nouveau: dict, ancien: dict | None, relations: tuple[str, ...]) -> str:
    """Le texte d'une mesure : par relation (dans l'ordre des preuves décroissantes), P / R / F1 du lecteur V2 et du V1 côte à côte."""
    lignes = [f"== {nom_jeu} : {nouveau['vitesse']['paragraphes']:,} paragraphes ==",
              f"{'relation':44s} {'preuves':>7s} | V2 {'P':>5s} {'R':>5s} {'F1':>5s} | V1 {'P':>5s} {'R':>5s} {'F1':>5s}"]
    tous = nouveau["tous"]["par_relation"]
    for r in sorted(relations, key=lambda r: -tous[r]["preuves"]) + ["micro"]:
        x = nouveau["tous"]["micro"] if r == "micro" else tous[r]
        if not x["preuves"]:
            continue
        ligne = f"{r[:44]:44s} {x['preuves']:7d} |    {x['precision']:5.3f} {x['rappel']:5.3f} {x['f1']:5.3f}"
        if ancien is not None:
            y = ancien["tous"]["micro"] if r == "micro" else ancien["tous"]["par_relation"].get(r)
            if y and (r == "micro" or r in RELATIONS):
                ligne += f" |    {y['precision']:5.3f} {y['rappel']:5.3f} {y['f1']:5.3f}"
        lignes.append(ligne)
    if ancien is not None:
        communs = [r for r in RELATIONS if tous.get(r, {}).get("preuves")]
        for nom, rap in (("V2", nouveau), ("V1", ancien)):
            c = Counter()
            for r in communs:
                m = rap["tous"]["par_relation"].get(r, {})
                for k in ("preuves", "trouves", "juges", "justes"):
                    c[k] += m.get(k, 0)
            lignes.append(f"micro sur les 26 relations du V1, {nom} : {json.dumps(mesures(c), ensure_ascii=False)}")
    return "\n".join(lignes)


def mesurer_v2(chemin_v2: Path = CHEMIN_MODELE_V2, chemin_v1: Path = CHEMIN_MODELE_DEFAUT, jeux: tuple[str, ...] = ("dev", "test",
               "eval-externes", "2wiki-dev", "musique-dev"), parts_externes: int = 64, sortie: Path | None = None) -> dict:
    """La mesure du lecteur seul, V2 contre V1, sur chaque jeu : dev et test du jeu V2 (tous les paragraphes à faits gardés), eval-externes
    (les `parts_externes` premières parts), le dev de 2Wiki (le jeu V1), MuSiQue dev ; écrit `<sortie>.mesures.json` et `.txt`."""
    v2 = LecteurParagraphe.charger(chemin_v2)
    v1 = LecteurParagraphe.charger(chemin_v1)
    relations = tuple(r for r in SCHEMA_V2.relations if r != SCHEMA_V2.autre)
    sortie = sortie or chemin_v2
    resultats, textes = {}, []
    for jeu in jeux:
        if jeu == "2wiki-dev":
            corrige = corrige_v1()
        elif jeu == "musique-dev":
            corrige = corrige_musique()
        elif jeu == "eval-externes":
            corrige = corrige_v2(jeu, parts_du_partage(jeu)[:parts_externes])
        elif jeu.endswith("-sans-filtre"):
            # tous les faits alignés, sans `garde_par_filtre` (« test-sans-filtre ») : à lire à côté du chiffre filtré
            partage = jeu.removesuffix("-sans-filtre")
            parts = parts_du_partage(partage)[:parts_externes] if partage == "eval-externes" else None
            corrige = corrige_v2(partage, parts, filtre=False)
        else:
            corrige = corrige_v2(jeu)
        r2, _ = lire_et_juger(v2, corrige, relations)
        r1, _ = lire_et_juger(v1, corrige, relations)
        resultats[jeu] = {"v2": r2, "v1": r1}
        textes.append(rapport_comparatif(jeu, r2, r1, relations))
        print(textes[-1], file=sys.stderr, flush=True)
        base = Path(str(sortie).removesuffix(".pt"))
        Path(f"{base}.mesures.json").write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")
        Path(f"{base}.mesures.txt").write_text("\n\n".join(textes), encoding="utf-8")
    return resultats


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--donnees", type=Path, default=DOSSIER_SORTIE)
    p.add_argument("--sortie", type=Path, default=CHEMIN_MODELE_DEFAUT)
    p.add_argument("--epoques", type=int, default=4)
    p.add_argument("--lot", type=int, default=32)
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--d", type=int, default=D)
    p.add_argument("--couches", type=int, default=COUCHES)
    p.add_argument("--tetes", type=int, default=TETES)
    p.add_argument("--limite", type=int, default=None, help="n'utiliser que les N premiers paragraphes de train (essai)")
    p.add_argument("--limite-dev", type=int, default=None)
    p.add_argument("--ouvriers", type=int, default=6)
    p.add_argument("--evaluer-seulement", action="store_true")
    p.add_argument("--recaler", action="store_true", help="recaler les seuils du modèle `--sortie` sur la validation, puis évaluer")
    p.add_argument("--seuil-minimum", type=float, default=0.5)
    p.add_argument("--sans-poids-positifs", dest="poids_positifs", action="store_false",
                   help="tous les positifs pèsent 1 (le lecteur v1)")
    p.add_argument("--v2", action="store_true", help="le lecteur V2 sur le jeu Wikipédia × Wikidata (sortie par défaut : "
                                                       "lecteur_paragraphe_v2.pt)")
    p.add_argument("--mesurer-v2", action="store_true", help="mesurer seulement le modèle V2 `--sortie` contre le V1 installé")
    p.add_argument("--caler-v2", action="store_true", help="recaler seulement les seuils du modèle V2 `--sortie`")
    p.add_argument("--parts-max", type=int, default=None, help="V2 : n'utiliser que les N premières parts du train (essai : 5 ≈ 1 %%)")
    p.add_argument("--plafond", type=int, default=PLAFOND_PAR_RELATION)
    p.add_argument("--repetitions-v1", type=int, default=2)
    p.add_argument("--validation-v2", type=int, default=5000)
    p.add_argument("--calage-v2", type=int, default=30000)
    p.add_argument("--nom-journal", default="v2")
    p.add_argument("--reprendre", action="store_true")
    p.add_argument("--jeux", default="dev,test,eval-externes,2wiki-dev,musique-dev",
                   help="les jeux de --mesurer-v2 ; « test-sans-filtre » : le test V2 avec tous les faits alignés (sans garde_par_filtre)")
    p.add_argument("--sortie-mesures", type=Path, default=None,
                   help="--mesurer-v2 : écrire <ceci>.mesures.json / .txt au lieu de <modèle>.mesures.* (ne pas écraser la mesure de référence)")
    a = p.parse_args(argv)
    import torch
    appareil = "cuda" if torch.cuda.is_available() else "cpu"

    def journal(texte: str) -> None:
        print(texte, file=sys.stderr, flush=True)

    if a.v2 or a.mesurer_v2 or a.caler_v2:
        sortie = a.sortie if a.sortie != CHEMIN_MODELE_DEFAUT else CHEMIN_MODELE_V2
        if a.v2:
            table = charger_table()
            t0 = time.time()
            reseau, historique, infos = entrainer_v2(table, sortie, a.epoques, a.lr, a.d, a.couches, a.tetes, a.ouvriers, a.plafond,
                                                     a.repetitions_v1, a.parts_max, a.nom_journal, a.reprendre, validation_v2=a.validation_v2,
                                                     journal=journal)
            seuils, precision = caler_v2(reseau, table, appareil, a.calage_v2, minimum=a.seuil_minimum)
            infos.update(precision_validation=precision, duree_totale_s=round(time.time() - t0, 1))
            sortie.parent.mkdir(parents=True, exist_ok=True)
            torch.save({"etat": reseau.state_dict(), "config": {"d": a.d, "couches": a.couches, "tetes": a.tetes, "schema": "v2"},
                        "seuils": seuils, "table_mots": table.mots, "table_vecteurs": table.vecteurs, "infos": infos}, sortie)
            journal(f"modèle écrit : {sortie} ; seuils : {json.dumps({r: round(v, 3) for r, v in seuils.items()}, ensure_ascii=False)}")
        if a.caler_v2:
            sauve = torch.load(sortie, map_location="cpu", weights_only=False)
            lecteur = LecteurParagraphe.charger(sortie)
            sauve["seuils"], precision = caler_v2(lecteur.reseau, lecteur.table, appareil, a.calage_v2, minimum=a.seuil_minimum)
            sauve.setdefault("infos", {})["precision_validation"] = precision
            torch.save(sauve, sortie)
            journal(f"seuils recalés : {json.dumps({r: round(v, 3) for r, v in sauve['seuils'].items()}, ensure_ascii=False)}")
        mesurer_v2(sortie, jeux=tuple(a.jeux.split(",")), sortie=a.sortie_mesures)
        return

    if a.recaler:
        sauve = torch.load(a.sortie, map_location="cpu", weights_only=False)
        lecteur = LecteurParagraphe.charger(a.sortie)
        finale = mesurer_validation(lecteur.reseau, lire_lignes(a.donnees / "validation.jsonl"), lecteur.table, appareil)
        sauve["seuils"] = caler_seuils(finale["probabilites"], finale["etiquettes_paires"], minimum=a.seuil_minimum, cases=finale["cases"])
        sauve.setdefault("infos", {})["calage"] = {"minimum": a.seuil_minimum, "par_case": True}
        sauve["infos"]["precision_validation"] = precisions_aux_seuils(finale["probabilites"], finale["etiquettes_paires"], finale["cases"],
                                                                       sauve["seuils"])
        torch.save(sauve, a.sortie)
        journal(f"seuils recalés : {json.dumps({r: round(v, 3) for r, v in sauve['seuils'].items()})}")
    elif not a.evaluer_seulement:
        table = charger_table()
        train = lire_lignes(a.donnees / "train.jsonl", a.limite)
        validation = lire_lignes(a.donnees / "validation.jsonl")
        journal(f"train {len(train):,} paragraphes, validation {len(validation):,}")
        t0 = time.time()
        poids = poids_des_positifs(a.donnees / "stats.json") if a.poids_positifs else None
        if poids is not None:
            journal("poids des positifs : " + json.dumps({r: round(float(w), 2) for r, w in zip(RELATIONS, poids)}))
        reseau, historique = entrainer(train, validation, table, a.epoques, a.lot, a.lr, appareil, a.d, a.couches, a.tetes, a.ouvriers,
                                       journal=journal, poids_positifs=poids)
        finale = mesurer_validation(reseau, validation, table, appareil)
        seuils = caler_seuils(finale["probabilites"], finale["etiquettes_paires"], minimum=a.seuil_minimum, cases=finale["cases"])
        precision_validation = precisions_aux_seuils(finale["probabilites"], finale["etiquettes_paires"], finale["cases"], seuils)
        journal(f"seuils : {json.dumps({r: round(s, 3) for r, s in seuils.items()})}")
        a.sortie.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"etat": reseau.state_dict(), "config": {"d": a.d, "couches": a.couches, "tetes": a.tetes}, "seuils": seuils,
                    "table_mots": table.mots, "table_vecteurs": table.vecteurs,
                    "infos": {"historique": historique, "train": len(train), "validation": len(validation), "epoques": a.epoques,
                              "lot": a.lot, "lr": a.lr, "duree_entrainement_s": round(time.time() - t0, 1),
                              "poids_positifs": None if poids is None else [round(float(w), 3) for w in poids],
                              "precision_validation": precision_validation}}, a.sortie)
        journal(f"modèle écrit : {a.sortie} ({time.time() - t0:.0f} s)")
    rapport = evaluer_dev(a.sortie, a.donnees / "dev.jsonl", a.sortie, a.limite_dev)
    print(rapport_lisible(rapport))


if __name__ == "__main__":
    main()
